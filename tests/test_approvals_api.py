# -*- coding: utf-8 -*-
"""P4-1 승인 API 코어 단위테스트 — validate_decision(순수) + fetch_pending(fake conn).

fastapi/psycopg2/langgraph 불요. 라우트·실 DB·resume 실행은 사용자 env(#23 수동 / #24 Level 2).
실행: python tests/test_approvals_api.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # repo 루트 — gateway 상대 임포트(..orchestrator) 정합 (21c74fe)
from src.gateway.approvals import validate_decision, fetch_pending  # noqa: E402


def _expect_error(body):
    try:
        validate_decision(body)
    except ValueError:
        return True
    return False


def test_validate_approve_ok():
    p = validate_decision({"action": "approve", "approver": "eng1", "approver_role": "process"})
    assert p["action"] == "approve" and p["approver"] == "eng1" and p["approver_role"] == "process"
    assert "modified_value" not in p


def test_validate_modify_ok():
    p = validate_decision({"action": "modify", "approver": "eng2", "modified_value": -297.3})
    assert p["action"] == "modify" and p["modified_value"] == -297.3


def test_validate_bad_action():
    assert _expect_error({"action": "bogus", "approver": "e"})
    assert _expect_error({"approver": "e"})               # action 누락


def test_validate_missing_approver():
    assert _expect_error({"action": "approve"})           # approver 필수


def test_validate_modify_requires_value():
    assert _expect_error({"action": "modify", "approver": "e"})   # modified_value 필수


def test_validate_escalate_ok():
    assert validate_decision({"action": "escalate", "approver": "e"})["action"] == "escalate"


def test_validate_reject_requires_reason_and_reanalyze():
    assert _expect_error({"action": "reject", "approver": "e"})              # reason 필수
    p = validate_decision({"action": "reject", "approver": "e", "reason": "x"})
    assert p["reason"] == "x" and p["reanalyze"] is True                     # 기본 재분석
    p2 = validate_decision({"action": "reject", "approver": "e", "reason": "x", "reanalyze": False})
    assert p2["reanalyze"] is False                                          # 종료 선택


class _FakeCur:
    def __init__(self, rows, cols):
        self._rows = rows
        self.description = [(c,) for c in cols]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        pass

    def fetchall(self):
        return self._rows


class _FakeConn:
    def __init__(self, rows, cols):
        self._cur = _FakeCur(rows, cols)

    def cursor(self):
        return self._cur


def test_fetch_pending_shapes_rows():
    cols = ["incident_id", "chamber_id", "request_type", "selected_option",
            "requested_at", "priority_score", "severity_max"]
    rows = [("INC-1", "SIM_CH_3", "correction", "limit_option", "2026-07-13T10:00:00Z", 2072.0, "CRITICAL")]
    out = fetch_pending(_FakeConn(rows, cols))
    assert out == [{"incident_id": "INC-1", "chamber_id": "SIM_CH_3", "request_type": "correction",
                    "selected_option": "limit_option", "requested_at": "2026-07-13T10:00:00Z",
                    "priority_score": 2072.0, "severity_max": "CRITICAL"}]


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print(f"PASS {name}")
    print(f"ALL {len(tests)} TESTS PASS")
