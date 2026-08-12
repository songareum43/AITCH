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


# ---------------------------------------------------------------------------
# compose 컨테이너 상태 (2026-08-10) — 이 패널의 새 용도.
#   원래 이 러너는 호스트 자식 프로세스를 관리했지만 b-spc(#88)·a-pred·grouper(#130)·
#   c-agent(#142) 가 차례로 compose 로 이관돼 `stack.services` 가 비었다. 그래서 패널은
#   0줄이 됐는데 `[].every()` 가 true 라 "전체 가동 중" 초록불이 켜지는 허위 신호였다.
#   지우는 대신 **볼 대상을 바꾼다** — 이제 확인이 필요한 것은 compose 컨테이너다.
#   (agent-service 가 죽어 있으면 Brief 가 0건, spc-consumer 가 Restarting 이면 알람이
#    0건인데 화면만 보면 "조용한 정상"과 구분이 안 된다 — 8/10 새벽에 실제로 겪었다.)
#   읽기 전용이다: 여기서 컨테이너를 죽이거나 살리지 않는다.
# ---------------------------------------------------------------------------

# 시연 판정에 직접 걸리는 것만 — kafka-ui 등 곁가지는 뺀다(패널이 길어지면 안 읽힌다).
COMPOSE_WATCH = ["postgres", "kafka", "qdrant", "prediction-sink",
                 "spc-consumer", "a-pred", "grouper", "agent-service"]


def compose_status(timeout: int = 8) -> list[dict]:
    """`docker compose ps` → [{service, name, state, health, ok}] (COMPOSE_WATCH 순서).

    compose 버전에 따라 `--format json` 이 **JSON 배열**이거나 **줄당 1객체(JSONL)** 다 —
    둘 다 받는다. docker 미설치·미기동이면 빈 목록(패널이 '확인 불가'를 표시).
    """
    try:
        r = subprocess.run(["docker", "compose", "ps", "-a", "--format", "json"],
                           cwd=str(ROOT), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
        if r.returncode != 0:
            log.warning("docker compose ps 실패: %s", (r.stderr or "")[:160])
            return []
        import json
        raw = (r.stdout or "").strip()
        items: list[dict] = []
        if raw.startswith("["):
            items = json.loads(raw)
        else:
            for line in raw.splitlines():
                line = line.strip()
                if line:
                    try:
                        items.append(json.loads(line))
                    except Exception:                    # noqa: BLE001 — 한 줄 손상은 건너뛴다
                        pass
    except Exception as e:                               # noqa: BLE001 — 게이트웨이 생존
        log.warning("compose_status 예외: %s", e)
        return []

    by_svc = {str(it.get("Service") or ""): it for it in items}
    out: list[dict] = []
    for svc in COMPOSE_WATCH:
        it = by_svc.get(svc)
        state = str((it or {}).get("State") or "absent")
        health = str((it or {}).get("Health") or "")
        # running + (health 없음 또는 healthy) 만 초록. restarting·exited 는 빨강.
        ok = state == "running" and health in ("", "healthy")
        out.append({"service": svc, "name": str((it or {}).get("Name") or "—"),
                    "state": state, "health": health, "ok": ok,
                    "status": str((it or {}).get("Status") or "")})
    return out


if __name__ == "__main__":                                   # 수동 점검용
    logging.basicConfig(level=logging.INFO)
    r = StackRunner()
    print("services:", r.names())
    print(r.status())
    for c in compose_status():
        print(c)
    sys.exit(0)
