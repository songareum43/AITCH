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

from src.agent_b_spc.nelson_rules import RULES, MAX_WINDOW, RuleSpec, Zones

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
        self._warn_missing_limits(self.whitelist)

    def _warn_missing_limits(self, groups: set) -> None:
        """화이트리스트 그룹 중 관리선 없는 것을 경고 (config 갭 조기 발견 — __init__·축소 공용)."""
        for gk in groups:
            if gk not in self.limits:
                logger.warning("화이트리스트 그룹에 관리선 없음(config 갭): %s", gk)

    def _zones(self, gk: tuple) -> Zones:
        """그룹 관리선에서 Zones 계산 (결정 A 오면 이 메서드만 교체)."""
        lim = self.limits[gk]
        return Zones.from_limit(lim["center"], lim["sigma"])

    def feed(self, point: Point) -> list[dict]:
        """점 1개 처리 → 새로 발행된 위반 목록.

        시간 규약: **엄격히 과거**(dt < last_dt)인 점만 드롭한다. **동일 timestamp**
        (dt == last_dt)는 같은 순간의 다중 wafer로 보고 **도착 순서대로 버퍼에 수용**한다
        (드롭하지 않음) — 상류가 wafer를 시간순 공급하는 계약(Point) 전제.
        """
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
        # 리셋 판정 (설계 §4)
        if st.last_pm_count is not None and point.pm_count > st.last_pm_count:
            st.buffer.clear()                                  # ① PM
            st.episodes.clear()
        elif st.last_dt is not None and (dt - st.last_dt).total_seconds() > self.time_gap_sec:
            st.buffer.clear()                                  # ③ time-gap
            st.episodes.clear()
        elif st.last_limit_version is not None and point.limit_version != st.last_limit_version:
            self._rebaseline(gk, st)                          # ② limit_version — 버퍼 유지
        # 버퍼 적재
        st.buffer.append(BufPoint(point.wafer_id, point.value, point.timestamp))
        st.last_dt = dt
        st.last_pm_count = point.pm_count
        st.last_limit_version = point.limit_version
        return self._evaluate(gk, st)

    def update_whitelist(self, new_set: set) -> None:
        """감시 대상 런타임 교체. 축소 시 제외 그룹 상태 삭제(stale 버퍼·잔류 방지).

        ⚠️ 컨슈머(feed) 스레드에서만 호출 — 외부 트리거는 커맨드 큐로 전달해 feed 루프가
        적용해야 lock-free 성립 (별도 스레드 직접 호출 금지).
        """
        new_set = set(new_set)
        for gk in list(self._state):
            if gk not in new_set:
                del self._state[gk]           # 제외 그룹 GroupState 삭제
        self.whitelist = new_set
        self._warn_missing_limits(new_set)

    def reset(self, group_key: tuple) -> None:
        """그룹 상태 수동 리셋 (버퍼·에피소드 비움)."""
        self._state.pop(group_key, None)

    def _rebaseline(self, gk: tuple, st: _GroupState) -> None:
        """limit_version 변경 시 zones 재계산 + 에피소드 silent 재기준(발행 없음).

        σ≤0이면 σ-존 룰은 재기준에서 제외 — _evaluate와 동일 가드로 두 경로 일관성 유지.
        """
        zones = self._zones(gk)
        values = [bp.value for bp in st.buffer]
        sigma_ok = self.limits[gk]["sigma"] > 0
        for spec in self.active_rules:
            if spec.trigger != "edge":
                continue
            if not sigma_ok and spec.zone in ("1sigma", "2sigma", "3sigma"):
                continue
            st.episodes[spec.id] = spec.fn(values, zones)

    def _evaluate(self, gk: tuple, st: _GroupState) -> list[dict]:
        """활성 룰을 버퍼에 평가하고 trigger(N1 level / 나머지 edge)로 위반 생성.

        σ≤0(붕괴)이면 σ-존 룰(1/2/3σ 의존)을 스킵한다 — zones가 center로 붕괴해
        헛발동(N1 폭풍)하는 것 방지 (스펙 §5 defense-in-depth). N2(center)/N3/N4는 무관.
        """
        zones = self._zones(gk)
        values = [bp.value for bp in st.buffer]
        sigma_ok = self.limits[gk]["sigma"] > 0
        if not sigma_ok:
            logger.warning("σ=0 그룹 — σ-존 룰 스킵(헛발동 방지): %s", gk)
        emitted: list[dict] = []
        for spec in self.active_rules:
            if not sigma_ok and spec.zone in ("1sigma", "2sigma", "3sigma"):
                continue
            fired = spec.fn(values, zones)
            if spec.trigger == "level":
                if fired:
                    emitted.append(self._make_violation(gk, st, spec, zones))
            else:  # edge
                prev = st.episodes.get(spec.id, False)
                if fired and not prev:
                    emitted.append(self._make_violation(gk, st, spec, zones))
                st.episodes[spec.id] = fired
        return emitted

    def _make_violation(self, gk: tuple, st: _GroupState, spec: RuleSpec, zones: Zones) -> dict:
        """위반 dict 생성 — spc_violations 매핑 + offending(N5/N6) + limit_basis + run 서술."""
        chamber_id, recipe_id, step, sensor_window, sensor_id = gk
        lim = self.limits[gk]
        latest = st.buffer[-1]
        win = list(st.buffer)[-spec.window:]
        w_range = f"{win[0].wafer_id}..{win[-1].wafer_id}" if len(win) > 1 else latest.wafer_id
        # offending: 귀속 애매한 N5/N6에 채움 (해당 zone 밖 점들)
        offending = []
        if spec.id in ("N5", "N6"):
            edge_p = zones.s2p if spec.id == "N5" else zones.s1p
            edge_m = zones.s2m if spec.id == "N5" else zones.s1m
            offending = [{"wafer_id": bp.wafer_id, "value": bp.value}
                         for bp in win if bp.value > edge_p or bp.value < edge_m]
        return {
            "chamber_id": chamber_id, "recipe_id": recipe_id, "step": step,
            "sensor_window": sensor_window, "sensor_id": sensor_id,
            "rule_id": spec.id, "severity": spec.severity,
            "current_value": latest.value,
            "control_limit_upper": lim["ucl"], "control_limit_lower": lim["lcl"],
            "limit_version": lim["limit_version"],
            "limit_basis": "firm",   # 가한계 대비 예약 (W5 활성)
            "description": f"{spec.id}: {spec.window}점 창 ({w_range})",   # run 범위 = 자기완결
            "wafer_id": latest.wafer_id, "timestamp": latest.timestamp,
            "offending": offending,
        }
