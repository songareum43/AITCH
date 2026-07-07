"""
[공용] PDF OCR 추출 유틸리티 (팀원 D — 장비 매뉴얼 비정형 텍스트 파이프라인)

스캔 이미지 기반 PDF(텍스트 레이어 없음)를 페이지별 이미지로 렌더링한 뒤
Tesseract OCR로 텍스트를 추출합니다. 로컬 실행(외부 API 미사용) — 문서가
외부로 나가지 않아야 한다는 보안 요구사항(로컬 LLM 방향)과 일치합니다.
"""

import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytesseract
from PIL import Image

logging.basicConfig(level=logging.INFO, format="%(asctime)s │ %(levelname)-7s │ [OCR] %(message)s")
log = logging.getLogger("ocr")

# winget 설치 시 PATH가 즉시 갱신되지 않는 환경(Windows)을 위한 폴백 경로
_POPPLER_FALLBACK = list(
    Path("C:/Users/") .glob("*/AppData/Local/Microsoft/WinGet/Packages/oschwartz10612.Poppler_*/poppler-*/Library/bin")
)
_TESSERACT_FALLBACK = "C:/Program Files/Tesseract-OCR/tesseract.exe"


def _resolve_pdftoppm() -> str:
    """pdftoppm 실행 파일 경로를 PATH 또는 winget 설치 경로에서 찾습니다."""
    found = shutil.which("pdftoppm")
    if found:
        return found
    for cand in _POPPLER_FALLBACK:
        exe = cand / "pdftoppm.exe"
        if exe.exists():
            return str(exe)
    raise RuntimeError("pdftoppm을 찾을 수 없습니다. poppler를 설치하세요 (winget install oschwartz10612.Poppler).")


def _configure_tesseract() -> None:
    """pytesseract가 사용할 tesseract.exe 경로를 설정합니다."""
    found = shutil.which("tesseract")
    if found:
        pytesseract.pytesseract.tesseract_cmd = found
        return
    if Path(_TESSERACT_FALLBACK).exists():
        pytesseract.pytesseract.tesseract_cmd = _TESSERACT_FALLBACK
        return
    raise RuntimeError("tesseract를 찾을 수 없습니다 (winget install tesseract-ocr.tesseract).")


def render_pdf_to_images(pdf_path: str, out_dir: str, dpi: int = 200) -> list[str]:
    """PDF의 각 페이지를 PNG 이미지로 렌더링하고 생성된 파일 경로 목록을 반환합니다."""
    pdftoppm = _resolve_pdftoppm()
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    prefix = str(Path(out_dir) / Path(pdf_path).stem)
    subprocess.run([pdftoppm, "-png", "-r", str(dpi), pdf_path, prefix], check=True)
    images = sorted(Path(out_dir).glob(f"{Path(pdf_path).stem}-*.png"))
    log.info(f"{Path(pdf_path).name}: {len(images)}페이지 렌더링 완료")
    return [str(p) for p in images]


def ocr_pdf(pdf_path: str, image_cache_dir: str, lang: str = "eng", dpi: int = 200) -> str:
    """PDF 전체를 OCR하여 페이지 구분자(\\f)를 포함한 전체 텍스트를 반환합니다."""
    _configure_tesseract()
    image_paths = render_pdf_to_images(pdf_path, image_cache_dir, dpi=dpi)
    pages = []
    for img_path in image_paths:
        text = pytesseract.image_to_string(Image.open(img_path), lang=lang)
        pages.append(text)
    log.info(f"{Path(pdf_path).name}: OCR 완료 ({len(pages)}페이지, {sum(len(p) for p in pages)}자)")
    return "\f".join(pages)
