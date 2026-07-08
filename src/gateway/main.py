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
from fastapi import FastAPI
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
