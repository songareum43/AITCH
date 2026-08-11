"""선화 전처리 — 배경 투명화 + 여백 잘라내기 + 좌표계 실측.

왜 필요한가
  ① **다크모드**: 흰 배경 그대로면 어두운 화면에 흰 판이 뜬다. 배경을 투명으로 빼면
     선만 남아 라이트/다크 양쪽에 얹힌다 (styles.css 의 테마 토큰과 충돌하지 않음).
  ② **좌표계**: ToolOverview 의 `ART_W`/`ART_H` 는 SVG viewBox 값이고, 실제 이미지
     픽셀 크기와 **정확히 같아야** 히트스팟이 정렬된다. 이 스크립트가 실측값을 찍어준다.
  ③ **여백**: 그림 주변 빈 공간을 잘라야 히어로에서 실제로 크게 보인다. 잘라내면
     좌표계가 바뀌므로 ①②③ 을 한 번에 처리해 값을 한 번만 갱신한다.

사용법 (frontend/ 에서)
    python tools/prep_lineart.py public/tool-lineart.png

    --keep-bg         배경을 투명화하지 않는다 (이미 투명하거나 배경을 살릴 때)
    --no-crop         여백을 자르지 않는다 (좌표계를 유지하고 싶을 때 — 권장)
    --fill-interior   장비 **안쪽만** 불투명하게 (배경 격자가 그림을 통과해 보이지 않게)
    --thresh 240      이 값 이상으로 밝은 화소를 배경으로 본다 (기본 240)

원본은 `<이름>.orig.<확장자>` 로 남긴다 — 덮어쓰기 사고 방지 (헌법 4-1 "덮어쓰지 않는다"와 같은 취지).
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("prep_lineart")

# 배경 판정 밝기 — 이 값 이상(0~255)이면 배경(흰 종이)으로 본다.
# 선화는 선이 어둡고 배경이 거의 순백이라 240 이 안전한 기본값.
DEFAULT_BG_THRESHOLD = 240
# 잘라낼 때 남기는 테두리 여백(px) — 0 이면 선에 딱 붙어 답답해 보인다.
CROP_PADDING = 12


def to_transparent(img: Image.Image, thresh: int) -> Image.Image:
    """밝은 배경 화소의 알파를 0 으로. 선의 안티에일리어싱은 밝기에 비례해 남긴다.

    단순 이진 마스크로 지우면 선 경계가 톱니처럼 깨진다. 밝을수록 더 투명하게
    (alpha = 255 - 밝기) 만들면 회색 반투명 경계가 살아 선이 매끄럽게 보인다.
    """
    rgb = np.asarray(img.convert("RGB")).astype(np.int16)
    lum = rgb.max(axis=2)  # 가장 밝은 채널 = 종이 흰색 판정에 강함

    alpha = np.clip(255 - lum, 0, 255).astype(np.uint8)
    alpha[lum >= thresh] = 0  # 확실한 배경은 완전 투명

    # 선 색은 원본 유지 — 톤 조정은 CSS(filter/opacity)에서 해야 테마를 따라간다
    out = np.dstack([rgb.astype(np.uint8), alpha])
    return Image.fromarray(out, mode="RGBA")


def fill_interior(img: Image.Image, ink_alpha: int = 25) -> tuple[Image.Image, float]:
    """장비 **안쪽**만 불투명하게. 바깥 배경은 투명으로 남긴다.

    왜 필요한가 — 배경을 통째로 투명하게 두면 페이지의 격자 무늬가 장비를 **통과해**
    보여 그림이 반투명 유리처럼 읽힌다. 선 바깥(종이)은 투명이어야 격자가 살고,
    선 안쪽(장비)은 불투명이어야 그림이 물체로 읽힌다.

    방법 — 이미지 테두리에서 '선이 아닌 곳'을 타고 번져 나가면 그게 **바깥**이다.
    나머지가 안쪽. 안쪽의 반투명 화소는 흰 바탕 위에 합성해 불투명하게 만든다.
    (다크 모드에서는 CSS invert 가 이 흰 바탕을 어둡게 뒤집는다)
    """
    a = np.asarray(img.convert("RGBA")).astype(np.int16)
    ink = ndimage.binary_dilation(a[:, :, 3] > ink_alpha, iterations=2)  # 선 끊김 메움

    # 테두리에 닿은 '선 아님' 성분 = 바깥
    lab, _ = ndimage.label(~ink)
    edge = set(lab[0, :]) | set(lab[-1, :]) | set(lab[:, 0]) | set(lab[:, -1])
    edge.discard(0)
    outside = np.isin(lab, list(edge))
    inside = ~outside

    al = a[:, :, 3:4] / 255.0
    rgb = a[:, :, :3] * al + 255 * (1 - al)          # 흰 바탕 위 합성
    out = a.copy()
    out[:, :, :3] = np.where(inside[:, :, None], rgb, a[:, :, :3])
    out[:, :, 3] = np.where(inside, 255, a[:, :, 3])
    return Image.fromarray(out.astype(np.uint8), "RGBA"), float(inside.mean())


def crop_to_ink(img: Image.Image, pad: int) -> tuple[Image.Image, tuple[int, int, int, int] | None]:
    """알파가 있는 영역(=선)에 맞춰 잘라낸다. 자를 것이 없으면 원본을 그대로 돌려준다."""
    box = img.getbbox()  # RGBA 면 알파 0 영역을 제외한 경계
    if box is None:
        return img, None
    left, top, right, bottom = box
    left = max(0, left - pad)
    top = max(0, top - pad)
    right = min(img.width, right + pad)
    bottom = min(img.height, bottom + pad)
    if (left, top, right, bottom) == (0, 0, img.width, img.height):
        return img, None
    return img.crop((left, top, right, bottom)), (left, top, right, bottom)


def main() -> int:
    ap = argparse.ArgumentParser(description="선화 전처리 (투명화·크롭·좌표 실측)")
    ap.add_argument("path", type=Path, help="선화 파일 (예: public/tool-lineart.png)")
    ap.add_argument("--keep-bg", action="store_true", help="배경 투명화를 건너뛴다")
    ap.add_argument("--no-crop", action="store_true", help="여백 잘라내기를 건너뛴다")
    ap.add_argument("--fill-interior", action="store_true",
                    help="장비 안쪽을 불투명하게 (배경 격자가 그림을 통과해 보이지 않게)")
    ap.add_argument("--thresh", type=int, default=DEFAULT_BG_THRESHOLD,
                    help=f"배경 판정 밝기 (기본 {DEFAULT_BG_THRESHOLD})")
    args = ap.parse_args()

    src: Path = args.path
    if not src.exists():
        log.error("파일이 없습니다: %s", src.resolve())
        log.error("이 경로에 선화를 저장한 뒤 다시 실행하세요.")
        return 1

    img = Image.open(src)
    log.info("원본  : %s  %dx%d  mode=%s", src.name, img.width, img.height, img.mode)

    if not args.keep_bg:
        img = to_transparent(img, args.thresh)
        opaque = int((np.asarray(img)[:, :, 3] > 0).sum())
        log.info("투명화: 밝기>=%d 를 배경 처리 · 남은 화소 %s (%.1f%%)",
                 args.thresh, f"{opaque:,}", 100 * opaque / (img.width * img.height))
    else:
        img = img.convert("RGBA")

    if args.fill_interior:
        img, ratio = fill_interior(img)
        log.info("안쪽 채움: 불투명 %.1f%%", 100 * ratio)
        if ratio > 0.85:
            log.warning("⚠ 안쪽 비율이 너무 큽니다 — 외곽선이 뚫려 바깥까지 채워졌을 수 있습니다.")

    if not args.no_crop:
        img, box = crop_to_ink(img, CROP_PADDING)
        log.info("크롭  : %s", f"{box} → {img.width}x{img.height}" if box else "자를 여백 없음")

    # 원본 보존 후 저장 (덮어쓰기 사고 방지)
    backup = src.with_suffix(f".orig{src.suffix}")
    if not backup.exists():
        Image.open(src).save(backup)
        log.info("원본 보존: %s", backup.name)

    out = src.with_suffix(".png")  # 투명도가 필요하므로 항상 PNG
    img.save(out, optimize=True)
    log.info("저장  : %s  %dx%d  (%.0f KB)", out.name, img.width, img.height,
             out.stat().st_size / 1024)

    log.info("")
    log.info("가로세로비 %.6f  (%dx%d)", img.width / img.height, img.width, img.height)
    log.info("→ ToolIntro.tsx 의 ART_W/ART_H 는 **viewBox 좌표계**이지 파일 화소 수가 아니다.")
    log.info("  비율만 같으면 파일을 줄여도 히트스팟은 그대로 맞는다(그래서 --no-crop 권장).")
    log.info("  비율이 바뀌었다면(크롭·리사이즈 왜곡) ART_W/ART_H 를 갱신하고")
    log.info("  tools/extract_chambers.py 로 좌표를 다시 뽑아야 한다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
