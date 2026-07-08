# -*- coding: utf-8 -*-
"""YAML 시나리오 주입기 — P3-1.

시나리오 YAML을 읽어 지정 챔버·센서에 이상 패턴을 주입하고,
주입 이벤트를 sim_events(JSONL — 답안지)로 기록한다.

패턴 (v1):
  - drift : duration_wafers에 걸쳐 0 → magnitude_sigma×std 선형 램프 후 유지
  - shift : start 시점부터 magnitude_sigma×std 계단 이동
  - spike : start 시점 wafer 1장만 magnitude_sigma×std (crazy wafer 재현)

경계 (화면 정의서 S11): 주입은 fdc.raw 위쪽(데이터 생성)만 제어.
파이프라인은 sim_events를 읽지 않는다 (헌법 — 답안지 커닝 금지).
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import yaml

log = logging.getLogger("scenario-injector")

REQUIRED_KEYS = {"scenario_id", "target_chamber", "pattern", "sensor",
                 "start_after_wafers", "magnitude_sigma", "ground_truth"}
PATTERNS = {"drift", "shift", "spike"}


def load_scenario(path: Path) -> dict:
    """시나리오 YAML 로드 + 필수 키 검증 (실패 시 명시적 에러)."""
    with open(path, encoding="utf-8") as f:
        sc = yaml.safe_load(f)
    missing = REQUIRED_KEYS - set(sc)
    if missing:
        raise ValueError(f"시나리오 {path} 필수 키 누락: {missing}")
    if sc["pattern"] not in PATTERNS:
        raise ValueError(f"지원하지 않는 pattern: {sc['pattern']} (지원: {PATTERNS})")
    if sc["pattern"] == "drift" and "duration_wafers" not in sc:
        raise ValueError("drift 패턴은 duration_wafers 필수")
    return sc


class ScenarioInjector:
    """주입 상태 머신 — 챔버별 wafer 카운트 기준으로 패턴 적용."""

    def __init__(self, scenarios: list[dict], sensor_std: dict[str, float],
                 events_path: Path = Path("sim_events.jsonl")):
        self.scenarios = scenarios
        self.sensor_std = sensor_std
        self.events_path = events_path
        self._announced: set[str] = set()

    def _record_event(self, sc: dict, chamber_wafer_index: int):
        """주입 시작 시 답안지(JSONL) 기록 — DB 적재는 P4에서 sim_events 테이블로 전환."""
        event = {
            "event_id": f"SIMEV-{sc['scenario_id']}",
            "scenario_id": sc["scenario_id"],
            "chamber_id": sc["target_chamber"],
            "sensor_id": sc["sensor"],
            "pattern": sc["pattern"],
            "magnitude_sigma": sc["magnitude_sigma"],
            "injected_at_wafer_index": chamber_wafer_index,
            "injected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "ground_truth": sc["ground_truth"],
        }
        with open(self.events_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
        log.info(f"💉 주입 시작: {sc['scenario_id']} ({sc['pattern']} {sc['sensor']} "
                 f"@{sc['target_chamber']}, wafer#{chamber_wafer_index})")

    def delta(self, chamber_id: str, sensor: str, chamber_wafer_index: int) -> float:
        """이 (챔버, 센서, wafer 시점)에 더할 주입량. 없으면 0."""
        total = 0.0
        for sc in self.scenarios:
            if sc["target_chamber"] != chamber_id or sc["sensor"] != sensor:
                continue
            start = sc["start_after_wafers"]
            k = chamber_wafer_index - start
            if k < 0:
                continue
            if sc["scenario_id"] not in self._announced:
                self._announced.add(sc["scenario_id"])
                self._record_event(sc, chamber_wafer_index)

            std = self.sensor_std.get(sensor, 0.0)
            mag = sc["magnitude_sigma"] * std
            if sc["pattern"] == "shift":
                total += mag
            elif sc["pattern"] == "spike":
                total += mag if k == 0 else 0.0
            elif sc["pattern"] == "drift":
                dur = max(1, sc["duration_wafers"])
                total += mag * min(1.0, k / dur)
        return total
