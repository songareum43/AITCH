"""
[일회성 정리] 기존에 Qdrant에 적재된 raw OCR 포인트(error_manual_ocr.jsonl)를 삭제한다.

배경: error_manual_ocr.jsonl(577청크)은 84%가 플라즈마 클리너 raw 덤프이고, 해당 지식은
큐레이션 골든셋(ERR-*)으로 이미 커버됨. RIE 매뉴얼은 vision 추출본이 더 우수해 OCR을
KB에서 제외하기로 결정(qdrant_ingest.py의 INGEST_JOBS에서도 제거). 이 스크립트는 이미
DB에 남아있는 OCR 포인트를 정리한다.

대상 point_id는 rag_kb/error_manual/error_manual_ocr.jsonl 의 manual_id 로부터 결정론적으로 재계산하므로
정확히 OCR이 적재한 포인트만 지운다(다른 소스 무영향). 기본 모델 컬렉션 + 비교 모델 컬렉션 모두 처리.

실행: python -m src.agent_service.script.cleanup_ocr_points [--dry-run]
사전조건: docker compose up -d 로 qdrant 가 떠 있어야 함.
"""

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from src.agent_service.vectordb import (
    EMBEDDING_MODEL_COMPARISON,
    _point_id,
    collection_name_for,
    get_qdrant_client,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s │ %(levelname)-7s │ [CleanupOCR] %(message)s")
log = logging.getLogger("cleanup-ocr")

RAG_KB_DIR = Path(__file__).resolve().parents[1] / "rag_kb"
OCR_FILE = RAG_KB_DIR / "error_manual" / "error_manual_ocr.jsonl"
BASE_COLLECTION = "error_manual"
ID_FIELD = "manual_id"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="삭제하지 않고 대상 건수만 출력")
    args = parser.parse_args()

    if not OCR_FILE.exists():
        log.error(f"OCR 소스 파일 없음: {OCR_FILE} — 삭제할 point_id를 재계산할 수 없습니다.")
        sys.exit(1)

    record_ids = [json.loads(line)[ID_FIELD] for line in OCR_FILE.open(encoding="utf-8") if line.strip()]
    log.info(f"OCR 레코드 {len(record_ids)}건 로드 (예: {record_ids[0]})")

    # OCR은 기본 모델 컬렉션 + 비교 모델 컬렉션 두 곳에 적재됨
    collections = [BASE_COLLECTION, collection_name_for(BASE_COLLECTION, EMBEDDING_MODEL_COMPARISON)]
    client = get_qdrant_client()
    existing = {c.name for c in client.get_collections().collections}

    for coll in collections:
        if coll not in existing:
            log.warning(f"컬렉션 없음, 스킵: {coll}")
            continue
        point_ids = [_point_id(coll, rid) for rid in record_ids]
        before = client.count(collection_name=coll, exact=True).count
        if args.dry_run:
            log.info(f"[dry-run] {coll}: 현재 {before}건 중 OCR {len(point_ids)}건 삭제 예정")
            continue
        client.delete(collection_name=coll, points_selector=point_ids)
        after = client.count(collection_name=coll, exact=True).count
        log.info(f"{coll}: {before} → {after} ({before - after}건 삭제)")

    log.info("완료" + (" (dry-run)" if args.dry_run else ""))


if __name__ == "__main__":
    main()
