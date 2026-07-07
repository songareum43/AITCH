"""
RAG 검색 결과를 사람이 읽기 좋게 보여주는 CLI 도구.

Qdrant 대시보드는 숫자·raw JSON 위주라 직관적으로 확인하기 어려워서,
쿼리 하나 던지면 컬렉션별 상위 결과를 요약해서 보여줍니다.

실행 예:
    python -m src.agent_service.search_cli "RF 반사 전력이 높을 때 뭘 확인해야 해"
    python -m src.agent_service.search_cli "TTTM이 뭐야" --collection process_knowledge
    python -m src.agent_service.search_cli "focus ring wear" --top-k 5
    python -m src.agent_service.search_cli "TTTM 편차 확인해야 하나요" --synonyms --rerank
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from src.agent_service.reranker import rerank as rerank_candidates
from src.agent_service.synonyms import expand_query
from src.agent_service.vectordb import EMBEDDING_MODEL_NAME, embed_text, get_qdrant_client

# 컬렉션별로 결과를 요약할 때 보여줄 대표 필드 (id 필드, 제목 필드, 본문 필드)
DISPLAY_FIELDS = {
    "error_manual": ("manual_id", "symptom", "troubleshooting_steps"),
    "historical_case": ("case_id", "situation", "lesson"),
    "process_knowledge": ("knowledge_id", "topic", "principle"),
    "recipe_change_log": ("log_id", None, None),
}

ALL_COLLECTIONS = ["error_manual", "historical_case", "process_knowledge", "recipe_change_log"]
RERANK_POOL_SIZE = 10


def _summarize(collection: str, payload: dict, max_len: int = 160) -> str:
    id_field, title_field, body_field = DISPLAY_FIELDS.get(collection, (None, None, None))
    parts = []
    if id_field and id_field in payload:
        parts.append(f"[{payload[id_field]}]")
    if title_field and title_field in payload:
        parts.append(str(payload[title_field])[:60])
    elif "heading" in payload:  # OCR 원본 청크
        parts.append(str(payload["heading"])[:60])
    title = " ".join(parts)

    body_key = body_field if (body_field and body_field in payload) else ("text" if "text" in payload else None)
    body = str(payload.get(body_key, ""))[:max_len].replace("\n", " ") if body_key else ""
    return title, body


def _rerank_text(collection: str, payload: dict) -> str:
    """Reranker 채점용 텍스트 (요약 표시용 160자 제한 없이, 대표 필드를 넉넉히 이어붙임)."""
    title, body = _summarize(collection, payload, max_len=800)
    return f"{title} {body}"


def search(
    query: str,
    collections: list[str],
    top_k: int = 3,
    use_synonyms: bool = False,
    use_reranker: bool = False,
) -> None:
    """쿼리 하나를 지정된 컬렉션들에서 검색해 상위 결과를 콘솔에 출력합니다."""
    client = get_qdrant_client()
    query_text = expand_query(query) if use_synonyms else query
    vector = embed_text(query_text)

    print(f"\n쿼리: \"{query}\" (모델: {EMBEDDING_MODEL_NAME}"
          f"{', 동의어확장' if use_synonyms else ''}{', Reranker' if use_reranker else ''})\n{'=' * 70}")
    if use_synonyms and query_text != query:
        print(f"확장된 쿼리: \"{query_text}\"")
    for collection in collections:
        fetch_limit = RERANK_POOL_SIZE if use_reranker else top_k
        try:
            results = client.query_points(collection_name=collection, query=vector, limit=fetch_limit).points
            if use_reranker:
                results = rerank_candidates(query_text, results, lambda p: _rerank_text(collection, p.payload), top_k=top_k)
        except Exception as e:
            print(f"\n[{collection}] 검색 실패: {e}")
            continue

        print(f"\n[{collection}] (top {top_k})")
        if not results:
            print("  결과 없음 (컬렉션이 비어있을 수 있음)")
            continue
        for rank, point in enumerate(results, start=1):
            title, body = _summarize(collection, point.payload)
            print(f"  {rank}. (score={point.score:.3f}) {title}")
            if body:
                print(f"     {body}{'...' if len(body) >= 160 else ''}")


def main():
    parser = argparse.ArgumentParser(description="RAG 검색 결과를 사람이 읽기 좋게 출력합니다.")
    parser.add_argument("query", help="검색할 질문/키워드")
    parser.add_argument("--collection", default=None, help="특정 컬렉션만 검색 (기본: 4종 전체)")
    parser.add_argument("--top-k", type=int, default=3, help="컬렉션당 상위 몇 개를 보여줄지 (기본 3)")
    parser.add_argument("--synonyms", action="store_true", help="동의어 사전으로 쿼리 확장")
    parser.add_argument("--rerank", action="store_true", help="Reranker(bge-reranker-v2-m3)로 재정렬")
    args = parser.parse_args()

    collections = [args.collection] if args.collection else ALL_COLLECTIONS
    search(args.query, collections, top_k=args.top_k, use_synonyms=args.synonyms, use_reranker=args.rerank)


if __name__ == "__main__":
    main()
