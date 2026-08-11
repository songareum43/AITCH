# -*- coding: utf-8 -*-
"""회차 초기화 — S11 [회차 초기화] 버튼의 백엔드 (2026-08-10).

왜 필요한가: 「리허설 준비에 명령창을 쓰지 않는다」가 원칙인데 A-2(운영 데이터 초기화)만
회차마다 터미널을 요구해 '다음-다음-다음'이 거기서 끊겼다. 2026-08-10 리허설에서 손으로
돈 절차를 **그 순서 그대로** 옮긴다 (`_round1_retry.ps1` R1b 실측 = 약 60초).

⚠️ 순서가 규약이다 — 바꾸면 조용히 실패한다. 각 단계의 존재 이유:
  ① 세계 정지 — producer 가 살아 있으면 초기화 직후 다시 채워진다.
  ② 컨슈머 컨테이너 정지 — Kafka 는 **활성 그룹의 오프셋 리셋을 거부**한다. 이걸 건너뛰면
     ③이 전부 실패하는데 종료코드만 보면 "0건 리셋"으로 조용히 지나간다.
  ③ 오프셋 latest 리셋 — 오프셋은 **브로커에 있어 SQL 초기화로 안 지워진다.** 2026-08-10
     실측 `consumer-group-prediction × fdc.raw` LAG **4,321,562** — 안 지우면 초기화
     직후 `wafer_predictions` 가 되찬다(97행 재출현이 그 증거). `--all-topics` 금지:
     그룹이 구독하지 않는 토픽까지 건드린다 → **그룹 × 토픽 개별 지정.**
  ④ 초기화 SQL — `docker cp` 후 `-f` 로 실행한다. stdin 파이프는 인코딩·개행이 변형돼
     구문 오류를 만들고, `ON_ERROR_STOP=1` 이 없으면 BEGIN 안의 에러가 조용히 **전체
     롤백**으로 끝나 초기화가 안 된 채 "완료"처럼 보인다(reset_demo_state.sql 머리말).
  ⑤ Qual 스냅샷 재시딩 — ④가 `qual_snapshots` 를 비우므로 4챔버 × 28그룹을 다시 심는다.
     빼먹으면 σ-갭이 비교 기준을 잃어 **Qual 판정 자체가 성립하지 않는다.**
  ⑥ 컨슈머 재기동 — `spc-consumer` 는 start 가 아니라 **restart**: 가한계 복구 상태를 새
     DB 기준으로 다시 파생해야 한다(`provisional_seams.derive_restore_state`).

🚫 절대 쓰지 않는 것: `docker compose down -v` · `docker volume prune` · `docker system
   prune --volumes` · `docker container prune` — Qdrant KB 와 `aitch_hf_cache`(6.4GB)가
   날아간다. 이 모듈은 컨테이너를 **stop/start** 만 하고 볼륨·이미지를 건드리지 않는다.
"""

from __future__ import annotations

import logging
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlparse

log = logging.getLogger("demo-reset")

ROOT = Path(__file__).resolve().parents[2]

# 컨슈머 컨테이너 — 정지 순서는 상류→하류 무관(전부 멈춰야 오프셋 리셋이 허용된다).
CONSUMERS = ["fdc-spc-consumer", "fdc-a-pred", "fdc-grouper",
             "fdc-agent-service", "fdc-prediction-sink"]
# 재기동 순서는 의미가 있다 — 싱크가 먼저 떠 있어야 첫 예측을 흘리지 않는다.
RESTART_ORDER = ["fdc-prediction-sink", "fdc-spc-consumer", "fdc-a-pred", "fdc-grouper"]

TOPICS = ["fdc.raw", "fdc.alert", "fdc.prediction", "fdc.actual"]
KAFKA_CONTAINER = "fdc-kafka"
KAFKA_BIN = "/opt/kafka/bin/kafka-consumer-groups.sh"
KAFKA_INTERNAL = "kafka:9093"          # 컨테이너 안에서 보는 리스너 (호스트 9092 아님)
PG_CONTAINER = "fdc-postgres"
RESET_SQL = "scripts/reset_demo_state.sql"

SETTLE_SEC = 20                        # 컨슈머 재기동 후 그룹 조인 대기 (실측 30s → 20s)


def _run(argv: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    """docker CLI 호출 — 게이트웨이는 호스트 프로세스라 docker 에 닿는다.
    실패해도 예외를 올리지 않는다(호출부가 returncode 로 판단 · 단계별 로그 유지)."""
    return subprocess.run(argv, cwd=str(ROOT), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def _pg_identity() -> tuple[str, str]:
    """psql 에 넘길 (user, dbname) — DATABASE_URL 에서 파싱한다.
    컨테이너 내부 `docker exec` 는 trust 인증이라 비밀번호가 필요 없다 —
    이 모듈은 비밀번호를 읽지도, 로그에 남기지도 않는다."""
    import os
    dsn = os.environ.get("DATABASE_URL", "")
    try:
        u = urlparse(dsn)
        return (u.username or "fdc_admin"), (u.path.lstrip("/") or "fdc_platform")
    except Exception:                                   # noqa: BLE001
        return "fdc_admin", "fdc_platform"


class DemoResetRunner:
    """회차 초기화 1회 실행 — 백그라운드 스레드 + 단계 로그.

    HTTP 는 즉시 202 로 돌려주고(60초 이상 걸려 어떤 프론트 타임아웃도 못 버틴다)
    화면은 `/demo/reset/status` 를 폴링해 진행을 본다.
    """

    STEPS = ["세계 정지", "컨슈머 정지", "오프셋 리셋", "초기화 SQL",
             "Qual 재시딩", "컨슈머 재기동"]

    def __init__(self, stop_world: Optional[Callable[[], object]] = None):
        self._stop_world = stop_world
        self._lock = threading.Lock()
        self._th: Optional[threading.Thread] = None
        self._state: dict = {"running": False, "step": None, "step_i": 0,
                             "ok": None, "lines": [], "started_at": None,
                             "elapsed_sec": 0, "detail": ""}

    # ---- 상태 ---------------------------------------------------------------
    def status(self) -> dict:
        s = dict(self._state)
        s["steps"] = self.STEPS
        if s["running"] and s.get("_t0"):
            s["elapsed_sec"] = int(time.monotonic() - s["_t0"])
        s.pop("_t0", None)
        return s

    def _log(self, msg: str) -> None:
        self._state["lines"] = (self._state["lines"] + [msg])[-60:]
        log.info("[회차 초기화] %s", msg)

    def _phase(self, i: int) -> None:
        self._state["step_i"] = i
        self._state["step"] = self.STEPS[i]
        self._log(f"── {i + 1}/{len(self.STEPS)} {self.STEPS[i]}")

    # ---- 실행 ---------------------------------------------------------------
    def start(self) -> dict:
        with self._lock:
            if self._state["running"]:
                return {"accepted": False, "detail": "이미 실행 중", **self.status()}
            self._state = {"running": True, "step": self.STEPS[0], "step_i": 0,
                           "ok": None, "lines": [], "_t0": time.monotonic(),
                           "started_at": time.strftime("%H:%M:%S"),
                           "elapsed_sec": 0, "detail": ""}
            self._th = threading.Thread(target=self._work, daemon=True)
            self._th.start()
            return {"accepted": True, "detail": "회차 초기화 시작 — 약 60초", **self.status()}

    def _work(self) -> None:
        t0 = time.monotonic()
        try:
            self._phase(0)
            if self._stop_world is not None:
                try:
                    self._stop_world()
                    self._log("상시 세계 종료 요청 완료")
                except Exception as e:                  # noqa: BLE001 — 이미 정지 상태 등
                    self._log(f"세계 정지 skip: {e}")
            else:
                self._log("세계 정지 콜백 없음 — skip")

            self._phase(1)
            for c in CONSUMERS:
                r = _run(["docker", "stop", c], timeout=60)
                self._log(f"stop {c} → {'ok' if r.returncode == 0 else r.stderr.strip()[:80]}")

            self._phase(2)
            r = _run(["docker", "exec", KAFKA_CONTAINER, KAFKA_BIN,
                      "--bootstrap-server", KAFKA_INTERNAL, "--list"], timeout=90)
            groups = [g.strip() for g in (r.stdout or "").splitlines() if g.strip()]
            if not groups:
                raise RuntimeError(f"컨슈머 그룹 목록을 못 읽었다 — {(r.stderr or '')[:160]}")
            n_ok = 0
            for g in groups:
                for t in TOPICS:                        # --all-topics 금지 (모듈 머리말 ③)
                    rr = _run(["docker", "exec", KAFKA_CONTAINER, KAFKA_BIN,
                               "--bootstrap-server", KAFKA_INTERNAL, "--group", g,
                               "--topic", t, "--reset-offsets", "--to-latest",
                               "--execute"], timeout=90)
                    if rr.returncode == 0:
                        n_ok += 1                       # 미구독 토픽은 실패가 정상 — 세지 않는다
            self._log(f"오프셋 latest 리셋: 그룹 {len(groups)}개 · {n_ok} group×topic")
            if n_ok == 0:
                raise RuntimeError("리셋 0건 — 컨슈머가 아직 살아 있을 수 있다 (활성 그룹은 거부됨)")

            self._phase(3)
            r = _run(["docker", "cp", RESET_SQL, f"{PG_CONTAINER}:/tmp/reset.sql"], timeout=60)
            if r.returncode != 0:
                raise RuntimeError(f"docker cp 실패 — {(r.stderr or '')[:160]}")
            user, db = _pg_identity()
            r = _run(["docker", "exec", PG_CONTAINER, "psql", "-U", user, "-d", db,
                      "-v", "ON_ERROR_STOP=1", "-f", "/tmp/reset.sql"], timeout=180)
            for ln in (r.stdout or "").splitlines()[-8:]:
                if ln.strip():
                    self._log(f"psql| {ln.strip()[:110]}")
            if r.returncode != 0:                       # ON_ERROR_STOP 이 여기서 걸린다
                raise RuntimeError(f"초기화 SQL 실패 (exit {r.returncode}) — "
                                   f"{(r.stderr or '')[:160]}")
            self._log("초기화 SQL exit 0 — 운영 테이블 비움 · 관리선 initial 원복")

            self._phase(4)
            r = _run(["docker", "compose", "run", "--rm", "spc-seed",
                      "python", "-m", "src.agent_b_spc.seed_qual_snapshots"], timeout=240)
            for ln in (r.stdout or "").splitlines()[-3:]:
                if ln.strip():
                    self._log(f"seed| {ln.strip()[:110]}")
            if r.returncode != 0:
                raise RuntimeError(f"Qual 재시딩 실패 (exit {r.returncode}) — "
                                   "σ-갭 기준이 없으면 Qual 판정이 성립하지 않는다")

            self._phase(5)
            for c in RESTART_ORDER:
                _run(["docker", "start", c], timeout=60)
            # spc-consumer 만 restart — 가한계 복구 상태를 새 DB 로 다시 파생해야 한다.
            _run(["docker", "restart", "fdc-spc-consumer"], timeout=90)
            _run(["docker", "start", "fdc-agent-service"], timeout=60)
            self._log(f"컨슈머 재기동 — 그룹 조인 대기 {SETTLE_SEC}초")
            time.sleep(SETTLE_SEC)

            self._state["ok"] = True
            self._state["detail"] = ("초기화 완료 — S11 에서 시나리오 1 RUN → 90초 → "
                                    "시나리오 2 주입 순서로 시작하세요")
            self._log(f"✅ 완료 ({int(time.monotonic() - t0)}초)")
        except Exception as e:                          # noqa: BLE001 — 실패도 상태로 보고
            self._state["ok"] = False
            self._state["detail"] = str(e)
            self._log(f"❌ 중단: {e}")
        finally:
            self._state["running"] = False
            self._state["elapsed_sec"] = int(time.monotonic() - t0)
            self._state.pop("_t0", None)
