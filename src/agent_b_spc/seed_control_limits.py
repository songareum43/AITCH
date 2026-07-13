"""B3-2 Task1: 순수 transform — (limits_df, whitelist_df, offsets) → control_limits 시딩 row.

`initial_limits_v1.csv`(원 챔버 C24_0 placeholder, 77그룹)와 `monitoring_whitelist_v1.csv`
(decision/method)를 GROUP_KEYS로 조인해 감시 대상(KEEP/KEEP*)만 추린 뒤,
`chamber_offsets.json`의 챔버별 센서 오프셋으로 밴드 전체를 shift해 SIM_CH_* 챔버로
전개한다. DB·파일 IO가 없는 순수 함수 — Task2(DB 시딩)가 이 결과를 감싸 INSERT한다.

shift 규칙 (설계 §3-3, 리뷰 v2):
  center' = center + off
  method=sigma(KEEP)    : ucl'=ucl+off, lcl'=lcl+off, k_sigma=CSV carry, q_low=q_high=None
  method=quantile(KEEP*): ucl'=q_ucl+off, lcl'=q_lcl+off, k_sigma=None, q_low/q_high=CSV carry
  sigma(통계량)는 불변.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd

from src.agent_b_spc import initial_limits

logger = logging.getLogger(__name__)

GROUP_KEYS = ["chamber_id", "recipe_id", "step", "sensor_window", "sensor_id"]

# 상태값 상수 (헌법 6-1: 인라인 'v1'/'initial' 금지) — initial_limits의 단일 소스를 재사용.
LIMIT_VERSION = initial_limits.INITIAL_LIMIT_VERSION
TRIGGER_INITIAL = "initial"

# monitoring_whitelist의 감시 대상 판정값 (B3-1 소비 규칙과 동일)
MONITORED_DECISIONS = {"KEEP", "KEEP*"}

# 방출 화이트리스트 = control_limits DDL 컬럼(db/init.sql). id/effective_from/created_at은
# DB 디폴트라 여기서 만들지 않는다. CSV 전용 컬럼(cv/sample_min/sample_max/n_distinct/
# false_alarm_pct/n_used/q_lcl/q_ucl)은 여기 없어 자동으로 DROP된다.
DDL_COLUMNS = [
    "chamber_id", "recipe_id", "step", "sensor_window", "sensor_id",
    "limit_version", "method", "center", "sigma", "ucl", "lcl",
    "k_sigma", "q_low", "q_high", "n_wafers", "calc_window_n",
    "trigger_type", "qa_flags", "is_active",
]


def load_offsets(path: Path | str) -> dict[str, dict[str, float]]:
    """chamber_offsets.json을 읽어 `offsets`(챔버별 센서 오프셋)만 반환한다."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data["offsets"]


def _native(value):
    """numpy 스칼라(int64/float64/bool_) → 파이썬 네이티브 (SMALLINT/FLOAT/BOOLEAN INSERT 정합, 헌법 6-1)."""
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        return value.item()
    return value


def _shift_row(r: pd.Series, ch: str, off: float) -> dict:
    """한 감시 그룹(row) x 챔버(off)의 shift·method 매핑을 DDL_COLUMNS dict로 만든다."""
    if r["method"] == "sigma":
        ucl, lcl = r["ucl"] + off, r["lcl"] + off
        k_sigma, q_low, q_high = r["k_sigma"], None, None
    elif r["method"] == "quantile":
        ucl, lcl = r["q_ucl"] + off, r["q_lcl"] + off
        k_sigma, q_low, q_high = None, r["q_low"], r["q_high"]
    else:
        raise ValueError(f"알 수 없는 method: {r['method']!r} (chamber={ch}, sensor={r['sensor_id']})")

    full = {
        "chamber_id": ch,
        "recipe_id": r["recipe_id"],
        "step": r["step"],
        "sensor_window": r["sensor_window"],
        "sensor_id": r["sensor_id"],
        "limit_version": LIMIT_VERSION,
        "method": r["method"],
        "center": r["center"] + off,
        "sigma": r["sigma"],
        "ucl": ucl,
        "lcl": lcl,
        "k_sigma": k_sigma,
        "q_low": q_low,
        "q_high": q_high,
        "n_wafers": r["n_wafers"],
        "calc_window_n": r["calc_window_n"],
        "trigger_type": TRIGGER_INITIAL,
        "qa_flags": r["qa_flags"],
        "is_active": True,
    }
    return {col: _native(full[col]) for col in DDL_COLUMNS}


def build_seed_rows(limits_df: pd.DataFrame, whitelist_df: pd.DataFrame, offsets: dict) -> list[dict]:
    """(limits_df, whitelist_df, offsets) → control_limits 시딩용 row dict 리스트.

    순수 함수(부작용·DB·파일 IO 없음). 조인 정합 가드 → 감시 필터(KEEP/KEEP*) →
    챔버 x 그룹 이중 루프로 shift·method 매핑을 적용한다.
    """
    merged = limits_df.merge(
        whitelist_df[GROUP_KEYS + ["decision", "method"]], on=GROUP_KEYS, how="inner"
    )
    # 가드 ⓑ: CSV(limits)⋈whitelist 조인 후 행수가 양쪽 원본과 달라지면 GROUP_KEYS 정합이
    # 깨진 것 — 소비자 몰래 그룹이 늘거나(중복 키) 줄면(불일치 키) 안 되므로 즉시 실패.
    if len(merged) != len(limits_df) or len(merged) != len(whitelist_df):
        raise ValueError(
            f"조인 후 행수 불일치: limits={len(limits_df)}, whitelist={len(whitelist_df)}, "
            f"merged={len(merged)} — GROUP_KEYS(chamber/recipe/step/window/sensor) 정합이 깨졌습니다."
        )

    monitored = merged[merged["decision"].isin(MONITORED_DECISIONS)]
    logger.info("감시 그룹 %d건(전체 %d건 중) × 챔버 %d개", len(monitored), len(merged), len(offsets))

    rows: list[dict] = []
    for ch, ch_offsets in offsets.items():
        for _, r in monitored.iterrows():
            sensor_id = r["sensor_id"]
            # 가드 ⓐ: 감시 대상 센서가 해당 챔버 offsets에 없으면 silent 0-shift 대신 즉시 실패.
            if sensor_id not in ch_offsets:
                raise ValueError(
                    f"오프셋 없음: chamber={ch}, sensor={sensor_id} — 감시 센서는 "
                    f"chamber_offsets.json[offsets][{ch}]에 반드시 존재해야 합니다(가드 ⓐ)."
                )
            off = ch_offsets[sensor_id]
            rows.append(_shift_row(r, ch, off))

    return rows
