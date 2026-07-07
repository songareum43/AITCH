"""
PDF → RAG 원클릭 파이프라인.

rag_kb/error_manual/raw_manuals/에 매뉴얼 PDF를 넣고 이 스크립트 하나만 실행하면:
1) 신규/변경된 PDF만 OCR + 계층적 청킹 (ocr_extract.run_ocr_pipeline)
2) rag_kb/<컬렉션>/*.jsonl 전체를 KURE-v1 + bge-m3로 임베딩해 Qdrant에 적재 (qdrant_ingest.main)
   — 임베딩도 증분(변경 없는 레코드는 재임베딩 스킵)이라 반복 실행에 안전합니다.

실행: python -m src.agent_service.pipeline [--limit N] [--force-ocr]
사전 조건: docker compose up -d 로 qdrant 서비스가 떠 있어야 함
"""

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from src.agent_service.ocr_extract import run_ocr_pipeline
from src.agent_service.qdrant_ingest import main as ingest_main

for _stream in (sys.stdout, sys.stderr):
    if _stream.encoding and _stream.encoding.lower() != "utf-8":
        _stream.reconfigure(encoding="utf-8")

logging.basicConfig(level=logging.INFO, format="%(asctime)s │ %(levelname)-7s │ [Pipeline] %(message)s")
log = logging.getLogger("pipeline")


def main():
    """OCR(증분) → Qdrant 적재(증분)를 순서대로 실행합니다."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="OCR 처리할 PDF 개수 제한 (테스트용)")
    parser.add_argument("--force-ocr", action="store_true", help="변경 여부와 무관하게 전체 PDF 재OCR")
    args = parser.parse_args()

    log.info("1/2 단계: PDF OCR + 청킹")
    new_pdf_count = run_ocr_pipeline(limit=args.limit, force=args.force_ocr)
    log.info(f"OCR 완료 — 신규/변경 PDF {new_pdf_count}개 처리")

    log.info("2/2 단계: Qdrant 임베딩 적재")
    ingest_main()
    log.info("파이프라인 완료")


if __name__ == "__main__":
    main()
