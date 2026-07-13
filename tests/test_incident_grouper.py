# -*- coding: utf-8 -*-
"""P4-3 검증 — incident_grouper 그룹핑 로직 단위테스트 (Fake DB).

실 Postgres 없이 handle_alert의 결정 로직(병합/신규/idempotency/집계)을 검증한다.
전체 SQL 정합성은 docker-compose 통합테스트(CI)에서 별도 확인.
실행: python tests/test_incident_grouper.py   (또는 pytest)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from orchestrator.incident_grouper import IncidentGrouper  # noqa: E402


class FakeCursor:
    """grouper가 실제로 실행하는 SQL만 패턴 매칭해 in-memory dict로 응답하는 테스트 스텁."""

    def __init__(self, db):
        self.db = db
        self._result = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=()):
        s = " ".join(sql.split())
        db = self.db
        if "FROM incident_alerts WHERE alert_id" in s:
            aid = params[0]
            self._result = [(1,)] if any(a["alert_id"] == aid for a in db["alerts"]) else []
        elif "FROM incidents i JOIN incident_alerts" in s:
            chamber = params[0]
            best = None
            for inc in db["incidents"]:
                if inc["chamber_id"] != chamber or inc["lifecycle"] == "closed":
                    continue
                ts = [a["alert_ts"] for a in db["alerts"] if a["incident_id"] == inc["incident_id"]]
                if not ts:
                    continue
                last = max(ts)
                if best is None or last > best[1]:
                    best = (inc["incident_id"], last)
            self._result = [best] if best else []
        elif "SELECT incident_id FROM incidents WHERE incident_id LIKE" in s:
            prefix = params[0][:-1]  # 끝의 % 제거
            self._result = [(inc["incident_id"],) for inc in db["incidents"]
                            if inc["incident_id"].startswith(prefix)]
        elif s.startswith("INSERT INTO incidents"):
            db["incidents"].append({
                "incident_id": params[0], "chamber_id": params[1], "lifecycle": params[2],
                "severity_max": params[3], "priority_score": params[4],
                "suspect_window_start": params[5], "suspect_window_end": params[6]})
            self._result = []
        elif s.startswith("INSERT INTO incident_alerts"):
            aid = params[1]
            if not any(a["alert_id"] == aid for a in db["alerts"]):
                db["alerts"].append({
                    "incident_id": params[0], "alert_id": aid, "chamber_id": params[2],
                    "severity": params[3], "context_score": params[4], "alert_ts": params[5],
                    "suspect_start": params[6], "suspect_end": params[7]})
            self._result = []
        elif "SELECT severity_max, priority_score FROM incidents" in s:
            inc = next(i for i in db["incidents"] if i["incident_id"] == params[0])
            self._result = [(inc["severity_max"], inc["priority_score"])]
        elif s.startswith("UPDATE incidents SET"):
            sev, pri, end_wafer, iid = params
            inc = next(i for i in db["incidents"] if i["incident_id"] == iid)
            inc["severity_max"], inc["priority_score"] = sev, pri
            if end_wafer is not None:
                inc["suspect_window_end"] = end_wafer
            self._result = []
        else:
            raise AssertionError(f"미지원 SQL: {s[:70]}")

    def fetchone(self):
        return self._result[0] if self._result else None

    def fetchall(self):
        return list(self._result)


class FakeConn:
    """psycopg2 connection 인터페이스 최소 구현 (with/cursor/rollback)."""

    def __init__(self):
        self.db = {"incidents": [], "alerts": []}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def cursor(self):
        return FakeCursor(self.db)

    def rollback(self):
        pass

    def close(self):
        pass


def _alert(aid, chamber, ts, sev, ctx, sw_start="C64_1", sw_end="C64_9"):
    """계약 §3 최소 alert payload."""
    return {"alert_id": aid, "chamber_id": chamber, "timestamp": ts,
            "violations": [{"severity": sev}], "context_score": ctx,
            "suspect_window": {"start_wafer": sw_start, "end_wafer": sw_end}}


def _grouper():
    conn = FakeConn()
    return conn, IncidentGrouper(conn, merge_gap_sec=300, initial_lifecycle="open", agent_min=31)


def test_new_then_merge_then_split():
    """같은 챔버: 근접(2분)→병합·severity 상향, 초과(4h)→신규 채번."""
    conn, g = _grouper()
    id1 = g.handle_alert(_alert("ALERT-1", "SIM_CH_3", "2026-07-13T10:05:00.000Z", "WARNING", 60))
    assert id1 == "INC-20260713-SIMCH3-001"
    id2 = g.handle_alert(_alert("ALERT-2", "SIM_CH_3", "2026-07-13T10:07:00.000Z", "CRITICAL", 80))
    assert id2 == id1                                    # 병합
    assert len(conn.db["incidents"]) == 1
    assert len(conn.db["alerts"]) == 2
    inc = conn.db["incidents"][0]
    assert inc["severity_max"] == "CRITICAL"             # 상향
    assert inc["priority_score"] == 2080.0               # CRITICAL(2)*1000 + 80
    id3 = g.handle_alert(_alert("ALERT-3", "SIM_CH_3", "2026-07-13T14:00:00.000Z", "WARNING", 55))
    assert id3 == "INC-20260713-SIMCH3-002"              # gap 초과 → 신규
    assert len(conn.db["incidents"]) == 2


def test_chamber_separation():
    """다른 챔버는 시간 근접해도 분리."""
    conn, g = _grouper()
    g.handle_alert(_alert("A-CH3", "SIM_CH_3", "2026-07-13T10:05:00.000Z", "WARNING", 60))
    id_ch2 = g.handle_alert(_alert("A-CH2", "SIM_CH_2", "2026-07-13T10:06:00.000Z", "WARNING", 60))
    assert id_ch2 == "INC-20260713-SIMCH2-001"
    assert len(conn.db["incidents"]) == 2


def test_idempotent_duplicate():
    """같은 alert_id 재전달 → 스킵(None), 고아 incident 미생성."""
    conn, g = _grouper()
    g.handle_alert(_alert("DUP", "SIM_CH_3", "2026-07-13T10:05:00.000Z", "WARNING", 60))
    again = g.handle_alert(_alert("DUP", "SIM_CH_3", "2026-07-13T10:05:30.000Z", "WARNING", 60))
    assert again is None
    assert len(conn.db["alerts"]) == 1
    assert len(conn.db["incidents"]) == 1


def test_low_context_still_grouped():
    """context_score<31도 그룹핑·기록은 됨 (agent 트리거만 downstream gating)."""
    conn, g = _grouper()
    iid = g.handle_alert(_alert("LOW", "SIM_CH_4", "2026-07-13T10:05:00.000Z", "WARNING", 20))
    assert iid == "INC-20260713-SIMCH4-001"
    assert len(conn.db["alerts"]) == 1


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print(f"PASS {name}")
    print(f"ALL {len(tests)} TESTS PASS")
