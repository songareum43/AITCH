# -*- coding: utf-8 -*-
"""P6-3 — S11 RUN 실배선 코어 (fastapi 무의존, 단위 테스트 대상).

역할: 시나리오 YAML 목록 제공 + kafka_producer를 시나리오 장전 서브프로세스로 기동/중지,
stdout을 링버퍼로 수집해 S11 주입 로그 패널에 공급한다.

원칙:
  · 동시 실행 1개 (가드) — 리플레이 세계는 한 번에 하나 (오프셋·차트 혼선 방지)
  · 시나리오 id = 파일명 stem, [a-z0-9_] 화이트리스트 (경로 주입 차단)
  · 중지 = terminate (Windows에선 하드 종료 — producer flush 일부 유실 가능, 데모 허용 범위.
    graceful은 콘솔 Ctrl+C 경로가 담당 — 헌법 6-2)
  · 경계 유지: 이 러너는 fdc.raw 위쪽(주입)만 만진다 — 판정·Incident 조작 경로 없음 (스펙 §핵심 원칙)
"""

from __future__ import annotations

import logging
import re
import os
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path
from typing import Optional

import yaml

log = logging.getLogger("sim-runner")

ROOT = Path(__file__).resolve().parents[2]
SCENARIOS_DIR = ROOT / "src" / "simulator" / "scenarios"
_ID_RE = re.compile(r"^[a-z0-9_]+$")
LOG_MAX = 400


class RunnerBusy(RuntimeError):
    """이미 실행 중 — 동시 실행 1개 가드."""


class UnknownScenario(KeyError):
    """화이트리스트 밖 또는 존재하지 않는 시나리오."""


class SimulatorRunner:
    """kafka_producer 서브프로세스 수명주기 + 로그 링버퍼."""

    def __init__(self, scenarios_dir: Path = SCENARIOS_DIR, root: Path = ROOT):
        self.scenarios_dir = scenarios_dir
        self.root = root
        self._proc: Optional[subprocess.Popen] = None
        self._meta: dict = {}
        self._logs: deque[str] = deque(maxlen=LOG_MAX)
        self._lock = threading.Lock()

    # ---- 조회 ---------------------------------------------------------------
    def list_scenarios(self) -> list[dict]:
        """scenarios/*.yaml → 표시 메타 (id=파일 stem, 스키마 필드 요약)."""
        out = []
        for p in sorted(self.scenarios_dir.glob("*.yaml")):
            try:
                sc = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
            except Exception as e:  # 손상 yaml — 목록에서 제외하지 않고 사유 표기
                out.append({"id": p.stem, "error": f"yaml 파싱 실패: {e}"})
                continue
            chambers = sc.get("target_chambers") or ([sc.get("target_chamber")]
                                                     if sc.get("target_chamber") else [])
            out.append({
                "id": p.stem,
                "scenario_id": sc.get("scenario_id"),
                "pattern": sc.get("pattern"),
                "chambers": chambers,
                "description": sc.get("description"),
                "ground_truth_type": (sc.get("ground_truth") or {}).get("type"),
            })
        return out

    def _resolve(self, sid: str) -> Path:
        if not _ID_RE.match(sid or ""):
            raise UnknownScenario(f"시나리오 id 형식 위반: {sid!r}")
        p = self.scenarios_dir / f"{sid}.yaml"
        if not p.exists():
            raise UnknownScenario(f"시나리오 없음: {sid}")
        return p

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def status(self) -> dict:
        p = self._proc
        return {
            "running": self.is_running(),
            "scenario": self._meta.get("scenario"),
            "started_at": self._meta.get("started_at"),
            "pid": (p.pid if p is not None else None),
            "returncode": (p.poll() if p is not None else None),
            "last_line": (self._logs[-1] if self._logs else None),
        }

    def logs(self, n: int = 120) -> list[str]:
        return list(self._logs)[-max(1, min(n, LOG_MAX)):]

    # ---- 수명주기 -------------------------------------------------------------
    def _cmd(self, path: Path, delay: float, limit: int) -> list[str]:
        """실행 커맨드 조립 — 테스트에서 오버라이드하는 시임."""
        return [sys.executable, "-m", "src.simulator.kafka_producer",
                "--scenario", str(path), "--delay", str(delay), "--limit", str(limit)]

    def start(self, sid: str, delay: float = 0.01, limit: int = 900) -> dict:
        path = self._resolve(sid)
        with self._lock:
            if self.is_running():
                raise RunnerBusy(f"실행 중: {self._meta.get('scenario')} (동시 1개 가드)")
            self._logs.clear()
            env = {**os.environ, "PYTHONIOENCODING": "utf-8"}  # Windows cp949 깨짐 방지
            self._proc = subprocess.Popen(
                self._cmd(path, delay, limit), cwd=str(self.root), env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1)
            self._meta = {"scenario": sid,
                          "started_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
            threading.Thread(target=self._pump, args=(self._proc,), daemon=True).start()
        log.info(f"▶ 시뮬 기동: {sid} (delay={delay}, limit={limit}, pid={self._proc.pid})")
        return self.status()

    def _pump(self, proc: subprocess.Popen) -> None:
        """stdout → 링버퍼 (프로세스 종료까지)."""
        try:
            for line in proc.stdout or []:
                self._logs.append(line.rstrip("\n"))
        except Exception as e:  # 파이프 종료 등 — 수집만 멈춘다
            self._logs.append(f"[pump 종료: {e}]")

    def stop(self) -> dict:
        with self._lock:
            if not self.is_running():
                return self.status()
            self._proc.terminate()
        try:
            self._proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._logs.append("[강제 종료 — terminate 5s 초과]")
        log.info(f"⏹ 시뮬 중지: {self._meta.get('scenario')}")
        return self.status()
