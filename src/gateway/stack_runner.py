# -*- coding: utf-8 -*-
"""P6-4 원클릭 리허설 — 앱 서비스(컨슈머·그루퍼) 수명주기 관리 (SimulatorRunner 패턴 확장).

배경: 리허설이 PowerShell 5창(run_stack.ps1) 수동 기동 + 콘솔 육안 관제라 가시성이
나빴다. 이 러너로 gateway가 서비스들을 자식 프로세스로 관리하고, S11 스택 패널이
상태 LED·마지막 로그를 보여준다 → 운영자는 브라우저의 [서비스 모두 시작] 버튼 하나.

  창 5개(run_stack) → 2개: GATEWAY(uvicorn) + FRONTEND(vite). docker는 별도(compose).

설계 원칙:
  · 서비스 정의는 **params.yaml `stack.services`가 유일 소스** (6-1) — REST는 name만
    받는다. 임의 커맨드 실행 API가 되지 않게 화이트리스트 밖 name은 거부.
  · gateway env를 상속(DATABASE_URL·KAFKA_BOOTSTRAP은 gateway 기동 셸에서 이미 주입)
    + 서비스별 env(params)를 덮어쓴다. PYTHONIOENCODING=utf-8 고정(Windows cp949).
  · stop = terminate → 5s → kill (SimulatorRunner 규약). gateway 종료 시 전체 정리.
  · ⚠️ TSR-0001: torch 서비스(a-pred)가 파이프 자식에서 WDAC에 막히면 params에서
    해당 서비스 `new_console: true` — 별도 콘솔 창을 자동 스폰(로그는 그 창에서).
"""

from __future__ import annotations

import logging
import os
import shlex
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path
from typing import Optional

log = logging.getLogger("stack-runner")

ROOT = Path(__file__).resolve().parents[2]
LOG_MAX = 400


def _stack_cfg() -> list[dict]:
    """params.yaml `stack.services` — 없으면 빈 목록 (패널이 '미구성' 표시)."""
    try:
        import yaml
        with open(ROOT / "config" / "params.yaml", encoding="utf-8") as f:
            return ((yaml.safe_load(f) or {}).get("stack") or {}).get("services") or []
    except Exception as e:                                   # noqa: BLE001
        log.warning("stack.services 로드 실패 → 빈 목록: %s", e)
        return []


class _Service:
    """서비스 1개 — Popen 수명주기 + 로그 링버퍼 (SimulatorRunner._pump 규약)."""

    def __init__(self, spec: dict):
        self.name: str = spec["name"]
        self.cmd: str = spec["cmd"]
        self.env: dict = dict(spec.get("env") or {})
        self.cwd: Path = ROOT / spec.get("cwd", ".")
        self.enabled: bool = bool(spec.get("enabled", True))
        self.new_console: bool = bool(spec.get("new_console", False))
        self._proc: Optional[subprocess.Popen] = None
        self._logs: deque[str] = deque(maxlen=LOG_MAX)
        self._started_at: Optional[float] = None

    # -- 상태 ---------------------------------------------------------------
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def status(self) -> dict:
        p = self._proc
        return {
            "name": self.name,
            "enabled": self.enabled,
            "running": self.is_running(),
            "pid": (p.pid if p is not None and self.is_running() else None),
            "returncode": (p.poll() if p is not None else None),
            "uptime_sec": (int(time.monotonic() - self._started_at)
                           if self.is_running() and self._started_at else None),
            "last_line": (self._logs[-1] if self._logs else None),
            "new_console": self.new_console,
        }

    def logs(self, n: int = 120) -> list[str]:
        return list(self._logs)[-max(1, min(n, LOG_MAX)):]

    # -- 수명주기 -------------------------------------------------------------
    def start(self) -> dict:
        if self.is_running():
            return self.status()                             # 멱등 — 이미 가동
        env = {**os.environ, **{k: str(v) for k, v in self.env.items()},
               "PYTHONIOENCODING": "utf-8"}
        argv = shlex.split(self.cmd)
        kwargs: dict = {"cwd": str(self.cwd), "env": env}
        if self.new_console and os.name == "nt":             # TSR-0001 폴백 — 창 자동 스폰
            kwargs["creationflags"] = subprocess.CREATE_NEW_CONSOLE  # type: ignore[attr-defined]
        else:
            kwargs.update(stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace", bufsize=1)
        self._logs.clear()
        self._proc = subprocess.Popen(argv, **kwargs)
        self._started_at = time.monotonic()
        if not self.new_console:
            threading.Thread(target=self._pump, args=(self._proc,), daemon=True).start()
        log.info("▶ 서비스 기동: %s (pid=%s)", self.name, self._proc.pid)
        return self.status()

    def _pump(self, proc: subprocess.Popen) -> None:
        try:
            for line in proc.stdout or []:
                self._logs.append(line.rstrip("\n"))
        except Exception as e:                               # noqa: BLE001 — 수집만 멈춘다
            self._logs.append(f"[pump 종료: {e}]")

    def stop(self) -> dict:
        if not self.is_running():
            return self.status()
        assert self._proc is not None
        self._proc.terminate()
        try:
            self._proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._logs.append("[강제 종료 — terminate 5s 초과]")
        log.info("⏹ 서비스 종료: %s", self.name)
        return self.status()


class StackRunner:
    """params `stack.services` 화이트리스트 기반 서비스 집합 관리."""

    def __init__(self):
        self._svcs: dict[str, _Service] = {
            s["name"]: _Service(s) for s in _stack_cfg() if s.get("name") and s.get("cmd")
        }
        self._lock = threading.Lock()

    def names(self) -> list[str]:
        return list(self._svcs.keys())

    def status(self) -> list[dict]:
        return [s.status() for s in self._svcs.values()]

    def logs(self, name: str, n: int = 120) -> list[str]:
        if name not in self._svcs:
            raise KeyError(name)
        return self._svcs[name].logs(n)

    def start(self, name: Optional[str] = None) -> list[dict]:
        """name 지정 시 1개, 아니면 enabled 전체 (registered 순서대로, 400ms 간격)."""
        with self._lock:
            targets = ([self._svcs[name]] if name else
                       [s for s in self._svcs.values() if s.enabled])
            if name and name not in self._svcs:
                raise KeyError(name)
            out = []
            for s in targets:
                out.append(s.start())
                time.sleep(0.4)                              # run_stack.ps1 과 동일 간격
            return out

    def stop(self, name: Optional[str] = None) -> list[dict]:
        with self._lock:
            if name:
                if name not in self._svcs:
                    raise KeyError(name)
                return [self._svcs[name].stop()]
            return [s.stop() for s in self._svcs.values()]

    def shutdown(self) -> None:
        """gateway 종료 훅 — 자식 프로세스 고아화 방지."""
        for s in self._svcs.values():
            try:
                s.stop()
            except Exception:                                # noqa: BLE001
                pass


if __name__ == "__main__":                                   # 수동 점검용
    logging.basicConfig(level=logging.INFO)
    r = StackRunner()
    print("services:", r.names())
    print(r.status())
    sys.exit(0)
