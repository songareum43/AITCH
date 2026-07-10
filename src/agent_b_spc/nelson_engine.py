"""NelsonEngine — 그룹별 버퍼·리셋·trigger로 위반을 생성하는 상태 엔진 (B3-1).

인스턴스당 단일 스레드. limits·whitelist는 주입받고, Kafka·DB·alert와 분리.
설계: src/agent_b_spc/specs/2026-07-09-nelson-engine-design.md
"""

from __future__ import annotations

import logging
import math
from collections import deque, namedtuple
from dataclasses import dataclass
from datetime import datetime

from src.agent_b_spc.nelson_rules import RULES, MAX_WINDOW, Zones

logger = logging.getLogger(__name__)

# TODO: config/params.yaml 등재(PM 협의) — 신규 파라미터. >53h(관측 최대 양성 공백)
TIME_GAP_THRESHOLD_HOURS = 72

BufPoint = namedtuple("BufPoint", "wafer_id value timestamp")


@dataclass
class Point:
    """엔진 입력 — wafer 요약점 1개 (상류가 fdc.raw에서 시간순 공급)."""

    group_key: tuple
    wafer_id: str
    timestamp: str        # ISO 8601 UTC ("Z")
    value: float
    pm_count: int
    limit_version: str


class _GroupState:
    """그룹별 상태 — 점 버퍼(최대 MAX_WINDOW) + 리셋 추적 + 규칙별 에피소드."""

    def __init__(self) -> None:
        self.buffer: deque = deque(maxlen=MAX_WINDOW)
        self.last_pm_count: int | None = None
        self.last_limit_version: str | None = None
        self.last_dt: datetime | None = None
        self.episodes: dict[str, bool] = {}


class NelsonEngine:
    """Nelson 판정 엔진. feed(point) → 새로 발행된 위반 목록."""

    def __init__(self, limits: dict, whitelist: set,
                 active_rules=RULES, time_gap_hours: float = TIME_GAP_THRESHOLD_HOURS) -> None:
        """limits·whitelist 주입. 화이트리스트 각 그룹의 관리선 존재를 __init__에서 점검."""
        self.limits = limits
        self.whitelist = set(whitelist)
        self.active_rules = active_rules
        self.time_gap_sec = time_gap_hours * 3600
        self._state: dict[tuple, _GroupState] = {}
        for gk in self.whitelist:
            if gk not in self.limits:
                logger.warning("화이트리스트 그룹에 관리선 없음(config 갭): %s", gk)

    def _zones(self, gk: tuple) -> Zones:
        """그룹 관리선에서 Zones 계산 (결정 A 오면 이 메서드만 교체)."""
        lim = self.limits[gk]
        return Zones.from_limit(lim["center"], lim["sigma"])

    def feed(self, point: Point) -> list[dict]:
        """점 1개 처리 → 새로 발행된 위반 목록. (규칙 평가는 Task 7에서 추가)"""
        gk = point.group_key
        if gk not in self.whitelist:
            return []
        # 입력 방어
        if point.value is None or (isinstance(point.value, float) and math.isnan(point.value)):
            logger.warning("값 결측/NaN — 점 스킵: wafer=%s", point.wafer_id)
            return []
        if gk not in self.limits:
            logger.error("관리선 없는 화이트리스트 그룹 — 스킵: %s", gk)
            return []
        try:
            dt = datetime.fromisoformat(point.timestamp)
        except (ValueError, TypeError):
            logger.warning("timestamp 파싱 실패 — 점 스킵: wafer=%s ts=%s", point.wafer_id, point.timestamp)
            return []
        st = self._state.setdefault(gk, _GroupState())
        if st.last_dt is not None and dt < st.last_dt:
            logger.warning("timestamp 역전 — 드롭: wafer=%s", point.wafer_id)
            return []
        # 버퍼 적재
        st.buffer.append(BufPoint(point.wafer_id, point.value, point.timestamp))
        st.last_dt = dt
        st.last_pm_count = point.pm_count
        st.last_limit_version = point.limit_version
        # 규칙 평가·trigger는 Task 7
        return self._evaluate(gk, st)

    def _evaluate(self, gk: tuple, st: _GroupState) -> list[dict]:
        """규칙 평가 + trigger (Task 7에서 구현). 지금은 빈 목록."""
        return []
