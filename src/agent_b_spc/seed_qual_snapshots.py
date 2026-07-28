"""B5-2: Qual 스냅샷 시딩 — seg1 전체창 σ 지문을 qual_snapshots에 적재.

정비 후 σ-갭 판정의 비교 기준(직전 유효 스냅샷)을 부트스트랩한다. 표본 = seg1 복귀블록
(initial_limits와 동일 소스 — R3), 건강센서 8종(C12 제외·과도 제외). 산식은
`compute_group_limits` 재사용(전체창 σ — rolling-500 클립 안 함, F12) + 분위수 center=median(M2).
챔버 전개는 `chamber_offsets.json` offset shift(밴드폭 보존). 멱등(챔버별 is_active 1개).

라이브 시딩은 PM의 chamber_offsets 6→4 재생성이 전제(H3). 순수 변환은 offsets 주입식이라
테스트가 4챔버 fixture로 공유 config를 건드리지 않는다.
"""

from __future__ import annotations

import json
import logging

import numpy as np
from sqlalchemy import text

from src.agent_b_spc.initial_limits import LimitConfig, compute_group_limits

logger = logging.getLogger(__name__)

# 건강센서 8종 (C12 제외 — 제어 기준값이지 건강 신호 아님). C57/C58은 KEEP*지만 건강8종 밖 → 제외.
HEALTH_SENSORS = ["C11", "C15", "C16", "C17", "C31", "C61", "C62", "C63"]

QUAL_BOOTSTRAP_ID = "seg1-bootstrap"


def snapshot_stats_for_group(values, method: str, cfg: LimitConfig) -> dict:
    """seg1 전체창 값 → 스냅샷 통계 {center,sigma,ucl,lcl,method} (method별 center/band — M2·M3).

    `compute_group_limits` 재사용(전체창 σ). σ그룹: center=mean·band=±kσ / 분위수그룹:
    center=median(M2)·band=q_lcl/q_ucl(M3 — sigma_ref_of가 robust-σ를 q밴드에서 역산).
    """
    arr = np.asarray(values, dtype=float)
    r = compute_group_limits(arr, cfg)
    if method == "quantile":
        return {"center": float(np.median(arr)), "sigma": r["sigma"],
                "ucl": r["q_ucl"], "lcl": r["q_lcl"], "method": "quantile"}
    return {"center": r["center"], "sigma": r["sigma"],
            "ucl": r["ucl"], "lcl": r["lcl"], "method": "sigma"}


def shift_snapshot_row(stats: dict, offset: float) -> dict:
    """center·ucl·lcl을 같은 offset으로 평행이동 (밴드폭=robust-σ 보존). sigma는 불변.

    center만 옮기고 밴드 방치하면 밴드폭·σ가 왜곡되므로 셋을 함께 이동한다.
    """
    return {**stats, "center": stats["center"] + offset,
            "ucl": stats["ucl"] + offset, "lcl": stats["lcl"] + offset}


def gk_str(chamber, recipe, step, window, sensor) -> str:
    """"chamber|recipe|step|window|sensor" (normalize_group_key와 대칭 — 5필드 파이프)."""
    return f"{chamber}|{recipe}|{step}|{window}|{sensor}"


def build_sensor_stats(base_stats: dict, chamber: str, chamber_offsets: dict) -> dict:
    """base_stats {(recipe,step,window,sensor): stats} → 챔버 gk_str-keyed sensor_stats (offset shift).

    chamber_offsets = {sensor: offset}. 센서 오프셋 없으면 0(원 밴드).
    """
    out: dict[str, dict] = {}
    for (recipe, step, window, sensor), stats in base_stats.items():
        off = float(chamber_offsets.get(sensor, 0.0))
        out[gk_str(chamber, recipe, step, window, sensor)] = shift_snapshot_row(stats, off)
    return out


_DEACTIVATE = text(
    "UPDATE qual_snapshots SET is_active = false WHERE chamber_id = :ch AND is_active")
_INSERT = text(
    "INSERT INTO qual_snapshots (snapshot_id, chamber_id, qual_id, sensor_stats, is_active) "
    "VALUES (:sid, :ch, :qid, CAST(:stats AS JSONB), true)")


def write_sensor_stats(conn, chamber: str, sensor_stats: dict, *,
                       qual_id: str, snapshot_id: str) -> None:
    """이미 gk_str-keyed인 최종 sensor_stats를 qual_snapshots에 적재 — 기존 active 비활성 → 신규 active.

    챔버별 is_active 1개 불변식(앱 레벨). B6-3-b 리베이스(`rebase_snapshot`)는 실 챔버 데이터라
    offset shift 없이 이 함수로 직접 쓰고, 부트스트랩 시딩(`seed_snapshot`)은 offset shift 후 위임.
    commit=호출자(tttm_writer 패턴).
    """
    conn.execute(_DEACTIVATE, {"ch": chamber})
    conn.execute(_INSERT, {"sid": snapshot_id, "ch": chamber, "qid": qual_id,
                           "stats": json.dumps(sensor_stats)})
    logger.info("qual 스냅샷 적재: chamber=%s 그룹 %d개 (snapshot=%s)",
                chamber, len(sensor_stats), snapshot_id)


def seed_snapshot(conn, chamber: str, base_stats: dict, chamber_offsets: dict, *,
                  qual_id: str = QUAL_BOOTSTRAP_ID, snapshot_id: str) -> None:
    """챔버 1개 스냅샷 멱등 시딩 — base_stats를 offset shift 후 적재. commit=호출자.

    sensor_stats는 offset shift된 gk_str-keyed dict. 쓰기 자체는 `write_sensor_stats` 위임
    (리베이스와 write 경로 공유 — 단일 소스).
    """
    sensor_stats = build_sensor_stats(base_stats, chamber, chamber_offsets)
    write_sensor_stats(conn, chamber, sensor_stats, qual_id=qual_id, snapshot_id=snapshot_id)
