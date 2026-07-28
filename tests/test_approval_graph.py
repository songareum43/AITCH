# -*- coding: utf-8 -*-
"""P4-1 검증 — 승인 게이트 노드 로직 단위테스트 (Fake DB, langgraph 불요).

interrupt/resume의 **비즈니스 로직**(판정 기록·멱등·lifecycle 전이·reopen_count·이벤트·옵션별 적용 분기)을
langgraph 없이 검증한다. 그래프 실행(interrupt→resume 왕복 라우팅·PostgresSaver)은 실 langgraph+Postgres
(사용자 env / docker-compose)에서 별도 통합테스트(#24) — 이 파일 범위 밖.
실행: python tests/test_approval_graph.py   (또는 pytest)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from orchestrator.approval_graph import (  # noqa: E402
    ACTION_STATUS, merge_reports, gate_ensure, gate_parse,
    apply_correction, reject_and_learn, escalate, apply_target, request_type_for,
)


class FakeStore:
    """ApprovalStore 인터페이스 in-memory 구현 (원자 open_pending / commit_decision)."""

    def __init__(self):
        self.records = {}      # incident_id -> row dict
        self.lifecycle = {}    # incident_id -> lifecycle
        self.reopen = {}       # incident_id -> reopen_count

    def set_lifecycle(self, incident_id, lifecycle):
        self.lifecycle[incident_id] = lifecycle

    def open_pending(self, incident_id, request_type, selected_option, original_value):
        rec = self.records.get(incident_id)
        if rec and rec["status"] == "PENDING":
            return False
        self.records[incident_id] = {"status": "PENDING", "request_type": request_type,
                                     "selected_option": selected_option,
                                     "original_value": original_value}
        self.lifecycle[incident_id] = "pending"
        return True

    def commit_decision(self, incident_id, action, modified_value, reason, approver,
                        approver_role, new_lifecycle=None, bump_reopen=False):
        rec = self.records.get(incident_id)
        if not rec or rec["status"] != "PENDING":
            return False
        rec.update(status=ACTION_STATUS.get(action, "REJECTED"), modified_value=modified_value,
                   reason=reason, approver=approver, approver_role=approver_role)
        if new_lifecycle:
            self.lifecycle[incident_id] = new_lifecycle
        if bump_reopen:
            self.reopen[incident_id] = self.reopen.get(incident_id, 0) + 1
        return True


def _emit_into(events):
    def _emit(event_type, payload):
        events.append((event_type, payload))
    return _emit


def _report(option="limit_option"):
    return {"selected_option": option, "request_type": request_type_for(option)}


def test_merge_sets_analyzing():
    s = FakeStore()
    out = merge_reports({"incident_id": "INC-1", "report": _report()}, s)
    assert s.lifecycle["INC-1"] == "analyzing"
    assert out["report"]["selected_option"] == "limit_option"


def test_gate_ensure_idempotent():
    """최초엔 [PENDING+pending] 원자 생성 + ApprovalRequested, 재실행엔 중복 없음."""
    s, ev = FakeStore(), []
    st = {"incident_id": "INC-1", "report": _report()}
    assert gate_ensure(st, s, _emit_into(ev)) is True
    assert s.records["INC-1"]["status"] == "PENDING"
    assert s.lifecycle["INC-1"] == "pending"
    assert gate_ensure(st, s, _emit_into(ev)) is False          # interrupt 노드 재실행 멱등
    assert sum(1 for e in ev if e[0] == "ApprovalRequested") == 1


def test_apply_approve_full_and_idempotent():
    s, ev = FakeStore(), []
    emit = _emit_into(ev)
    inc = "INC-2"
    st = {"incident_id": inc, "report": _report("recipe_option")}
    gate_ensure(st, s, emit)
    st2 = {**st, **gate_parse(st, {"action": "approve", "approver": "eng1", "approver_role": "process"})}
    out = apply_correction(st2, s, emit)
    assert s.records[inc]["status"] == "APPROVED" and s.records[inc]["approver"] == "eng1"
    assert s.lifecycle[inc] == "verifying"   # P6-1 — 발행 직후 actioned→verifying (관측 창 시작)
    assert out["result"]["correction_type"] == "recipe" and out["result"]["consumer"] == "simulator"
    types = [e[0] for e in ev]
    assert "CorrectionApplied" in types and "ApprovalCompleted" in types
    out2 = apply_correction(st2, s, emit)                       # 중복 승인 클릭 → 멱등 스킵
    assert out2["result"].get("skipped")
    assert s.lifecycle[inc] == "verifying"   # 멱등 재호출이 lifecycle을 되돌리지 않음


def test_apply_manual_option_disposition():
    """manual_option 승인 → WaferDispositioned 이벤트 분기 + request_type=disposition."""
    s, ev = FakeStore(), []
    emit = _emit_into(ev)
    inc = "INC-2b"
    st = {"incident_id": inc, "report": _report("manual_option")}
    assert s and _report("manual_option")["request_type"] == "disposition"
    gate_ensure(st, s, emit)
    assert s.records[inc]["request_type"] == "disposition"
    st2 = {**st, **gate_parse(st, {"action": "approve", "approver": "eng9"})}
    apply_correction(st2, s, emit)
    assert "WaferDispositioned" in [e[0] for e in ev]
    assert s.lifecycle[inc] == "verifying"   # P6-1 — 정비/처분 발행도 관측 창 진입 (sweep이 종결)


def test_modify_records_value():
    s, ev = FakeStore(), []
    emit = _emit_into(ev)
    inc = "INC-3"
    st = {"incident_id": inc, "report": _report("limit_option")}
    gate_ensure(st, s, emit)
    st2 = {**st, **gate_parse(st, {"action": "modify", "modified_value": -297.3, "approver": "eng2"})}
    apply_correction(st2, s, emit)
    assert s.records[inc]["status"] == "MODIFIED"
    assert s.records[inc]["modified_value"] == -297.3          # Modify-and-Approve 값 기록


def test_reject_reanalyze_or_close():
    """reject 거취 = 엔지니어 선택: reanalyze True→analyzing / False→closed (자동 루프가드 없음)."""
    s, ev = FakeStore(), []
    emit = _emit_into(ev)
    inc = "INC-4"
    st = {"incident_id": inc, "report": _report()}
    gate_ensure(st, s, emit)
    st2 = {**st, **gate_parse(st, {"action": "reject", "reason": "오진단", "approver": "eng3", "reanalyze": True})}
    out = reject_and_learn(st2, s, emit)
    assert s.records[inc]["status"] == "REJECTED" and out["result"]["rejected"]
    assert s.lifecycle[inc] == "analyzing"                    # 재분석 요청
    inc2 = "INC-4b"
    st = {"incident_id": inc2, "report": _report()}
    gate_ensure(st, s, emit)
    st2 = {**st, **gate_parse(st, {"action": "reject", "reason": "오탐", "approver": "eng3", "reanalyze": False})}
    reject_and_learn(st2, s, emit)
    assert s.lifecycle[inc2] == "closed"                      # 종료 (오탐/조치 불필요)
    assert "RejectionLearned" in [e[0] for e in ev]


def test_escalate_reopens_and_bumps_count():
    s, ev = FakeStore(), []
    emit = _emit_into(ev)
    inc = "INC-5"
    st = {"incident_id": inc, "report": _report()}
    gate_ensure(st, s, emit)
    st2 = {**st, **gate_parse(st, {"action": "escalate", "approver": "eng4"})}
    out = escalate(st2, s, emit)
    assert s.records[inc]["status"] == "ESCALATED" and out["result"]["escalated"]
    assert s.lifecycle[inc] == "reopened"                     # 기획서 line 673: Reopen + HOLD
    assert s.reopen[inc] == 1                                 # reopen_count++
    assert "Escalated" in [e[0] for e in ev]


def test_unknown_action_fail_closed():
    """미지 action → gate_parse가 그대로 통과(경고)하고 route는 반려로 fail-closed."""
    from orchestrator.approval_graph import route_decision
    p = gate_parse({}, {"action": "bogus"})
    assert route_decision(p["decision"]) == "reject_and_learn"


def test_apply_target_polymorphism():
    assert apply_target("limit_option")["consumer"] == "B"
    assert apply_target("recipe_option")["consumer"] == "simulator"
    assert apply_target("manual_option")["table"] == "wafer_dispositions"
    assert "적용 없음" in apply_target("unknown")["note"]


def test_start_incident_invokes_graph():
    """트리거: start_incident가 initial_state + thread_id로 그래프를 invoke."""
    from orchestrator.approval_graph import start_incident
    calls = []

    class _App:
        def invoke(self, state, config):
            calls.append((state, config))

    start_incident(_App(), "INC-9", {"selected_option": "limit_option"})
    (state, cfg), = calls
    assert state["incident_id"] == "INC-9"
    assert cfg["configurable"]["thread_id"] == "INC-9"


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print(f"PASS {name}")
    print(f"ALL {len(tests)} TESTS PASS")
