# -*- coding: utf-8 -*-
"""YAML 시나리오 주입기 — P3-1.

시나리오 YAML을 읽어 지정 챔버·센서에 이상 패턴을 주입하고,
주입 이벤트를 sim_events(JSONL — 답안지)로 기록한다.

패턴 (v1.1):
  - drift       : duration_wafers에 걸쳐 0 → magnitude_sigma×std 선형 램프 후 유지
  - shift       : start 시점부터 magnitude_sigma×std 계단 이동
  - spike       : start 시점 wafer 1장만 magnitude_sigma×std (crazy wafer 재현)
  - oscillation : ±magnitude_sigma×std 교대 (N4 유도, period_wafers 주기 — 기본 매 wafer 교대)

대상 지정 (v1.1 — 하위 호환):
  - target_chamber(str) 또는 target_chambers(list) — multi_chamber 시나리오용
  - sensor(str) 또는 sensors(list) — alarm storm(다중 센서 동시)용

경계 (화면 정의서 S11): 주입은 fdc.raw 위쪽(데이터 생성)만 제어.
파이프라인은 sim_events를 읽지 않는다 (헌법 — 답안지 커닝 금지).
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import yaml

log = logging.getLogger("scenario-injector")

REQUIRED_KEYS = {"scenario_id", "pattern", "start_after_wafers",
                 "magnitude_sigma", "ground_truth"}
PATTERNS = {"drift", "shift", "spike", "oscillation"}
DEFAULT_OSC_PERIOD = 2  # oscillation 기본 주기(wafer) — 매 wafer 교대 (N4 유도)


def load_scenario(path: Path) -> dict:
    """시나리오 YAML 로드 + 필수 키 검증 + 대상 필드 정규화 (실패 시 명시적 에러).

    반환 dict에는 정규화된 `chambers`(list)·`sensors`(list)가 추가된다.
    """
    with open(path, encoding="utf-8") as f:
        sc = yaml.safe_load(f)

    missing = REQUIRED_KEYS - set(sc)
    if missing:
        raise ValueError(f"시나리오 {path} 필수 키 누락: {missing}")
    if sc["pattern"] not in PATTERNS:
        raise ValueError(f"지원하지 않는 pattern: {sc['pattern']} (지원: {PATTERNS})")
    if sc["pattern"] == "drift" and "duration_wafers" not in sc:
        raise ValueError("drift 패턴은 duration_wafers 필수")

    # 대상 정규화 — 단수/복수 키 하위 호환
    chambers = sc.get("target_chambers") or ([sc["target_chamber"]] if "target_chamber" in sc else None)
    sensors = sc.get("sensors") or ([sc["sensor"]] if "sensor" in sc else None)
    if not chambers:
        raise ValueError(f"시나리오 {path}: target_chamber(s) 필수")
    if not sensors:
        raise ValueError(f"시나리오 {path}: sensor(s) 필수")
    sc["chambers"] = list(chambers)
    sc["sensors"] = list(sensors)
    return sc


class ScenarioInjector:
    """주입 상태 머신 — 챔버별 wafer 카운트 기준으로 패턴 적용."""

    def __init__(self, scenarios: list[dict], sensor_std: dict[str, float],
                 events_path: Path = Path("sim_events.jsonl")):
        self.scenarios = scenarios
        self.sensor_std = sensor_std
        self.events_path = events_path
        self._announced: set[tuple[str, str]] = set()  # (scenario_id, chamber)

    def _record_event(self, sc: dict, chamber_id: str, chamber_wafer_index: int):
        """주입 시작 시 답안지(JSONL) 기록 — DB 적재는 P4에서 sim_events 테이블로 전환."""
        event = {
            "event_id": f"SIMEV-{sc['scenario_id']}-{chamber_id}",
            "scenario_id": sc["scenario_id"],
            "chamber_id": chamber_id,
            "sensor_ids": sc["sensors"],
            "pattern": sc["pattern"],
            "magnitude_sigma": sc["magnitude_sigma"],
            "injected_at_wafer_index": chamber_wafer_index,
            "injected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "ground_truth": sc["ground_truth"],
        }
        with open(self.events_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
        log.info(f"💉 주입 시작: {sc['scenario_id']} ({sc['pattern']} {sc['sensors']} "
                 f"@{chamber_id}, wafer#{chamber_wafer_index})")

    @staticmethod
    def pattern_delta(sc: dict, std: float, k: int) -> float:
        """주입 시작 후 k(≥0)번째 wafer에서 단일 시나리오의 기여량 — 순수 함수.

        발행(delta)과 검증(dry_run 기대값)이 같은 산식을 쓰는 단일 소스.
        """
        if k < 0:
            return 0.0
        mag = sc["magnitude_sigma"] * std
        if sc["pattern"] == "shift":
            return mag
        if sc["pattern"] == "spike":
            return mag if k == 0 else 0.0
        if sc["pattern"] == "drift":
            dur = max(1, sc["duration_wafers"])
            return mag * min(1.0, k / dur)
        if sc["pattern"] == "oscillation":
            period = max(2, int(sc.get("period_wafers", DEFAULT_OSC_PERIOD)))
            return mag if (k % period) < period / 2 else -mag
        return 0.0

    def delta(self, chamber_id: str, sensor: str, chamber_wafer_index: int) -> float:
        """이 (챔버, 센서, wafer 시점)에 더할 주입량 (전 시나리오 스택 합). 없으면 0."""
        total = 0.0
        for sc in self.scenarios:
            if chamber_id not in sc["chambers"] or sensor not in sc["sensors"]:
                continue
            k = chamber_wafer_index - sc["start_after_wafers"]
            if k < 0:
                continue
            key = (sc["scenario_id"], chamber_id)
            if key not in self._announced:
                self._announced.add(key)
                self._record_event(sc, chamber_id, chamber_wafer_index)
            total += self.pattern_delta(sc, self.sensor_std.get(sensor, 0.0), k)
        return total
