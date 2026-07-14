"""C4-1 Day2 관통 테스트 — alert 1건 → 3조수 병렬 팬아웃 → 리포트 3건.

완료선(DoD)을 잠그는 회귀 테스트:
  · 게이트 통과(score≥31) alert → 리포트 정확히 3건 (recipe/limit/manual)
  · 게이트 미통과(score<31) alert → 리포트 0건 (기록만, B7)
  · report_id 포맷 = <PREFIX>-<YYYYMMDD>-<CHAMBER>-<SEQ>
  · replay 소스: 30건 중 파손 1건 스킵 → 29건 파싱 (헌법 6-2 무중단)

pytest-asyncio 미의존 — asyncio.run 으로 코루틴을 직접 구동한다.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "src"))

from agent_service.app.config import load_settings  # noqa: E402
from agent_service.app.pipeline import handle_alert  # noqa: E402
from agent_service.app.schemas.alert import AlertModel  # noqa: E402
from agent_service.app.source import iter_replay_alerts  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "alerts"
SETTINGS = load_settings()

EXPECTED_OPTION_TYPES = {"recipe_option", "limit_option", "manual_option"}


def _alert(name: str) -> AlertModel:
    return AlertModel.model_validate(json.loads((FIXTURES / name).read_text(encoding="utf-8")))


def _run(alert: AlertModel):
    return asyncio.run(handle_alert(alert, SETTINGS))


# --- 완료선: 1 alert → 3 리포트 -----------------------------------------------
def test_gate_open_yields_exactly_three_reports() -> None:
    """게이트 통과 alert(17: score 84)는 정확히 3종 리포트를 낸다."""
    reports = _run(_alert("17_equipment_fault_high.json"))
    assert len(reports) == 3
    assert {r.option_type for r in reports} == EXPECTED_OPTION_TYPES


def test_gate_edge_31_is_open() -> None:
    """경계값 31(포함)도 게이트 통과 → 3건."""
    reports = _run(_alert("02_baseline_aging_gate_edge.json"))
    assert len(reports) == 3


def test_gate_closed_yields_zero_reports() -> None:
    """게이트 미통과 alert(01: score 22)는 리포트 0건 (기록만)."""
    reports = _run(_alert("01_baseline_aging_below_gate.json"))
    assert reports == []


# --- report_id 포맷 -----------------------------------------------------------
def test_report_id_format_and_prefixes() -> None:
    """report_id = <PREFIX>-<YYYYMMDD>-<CHAMBER>-<SEQ>. alert 의 날짜·챔버·SEQ 재사용."""
    reports = _run(_alert("17_equipment_fault_high.json"))  # ALERT-20260713-SIMCH5-0017
    by_type = {r.option_type: r.report_id for r in reports}
    assert by_type["recipe_option"] == "RCP-20260713-SIMCH5-0017"
    assert by_type["limit_option"] == "LIM-20260713-SIMCH5-0017"
    assert by_type["manual_option"] == "MNT-20260713-SIMCH5-0017"


# --- 스텁 리포트 계약 ---------------------------------------------------------
def test_stub_reports_are_valid_low_confidence() -> None:
    """Day2 스텁: 리포트는 유효하게 검증되고 confidence 는 0.0 (미연결 정직 표지)."""
    reports = _run(_alert("17_equipment_fault_high.json"))
    for r in reports:
        assert 0.0 <= r.confidence <= 1.0
        assert r.confidence == 0.0
        assert "스텁" in r.rationale


# --- replay 소스 무중단 (헌법 6-2) --------------------------------------------
def test_replay_skips_broken_and_parses_29() -> None:
    """fixtures 30건 중 파손 1건은 스킵되고 29건만 방출된다 (파이프라인 무중단)."""
    alerts = list(iter_replay_alerts(FIXTURES))
    assert len(alerts) == 29


def test_replay_end_to_end_report_count() -> None:
    """관통: 29건 재생 시 게이트 통과 건마다 3건 — 총 리포트 = 통과건수 × 3."""
    alerts = list(iter_replay_alerts(FIXTURES))
    gate_open = [a for a in alerts if a.context_score >= 31]
    total = 0
    for a in alerts:
        total += len(_run(a))
    assert total == len(gate_open) * 3
