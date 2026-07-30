# -*- coding: utf-8 -*-
"""M3 ② SimulatorRunner 상주화 단위 테스트 — Kafka 무의존 (스텁 baseline 프로세스).

검증: 최초 RUN=기동+드롭 · 2번째 RUN=드롭만(프로세스 재사용, RunnerBusy 미발생) ·
STOP=세계 종료 · status mode/injected. 실행: python tests/test_simulator_runner_persistent.py
"""

import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gateway.simulator_runner import SimulatorRunner  # noqa: E402

SC_YAML = """scenario_id: T-{sid}
pattern: shift
target_chamber: SIM_CH_1
sensor: C11
magnitude_sigma: 1.0
start_after_wafers: 0
ground_truth: test
"""


class StubRunner(SimulatorRunner):
    """baseline을 무해한 sleep 프로세스로 대체 — 수명주기만 검증."""

    def _cmd_baseline(self, delay: float, limit: int) -> list[str]:
        return [sys.executable, "-c", "import time; time.sleep(30)"]


def _runner():
    scen = Path(tempfile.mkdtemp(prefix="scen_"))
    for sid in ("alpha", "beta"):
        (scen / f"{sid}.yaml").write_text(SC_YAML.format(sid=sid), encoding="utf-8")
    r = StubRunner(scenarios_dir=scen)
    r.control_dir = Path(tempfile.mkdtemp(prefix="ctl_"))  # params 무관 격리
    return r


def test_first_run_starts_world_and_injects():
    r = _runner()
    try:
        out = r.start("alpha")
        assert out["mode"] == "started+injected" and out["running"] is True
        assert len(list(r.control_dir.glob("*.yaml"))) == 1     # 드롭 1건
        assert [i["scenario"] for i in out["injected"]] == ["alpha"]
    finally:
        r.stop()


def test_second_run_injects_without_respawn():
    """★핵심 — 실행 중 RUN은 새 프로세스를 띄우지 않고 드롭만 (상시 세계 유지)."""
    r = _runner()
    try:
        pid1 = r.start("alpha")["pid"]
        out2 = r.start("beta")                                  # 구 RunnerBusy 지점
        assert out2["mode"] == "injected" and out2["pid"] == pid1   # 같은 세계
        assert len(list(r.control_dir.glob("*.yaml"))) == 2
        assert [i["scenario"] for i in out2["injected"]] == ["alpha", "beta"]
        assert out2["scenario"] == "beta"                       # 마지막 주입 표시
    finally:
        r.stop()


def test_stop_ends_world():
    r = _runner()
    r.start("alpha")
    st = r.stop()
    time.sleep(0.1)
    assert r.is_running() is False and st["mode"] == "persistent"


def test_status_shape():
    """status 계약 — S11이 읽는 필드 (mode·injected 추가, 기존 키 유지)."""
    r = _runner()
    st = r.status()
    for k in ("running", "scenario", "pid", "returncode", "last_line", "mode", "injected"):
        assert k in st
    assert st["running"] is False and st["mode"] == "persistent"


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn(); print(f"  ✓ {fn.__name__}")
    print(f"{len(fns)}/{len(fns)} PASS")
