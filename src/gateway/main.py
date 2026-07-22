# -*- coding: utf-8 -*-
"""FastAPI Gateway 뼈대 — P3-2 (S0 지원: /health + SSE 푸시 채널).

역할 (화면 정의서 v1.1 백엔드 연동 요약 기준):
    - GET /health : heartbeat (S0 상단바) — Kafka/DB 연결 상태는 후속 태스크에서 실측으로 교체
    - GET /events : SSE 푸시 채널 (pending badge·heartbeat) — 현재는 주기 heartbeat 스텁
    - 이후 W4~W5에서 /dashboard/summary, /incidents 등 화면별 엔드포인트가 추가된다.

실행:
    uvicorn src.gateway.main:app --reload --port 8000
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import yaml
from fastapi import Body, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

logging.basicConfig(level=logging.INFO, format="%(asctime)s │ %(levelname)-7s │ %(message)s")
log = logging.getLogger("gateway")

# ---- config (헌법 6-1: 매직 넘버는 params.yaml) ------------------------------
PARAMS_PATH = Path(__file__).resolve().parents[2] / "config" / "params.yaml"


def load_params() -> dict:
    """config/params.yaml 로드 (없으면 명시적 에러 — 조용한 기본값 금지)."""
    if not PARAMS_PATH.exists():
        raise FileNotFoundError(f"config/params.yaml 없음: {PARAMS_PATH}")
    with open(PARAMS_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


PARAMS = load_params()
SSE_INTERVAL_SEC = PARAMS["operations"]["dashboard_poll_sec"]  # E5

app = FastAPI(title="AITCH Gateway", version="0.1.0")

from .predictions_router import router as predictions_router
app.include_router(predictions_router)

# 개발 편의: Vite dev 서버 허용 (배포 시 도메인 고정)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def now_iso() -> str:
    """UTC ISO-8601 타임스탬프."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@app.get("/health")
async def health() -> dict:
    """S0 heartbeat — 컴포넌트별 생존 상태.

    TODO(W4): kafka/db/agent_service 실제 연결 검사로 교체 (오픈이슈 6-3).
    """
    return {
        "status": "ok",
        "ts": now_iso(),
        "components": {
            "gateway": "ok",
            "kafka_consumer": "unknown",   # W4에서 실측
            "db": "unknown",               # W4에서 실측
            "agent_service": "unknown",    # W4에서 실측
        },
        "last_data_received_at": None,     # W4: fdc.raw 소비 시각 연동
    }


async def sse_stream():
    """SSE 이벤트 제너레이터 — heartbeat + pending badge 스텁.

    TODO(W4~W5): Kafka(fdc.agent)·DB(approval_records) 연동으로
    pending_count 실시간 푸시로 교체. 지금은 S0 배선 검증용 주기 이벤트.
    """
    while True:
        payload = {"type": "heartbeat", "ts": now_iso(), "pending_count": 0}
        yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
        await asyncio.sleep(SSE_INTERVAL_SEC)


@app.get("/events")
async def events() -> StreamingResponse:
    """SSE 푸시 채널 (S0 상단바 구독)."""
    return StreamingResponse(sse_stream(), media_type="text/event-stream")


# ---- P4-1 승인 게이트 (지연 배선 — /health·/events는 deps 없이도 동작) -----------
#   run: PYTHONPATH=src uvicorn gateway.main:app   (src를 path에 두고 실행)
_gate: dict = {"app": None, "conn": None, "pool": None, "cm": None, "producer": None}


@app.on_event("startup")
def _wire_approval_gate() -> None:
    """graph app + ApprovalStore + PostgresSaver 배선. 실패해도 /health 유지(경고만)."""
    import os
    try:
        import psycopg2
        from psycopg2.pool import ThreadedConnectionPool
        from langgraph.checkpoint.postgres import PostgresSaver
        from ..orchestrator.approval_graph import ApprovalStore, build_graph, emit_event
        from ..orchestrator.events import build_producer, make_kafka_emit
        dsn = os.environ["DATABASE_URL"]
        pool = ThreadedConnectionPool(1, 8, dsn)     # A6: 동시 resume 대비 (op당 acquire/release)
        conn = psycopg2.connect(dsn)                 # /approvals/pending 읽기 전용
        cm = PostgresSaver.from_conn_string(dsn)
        cp = cm.__enter__()
        cp.setup()                                   # 체크포인터 테이블 최초 1회
        producer = None
        try:                                         # A1: 실 Kafka 발행 (실패 시 로그 stub 폴백)
            producer = build_producer(os.getenv("KAFKA_BOOTSTRAP", "localhost:9092"))
            emit = make_kafka_emit(producer)
        except Exception as ke:                      # noqa: BLE001
            log.warning(f"Kafka producer 미배선 → 이벤트 로그 stub: {ke}")
            emit = emit_event
        _gate.update(app=build_graph(ApprovalStore(pool=pool), cp, emit=emit),
                     conn=conn, pool=pool, cm=cm, producer=producer)
        log.info("✅ 승인 게이트 배선 완료 (PostgresSaver)")
    except Exception as e:                           # noqa: BLE001 — /health는 살려둠
        log.warning(f"승인 게이트 미배선 → /approvals 503 (DATABASE_URL/langgraph 필요): {e}")


@app.on_event("shutdown")
def _teardown_approval_gate() -> None:
    """종료 정리 — Kafka flush(이벤트 유실 방지) + 체크포인터/풀/커넥션 닫기."""
    p = _gate.get("producer")
    if p is not None:
        try:
            p.flush(5)                               # 미전송 이벤트 전달 (최대 5s)
        except Exception:
            pass
    cm = _gate.get("cm")
    if cm is not None:
        try:
            cm.__exit__(None, None, None)            # PostgresSaver 컨텍스트 종료
        except Exception:
            pass
    pool = _gate.get("pool")
    if pool is not None:
        try:
            pool.closeall()
        except Exception:
            pass
    conn = _gate.get("conn")
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass


@app.get("/approvals/pending")
def approvals_pending() -> dict:
    """승인 대기 목록 (S3 큐) — approval_records PENDING."""
    if _gate["conn"] is None:
        raise HTTPException(status_code=503, detail="approval gate not wired (DATABASE_URL/langgraph 필요)")
    from .approvals import fetch_pending
    return {"pending": fetch_pending(_gate["conn"])}


@app.post("/approvals/{incident_id}")
def approvals_decide(incident_id: str, body: dict = Body(...)) -> dict:
    """엔지니어 결정(approve/modify/reject/escalate) → 그래프 resume (헌법 1-1 HITL)."""
    if _gate["app"] is None:
        raise HTTPException(status_code=503, detail="approval gate not wired")
    from .approvals import resume_decision, validate_decision
    try:
        payload = validate_decision(body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    resume_decision(_gate["app"], incident_id, payload)
    return {"incident_id": incident_id, "action": payload["action"], "status": "resumed"}


# ---------------------------------------------------------------------------
# P6-3 — S11 시뮬레이터 실배선 (RUN 버튼 = CLI와 동일 효과)
# 코어는 gateway/simulator_runner.py (fastapi 무의존) — 여기는 라우트만.
# ---------------------------------------------------------------------------
from .simulator_runner import (RunnerBusy, SimulatorRunner,  # noqa: E402
                                      UnknownScenario)

_runner = SimulatorRunner()


@app.get("/simulator/scenarios")
def simulator_scenarios() -> dict:
    """시나리오 라이브러리 (src/simulator/scenarios/*.yaml) — S11 목록 소스."""
    return {"scenarios": _runner.list_scenarios()}


@app.get("/simulator/status")
def simulator_status() -> dict:
    """실행 상태 (running·scenario·pid·returncode·last_line)."""
    return _runner.status()


@app.get("/simulator/logs")
def simulator_logs(n: int = 120) -> dict:
    """producer stdout 링버퍼 tail — S11 주입 로그 패널."""
    return {"lines": _runner.logs(n)}


@app.post("/simulator/scenarios/{sid}/run")
def simulator_run(sid: str, body: dict = Body(default={})) -> dict:
    """시나리오 기동 — 동시 1개 가드(409). body: {delay?: float, limit?: int}."""
    try:
        return _runner.start(sid,
                             delay=float(body.get("delay", 0.01)),
                             limit=int(body.get("limit", 900)))
    except UnknownScenario as e:
        raise HTTPException(status_code=404, detail=str(e))
    except RunnerBusy as e:
        raise HTTPException(status_code=409, detail=str(e))


@app.post("/simulator/stop")
def simulator_stop() -> dict:
    """실행 중지 (terminate — 데모 허용 범위, 헌법 6-2 주석 참조)."""
    return _runner.stop()
