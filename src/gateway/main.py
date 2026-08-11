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


def _load_env() -> None:
    """`.env` 로드 — 게이트웨이만 이걸 안 해서 매번 셸에 DATABASE_URL 을 수동 export 했다.

    ⚠️ **startup 훅이 아니라 모듈 import 시점에 즉시 호출한다** (2026-07-31 개정).
    구 startup 훅 방식의 사고: 피드 객체(`_feed`·`_raw`)는 모듈 레벨에서 생성되며
    생성자가 `os.getenv("DATABASE_URL")` 을 **import 시점**에 캡처한다 — 훅(startup)은
    그보다 늦게 돌아, 셸 export 없이 띄우면 raw_feed 관리선 캐시가 dsn=None(σ 미환산)
    으로 고착됐다. 실측: S1 전 센서 `sig:null` → 대시보드가 조용히 목업 폴백.
    (승인 게이트는 startup 훅 안에서 getenv 하므로 멀쩡했다 — 증상이 갈린 이유.)

    `override=False` — 셸에 이미 있는 값이 우선이다(운영/컨테이너에서 주입한 값 보호).
    python-dotenv 미설치·파일 부재는 경고만 (기존처럼 셸 환경변수로 동작 — 6-2).
    """
    try:
        from dotenv import load_dotenv
        from pathlib import Path
        env_path = Path(__file__).resolve().parents[2] / ".env"
        load_dotenv(env_path, override=False)
        log.info("✅ .env 로드: %s (override=False — 셸 값 우선)", env_path.name)
    except Exception as e:                           # noqa: BLE001 — 없으면 셸 환경변수로 진행
        log.warning("`.env` 로드 skip (셸 환경변수 사용): %s", e)


_load_env()                                          # import 즉시 — 모듈 레벨 피드 생성자보다 먼저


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
        try:                                         # CT² 배포 승인 그래프 (파생 thread — §8-E)
            from ..orchestrator.ct2_deploy_approval import build_ct2_graph
            _gate["ct2_app"] = build_ct2_graph(pool, cp)
            log.info("✅ CT² 배포 승인 그래프 배선 (ct2_deploy · 파생 thread)")
        except Exception as ce:                      # noqa: BLE001 — 선택 기능, 본편 게이트는 유지
            log.warning(f"CT² 승인 그래프 미배선(선택): {ce}")
        log.info("✅ 승인 게이트 배선 완료 (PostgresSaver)")
    except Exception as e:                           # noqa: BLE001 — /health는 살려둠
        log.warning(f"승인 게이트 미배선 → /approvals 503 (DATABASE_URL/langgraph 필요): {e}")


@app.on_event("shutdown")
def _teardown_approval_gate() -> None:
    """종료 정리 — Kafka flush(이벤트 유실 방지) + 체크포인터/풀/커넥션 닫기 + 스택 자식 정리."""
    if _stack.get("runner") is not None:
        _stack["runner"].shutdown()                  # P6-4 — 자식 서비스 고아화 방지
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


def _pending_timeout_sec():
    """params.incident.pending_timeout_sec — 에이징 표시 기준 (P6-1, 미설정=표시 생략)."""
    try:
        from ..orchestrator.incident_grouper import load_params
        return (load_params().get("incident", {}) or {}).get("pending_timeout_sec")
    except Exception:                                # noqa: BLE001 — 표시용이라 실패해도 목록은 산다
        return None


def _cum_warn_cfg() -> tuple:
    """params.limit_engine — (누적 표류 경고 임계 σ, k_sigma). 실패 시 (None, None) = 배지 생략.

    A-warn(2026-07-31 B): 승인마다 리셋되는 A3 누적 가드가 못 보는 **v1 대비 총 표류**를
    S4 배지로 띄우기 위한 임계. 표시용이므로 로드 실패가 승인 목록을 죽이면 안 된다.
    """
    try:
        le = PARAMS.get("limit_engine") or {}
        return le.get("reset_cum_from_initial_warn_sigma"), le.get("control_limit_k_sigma")
    except Exception:                                # noqa: BLE001 — 표시용 fail-open
        return None, None


@app.get("/approvals/pending")
def approvals_pending() -> dict:
    """승인 대기 목록 (S3 큐) — approval_records PENDING (+ 에이징·누적 표류 표시).

    동봉 표시 필드: `age_sec`/`is_aged`(P6-1) · `cum_from_initial_sigma`/`is_cum_warned`
    (A-warn, 2026-08-07 — v1 대비 누적 표류 배지). 둘 다 **비차단 표시**다 (헌법 1-1).
    """
    if _gate["conn"] is None:
        raise HTTPException(status_code=503, detail="approval gate not wired (DATABASE_URL/langgraph 필요)")
    from .approvals import fetch_pending
    warn_sigma, k_sigma = _cum_warn_cfg()
    return {"pending": fetch_pending(_gate["conn"],
                                     pending_timeout_sec=_pending_timeout_sec(),
                                     cum_warn_sigma=warn_sigma, k_sigma=k_sigma)}


@app.post("/approvals/{incident_id}")
def approvals_decide(incident_id: str, body: dict = Body(...)) -> dict:
    """엔지니어 결정(approve/modify/reject/escalate) → 그래프 resume (헌법 1-1 HITL)."""
    if _gate["app"] is None:
        raise HTTPException(status_code=503, detail="approval gate not wired")
    from .approvals import has_resume_point, resume_decision, validate_decision
    try:
        payload = validate_decision(body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    # CT² 배포(ct2_deploy)는 전용 그래프 + 파생 thread로 라우팅 (§8-E — 모델 게이트)
    # 같은 조회가 **유령 성공 가드 ①** 을 겸한다 (아래 pending_found — 추가 왕복 0).
    rtype = None
    pending_found: bool | None = None                 # None = 조회 불가 → 판정 보류(fail-open)
    try:
        if _gate["conn"] is not None:
            with _gate["conn"].cursor() as _c:
                _c.execute("SELECT request_type FROM approval_records "
                           "WHERE incident_id=%s AND status='PENDING' ORDER BY requested_at DESC, id DESC LIMIT 1", (incident_id,))
                _row = _c.fetchone()
                pending_found = _row is not None
                rtype = _row[0] if _row else None
            _gate["conn"].commit()                    # WP-B5 — read-only tx 종료 (idle-in-transaction 방지, 타 엔드포인트와 일관)
    except Exception:                                 # noqa: BLE001 — 조회 실패 시 본편 경로
        try:
            _gate["conn"].rollback()
        except Exception:
            pass
    # 🔴 유령 성공 차단 ① — 열린 승인 요청이 없으면 재개할 대상 자체가 없다 (PR #71).
    #   구 가드는 예외에만 의존해, **이미 결정된 Incident** 에 두 번째 결정을 보내면
    #   LangGraph 가 조용히 통과시켜 200 + `approval_records` 무변화가 됐다 — 엔지니어는
    #   반려했다고 믿는데 감사 추적엔 없다(헌법 1-1 훼손). S6 5초 폴링의 stale 선택이 실경로.
    if pending_found is False:
        raise HTTPException(
            status_code=409,
            detail=f"열린 승인 요청 없음 — 이미 결정됐거나 요청 미생성: {incident_id}")
    if rtype == "ct2_deploy":
        if _gate.get("ct2_app") is None:
            raise HTTPException(status_code=503, detail="ct2 approval graph not wired")
        if payload["action"] not in ("approve", "reject"):
            raise HTTPException(status_code=400,
                                detail="ct2_deploy는 approve/reject 2지선다 (번들 modify 불가 — §8-E)")
        from ..orchestrator.ct2_deploy_approval import thread_id_for
        _tid = thread_id_for(incident_id)
        if has_resume_point(_gate["ct2_app"], _tid) is False:      # 유령 성공 차단 ②
            raise HTTPException(status_code=409,
                                detail=f"재개할 CT² PENDING 없음 — thread 닫힘: {incident_id}")
        try:
            resume_decision(_gate["ct2_app"], _tid, payload)
        except Exception as e:                        # noqa: BLE001
            raise HTTPException(status_code=409,
                                detail=f"재개할 CT² PENDING 없음: {incident_id} ({type(e).__name__})")
        return {"incident_id": incident_id, "action": payload["action"],
                "status": "resumed", "request_type": "ct2_deploy"}
    # 유령 성공 차단 ② — DB 는 PENDING 인데 thread 가 닫힌 불일치까지 거른다.
    #   크래시 후 재개 지점이 남은 thread(next 비어있지 않음)는 재개가 정당하므로 통과시킨다.
    if has_resume_point(_gate["app"], incident_id) is False:
        raise HTTPException(
            status_code=409,
            detail=f"재개 지점 없음 — thread 가 닫혔거나 미시작: {incident_id}")
    # 결정 시점 증거층 스냅샷 (2026-07-31 — PR #70). resume **전에** 굳힌다: resume 이 끝나면
    # PENDING 행이 판정 상태로 넘어가 "무엇을 보고 결정했는가"를 붙일 자리가 사라진다.
    # 실패해도 결정은 막지 않는다 — 감사 보강이 승인을 인질로 잡으면 본말전도다(6-2).
    if _gate["conn"] is not None:
        try:
            snap = _evidence_of(_gate["conn"], incident_id)
            with _gate["conn"].cursor() as _c:
                _c.execute(
                    """UPDATE approval_records SET evidence_snapshot = %s::jsonb
                        WHERE incident_id = %s AND status = 'PENDING'""",
                    (json.dumps(snap, ensure_ascii=False, default=str), incident_id))
            _gate["conn"].commit()
        except Exception as e:                    # noqa: BLE001
            try:
                _gate["conn"].rollback()
            except Exception:
                pass
            log.warning("evidence_snapshot 기록 실패(결정은 계속): %s %s", incident_id, type(e).__name__)
    try:
        resume_decision(_gate["app"], incident_id, payload)
    except Exception as e:                        # noqa: BLE001 — 소진/미시작 스레드 재개 시도
        raise HTTPException(status_code=409,
                            detail=f"재개할 PENDING 없음 — 이미 결정됐거나 그래프 미시작: {incident_id} ({type(e).__name__})")
    return {"incident_id": incident_id, "action": payload["action"], "status": "resumed"}


@app.post("/corrections/{correction_id}/retry")
def corrections_retry(correction_id: str, body: dict = Body(...)) -> dict:
    """APPLY_FAILED correction 재처리 (P6-1 — B5-1 스펙 §5-3 오케스트레이터 몫).

    엔지니어 재입력값(*_modified) 갱신 + status→PROPOSED + 감사 행(단일 트랜잭션) 후
    **fdc.correction 재발행** — B는 재발행분을 받아 apply_approved 재실행(재검증 루프).
    body: {modified_value: {center|ucl|lcl}, approver, approver_role?, reason?}.
    대상이 APPLY_FAILED가 아니면 409 (이미 처리/오타 — 멱등).
    """
    if _gate["conn"] is None:
        raise HTTPException(status_code=503, detail="approval gate not wired (DATABASE_URL 필요)")
    from .approvals import retry_failed_correction
    try:
        info = retry_failed_correction(
            _gate["conn"], correction_id, (body or {}).get("modified_value"),
            approver=(body or {}).get("approver"), approver_role=(body or {}).get("approver_role"),
            reason=(body or {}).get("reason"))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if info is None:
        raise HTTPException(status_code=409,
                            detail=f"APPLY_FAILED 상태 아님 — 이미 처리됐거나 correction_id 오타: {correction_id}")
    # 재발행 — 발행 스키마는 계약 §6 fdc.correction 정합 (정량은 B: 값은 DB에서 재조회하므로 정보성)
    from ..orchestrator.approval_graph import emit_event
    from ..orchestrator.events import make_kafka_emit
    emit = make_kafka_emit(_gate["producer"]) if _gate.get("producer") else emit_event
    emit("CorrectionApplied", {                  # 계약 §6 형태 정합 — 미사용 필드 null 유지(이름 삭제 금지)
        "incident_id": info.get("incident_id"), "correction_type": "limit",
        "correction_id": correction_id, "sensor": info.get("sensor_id"),
        "limit_version": info.get("limit_version"), "effective_from": None,
        "parameter_id": None, "delta_pct": None, "recipe_correction_id": None,
        "value_proposed": (body or {}).get("modified_value"),   # 정보성 — 정본은 *_modified (B COALESCE)
        "retry_of": "APPLY_FAILED",              # 신규 정보성 필드 — 재처리 식별 (계약 §6 각주 동기)
    })
    return {"correction_id": correction_id, "status": "PROPOSED", "republished": True,
            "incident_id": info.get("incident_id")}


# ---------------------------------------------------------------------------
# P5-4 — S1 실배선 (fdc.prediction → REST 초기 이력 + SSE append)
# 코어는 gateway/prediction_feed.py (fastapi 무의존) — 여기는 라우트만.
# ---------------------------------------------------------------------------
from .prediction_feed import PredictionFeed  # noqa: E402

_feed = PredictionFeed()


@app.on_event("startup")
def _start_approval_autostart() -> None:
    """Brief 적재 → 승인 그래프 자동 시작 폴러 (P5-1 완성 — 2026-07-31).

    지금까지 그래프 시작은 start_approval CLI 의 **수동 대역**이었다(그 파일 docstring).
    리허설 실측(2026-07-30): Brief 가 agent_reports 까지 자동으로 쌓여도 Approvals 는
    비어 있었다 — 마지막 한 칸(그래프 invoke)이 수동이라서.

    동작: `SUP-%` Brief 가 있는데 approval_records 가 **0행**인 Incident 를 주기 스캔해
    `start_incident` 로 invoke 한다. merge_reports 경로③이 DB 에서 Brief 를 수합하고
    gate 노드가 PENDING 오픈 후 interrupt — LLM 무관이라 ms 단위.
      · '0행' 조건이 이중 invoke 를 막는다: PENDING 행은 gate 가 interrupt **전에** 만들고,
        종결(APPROVED/REJECTED)행이 있는 Incident 는 재시작하지 않는다(재분석 = 수동 경로).
      · incidents 실존 가드 포함 (7/24 유령 PENDING 사고 재발 방지 — start_approval 과 동일).
      · 폴러는 **자기 전용 DB 커넥션**을 쓴다 — _gate["conn"] 은 요청 스레드와 공유라
        동시 사용 경합이 난다(psycopg2 커넥션은 스레드 안전하지 않음).
    """
    import os as _os
    import threading
    import time as _time
    if _gate.get("app") is None:
        log.warning("승인 자동시작 폴러 미기동 — 승인 게이트 미배선")
        return
    try:
        sec = (load_params().get("incident", {}) or {}).get("approval_autostart_poll_sec")
    except Exception:                                # noqa: BLE001
        sec = None
    if not sec:
        log.warning("승인 자동시작 폴러 비활성 — params incident.approval_autostart_poll_sec 미설정 "
                    "(start_approval CLI 수동 대역)")
        return
    from ..orchestrator.approval_graph import start_incident

    def _loop() -> None:
        import psycopg2
        conn = None
        while True:
            _time.sleep(float(sec))
            try:
                if conn is None or conn.closed:
                    conn = psycopg2.connect(_os.environ["DATABASE_URL"])
                with conn.cursor() as cur:
                    cur.execute(
                        """SELECT DISTINCT ar.incident_id
                             FROM agent_reports ar
                            WHERE ar.report_id LIKE 'SUP-%%'
                              AND EXISTS (SELECT 1 FROM incidents i
                                           WHERE i.incident_id = ar.incident_id)
                              AND NOT EXISTS (SELECT 1 FROM approval_records p
                                               WHERE p.incident_id = ar.incident_id)
                            LIMIT 5""")
                    pending = [r[0] for r in cur.fetchall()]
                conn.commit()
                for inc in pending:
                    try:
                        start_incident(_gate["app"], inc, {})   # 경로③ — Brief 는 DB 에서 수합
                        log.info("✅ 승인 그래프 자동 시작: %s (PENDING 오픈)", inc)
                    except Exception as exc:                    # noqa: BLE001 — 한 건 실패가 폴러를 못 죽임
                        log.warning("승인 자동시작 실패 %s: %s", inc, exc)
            except Exception as exc:                            # noqa: BLE001
                try:
                    if conn is not None:
                        conn.rollback()
                except Exception:
                    conn = None                                 # 죽은 커넥션 — 다음 주기 재접속
                log.warning("승인 자동시작 폴러 스캔 실패(다음 주기 재시도): %s", exc)

    threading.Thread(target=_loop, daemon=True, name="approval-autostart").start()
    log.info("✅ 승인 자동시작 폴러 기동 — %ss 주기 (Brief 적재 → PENDING)", sec)


@app.on_event("startup")
def _start_ct2_reconciler() -> None:
    """CT² promote 이중 쓰기 정합 폴러 (A14) — **기본 off**.

    `ct.reconciler_poll_sec` 미설정/0 = 비활성 (수동 대역:
    `python -m src.orchestrator.ct2_reconciler --once`). 판정·조치는
    `ct2_reconciler.reconcile_once` — 쓰기 조치는 「APPROVED·드롭 이력 0곳 → 재드롭」
    하나뿐이고 실행당 1건 상한. 신호 파일을 옮기거나 지우지 않는다(소유 = consumer).
    approval-autostart 폴러와 동형: **자기 전용 커넥션** (psycopg2 커넥션은 스레드
    비안전 — _gate["conn"] 공유 금지).
    """
    import os as _os
    import threading
    import time as _time
    try:
        _ct = (load_params().get("ct", {}) or {})
        sec = _ct.get("reconciler_poll_sec")
    except Exception:                                # noqa: BLE001
        _ct, sec = {}, None
    if not sec:
        log.info("CT² reconciler 폴러 비활성 — params ct.reconciler_poll_sec 미설정/0 "
                 "(CLI --once 수동 대역)")
        return
    stale_min = float(_ct.get("reconciler_stale_min", 10))
    from ..orchestrator.ct2_reconciler import reconcile_once

    def _loop() -> None:
        import psycopg2
        conn = None
        while True:
            _time.sleep(float(sec))
            try:
                if conn is None or conn.closed:
                    conn = psycopg2.connect(_os.environ["DATABASE_URL"])
                summary = reconcile_once(conn, stale_min=stale_min)
                conn.commit()                        # SELECT 트랜잭션 정리 (idle-in-tx 방지)
                if summary["redropped"] or summary["escalate_failed"] or summary["stale"]:
                    log.warning("CT² reconciler 조치/이상: %s", summary)
            except Exception as exc:                  # noqa: BLE001 — 한 주기 실패가 폴러를 못 죽임
                try:
                    if conn is not None:
                        conn.rollback()
                except Exception:                     # noqa: BLE001
                    conn = None                       # 죽은 커넥션 — 다음 주기 재접속
                log.warning("CT² reconciler 주기 실패(다음 주기 재시도): %s", exc)

    threading.Thread(target=_loop, daemon=True, name="ct2-reconciler").start()
    log.info("✅ CT² reconciler 폴러 기동 — %ss 주기 · stale %s분", sec, stale_min)


@app.on_event("startup")
def _start_prediction_feed() -> None:
    """fdc.prediction 소비 스레드 기동 — Kafka 미가용이어도 gateway는 산다 (백오프 재시도)."""
    try:
        _feed.start()
        log.info("✅ fdc.prediction 피드 기동 (consumer-group-dashboard)")
    except Exception as e:                               # noqa: BLE001
        log.warning(f"prediction 피드 미기동: {e}")


@app.on_event("shutdown")
def _stop_prediction_feed() -> None:
    """소비 스레드 graceful 종료 (헌법 6-2)."""
    _feed.stop()


@app.get("/predictions/recent")
def predictions_recent(n: int = 40, chamber: str | None = None) -> dict:
    """S1 초기 이력 — 최근 예측 n건 (최신 우선) + 피드 상태."""
    return {"status": _feed.status(), "items": _feed.recent(n, chamber)}


async def _prediction_sse():
    """SSE 제너레이터 — 접속 시점 이후 신규만 push (이력은 REST가 담당)."""
    cursor = _feed.head_seq()
    while True:
        items = _feed.since(cursor)
        if items:
            cursor = items[-1]["_seq"]
            for it in items:
                yield f"event: prediction\ndata: {json.dumps(it, ensure_ascii=False)}\n\n"
        else:
            yield ": keep-alive\n\n"                     # 프록시 idle 타임아웃 방지
        await asyncio.sleep(1.0)


@app.get("/predictions/stream")
async def predictions_stream() -> StreamingResponse:
    """S1 append 채널 — wafer 예측 1건 = 이벤트 1건 (useLiveFdc의 wafer 클럭)."""
    return StreamingResponse(_prediction_sse(), media_type="text/event-stream")


# ---------------------------------------------------------------------------
# P6-1 선행 (2026-07-22, B6-3-c 요청 — 주간 당김) — 레짐 이벤트 2종 발행 경로
# 계약 §8-B QualVerdictConfirmed · §8-C ChamberRequalified. 빌더는 orchestrator/
# regime_events.py (무의존). S7 화면(P6-2)이 추후 이 엔드포인트를 호출 — 그 전까지는
# curl/수동 호출로 실발행 가능 (B 소비자 배선 테스트용). quals 영속화·R9 그래프
# 정식 연결은 P6-1 본체에서.
# ---------------------------------------------------------------------------
from ..orchestrator.regime_events import (RequalOnceGuard,  # noqa: E402
                                          build_chamber_requalified,
                                          build_qual_verdict)

_regime = {"emit": None}
_requal_guard = RequalOnceGuard()


@app.on_event("startup")
def _wire_regime_emitter() -> None:
    """레짐 이벤트 전용 emit 훅 — 승인 게이트(DB)와 독립으로 Kafka만 있으면 실발행.

    Kafka 미가용 시 로그 스텁 폴백 (게이트웨이 생존 — 시연 안전망 패턴).
    """
    import os
    try:
        from ..orchestrator.events import build_producer, make_kafka_emit
        producer = build_producer(os.getenv("KAFKA_BOOTSTRAP", "localhost:9092"))
        _regime["emit"] = make_kafka_emit(producer)
        _regime["producer"] = producer
        log.info("✅ 레짐 이벤트 emitter 배선 (fdc.agent)")
    except Exception as e:                               # noqa: BLE001
        def _stub(event_type: str, payload: dict) -> None:
            log.info(f"[emit-stub] {event_type} ({payload.get('incident_id') or payload.get('qual_id')})")
        _regime["emit"] = _stub
        log.warning(f"레짐 emitter 스텁 폴백 (Kafka 미가용): {e}")


@app.on_event("shutdown")
def _flush_regime_emitter() -> None:
    """미전송 레짐 이벤트 flush (유실 방지 — 헌법 6-2)."""
    p = _regime.get("producer")
    if p is not None:
        try:
            p.flush(5)
        except Exception:                                # noqa: BLE001
            pass


@app.post("/qual/verdict")
def qual_verdict(body: dict = Body(...)) -> dict:
    """조용/요란 판정 확정 → QualVerdictConfirmed 발행 (§8-B — S7 확정 백엔드 선행).

    body: {qual_id, chamber_id, verdict(loud|quiet), pm_count, approved_by, incident_id?}
    loud면 incident_id 필수 (레짐 전환 Incident — 신규 결정 10).
    """
    try:
        payload = build_qual_verdict(
            qual_id=body.get("qual_id", ""), chamber_id=body.get("chamber_id", ""),
            verdict=body.get("verdict", ""), pm_count=body.get("pm_count", 0),
            approved_by=body.get("approved_by", ""), incident_id=body.get("incident_id"))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    _regime["emit"]("QualVerdictConfirmed", payload)
    log.info(f"📢 QualVerdictConfirmed — {payload['chamber_id']} {payload['verdict']} ({payload['qual_id']})")
    return {"emitted": "QualVerdictConfirmed", **payload}


@app.post("/requalify/{incident_id}")
def requalify(incident_id: str, body: dict = Body(...)) -> dict:
    """재인증 완료 → ChamberRequalified 1회 발행 (§8-C — R9 완료 경계).

    body: {chamber_id, qual_id, pm_count, corrections_applied[], limit_version, approved_by}
    멱등: incident_id당 1회 (재호출 409). P6-1에서 R9 그래프 resume 뒤로 정식 이관.
    """
    if not _requal_guard.check_and_mark(incident_id):
        raise HTTPException(status_code=409, detail=f"이미 발행됨 — Incident당 1회 (멱등): {incident_id}")
    try:
        payload = build_chamber_requalified(
            incident_id=incident_id, chamber_id=body.get("chamber_id", ""),
            qual_id=body.get("qual_id", ""), pm_count=body.get("pm_count", 0),
            corrections_applied=body.get("corrections_applied", []),
            limit_version=body.get("limit_version", ""), approved_by=body.get("approved_by", ""))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    _regime["emit"]("ChamberRequalified", payload)
    log.info(f"📢 ChamberRequalified — {payload['chamber_id']} ({incident_id}, firm {len(payload['corrections_applied'])}건)")

    # RTD inhibit 해제 (헌법 1-1 예외 4 ⓒ) — 해제 경로는 requal 승인 하류인 '여기' 하나뿐.
    try:
        import os as _os
        import psycopg2 as _pg
        from src.orchestrator import chamber_inhibit as _ci
        _conn = _pg.connect(_os.environ["DATABASE_URL"])
        try:
            n = _ci.release(_conn, payload["chamber_id"], incident_id,
                            qual_id=payload.get("qual_id", ""),
                            released_by=payload.get("approved_by", ""))
            _conn.commit()
        finally:
            _conn.close()
        if n:
            log.info(f"□ RTD inhibit 해제 {n}건 — {payload['chamber_id']} (requal 하류)")
    except Exception as e:                # 해제 실패가 requal 발행 응답을 막지 않게 (수동 복구 대상)
        log.error(f"RTD inhibit 해제 실패 — {payload['chamber_id']}: {e}")

    return {"emitted": "ChamberRequalified", **payload}


# ---------------------------------------------------------------------------
# RTD 챔버 상태 — S1 배지 + uptime % (헌법 1-1 예외 4 · 멘토 제안 uptime 위젯)
# 단일 소스 = chamber_inhibits (inhibit 구간 = downtime)
# ---------------------------------------------------------------------------
@app.get("/chambers/status")
def chambers_status(window_hours: float = 24.0) -> dict:
    """챔버별 {inhibited, inhibited_at, incident_id, uptime_pct} — S1 카드용.

    uptime% = 1 − (창과 겹치는 inhibit 시간 합 / 창 길이). 창 기본 24h
    (params rtd.uptime_window_hours — 프론트가 쿼리로 전달). 읽기 전용.
    """
    import os as _os
    import psycopg2 as _pg
    win_sec = max(1.0, float(window_hours) * 3600.0)
    conn = _pg.connect(_os.environ["DATABASE_URL"])
    try:
        with conn.cursor() as cur:
            cur.execute("""SELECT DISTINCT chamber_id FROM wafer_predictions
                           UNION SELECT DISTINCT chamber_id FROM chamber_inhibits""")
            chambers = sorted(r[0] for r in cur.fetchall() if r[0])
            cur.execute(
                """SELECT chamber_id, incident_id, inhibited_at, released_at,
                          COALESCE(scope, 'chamber'), equipment_id
                     FROM chamber_inhibits
                    WHERE COALESCE(released_at, NOW()) > NOW() - make_interval(secs => %s)
                    ORDER BY inhibited_at""", (win_sec,))
            rows = cur.fetchall()
            cur.execute("SELECT NOW()")
            now = cur.fetchone()[0]
    finally:
        conn.close()

    from datetime import timedelta
    w0 = now - timedelta(seconds=win_sec)
    items = []
    for ch in chambers:
        down = 0.0
        open_inh = None
        for (cid, iid, t0, t1, sc, eq) in rows:
            if cid != ch:
                continue
            if t1 is None:
                open_inh = {"incident_id": iid, "inhibited_at": t0.isoformat(),
                            "scope": sc, "equipment_id": eq}
            down += max(0.0, (min(t1 or now, now) - max(t0, w0)).total_seconds())
        items.append({
            "chamber_id": ch,
            "inhibited": open_inh is not None,
            **({"incident_id": open_inh["incident_id"],
                "inhibited_at": open_inh["inhibited_at"],
                "scope": open_inh["scope"],                 # chamber | equipment
                **({"equipment_id": open_inh["equipment_id"]} if open_inh["equipment_id"] else {}),
                } if open_inh else {}),
            "uptime_pct": round(100.0 * (1.0 - min(down, win_sec) / win_sec), 1),
        })
    equip_stop = any(i.get("scope") == "equipment" for i in items)
    return {"window_hours": window_hours, "equipment_inhibited": equip_stop, "items": items}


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
    """S11 RUN = 상시 세계에 주입 (M3 ② 상주화) — 세계 미기동 시 baseline 자동 기동 후 주입.

    body {delay?, limit?}는 baseline 최초 기동에만 적용 (기본 = params persistent_run).
    응답 mode: "injected"(주입만) / "started+injected"(기동+주입). STOP만 세계 종료.
    """
    try:
        return _runner.start(sid,
                             delay=(float(body["delay"]) if "delay" in body else None),
                             limit=(int(body["limit"]) if "limit" in body else None))
    except UnknownScenario as e:
        raise HTTPException(status_code=404, detail=str(e))
    except RunnerBusy as e:                    # 상주화 이후 미발생 — 호환 보존 (구 클라이언트)
        raise HTTPException(status_code=409, detail=str(e))


@app.post("/simulator/stop")
def simulator_stop() -> dict:
    """실행 중지 (terminate — 데모 허용 범위, 헌법 6-2 주석 참조)."""
    return _runner.stop()


# ---------------------------------------------------------------------------
# #37 오너 편입 (2026-07-23, PM) — A 초안 이력 라우터 (wafer_predictions read-only)
# /predictions 네임스페이스: 실시간 계열 = 위 P5-4(recent·stream — 링버퍼),
# 이력 계열 = predictions_router(""·/chambers/summary·/wafer/{wafer_id} — DB).
# 파라미터 경로는 /wafer/ 아래로 격리 — 등록 순서와 무관하게 recent·stream 과 충돌 없음.
# ---------------------------------------------------------------------------
from .predictions_router import router as predictions_router  # noqa: E402

app.include_router(predictions_router)


# ---------------------------------------------------------------------------
# W6-① — S1 센서 곡선 실배선 (fdc.raw → wafer 집계 → REST + SSE) + F2·F3 데이터
# 코어는 gateway/raw_feed.py (fastapi 무의존) — 여기는 라우트만.
# useLiveFdc: 초기 이력 = /raw/recent, append = /raw/stream (event: wafer).
# F2(승인 마커)·F3(버전 칩) = /limits/active·/limits/corrections 폴링.
# ---------------------------------------------------------------------------
from .raw_feed import RawFeed  # noqa: E402

_raw = RawFeed()


@app.on_event("startup")
def _start_raw_feed() -> None:
    """fdc.raw 소비 스레드 기동 — Kafka/DB 미가용이어도 gateway는 산다."""
    try:
        _raw.start()
        log.info("✅ fdc.raw 피드 기동 (consumer-group-dashboard-raw)")
    except Exception as e:                               # noqa: BLE001
        log.warning(f"raw 피드 미기동: {e}")


@app.on_event("shutdown")
def _stop_raw_feed() -> None:
    """소비 스레드 graceful 종료 (헌법 6-2)."""
    _raw.stop()


@app.get("/raw/recent")
def raw_recent(n: int = 40, chamber: str | None = None) -> dict:
    """S1 센서 곡선 초기 이력 — wafer 점 최근 n장 (최신 우선) + 피드 상태."""
    return {"status": _raw.status(), "items": _raw.recent(n, chamber)}


async def _raw_sse():
    """SSE 제너레이터 — 접속 시점 이후 신규 wafer 점만 push (이력은 REST 담당)."""
    cursor = _raw.head_seq()
    while True:
        items = _raw.since(cursor)
        if items:
            cursor = items[-1]["_seq"]
            for it in items:
                yield f"event: wafer\ndata: {json.dumps(it, ensure_ascii=False)}\n\n"
        else:
            yield ": keep-alive\n\n"                     # 프록시 idle 타임아웃 방지
        await asyncio.sleep(1.0)


@app.get("/raw/stream")
async def raw_stream() -> StreamingResponse:
    """S1 센서 곡선 append 채널 — wafer 1장 = 이벤트 1건."""
    return StreamingResponse(_raw_sse(), media_type="text/event-stream")


# ---------------------------------------------------------------------------
# P6-2 — 실측 C65 지연 피드백 릴레이 (fdc.actual → REST + SSE)
# 코어는 gateway/actual_feed.py (fastapi 무의존). raw_feed와 동일 수명주기·조회 시그니처.
# ⚠ label_delay(≈13,900 wafer)로 시나리오 1회 중엔 실측이 거의 안 옴 — 발행자 활성화 시
#   자동 작동하는 아키텍처 완결용 순배선. 미발행 시 빈 스트림으로 무해 degrade.
# ---------------------------------------------------------------------------
from .actual_feed import ActualFeed  # noqa: E402

_actual = ActualFeed()


@app.on_event("startup")
def _start_actual_feed() -> None:
    """fdc.actual 소비 스레드 기동 — Kafka 미가용이어도 gateway는 산다."""
    try:
        _actual.start()
        log.info("✅ fdc.actual 릴레이 기동 (consumer-group-dashboard-actual)")
    except Exception as e:                               # noqa: BLE001
        log.warning(f"actual 릴레이 미기동: {e}")


@app.on_event("shutdown")
def _stop_actual_feed() -> None:
    """소비 스레드 graceful 종료 (헌법 6-2)."""
    _actual.stop()


@app.get("/actual/recent")
def actual_recent(n: int = 40, chamber: str | None = None) -> dict:
    """실측 라벨 초기 이력 — 최근 n장(최신 우선) + 피드 상태."""
    return {"status": _actual.status(), "items": _actual.recent(n, chamber)}


async def _actual_sse():
    """SSE 제너레이터 — 접속 시점 이후 신규 실측만 push (이력은 REST 담당)."""
    cursor = _actual.head_seq()
    while True:
        items = _actual.since(cursor)
        if items:
            cursor = items[-1]["_seq"]
            for it in items:
                yield f"event: actual\ndata: {json.dumps(it, ensure_ascii=False)}\n\n"
        else:
            yield ": keep-alive\n\n"                     # 프록시 idle 타임아웃 방지
        await asyncio.sleep(1.0)


@app.get("/actual/stream")
async def actual_stream() -> StreamingResponse:
    """실측 라벨 append 채널 — 실측 1건 = 이벤트 1건."""
    return StreamingResponse(_actual_sse(), media_type="text/event-stream")



def _rows_as_dicts(cur) -> list[dict]:
    """커서 결과 → dict 리스트 (timestamptz는 ISO 문자열로)."""
    cols = [c[0] for c in cur.description]
    out = []
    for r in cur.fetchall():
        d = dict(zip(cols, r))
        for k, v in d.items():
            if isinstance(v, datetime):
                d[k] = v.isoformat()
        out.append(d)
    return out


@app.get("/limits/active")
def limits_active(chamber: str | None = None) -> dict:
    """현행 관리선(is_active·settled) — F3 버전 칩 소스 (S1 표시 센서 한정 아님 — 전 센서).

    P6-2 S2: trigger_type·k_sigma 동봉 — trigger_type='provisional'(가한계 Phase 0~1, 광폭
    관리선)이면 S2가 '가한계·추정' 배지 표시 (일정 v5 S2 provisional 요구).
    """
    if _gate["conn"] is None:
        raise HTTPException(status_code=503, detail="DB not wired (DATABASE_URL 필요)")
    sql = """SELECT chamber_id, recipe_id, step, sensor_window, sensor_id, limit_version, method,
                    center, sigma, ucl, lcl, k_sigma, trigger_type, effective_from
             FROM control_limits
             WHERE is_active AND sensor_window = 'settled'"""
    args: list = []
    if chamber:
        sql += " AND chamber_id = %s"
        args.append(chamber)
    sql += " ORDER BY chamber_id, sensor_id, step"
    cur = _gate["conn"].cursor()
    try:
        cur.execute(sql, args)
        rows = _rows_as_dicts(cur)
    finally:
        cur.close()
        _gate["conn"].commit()          # read-only tx 종료 (idle-in-transaction 방지)
    return {"limits": rows}


@app.get("/limits/corrections")
def limits_corrections(chamber: str | None = None, n: int = 10) -> dict:
    """최근 correction 이력 — F2 승인 마커 소스 (최신순. status로 APPLIED 필터는 프론트)."""
    if _gate["conn"] is None:
        raise HTTPException(status_code=503, detail="DB not wired (DATABASE_URL 필요)")
    n = max(1, min(int(n), 50))
    sql = """SELECT correction_id, chamber_id, sensor_id, recipe_id, step,
                    limit_version_before, limit_version_after,
                    center_before, center_after, center_modified,
                    delta_sigma, trigger_type, status, effective_from, created_at
             FROM limit_corrections"""
    args: list = []
    if chamber:
        sql += " WHERE chamber_id = %s"
        args.append(chamber)
    sql += " ORDER BY created_at DESC LIMIT %s"
    args.append(n)
    cur = _gate["conn"].cursor()
    try:
        cur.execute(sql, args)
        rows = _rows_as_dicts(cur)
    finally:
        cur.close()
        _gate["conn"].commit()          # read-only tx 종료
    return {"corrections": rows}


@app.get("/quals/recent")
def quals_recent(chamber: str | None = None, n: int = 10) -> dict:
    """Qual 판정 이력 — S7 화면 소스 (P6-2). 4지표·proposed/confirmed verdict·상태 (최신순).

    proposed_verdict PASS=조용/FAIL=요란 (S7 매핑은 프론트). confirmed_verdict는 R9 확정 후.
    데이터 없으면 빈 배열 — A5-3(Qual 4지표 취합) 적재 전엔 목업 폴백(프론트).
    """
    if _gate["conn"] is None:
        raise HTTPException(status_code=503, detail="DB not wired (DATABASE_URL 필요)")
    n = max(1, min(int(n), 50))
    sql = """SELECT qual_id, chamber_id, wafer_ids, ae_anomaly_mean, tttm_gap_pct,
                    nelson_violations, c65_within_normal, thresholds, proposed_verdict,
                    approval_status, confirmed_verdict, confirmed_at, created_at
             FROM quals"""
    args: list = []
    if chamber:
        sql += " WHERE chamber_id = %s"
        args.append(chamber)
    sql += " ORDER BY created_at DESC LIMIT %s"
    args.append(n)
    cur = _gate["conn"].cursor()
    try:
        cur.execute(sql, args)
        rows = _rows_as_dicts(cur)
    finally:
        cur.close()
        _gate["conn"].commit()
    return {"quals": rows}


@app.get("/dispositions/pending")
def dispositions_pending(chamber: str | None = None, n: int = 50) -> dict:
    """wafer 처분 목록 — S6 화면 소스 (P6-2). 잠정(HOLD)·확정 행 (최신순).

    per_wafer 장별 판정 = wafer_dispositions 행 자체(wafer당 1행 — 계약 §4-B 상태 전이).
    predicted_c65·anomaly_score는 대응 컬럼 없이 recommendation_basis/hold_reason에 텍스트
    인용(계약 §6 각주) — 프론트가 필요 시 파싱, 없으면 미표시(실값 위장 금지).
    """
    if _gate["conn"] is None:
        raise HTTPException(status_code=503, detail="DB not wired (DATABASE_URL 필요)")
    n = max(1, min(int(n), 200))
    sql = """SELECT wafer_id, lot_id, chamber_id, incident_id, status,
                    hold_reason, system_recommendation, recommendation_basis,
                    decided_by, decided_at, created_at
             FROM wafer_dispositions"""
    args: list = []
    if chamber:
        sql += " WHERE chamber_id = %s"
        args.append(chamber)
    sql += " ORDER BY created_at DESC LIMIT %s"
    args.append(n)
    cur = _gate["conn"].cursor()
    try:
        cur.execute(sql, args)
        rows = _rows_as_dicts(cur)
    finally:
        cur.close()
        _gate["conn"].commit()
    return {"dispositions": rows}


# ---------------------------------------------------------------------------
# 증거층 (2026-07-31 — PR #70 '서사층/증거층 분리' 결정의 PM 파트)
# 서사(판단·권고)는 LLM 이 Incident 당 1회 만들어 얼리고, 증거(위반 건수·센서·severity)는
# **화면이 조회 시점에** 여기서 읽는다. 그래야 Brief 를 다시 만들지 않고도 엔지니어가
# 항상 현재 데이터를 본다 — LLM 21회 → 1회의 근거.
# ---------------------------------------------------------------------------
#: 증거 목록 상한 — 화면은 상위 6건만 그리지만, 신규분이 뒤로 밀리지 않게 여유를 둔다.
#: **집계에는 쓰지 않는다** (그게 2026-07-31 버그의 원인이었다).
EVIDENCE_LIST_MAX = 60


def _evidence_of(conn, incident_id: str) -> dict:
    """Incident 증거층 1건 — 위반 집계 + Brief 생성 이후 신규분 (배지 소스).

    집계 소스는 `incident_alerts`(멤버십 정본, raw 에 원본 payload 보존)다. spc_violations 가
    아니라 여기서 세는 이유는 그룹핑이 PM 소관이기 때문(계약 §4 — incidents_recent 와 동일 규칙).

    `since_brief` = 최신 SUP Brief 의 created_at 이후 편입된 알람. 이게 배지의 "생성 이후
    +N건 · 신규 센서" 다 — 화면이 낡음을 **드러내고** 사람이 [재분석] 을 당기게 하는 장치이지,
    시스템이 pending 을 몰래 갱신하는 게 아니다(감사 정합).
    """
    # ⚠️ 집계와 목록을 **다른 쿼리**로 나눈다 (2026-07-31 실측 버그 수정).
    #   목록에 LIMIT 을 걸고 그 결과로 집계까지 하면, 최신순으로 잘린 창이 전부 Brief
    #   이후 것이라 "알람 200건 · 생성 이후 +200건 · 신규 센서 16개"처럼 **본 것 전부**가
    #   신규로 잡힌다. 집계는 항상 Incident 전체를, 목록만 상한을 둔다.
    with conn.cursor() as cur:
        cur.execute(
            """SELECT COALESCE(brief_version, 1), needs_reanalysis, created_at
                 FROM agent_reports WHERE incident_id = %s AND report_id LIKE 'SUP-%%'
                ORDER BY id DESC LIMIT 1""", (incident_id,))
        b = cur.fetchone()
        brief_at = b[2] if b else None

        # ① 알람 집계 — 전체
        cur.execute(
            """SELECT count(*) AS n_all,
                      count(*) FILTER (WHERE %s::timestamptz IS NOT NULL
                                         AND ia.created_at > %s::timestamptz) AS n_new
                 FROM incident_alerts ia WHERE ia.incident_id = %s""",
            (brief_at, brief_at, incident_id))
        n_all, n_new = cur.fetchone()

        # ② 센서 집합 — 전체 (jsonb 전개). old/new 를 갈라야 "처음 등장한 센서"가 나온다
        cur.execute(
            """SELECT DISTINCT v->>'sensor' AS sensor,
                      (%s::timestamptz IS NOT NULL AND ia.created_at > %s::timestamptz) AS is_new
                 FROM incident_alerts ia,
                      LATERAL jsonb_array_elements(COALESCE(ia.raw->'violations', '[]'::jsonb)) v
                WHERE ia.incident_id = %s AND v->>'sensor' IS NOT NULL""",
            (brief_at, brief_at, incident_id))
        sensors_all: set[str] = set()
        sensors_new: set[str] = set()
        sensors_old: set[str] = set()
        for sid, is_new in cur.fetchall():
            sensors_all.add(sid)
            (sensors_new if is_new else sensors_old).add(sid)

        # ③ 목록 — 화면 표시분만 (신규 우선, 그다음 최신순)
        cur.execute(
            """SELECT ia.alert_id, ia.severity, ia.context_score, ia.alert_ts,
                      ia.suspect_start, ia.suspect_end, ia.raw,
                      (%s::timestamptz IS NOT NULL AND ia.created_at > %s::timestamptz) AS is_new
                 FROM incident_alerts ia
                WHERE ia.incident_id = %s
                ORDER BY is_new DESC, ia.alert_ts DESC
                LIMIT %s""", (brief_at, brief_at, incident_id, EVIDENCE_LIST_MAX))
        rows = _rows_as_dicts(cur)

    violations: list[dict] = []
    for r in rows:
        raw = r.get("raw") or {}
        for v in (raw.get("violations") or []):
            if not isinstance(v, dict):
                continue                              # 계약 밖 형태는 조용히 건너뛴다 (6-2)
            sid = v.get("sensor")
            violations.append({
                "alert_id": r.get("alert_id"), "alert_ts": r.get("alert_ts"),
                "sensor": str(sid) if sid else None, "rule_id": v.get("rule_id"),
                "severity": v.get("severity") or r.get("severity"),
                "description": v.get("description"),
                "current_value": v.get("current_value"),
                "limit_version": v.get("limit_version"),
                "is_new": bool(r.get("is_new")),
            })
    return {
        "incident_id": incident_id,
        "alarms": int(n_all or 0),                    # 전체 (목록 상한과 무관)
        "violations": violations[:EVIDENCE_LIST_MAX],
        "violations_truncated": int(n_all or 0) > len(rows),
        "sensors": sorted(sensors_all),
        # 배지 — new_sensors 는 "Brief 이후 **처음** 등장한" 센서만 (기존 등장분 제외).
        "since_brief": {
            "alarms": int(n_new or 0),
            "new_sensors": sorted(sensors_new - sensors_old),
            "stale": int(n_new or 0) > 0,
        },
        "brief_version": (b[0] if b else None),
        "needs_reanalysis": bool(b[1]) if b else False,
        "brief_created_at": brief_at,
    }


@app.get("/incidents/{incident_id}/evidence")
def incident_evidence(incident_id: str) -> dict:
    """S4 02 패널의 증거층 — 조회 시점 기준 (Brief 재생성 없이 최신값)."""
    if _gate["conn"] is None:
        raise HTTPException(status_code=503, detail="DB not wired (DATABASE_URL 필요)")
    try:
        return _evidence_of(_gate["conn"], incident_id)
    finally:
        _gate["conn"].commit()                        # SELECT 도 트랜잭션을 연다 (idle-in-tx 방지)


@app.post("/incidents/{incident_id}/reanalyze")
def incident_reanalyze(incident_id: str) -> dict:
    """[재분석] — 최신 Brief 에 needs_reanalysis 를 세운다 (재생성은 C 가 소비).

    시스템이 자동으로 다시 만들지 않는 이유: 자동 재생성은 "빨리 내면 정보 부족, 기다리면
    늦음" 딜레마에 빠지고 pending 이 사람 모르게 바뀐다. 사람이 당기는 구조면 그 딜레마가
    소멸하고 감사도 깨끗하다 (PR #70 결정).
    """
    if _gate["conn"] is None:
        raise HTTPException(status_code=503, detail="DB not wired (DATABASE_URL 필요)")
    conn = _gate["conn"]
    try:
        with conn.cursor() as cur:
            cur.execute(
                """UPDATE agent_reports SET needs_reanalysis = TRUE
                    WHERE id = (SELECT id FROM agent_reports
                                 WHERE incident_id = %s AND report_id LIKE 'SUP-%%'
                                 ORDER BY id DESC LIMIT 1)
                RETURNING report_id, COALESCE(brief_version, 1)""", (incident_id,))
            row = cur.fetchone()
        conn.commit()
    except Exception as e:                            # noqa: BLE001
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"재분석 표시 실패: {type(e).__name__}")
    if row is None:
        raise HTTPException(status_code=404, detail=f"Brief 없음: {incident_id}")
    return {"incident_id": incident_id, "report_id": row[0],
            "brief_version": row[1], "needs_reanalysis": True}


@app.get("/incidents/recent")
def incidents_recent(n: int = 60, chamber: str | None = None) -> dict:
    """S3 Incident 목록 — incidents + 알람 집계 + 최신 Agent 판정 (P6-2 후속).

    화면이 목업이던 자리(2026-07-30 리허설 실측 — 백엔드는 관통했는데 S3 에 안 보였다).
    · `alarms`/`context_score` = incident_alerts 집계. 멤버십 정본이 이 테이블이므로
      spc_violations 가 아니라 여기서 센다(계약 §4 — 그룹핑=PM 소관).
    · **점수는 max 와 avg 를 함께 낸다** — max 는 분류(가장 심각한 알람이 우선순위를 끈다),
      avg 는 전반 수준. max 만 내면 알람 925건 중 1건만 100이어도 Incident 가 100으로 보여
      DB 평균과 대조할 때 오해가 난다(2026-07-30 PM 실사용 혼선).
    · `title`/`verdict` = agent_reports 최신 1행(LATERAL). Agent 미가동 구간에는 NULL —
      프론트가 incident_type 으로 대체 문구를 만든다(실값 위장 금지, 계약 §6 각주 준수).
    · 정렬은 updated_at DESC — 그루퍼가 알람 편입마다 갱신하므로 "최근 움직인 사건" 순.
    """
    if _gate["conn"] is None:
        raise HTTPException(status_code=503, detail="DB not wired (DATABASE_URL 필요)")
    n = max(1, min(int(n), 200))
    sql = """
        SELECT i.incident_id, i.chamber_id, i.lifecycle, i.incident_type, i.severity_max,
               i.priority_score, i.reopen_count, i.is_escalated, i.claimed_by,
               i.created_at, i.updated_at, i.closed_at,
               COALESCE(a.n, 0)          AS alarms,
               COALESCE(a.max_score, 0)  AS context_score,
               a.avg_score               AS context_score_avg,
               r.supervisor_reason        AS title,
               r.supervisor_recommendation AS verdict,
               EXTRACT(EPOCH FROM (NOW() - i.created_at)) AS age_sec
          FROM incidents i
          LEFT JOIN (SELECT incident_id, count(*) AS n, max(context_score) AS max_score,
                            round(avg(context_score)::numeric, 1) AS avg_score
                       FROM incident_alerts GROUP BY incident_id) a
                 ON a.incident_id = i.incident_id
          LEFT JOIN LATERAL (SELECT supervisor_reason, supervisor_recommendation
                               FROM agent_reports ar
                              WHERE ar.incident_id = i.incident_id
                              ORDER BY ar.id DESC LIMIT 1) r ON TRUE
    """
    args: list = []
    if chamber:
        sql += " WHERE i.chamber_id = %s"
        args.append(chamber)
    sql += " ORDER BY i.updated_at DESC LIMIT %s"
    args.append(n)
    cur = _gate["conn"].cursor()
    try:
        cur.execute(sql, args)
        rows = _rows_as_dicts(cur)
    finally:
        cur.close()
        _gate["conn"].commit()
    return {"incidents": rows}


@app.get("/rtd/status")
def rtd_status() -> dict:
    """RTD 3단(장비 정지 「제안」) 판정 — 순수 조회·쓰기 0건 (2026-08-04 PM · 8/5 GO/NO-GO 대상).

    경로① 자동 감지: 어느 챔버든 `reference_suspect` 가 **연속 rtd_consecutive_k 롤업**(웨이퍼당
    챔버당 1롤업 ≈ K장) 지속되면 정지 제안. 근거 = 2026-08-03 실측(tttm_comparisons 124,846행):
    노이즈 런 최장 15 / 이벤트 런 최단 20 / **16~19 빈 골짜기**. K 는 params — B 검증(8/5 오전)으로
    값만 교체(코드 무변경). 판정 = 챔버별 **꼬리 열린 런**(마지막 false 이후 연속 true 개수).
    경로② 격리 승격(동시 격리 챔버 >= rtd_isolated_min_chambers): **2단 챔버 격리 미구현 —
    not_wired 로 정직 표기**(실값 위장 금지, 배선 전 판정 불참).
    카드는 상태 파생이다 — 런이 끊기면 제안도 스스로 내려간다(발화 이벤트 저장 없음·새 테이블 0건,
    8/3 §2-12-다). **자동 정지 아님** — 결정은 사람(헌법 1-1 HITL·멘토: RTD 는 한두 달에 한 번짜리 결정).
    """
    if _gate["conn"] is None:
        raise HTTPException(status_code=503, detail="DB not wired (DATABASE_URL 필요)")
    p = load_params().get("incident", {})
    k = int(p.get("rtd_consecutive_k", 18))
    scan = int(p.get("rtd_scan_rollups", 4000))
    iso_min = int(p.get("rtd_isolated_min_chambers", 2))
    sql = """
        WITH tail AS (
            SELECT chamber_id, id, is_reference_suspect
              FROM tttm_comparisons
             WHERE id > (SELECT COALESCE(MAX(id), 0) FROM tttm_comparisons) - %s
        ), last_false AS (
            SELECT chamber_id, MAX(id) AS f_id
              FROM tail WHERE NOT is_reference_suspect GROUP BY chamber_id
        ), runs AS (
            SELECT t.chamber_id, COUNT(*) AS open_run
              FROM tail t
              LEFT JOIN last_false f ON f.chamber_id = t.chamber_id
             WHERE t.is_reference_suspect AND t.id > COALESCE(f.f_id, 0)
             GROUP BY t.chamber_id
        )
        SELECT c.chamber_id, COALESCE(r.open_run, 0) AS open_run
          FROM (SELECT DISTINCT chamber_id FROM tail) c
          LEFT JOIN runs r ON r.chamber_id = c.chamber_id
         ORDER BY c.chamber_id
    """
    cur = _gate["conn"].cursor()
    try:
        cur.execute(sql, (scan,))
        rows = [{"chamber_id": r[0], "open_run": int(r[1]), "fired": int(r[1]) >= k}
                for r in cur.fetchall()]
    finally:
        cur.close()
        _gate["conn"].commit()
    fired = [r["chamber_id"] for r in rows if r["fired"]]
    return {
        "proposed": bool(fired),
        "lane1": {"k": k, "chambers": rows,
                  "max_open_run": max((r["open_run"] for r in rows), default=0),
                  "fired_chambers": fired},
        "lane2": {"status": "not_wired", "isolated_min": iso_min,
                  "note": "2단 챔버 격리 미구현 — 배선 전 판정 불참(실값 위장 금지)"},
        "basis": "2026-08-03 실측: 노이즈 런 <=15 / 이벤트 런 >=20 / 빈 골짜기 16~19 — K 는 B 검증 대기",
        "scan_rollups": scan,
        "ts": now_iso(),
    }


@app.get("/requalify/{incident_id}/package")
def requalify_package(incident_id: str) -> dict:
    """R9 승인 패키지 (§8-D 정본) — 대상 챔버 limit_corrections PROPOSED 수합 + settle_converged 경고.

    조립 orchestrator(PM) · 데이터 정본 B(PROPOSED) · C 무관. settle_converged=false(미수렴 폴백)면
    S7 승인 화면에 경고 배지 필수 (#53 연동 — "정착 미수렴, 승인 검토 주의"). 대표값 = 행들의 AND.

    **`release_brief` 합류 (2026-08-10 · 계약 §8-D-1 「소비」 항 이행 · #140)**: RTD 자동 정지된
    챔버의 재가동 판단 근거를 같은 패키지에 실어 S7 이 한 번에 읽게 한다. `incident_id` 1:1 이고
    **없을 수 있다**(정지가 없던 Incident) — 그때는 `null` 이며 화면은 그 절만 비운다.

    ⚠️ 없으면 **Brief 가 `release_briefs` 에 쌓이는데 화면에 영영 안 뜬다** — 적재도 로그도
    정상이라 밖에서 구별되지 않는다(계약에 "PM 배선 대기"로 남아 있던 자리를 여기서 닫는다).
    ⚠️ `release_authority` 는 **싣지 않는다** — 타입 상수(`"requal_approval_only"`)라 컬럼 자체가
    없고, 화면이 해제 권한을 표현할 수 있으면 무승인 통과 경로가 열린다(헌법 1-1 예외 4 ⓒ).
    """
    if _gate["conn"] is None:
        raise HTTPException(status_code=503, detail="DB not wired (DATABASE_URL 필요)")
    cur = _gate["conn"].cursor()
    try:
        cur.execute(
            """SELECT correction_id, sensor_id, step, center_before, center_after,
                      ucl_after, lcl_after, calc_window_n, settle_converged, chamber_id
                 FROM limit_corrections
                WHERE incident_id = %s AND status = 'PROPOSED'
                ORDER BY sensor_id, step""",
            (incident_id,))
        corrections = _rows_as_dicts(cur)
        # 해제 근거 Brief — 같은 Incident 의 최신 1건. 테이블이 없는 구 DB(마이그레이션 0014
        # 미적용)에서도 패키지 전체가 죽지 않게 독립 try 로 감싼다: 이 절이 비는 것과
        # 승인 화면이 통째로 503 이 되는 것은 무게가 다르다 (6-2 무중단).
        release_brief = None
        try:
            cur.execute(
                """SELECT report_id, readiness, summary, evidence, counter_evidence,
                          confidence, precheck_items, retrospect, scope, trigger_alert_id,
                          inhibited_at, created_at
                     FROM release_briefs
                    WHERE incident_id = %s
                    ORDER BY created_at DESC LIMIT 1""",
                (incident_id,))
            rows = _rows_as_dicts(cur)
            release_brief = rows[0] if rows else None
        except Exception as exc:  # noqa: BLE001 — UndefinedTable 포함
            log.warning(f"release_brief 조회 실패 — 그 절 없이 진행 ({type(exc).__name__}: {exc})")
            _gate["conn"].rollback()   # aborted 트랜잭션이 pool 로 돌아가지 않게 (0001 선례)
    finally:
        cur.close()
        _gate["conn"].commit()
    # settle_converged 대표값 = AND (하나라도 false면 경고). NULL(비-재수립)은 판단 제외
    flags = [c.get("settle_converged") for c in corrections if c.get("settle_converged") is not None]
    converged = all(flags) if flags else None
    return {
        "request_type": "requalify", "incident_id": incident_id,
        "chamber_id": corrections[0]["chamber_id"] if corrections else None,
        "corrections": corrections, "settle_converged": converged,
        "warning": (None if converged is not False
                    else "정착 미수렴 상태의 재수립 제안 — 승인 검토 주의 (#53)"),
        # 계약 §8-D-1. null = 이 Incident 에 RTD 정지가 없었다(정상) — 화면은 그 절만 비운다.
        "release_brief": release_brief,
    }

# ---- P6-4 원클릭 리허설 — 백엔드 스택 관리 (S11 스택 패널 소스) ----------------------
#   서비스 정의 = params.yaml stack.services (화이트리스트 — REST는 name만 받는다).
#   기동 흐름: docker compose up -d → GATEWAY(본 프로세스) → 브라우저 [서비스 모두 시작].
_stack: dict = {"runner": None}


def _stack_runner():
    """지연 생성 — params 로드 실패해도 /health 는 산다 (지연 배선 규약)."""
    if _stack["runner"] is None:
        from .stack_runner import StackRunner
        _stack["runner"] = StackRunner()
    return _stack["runner"]


@app.get("/stack/status")
def stack_status() -> dict:
    """서비스 상태 목록 — S11 스택 패널 3초 폴링 소스."""
    r = _stack_runner()
    return {"services": r.status()}


@app.post("/stack/start")
def stack_start(body: dict = Body(default={})) -> dict:
    """서비스 기동 — body.name 지정 시 1개, 생략 시 enabled 전체 (registered 순서)."""
    r = _stack_runner()
    try:
        return {"services": r.start((body or {}).get("name"))}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=f"미등록 서비스: {e} (params stack.services 참조)")


@app.post("/stack/stop")
def stack_stop(body: dict = Body(default={})) -> dict:
    """서비스 정지 — body.name 지정 시 1개, 생략 시 전체."""
    r = _stack_runner()
    try:
        return {"services": r.stop((body or {}).get("name"))}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=f"미등록 서비스: {e}")


@app.get("/stack/logs/{name}")
def stack_logs(name: str, n: int = 120) -> dict:
    """서비스 로그 꼬리 — 링버퍼 (new_console 서비스는 빈 목록: 로그는 그 창에)."""
    r = _stack_runner()
    try:
        return {"name": name, "lines": r.logs(name, n)}
    except KeyError:
        raise HTTPException(status_code=404, detail=f"미등록 서비스: {name}")


# ---------------------------------------------------------------------------
# A26 — 프라이어 시드 (R9 "신규 기준선 수립" · 승인 1회 경유) — 2026-08-09
# 코어는 gateway/prior_seed.py (fastapi 무의존) — 여기는 라우트만.
#   GET  /prior/proposal?chamber= : 시드 제안 (S4 SYSTEM 카드 — 활성 마커 × 원장 실측 조립)
#   POST /prior/seed              : 승인 → approval_records 기록 + control/ct0/bias_<ch>.json
# "기록 없으면 쓰기 없음"(R9): 승인 행 INSERT 와 파일 쓰기를 한 트랜잭션 단위로 묶고,
# 파일이 써진 뒤에만 commit 한다 — 행만 있고 파일이 없는(또는 반대) 반쪽 상태 방지.
# 적용(mode=active)은 이 라우트 밖 — P2 게이트(Scorecard 프로브 재현) 실증 뒤에만 (CT⓪ §13).
# 파일 포맷은 #152 ct0_bias/control_io.bias_payload 와 동형 — 민지님 모듈 무접촉 (계약 동결).
# ---------------------------------------------------------------------------
from . import prior_seed as _prior_seed  # noqa: E402


@app.get("/prior/proposal")
def prior_proposal(chamber: str) -> dict:
    """시드 제안 — 자 불일치는 basisMismatch 로 노출한다 (주입 공개 원칙 — 숨김 금지)."""
    try:
        return _prior_seed.build_proposal(chamber)
    except Exception as e:                           # noqa: BLE001 — DB 미가용 등
        raise HTTPException(status_code=503, detail=f"프라이어 제안 조립 불가: {type(e).__name__}")


@app.post("/prior/seed")
def prior_seed_write(body: dict = Body(...)) -> dict:
    """승인 1회 경유 시드 쓰기 (헌법 1-1 HITL — 자동 경로 없음. R9 상한 예외의 근거가 이 승인).

    body: {chamber, approver, approver_role?, reason?, valid_from_pm_count?}
    흐름: 제안 재조립(결정 시점 실측 — stale 카드 값으로 쓰지 않는다) → approval_records
    INSERT(RETURNING id → ct_id) → bias_<chamber>.json 원자 쓰기 → commit.
    파일 쓰기 실패 시 rollback — 기록도 남지 않는다 (쓰기 없으면 기록 없음, 그 역도 같다).
    """
    chamber = str((body or {}).get("chamber") or "").strip()
    approver = str((body or {}).get("approver") or "").strip()
    if not chamber or not approver:
        raise HTTPException(status_code=400, detail="chamber·approver 필수 — 승인자 없는 시드는 없다 (R9)")
    import os as _os
    import psycopg2 as _pg
    try:
        conn = _pg.connect(_os.environ["DATABASE_URL"])  # 요청 전용 커넥션 (_gate 공유 금지 — 스레드 경합)
    except Exception as e:                           # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"DB 연결 불가: {type(e).__name__}")
    try:
        prop = _prior_seed.build_proposal(chamber, conn=conn)
        if prop.get("seedBias") is None:
            raise HTTPException(status_code=409, detail=f"시드 산출 불가: {prop.get('reason')}")
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO approval_records
                       (incident_id, request_type, status, selected_option, original_value,
                        decision_reason, approver, approver_role, decided_at)
                   VALUES (%s, 'prior_seed', 'APPROVED', 'seed', %s::jsonb, %s, %s, %s, NOW())
                   RETURNING id""",
                (prop.get("incidentId") or prop["transitionId"],
                 json.dumps(prop, ensure_ascii=False, default=str),
                 (body or {}).get("reason") or prop.get("basisNote"),
                 approver, (body or {}).get("approver_role")))
            approval_id = f"APR-PRS-{cur.fetchone()[0]}"
        payload = _prior_seed.seed_payload(
            chamber, bias=prop["seedBias"], approval_id=approval_id,
            marker_version=prop["marker"], basis=prop["basis"], delta=prop["delta"],
            valid_from_pm_count=int((body or {}).get("valid_from_pm_count") or 0),
            tau_days=prop["template"]["tauDays"], amplitude=prop["template"]["amplitude"],
            ledger_ref=prop.get("sourceRef"), note=prop.get("basisNote"))
        path = _prior_seed.write_seed(payload)
        conn.commit()                                # 파일이 써진 뒤에만 기록 확정
    except HTTPException:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    except Exception as e:                           # noqa: BLE001
        try:
            conn.rollback()
        except Exception:
            pass
        raise HTTPException(status_code=500, detail=f"시드 쓰기 실패: {type(e).__name__}")
    finally:
        conn.close()
    log.info("🌱 프라이어 시드 승인·쓰기 — %s bias=%s %s (승인 %s)",
             chamber, payload["bias"], approval_id, approver)
    return {"chamber": chamber, "approval_id": approval_id, "bias": payload["bias"],
            "file": str(path), "status": "SEED", "mode": "off", "estimate": True,
            "basisMismatch": prop.get("basisMismatch"), "guard": prop.get("guard")}
