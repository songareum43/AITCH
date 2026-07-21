# -*- coding: utf-8 -*-
"""P6-3 러너 단위 테스트 — Kafka·fastapi 무의존 (가짜 커맨드로 수명주기 검증).

실행: python tests/test_simulator_runner.py
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gateway.simulator_runner import (  # noqa: E402
    RunnerBusy, SimulatorRunner, UnknownScenario)


class FakeCmdRunner(SimulatorRunner):
    """kafka_producer 대신 짧은 에코 프로세스 — 수명주기·로그 펌프 검증용."""
    def _cmd(self, path, delay, limit):
        code = ("import time,sys\n"
                f"print('FAKE start {path.stem} delay={delay} limit={limit}')\n"
                "sys.stdout.flush()\n"
                "time.sleep(0.4)\n"
                "print('FAKE done')\n")
        return [sys.executable, "-u", "-c", code]


def test_list_scenarios_fields():
    r = SimulatorRunner()
    lst = r.list_scenarios()
    ids = {s["id"] for s in lst}
    assert "drift_c11" in ids and "qual_loud_ch4" in ids
    q = next(s for s in lst if s["id"] == "qual_loud_ch4")
    assert q["pattern"] == "pm_reset" and q["chambers"] == ["SIM_CH_4"]
    assert q["ground_truth_type"] == "regime_transition"


def test_resolve_rejects_traversal():
    r = SimulatorRunner()
    for bad in ("../etc/passwd", "a/b", "DRIFT_C11", "", "drift c11"):
        try:
            r._resolve(bad)
            raise AssertionError(f"거부 실패: {bad!r}")
        except UnknownScenario:
            pass
    try:
        r._resolve("no_such_scenario_xyz")
        raise AssertionError("존재하지 않는 시나리오 통과")
    except UnknownScenario:
        pass


def test_lifecycle_and_busy_guard():
    r = FakeCmdRunner()
    st = r.start("drift_c11", delay=0.5, limit=7)
    assert st["running"] is True and st["scenario"] == "drift_c11" and st["pid"]
    try:
        r.start("qual_loud_ch4")
        raise AssertionError("동시 실행 가드 실패")
    except RunnerBusy:
        pass
    time.sleep(0.9)                      # FAKE 프로세스 종료 대기
    st2 = r.status()
    assert st2["running"] is False and st2["returncode"] == 0
    logs = r.logs()
    assert any("FAKE start drift_c11" in l for l in logs) and any("FAKE done" in l for l in logs)
    # 종료 후 재기동 가능
    st3 = r.start("qual_loud_ch4", delay=0.1, limit=3)
    assert st3["running"] is True
    r.stop()
    assert r.status()["running"] is False


def test_stop_terminates():
    r = FakeCmdRunner()
    r.start("drift_c11")
    st = r.stop()
    assert st["running"] is False


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for f in fns:
        f(); print(f"  ✓ {f.__name__}")
    print(f"{len(fns)}/{len(fns)} PASS")
