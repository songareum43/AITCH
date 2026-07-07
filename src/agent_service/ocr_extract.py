"""
장비 매뉴얼 PDF(스캔 이미지) → OCR → 계층적 청킹 파이프라인 (증분 처리).

rag_kb/error_manual/raw_manuals/*.pdf 를 처리하여 rag_kb/error_manual/error_manual_ocr.jsonl 에
청크 단위 레코드를 씁니다. 이미 처리한 PDF는 내용이 안 바뀌었으면 다시 OCR하지 않습니다
(rag_kb/error_manual/ocr_cache/manifest.json 에 파일별 해시를 기록해 변경 여부를 판단).

실행: python -m src.agent_service.ocr_extract [--limit N] [--force]
사전 조건: poppler(pdftoppm), tesseract 설치 (README 참고)

한 번에 OCR+청킹+임베딩+Qdrant 적재까지 다 하려면 pipeline.py를 실행하세요.
"""

import argparse
import hashlib
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from src.agent_service.chunking import hierarchical_chunk
from src.agent_service.ocr import ocr_pdf

for _stream in (sys.stdout, sys.stderr):
    if _stream.encoding and _stream.encoding.lower() != "utf-8":
        _stream.reconfigure(encoding="utf-8")

logging.basicConfig(level=logging.INFO, format="%(asctime)s │ %(levelname)-7s │ [OcrExtract] %(message)s")
log = logging.getLogger("ocr-extract")

_ERROR_MANUAL_DIR = Path(__file__).resolve().parent / "rag_kb" / "error_manual"
RAW_MANUALS_DIR = _ERROR_MANUAL_DIR / "raw_manuals"
IMAGE_CACHE_DIR = _ERROR_MANUAL_DIR / "ocr_cache"
OUTPUT_PATH = _ERROR_MANUAL_DIR / "error_manual_ocr.jsonl"
MANIFEST_PATH = IMAGE_CACHE_DIR / "manifest.json"

MIN_CHUNK_CHARS = 40  # 표지/목차/한 줄짜리 OCR 잡음 청크 제외


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_manifest() -> dict:
    if MANIFEST_PATH.exists():
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    return {}


def _save_manifest(manifest: dict) -> None:
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_existing_records() -> list[dict]:
    if not OUTPUT_PATH.exists():
        return []
    with open(OUTPUT_PATH, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def process_pdf(pdf_path: Path) -> list[dict]:
    """PDF 한 개를 OCR + 청킹하여 레코드 리스트로 변환합니다 (너무 짧은 잡음 청크는 제외)."""
    text = ocr_pdf(str(pdf_path), str(IMAGE_CACHE_DIR / pdf_path.stem))
    chunks = [c for c in hierarchical_chunk(text) if len(c["text"]) >= MIN_CHUNK_CHARS]
    records = []
    for i, chunk in enumerate(chunks):
        records.append(
            {
                "manual_id": f"OCR-{pdf_path.stem}-{i:04d}",
                "source_file": pdf_path.name,
                "heading": chunk["heading"],
                "chunk_index": chunk["chunk_index"],
                "text": chunk["text"],
            }
        )
    log.info(f"{pdf_path.name}: {len(records)}개 청크 생성")
    return records


def run_ocr_pipeline(limit: int = None, force: bool = False) -> int:
    """신규/변경된 PDF만 OCR+청킹하고, 기존 결과와 합쳐 error_manual_ocr.jsonl을 갱신합니다.

    이미 처리했고 내용도 그대로인 PDF는 건너뜁니다 (manifest.json 해시 비교).
    반환값: 이번 실행에서 새로 처리한 PDF 개수.
    """
    pdf_files = sorted(RAW_MANUALS_DIR.glob("*.pdf"))
    if limit:
        pdf_files = pdf_files[:limit]
    if not pdf_files:
        log.warning(f"처리할 PDF 없음: {RAW_MANUALS_DIR}")
        return 0

    manifest = _load_manifest()
    existing_records = _load_existing_records()

    to_process = []
    for pdf_path in pdf_files:
        file_hash = _file_hash(pdf_path)
        if not force and manifest.get(pdf_path.name) == file_hash:
            log.info(f"{pdf_path.name}: 변경 없음, OCR 스킵")
            continue
        to_process.append((pdf_path, file_hash))

    if not to_process:
        log.info("신규/변경된 PDF 없음 — OCR 스킵")
        return 0

    # 재처리 대상 파일의 기존 청크는 제거하고 새로 생성한 청크로 교체
    reprocessed_files = {p.name for p, _ in to_process}
    kept_records = [r for r in existing_records if r["source_file"] not in reprocessed_files]

    new_records = []
    for pdf_path, file_hash in to_process:
        new_records.extend(process_pdf(pdf_path))
        manifest[pdf_path.name] = file_hash

    all_records = kept_records + new_records
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        for record in all_records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    _save_manifest(manifest)

    log.info(
        f"{len(to_process)}개 PDF 신규 처리 ({len(new_records)}청크), "
        f"기존 유지 {len(kept_records)}청크, 총 {len(all_records)}청크를 {OUTPUT_PATH}에 저장"
    )
    return len(to_process)


def main():
    """CLI 진입점: rag_kb/error_manual/raw_manuals/의 신규/변경 PDF만 OCR·청킹합니다."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="처리할 PDF 개수 제한 (테스트용)")
    parser.add_argument("--force", action="store_true", help="변경 여부와 무관하게 전체 재처리")
    args = parser.parse_args()
    run_ocr_pipeline(limit=args.limit, force=args.force)


if __name__ == "__main__":
    main()
