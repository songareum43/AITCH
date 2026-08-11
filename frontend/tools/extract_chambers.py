"""빨간 표시선 이미지에서 챔버 뚜껑 외곽선 좌표를 추출한다.

배경 — 렌더 이미지에 챔버 6개가 이미 빨간 선으로 표시돼 있고, 선화 이미지와
**해상도가 동일**(2142×2016)하다. 즉 빨간 선의 좌표를 그대로 선화에 얹을 수 있다.
손으로 클릭해 따는 것보다 정확하고, 이미지가 바뀌면 다시 돌리면 되니 재현 가능하다.

왜 이 방법인가 (실패한 시도를 남겨 다음 사람이 반복하지 않게)
  ✗ 연결 성분 라벨링 — 아이소메트릭 투시로 챔버끼리 **겹쳐서** 6개가 2덩이로 병합된다.
  ✗ 채우기 후 침식(erode) 분리 — 겹침이 얇은 접촉이 아니라 넓은 면이라 안 갈라진다.
  ✗ k-means + 볼록껍질 — 배정은 맞지만 껍질이 클러스터 경계에서 **대각선으로 잘려**
     둥근 사각형 모양이 뭉개진다.
  ✓ **중심에서 내부 채우기(flood fill)** — 각 챔버의 내부는 자기 빨간 외곽선으로
     닫혀 있으므로, 중심에서 빨강이 아닌 영역을 넓히면 그 챔버 형태만 정확히 얻는다.

앞쪽 챔버는 앞 챔버의 선이 몸통을 가로지르지 않아 **뚜껑이 아니라 몸통 전체**가 채워진다.
뚜껑만 쓰도록, 정상적으로 뚜껑만 잡힌 챔버들의 **높이/폭 비율 중앙값**으로 잘라 통일한다.
(뚜껑을 쓰는 이유: 균일한 크기 · 이웃과 겹치지 않음 · 챔버를 대표하는 면이다.)

사용법 (frontend/ 에서)
    python tools/extract_chambers.py public/<빨간선이미지>.png --overlay public/_check.jpg
"""

from __future__ import annotations

import argparse
import logging
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.spatial import ConvexHull

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("extract_chambers")

# 빨강 판정 — 표시선은 R209 G55 B56(순수 빨강), FOUP 은 R122 G55 B22(주황)로 실측 구분됨.
# R 밝기 하한과 |G-B| 상한이 그 둘을 갈라낸다.
RED_MIN = 170
RED_DOMINANCE = 80
RED_GB_BALANCE = 45
# 선이 안티에일리어싱으로 끊긴 곳을 메운다 — 안 메우면 채우기가 밖으로 새어나간다.
LINE_CLOSE_ITERS = 3
# 채운 영역이 이 면적을 넘으면 배경으로 샌 것으로 본다 (챔버 뚜껑은 4~7만 화소).
LEAK_AREA = 400_000
# 높이/폭 비율이 이 값을 넘으면 뚜껑이 아니라 몸통까지 채워진 것으로 본다.
BODY_RATIO = 0.80
# 껍질에서 남길 점 수 — 둥근 사각형은 14점이면 형태가 충분히 산다.
HULL_PTS = 14

# 챔버 중심 씨앗 — 클러스터 툴은 챔버 배치가 고정이라 이미지가 같은 구도면 재사용 가능.
# 값은 이미지에서 각 챔버 뚜껑 중앙을 읽은 것. 씨앗은 뚜껑 안이기만 하면 되고
# 정확한 경계는 채우기가 찾으므로, 수십 화소 오차는 결과에 영향이 없다.
SEEDS: list[tuple[int, int]] = [
    (723, 319),    # 좌상단
    (976, 217),    # 상단 좌
    (1414, 188),   # 상단 우
    (1718, 305),   # 우측 상
    (1761, 612),   # 우측 하
    (1461, 871),   # 중앙 하 (앞쪽 — 몸통까지 채워지므로 뚜껑 비율로 자름)
]


def red_mask(img: Image.Image) -> np.ndarray:
    """빨간 표시선 화소만 True 인 마스크 (주황 FOUP 은 제외)."""
    a = np.asarray(img.convert("RGB")).astype(np.int16)
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    return (
        (r >= RED_MIN)
        & (r - g >= RED_DOMINANCE)
        & (r - b >= RED_DOMINANCE)
        & (np.abs(g - b) <= RED_GB_BALANCE)
    )


def simplify(hull: np.ndarray, keep: int) -> list[tuple[int, int]]:
    """볼록껍질 점을 각도 균등하게 솎고 시계방향으로 정렬한다.

    껍질은 점이 수십 개 나오지만 대부분 같은 변 위에 있어 형태에 기여하지 않는다.
    중심 기준 각도로 균등 표집하면 모양은 유지하고 점 수만 준다.
    """
    cx, cy = hull[:, 0].mean(), hull[:, 1].mean()
    ang = np.arctan2(hull[:, 1] - cy, hull[:, 0] - cx)
    order = np.argsort(ang)  # SVG 는 y 아래 방향 → 각도 증가 = 시계방향
    if len(order) > keep:
        order = order[np.linspace(0, len(order) - 1, keep, dtype=int)]
    return [(int(round(x)), int(round(y))) for x, y in hull[order]]


def fill_from(free_lab: np.ndarray, seed: tuple[int, int]) -> np.ndarray | None:
    """씨앗이 속한 '빨강 아님' 성분의 화소 좌표. 배경으로 샌 경우 None."""
    li = free_lab[seed[1], seed[0]]
    if li == 0:
        return None
    ys, xs = np.nonzero(free_lab == li)
    if len(ys) > LEAK_AREA:
        return None
    return np.column_stack([xs, ys])


def main() -> int:
    ap = argparse.ArgumentParser(description="빨간 표시선 → 챔버 뚜껑 외곽선 좌표")
    ap.add_argument("path", type=Path, help="빨간 선이 그려진 이미지")
    ap.add_argument("--pts", type=int, default=HULL_PTS, help=f"챔버당 점 수 (기본 {HULL_PTS})")
    ap.add_argument("--overlay", type=Path, default=None, help="추출 결과를 겹쳐 그린 확인용 이미지")
    args = ap.parse_args()

    if not args.path.exists():
        log.error("파일이 없습니다: %s", args.path.resolve())
        return 1

    img = Image.open(args.path)
    log.info("이미지: %s  %dx%d", args.path.name, img.width, img.height)

    red = ndimage.binary_dilation(red_mask(img), iterations=LINE_CLOSE_ITERS)
    log.info("빨강 화소: %s (선 메움 %d회 후)", f"{int(red.sum()):,}", LINE_CLOSE_ITERS)
    if not red.any():
        log.error("빨간 표시선을 찾지 못했습니다 — 다른 이미지인지 확인하세요.")
        return 1

    free_lab, _ = ndimage.label(~red)

    # 1차: 각 씨앗에서 내부를 채운다
    regions: list[np.ndarray | None] = [fill_from(free_lab, s) for s in SEEDS]
    bad = [i + 1 for i, q in enumerate(regions) if q is None]
    if bad:
        log.error("씨앗 %s 에서 채우기가 실패했습니다 (배경으로 샘). SEEDS 를 확인하세요.", bad)
        return 1

    # 뚜껑만 깨끗이 분리된 챔버 = 이웃 선이 몸통을 가로질러 준 것들. 이쪽을 기준으로 삼는다.
    lid_ok = [np.ptp(q[:, 1]) / (int(np.ptp(q[:, 0])) or 1) <= BODY_RATIO for q in regions]
    hulls = [q.astype(float)[ConvexHull(q.astype(float)).vertices] for q in regions]
    ratios = [np.ptp(h[:, 1]) / (np.ptp(h[:, 0]) or 1) for h, ok in zip(hulls, lid_ok) if ok]
    lid_ratio = float(np.median(ratios)) if ratios else 0.541
    log.info("뚜껑 분리 성공 %d/%d · 높이/폭 비율 중앙값 %.3f",
             sum(lid_ok), len(regions), lid_ratio)

    # 뚜껑 템플릿 — 분리된 뚜껑들을 단위 사각형으로 정규화해 평균낸 형태.
    # 아이소메트릭 위판이라 마름모(늘어난 육각형)에 가깝다. 각도로 재표집해 점을 대응시킨다.
    def unit(h: np.ndarray) -> np.ndarray:
        x0, y0 = h[:, 0].min(), h[:, 1].min()
        return np.column_stack([(h[:, 0] - x0) / (np.ptp(h[:, 0]) or 1),
                                (h[:, 1] - y0) / (np.ptp(h[:, 1]) or 1)])

    def resample(u: np.ndarray, n: int) -> np.ndarray:
        """단위 형태를 중심 기준 등각 n점으로 재표집 — 서로 평균낼 수 있게 점을 대응시킨다."""
        cx, cy = u[:, 0].mean(), u[:, 1].mean()
        ang = np.arctan2(u[:, 1] - cy, u[:, 0] - cx)
        o = np.argsort(ang)
        u, ang = u[o], ang[o]
        want = np.linspace(-math.pi, math.pi, n, endpoint=False)
        idx = [int(np.argmin(np.abs(((ang - w + math.pi) % (2 * math.pi)) - math.pi))) for w in want]
        return u[idx]

    tmpl = np.mean([resample(unit(h), args.pts) for h, ok in zip(hulls, lid_ok) if ok], axis=0)

    def left_corner_y(pts: np.ndarray) -> float:
        """왼쪽 꼭짓점의 y — 가장 왼쪽 화소들 중 가장 위."""
        x0 = pts[:, 0].min()
        near = pts[pts[:, 0] <= x0 + 8]
        return float(near[:, 1].min())

    # 뚜껑은 아이소메트릭 마름모라 왼쪽 꼭짓점이 높이의 약 중간에 온다.
    # 가려진 챔버는 위쪽이 이웃 선에 잘려 꼭대기를 못 믿지만 **왼쪽 꼭짓점은 안 가려진다** →
    # 이 비율로 뚜껑 상단을 역산한다. (비율을 상수로 박지 않고 다른 챔버에서 배운다)
    left_fracs = [
        (left_corner_y(h) - h[:, 1].min()) / (np.ptp(h[:, 1]) or 1)
        for h, ok in zip(hulls, lid_ok) if ok
    ]
    left_frac = float(np.median(left_fracs)) if left_fracs else 0.5
    log.info("왼쪽 꼭짓점의 뚜껑 내 높이 비율: 중앙값 %.3f", left_frac)

    shapes: list[tuple[tuple[float, float], list[tuple[int, int]]]] = []
    for i, (q, ok) in enumerate(zip(regions, lid_ok), 1):
        if ok:
            pts = simplify(hulls[i - 1], args.pts)
        else:
            # 앞쪽 챔버 — 가림이 없어 몸통까지 채워졌다. 뚜껑을 따로 오릴 수 없으니
            # **평균 뚜껑 템플릿**을 이 챔버의 폭과 왼쪽 꼭짓점에 맞춰 얹는다.
            # 자르기(clip)로 처리하면 둥근 아래변이 잘려 사각형이 되어 다른 챔버와 안 맞는다.
            # 세로 기준을 채우기 상단(y 최소)이 아니라 왼쪽 꼭짓점으로 잡는 이유:
            # 상단은 이웃 챔버 선에 잘려 실제 뚜껑보다 낮게 나온다(실측 ~170px 오차).
            x0, x1 = int(q[:, 0].min()), int(q[:, 0].max())
            w = x1 - x0
            h = w * lid_ratio
            y0 = left_corner_y(q.astype(float)) - left_frac * h
            placed = np.column_stack([x0 + tmpl[:, 0] * w, y0 + tmpl[:, 1] * h])
            pts = [(int(round(x)), int(round(y))) for x, y in placed]
            log.info("챔버 %d: 몸통까지 채워짐 → 평균 뚜껑 템플릿 배치 (폭 %d · 왼쪽꼭짓점 y=%d → 상단 y=%d)",
                     i, w, round(left_corner_y(q.astype(float))), round(y0))
        ax = sum(p[0] for p in pts) / len(pts)
        ay = sum(p[1] for p in pts) / len(pts)
        shapes.append(((ax, ay), pts))

    log.info("")
    log.info("─ ToolOverview.tsx 의 HOTSPOTS 를 이것으로 교체 ─")
    log.info("const HOTSPOTS: Hotspot[] = [")
    for i, ((cx, cy), pts) in enumerate(shapes, 1):
        body = ",".join(f"[{x},{y}]" for x, y in pts)
        log.info("  { cx: %d, cy: %d, pts: [%s] },", round(cx), round(cy), body)
    log.info("];")
    log.info("const ART_W = %d;", img.width)
    log.info("const ART_H = %d;", img.height)

    if args.overlay:
        base = img.convert("RGB")
        d = ImageDraw.Draw(base)
        for i, ((cx, cy), pts) in enumerate(shapes, 1):
            d.polygon(pts, outline=(0, 150, 255), width=11)
            d.ellipse([cx - 9, cy - 9, cx + 9, cy + 9], fill=(255, 0, 200))
        base.thumbnail((1000, 1000))
        base.save(args.overlay, quality=88)
        log.info("확인용 저장: %s", args.overlay)
    return 0


if __name__ == "__main__":
    sys.exit(main())
