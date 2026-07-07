"""
RAG 지식베이스(rag_kb/<컬렉션>/*.jsonl) 문서를 임베딩하여 Qdrant 컬렉션에 적재하는 스크립트.

실행: python -m src.agent_service.qdrant_ingest
사전 조건: docker compose up -d 로 qdrant 서비스가 떠 있어야 하고, qdrant_init.py로 컬렉션이 생성돼 있어야 함
"""

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from src.agent_service.vectordb import EMBEDDING_MODEL_COMPARISON, collection_name_for, get_qdrant_client, upsert_jsonl

logging.basicConfig(level=logging.INFO, format="%(asctime)s │ %(levelname)-7s │ [QdrantIngest] %(message)s")
log = logging.getLogger("qdrant-ingest")

RAG_KB_DIR = Path(__file__).resolve().parent / "rag_kb"

# (컬렉션명, JSONL 상대경로(컬렉션 폴더 하위), ID 필드, 임베딩 텍스트 생성 함수)
# rag_kb/는 컬렉션별 폴더로 분리됨: error_manual/ · historical_case/ · recipe_change_log/ · process_knowledge/ · _shared/
# Recipe Change Log DB는 R2R 로직 개정 확정 전이라 아직 미포함
INGEST_JOBS = [
    (
        "error_manual",
        "error_manual/error_manual.jsonl",
        "manual_id",
        lambda r: f"{r['symptom']}\n{r['troubleshooting_steps']}",
    ),
    (
        "process_knowledge",
        "process_knowledge/process_knowledge.jsonl",
        "knowledge_id",
        lambda r: f"{r['topic']}\n{r['principle']}",
    ),
    (
        "historical_case",
        "historical_case/historical_case.jsonl",
        "case_id",
        lambda r: f"{r['situation']}\n{r['action_taken']}\n{r['lesson']}",
    ),
    # [제외] error_manual_ocr.jsonl — 스캔 매뉴얼 raw OCR 청크.
    # 577청크 중 486(84%)이 플라즈마 클리너(march/plasmod/autoglow) raw 덤프이고,
    # 이 지식은 큐레이션 골든셋(ERR-*) 7건으로 이미 커버됨. RIE 매뉴얼(oxford_plasmalab80,
    # plasmatherm_790)은 vision 추출본이 CJK 정제·구조화되어 더 우수 → OCR은 노이즈로 판단해 적재 제외.
    # (기존 DB 적재분은 cleanup 스크립트로 삭제 — manual_id "OCR-*" 포인트)
    (
        # script/vision_llm_crawler.py 산출물 — 페이지 이미지를 Vision LLM으로 읽어 추출(표/그림 포함).
        # 핵심 필드(symptom/troubleshooting_steps)를 기존 스키마와 동일하게 맞춰 같은 컬렉션에 추가 적재.
        # 크롤러 --out 산출물을 rag_kb/error_manual/ 로 옮겨두면 인식됨(없으면 아래 존재체크에서 스킵).
        "error_manual",
        "error_manual/error_manual_vision.jsonl",
        "manual_id",
        lambda r: f"{r['symptom']}\n{r['troubleshooting_steps']}",
    ),
    (
        "process_knowledge",
        "process_knowledge/process_knowledge_vision.jsonl",
        "knowledge_id",
        lambda r: f"{r['topic']}\n{r['principle']}",
    ),
]


def main():
    """RAG_KB_DIR 아래 JSONL 소스 문서를 기본 모델(KURE-v1)과 비교 모델(bge-m3) 컬렉션에 각각 적재합니다."""
    client = get_qdrant_client()
    for collection_name, filename, id_field, text_builder in INGEST_JOBS:
        jsonl_path = RAG_KB_DIR / filename
        if not jsonl_path.exists():
            log.warning(f"소스 파일 없음, 스킵: {jsonl_path}")
            continue
        upsert_jsonl(client, collection_name, str(jsonl_path), text_builder, id_field)
        compare_name = collection_name_for(collection_name, EMBEDDING_MODEL_COMPARISON)
        upsert_jsonl(client, compare_name, str(jsonl_path), text_builder, id_field, model_name=EMBEDDING_MODEL_COMPARISON)


if __name__ == "__main__":
    main()
