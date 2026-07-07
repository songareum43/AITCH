"""
골든 질문셋(rag_kb/_shared/golden_set.jsonl) 기준 검색 품질 평가 스크립트.

각 질문을 지정된 컬렉션에서 검색해, 정답 문서가 top-K 안에 들어오는지로
Recall@K와 MRR(Mean Reciprocal Rank)을 계산합니다. 기본 모델과 비교 모델을
동일한 골든셋으로 비교하고, 동의어 확장(synonyms.py)과 Reranker(reranker.py)를
켜고 끈 조합별로도 비교합니다 (EMBEDDING_MODEL / EMBEDDING_MODEL_COMPARISON 환경변수 기준).

실행: python -m src.agent_service.eval_golden_set
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from src.agent_service.reranker import rerank
from src.agent_service.synonyms import expand_query
from src.agent_service.vectordb import (
    EMBEDDING_MODEL_COMPARISON,
    EMBEDDING_MODEL_NAME,
    collection_name_for,
    embed_text,
    get_qdrant_client,
)

for _stream in (sys.stdout, sys.stderr):
    if _stream.encoding and _stream.encoding.lower() != "utf-8":
        _stream.reconfigure(encoding="utf-8")

GOLDEN_SET_PATH = Path(__file__).resolve().parent / "rag_kb" / "_shared" / "golden_set.jsonl"
RESULTS_PATH = Path(__file__).resolve().parent / "rag_kb" / "_shared" / "golden_set_eval_results.json"
K_VALUES = (1, 3, 5)
RERANK_POOL_SIZE = 10  # reranker에 넘길 1차 검색 후보 수 (top_k보다 넉넉하게)

_ID_FIELD = {
    "error_manual": "manual_id",
    "historical_case": "case_id",
    "process_knowledge": "knowledge_id",
    "recipe_change_log": "log_id",
}
_PREVIEW_FIELD = {
    "error_manual": "symptom",
    "historical_case": "situation",
    "process_knowledge": "topic",
    "recipe_change_log": None,
}


def load_golden_set() -> list[dict]:
    with open(GOLDEN_SET_PATH, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _id_field_for(collection: str) -> str:
    return _ID_FIELD[collection]


def _preview(collection: str, payload: dict) -> str:
    field = _PREVIEW_FIELD.get(collection)
    if field and field in payload:
        return str(payload[field])[:100]
    return str(payload.get("heading") or payload.get("text", ""))[:100]


def _rerank_text(collection: str, payload: dict) -> str:
    """Reranker 채점용 텍스트. preview(100자)보다 길게, 문서의 핵심 내용을 담아 구성합니다."""
    if collection == "error_manual":
        if "symptom" in payload:
            return f"{payload.get('symptom', '')} {payload.get('troubleshooting_steps', '')}"[:1000]
        return f"{payload.get('heading', '')} {payload.get('text', '')}"[:1000]
    if collection == "process_knowledge":
        return f"{payload.get('topic', '')} {payload.get('principle', '')}"[:1000]
    if collection == "historical_case":
        return f"{payload.get('situation', '')} {payload.get('action_taken', '')} {payload.get('lesson', '')}"[:1000]
    return str(payload.get("text", ""))[:1000]


def evaluate(
    model_name: str = None,
    top_k: int = max(K_VALUES),
    use_synonyms: bool = False,
    use_reranker: bool = False,
) -> dict:
    """골든셋 전체를 평가해 문항별 결과(실제 검색된 top-K 포함)와 집계 지표를 반환합니다."""
    client = get_qdrant_client()
    questions = load_golden_set()

    rows = []
    for q in questions:
        collection_base = q["expected_collection"]
        collection = collection_name_for(collection_base, model_name)
        query_text = expand_query(q["query"]) if use_synonyms else q["query"]
        id_field = _id_field_for(collection_base)
        fetch_limit = RERANK_POOL_SIZE if use_reranker else top_k
        try:
            vector = embed_text(query_text, model_name=model_name)
            candidates = client.query_points(collection_name=collection, query=vector, limit=fetch_limit).points
            if use_reranker:
                candidates = rerank(query_text, candidates, lambda p: _rerank_text(collection_base, p.payload), top_k=top_k)
        except Exception as e:
            rows.append({**q, "rank": None, "retrieved": [], "error": str(e)})
            continue

        retrieved = [
            {
                "rank": i,
                "id": point.payload.get(id_field),
                "score": round(float(point.score), 4),
                "preview": _preview(collection_base, point.payload),
            }
            for i, point in enumerate(candidates, start=1)
        ]
        rank = next((r["rank"] for r in retrieved if str(r["id"]) == str(q["expected_id"])), None)
        rows.append({**q, "rank": rank, "retrieved": retrieved})

    n = len(rows)
    metrics = {f"recall@{k}": sum(1 for r in rows if r["rank"] is not None and r["rank"] <= k) / n for k in K_VALUES}
    metrics["mrr"] = sum((1 / r["rank"]) if r["rank"] else 0 for r in rows) / n
    metrics["misses"] = [r["qid"] for r in rows if r["rank"] is None]
    return {"rows": rows, "metrics": metrics}


def main():
    """기본/비교 모델 x 동의어확장/Reranker 조합을 골든셋으로 평가하고,
    문항별 실제 검색 결과를 rag_kb/_shared/golden_set_eval_results.json에 저장합니다."""
    all_results = {}
    configs = [
        ("primary", f"{EMBEDDING_MODEL_NAME} (기본)", None, False, False),
        ("primary_syn", f"{EMBEDDING_MODEL_NAME} (기본) + 동의어확장", None, True, False),
        ("primary_rerank", f"{EMBEDDING_MODEL_NAME} (기본) + Reranker", None, False, True),
        ("primary_syn_rerank", f"{EMBEDDING_MODEL_NAME} (기본) + 동의어확장 + Reranker", None, True, True),
        ("comparison", f"{EMBEDDING_MODEL_COMPARISON} (비교군)", EMBEDDING_MODEL_COMPARISON, False, False),
        ("comparison_rerank", f"{EMBEDDING_MODEL_COMPARISON} (비교군) + Reranker", EMBEDDING_MODEL_COMPARISON, False, True),
    ]
    for key, label, model_name, use_synonyms, use_reranker in configs:
        print(f"\n{'=' * 60}\n{label}\n{'=' * 60}")
        result = evaluate(model_name=model_name, use_synonyms=use_synonyms, use_reranker=use_reranker)
        m = result["metrics"]
        for k in K_VALUES:
            print(f"  Recall@{k}: {m[f'recall@{k}']:.1%}")
        print(f"  MRR:       {m['mrr']:.3f}")
        if m["misses"]:
            print(f"  미검출 문항: {', '.join(m['misses'])}")
        all_results[key] = {"model": model_name or EMBEDDING_MODEL_NAME, "label": label, **result}

    RESULTS_PATH.write_text(json.dumps(all_results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n문항별 상세 결과 저장: {RESULTS_PATH}")


if __name__ == "__main__":
    main()
