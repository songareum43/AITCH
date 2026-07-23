# -*- coding: utf-8 -*-
"""P5-1 어댑터 시임 단위 테스트 — DB·langgraph 무의존 (헌법 검증: 1-4 병렬 3종·1-1 fail-closed 위임).

실행: python -m pytest tests/test_supervisor_adapter.py -q  (또는 python tests/test_supervisor_adapter.py)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from orchestrator.supervisor_adapter import (  # noqa: E402
    _verdict_from_selected, to_gate_report, validate_brief)
from orchestrator.approval_graph import (  # noqa: E402
    build_correction_payload, merge_reports)


def _brief(**over):
    """라이브러리 §4 예시 축약형 — 정상 Brief."""
    b = {
        "report_id": "SUP-20260722-001",
        "incident_id": "INC-20260722-SIMCH3-001",
        "chamber_id": "SIM_CH_3",                     # C-② (2026-07-21) — agent_reports NOT NULL
        "context_score": 72,
        "suspected_root_causes": ["PM 후 정상 상태 이동"],
        "parallel_options": {
            "recipe_option": {"report_id": "RCP-20260722-SIMCH3-001", "action": "-",
                              "recipe_correction_id": "RCP-20260722-SIMCH3-002",
                              "confidence": 0.55, "rejected_because": "레짐 신호 우세"},
            "limit_option": {"report_id": "LIM-20260722-SIMCH3-001",
                             "correction_id": "LIM-20260722-SIMCH3-002",   # B 채번 승계 (B-② 2026-07-21)
                             "action": "C11 실력치 +2.5% 재설정", "confidence": 0.88,
                             "sensor": "C11", "limit_version_current": "v3",
                             "center_proposed": -64.2,
                             "evidence": ["N3 추세·급변 없음 [SPC]", "TTTM 0.8% [SPC]"],
                             "counter_evidence": "이동 속도 빠름 — 적용 후 30 wafer reopen 감시"},
            "manual_option": {"report_id": "MNT-20260722-SIMCH3-001", "action": "-",
                              "confidence": 0.42, "rejected_because": "급변·anomaly 부재"},
        },
        "supervisor_recommendation": {
            "decision_frame": "4지선다", "selected": "limit_option",
            "verdict": "baseline_aging", "reason": "기준선 노후",
            "evidence": ["e1", "e2", "e3"], "counter_evidence": "반증 1", "confidence": 0.88,
        },
        "approval_status": "PENDING",
    }
    b.update(over)
    return b


class FakeStore:
    """set_lifecycle만 기록 — conn 없음 (경로 ③ 비활성 확인용)."""
    def __init__(self):
        self.calls = []

    def set_lifecycle(self, inc, lc):
        self.calls.append((inc, lc))
        return True


def test_validate_pass():
    assert validate_brief(_brief()) == []


def test_validate_required_violations():
    assert any("report_id" in p for p in validate_brief(_brief(report_id="BAD-1")))
    assert any("incident_id" in p for p in validate_brief(_brief(incident_id="")))
    b = _brief(); del b["parallel_options"]["manual_option"]
    assert any("manual_option" in p for p in validate_brief(b))  # 병렬 3종 — 헌법 1-4
    b = _brief(); del b["chamber_id"]
    assert any("chamber_id" in p for p in validate_brief(b))     # C-② — agent_reports NOT NULL
    b = _brief(); b["supervisor_recommendation"]["selected"] = "yolo_option"
    assert any("selected" in p for p in validate_brief(b))
    b = _brief(); b["supervisor_recommendation"]["verdict"] = "aliens"
    assert any("verdict" in p for p in validate_brief(b))
    b = _brief(); b["supervisor_recommendation"]["confidence"] = 1.7
    assert any("confidence" in p for p in validate_brief(b))
    assert validate_brief("문자열") == ["brief가 dict가 아님"]


def test_to_gate_report_mapping():
    b = _brief()
    g = to_gate_report(b, b["parallel_options"]["limit_option"],
                       b["parallel_options"]["recipe_option"])
    assert g["selected_option"] == "limit_option"
    assert g["verdict"] == "baseline_aging"
    assert g["chamber_id"] == "SIM_CH_3"                   # C-② 승계
    assert g["limit_analysis"] == {"sensor": "C11", "limit_version_current": "v3",
                                   "center_proposed": -64.2,
                                   "correction_id": "LIM-20260722-SIMCH3-002"}
    assert g["brief"]["report_id"] == "SUP-20260722-001"   # 원문 보존 (감사·S4 렌더)


def test_gate_to_correction_payload():
    """어댑터 출력 → 기존 페이로드 빌더 접합 — limit형 수치가 그대로 흐른다 ('정량은 B' 보존)."""
    b = _brief()
    g = to_gate_report(b, b["parallel_options"]["limit_option"], None)
    p = build_correction_payload(b["incident_id"], g["selected_option"], g)
    assert p["correction_type"] == "limit" and p["sensor"] == "C11"
    assert p["value_proposed"] == -64.2 and p["limit_version"] == "v3"
    assert p["correction_id"] == "LIM-20260722-SIMCH3-002"  # B apply_approved 참조 키 (B-②)


def test_merge_reports_path2_brief():
    st = FakeStore()
    out = merge_reports({"incident_id": "INC-X", "report": _brief()}, st)
    r = out["report"]
    assert r["selected_option"] == "limit_option" and "validation_problems" not in r
    assert st.calls == [("INC-X", "analyzing")]


def test_merge_reports_path2_flags_problems():
    st = FakeStore()
    bad = _brief(); bad["supervisor_recommendation"]["verdict"] = "aliens"
    out = merge_reports({"incident_id": "INC-X", "report": bad}, st)
    assert any("verdict" in p for p in out["report"]["validation_problems"])  # 드랍 아님 — 표기 (ADR-31)


def test_merge_reports_path1_stub_preserved():
    st = FakeStore()
    legacy = {"selected_option": "limit_option", "limit_analysis": {"sensor": "C11"}}
    out = merge_reports({"incident_id": "INC-X", "report": legacy}, st)
    assert out["report"] is legacy or out["report"] == legacy   # 기존 동작 그대로


def test_verdict_fallback():
    assert _verdict_from_selected("manual_option") == "equipment_fault"
    assert _verdict_from_selected(None) is None or _verdict_from_selected(None) == ""


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for f in fns:
        f(); print(f"  ✓ {f.__name__}")
    print(f"{len(fns)}/{len(fns)} PASS")
