"""
Historical Case DB 증분 적재 (승인/반려 확정 시마다 케이스 1건씩 추가).

`qdrant_ingest.py`는 rag_kb/historical_case/historical_case.jsonl 전체를 다시 읽어 재적재하는
배치용이라, 운영 중 계속 늘어나는 실제 케이스에는 맞지 않습니다. 이 모듈은
Supervisor Agent의 ApprovalCompleted 처리 로직 등에서 승인/반려가 확정된
케이스 1건을 받아 (1) rag_kb/historical_case/historical_case.jsonl에 append하고 (2) Qdrant
(KURE-v1 + bge-m3)에 바로 upsert합니다.

Postgres의 historical_cases 테이블(db/init.sql) 기록은 이 모듈의 책임이 아닙니다 —
호출하는 쪽에서 Postgres INSERT와 함께 이 함수를 호출하세요.

사용 예:
    from src.agent_service.historical_case import add_case
    add_case({
        "case_id": "CASE-2026-07-04-001",
        "chamber_id": "E14_3",
        "equipment_id": "EQ_01",
        "nelson_rule": "N3",
        "trigger_type": "SPC_VIOLATION",
        "sensor": "C11",
        "situation": "...",
        "action_taken": "...",
        "param_delta_pct": -3.5,
        "c65_reduction_pct": 18.5,
        "success": True,
        "grounding": "실제 승인 완료 케이스 (Postgres 연동)",
        "lesson": "...",
        "source": "Supervisor Agent ApprovalCompleted",
    })
"""

import json
import logging
from pathlib import Path

from src.agent_service.vectordb import (
    EMBEDDING_MODEL_COMPARISON,
    collection_name_for,
    ensure_collection,
    get_qdrant_client,
    upsert_record,
)

log = logging.getLogger("historical-case")

COLLECTION_NAME = "historical_case"
ID_FIELD = "case_id"
JSONL_PATH = Path(__file__).resolve().parent / "rag_kb" / "historical_case" / "historical_case.jsonl"
REQUIRED_FIELDS = ("case_id", "situation", "action_taken", "lesson")


def _embed_text_builder(record: dict) -> str:
    return f"{record['situation']}\n{record['action_taken']}\n{record['lesson']}"


def _append_to_jsonl(record: dict) -> None:
    """rag_kb/historical_case/historical_case.jsonl에 케이스 1건을 추가합니다 (같은 case_id면 맨 끝에 새로 추가 — 최신 레코드가 우선).

    JSONL은 감사/재현용 기록이라 in-place 수정 대신 append-only로 유지합니다.
    Qdrant는 upsert_record가 point ID로 최신 값을 덮어쓰므로 중복 case_id가 있어도 검색 결과는 항상 최신본입니다.
    """
    JSONL_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(JSONL_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def add_case(record: dict) -> dict:
    """Historical Case 1건을 JSONL에 기록하고 Qdrant(KURE-v1 + bge-m3)에 증분 적재합니다.

    필수 필드: case_id, situation, action_taken, lesson (그 외 필드는 자유롭게 포함 가능).
    반환값: {"jsonl_path": ..., "point_ids": {model_name: point_id}}
    """
    missing = [f for f in REQUIRED_FIELDS if f not in record]
    if missing:
        raise ValueError(f"Historical Case 필수 필드 누락: {missing}")

    _append_to_jsonl(record)

    client = get_qdrant_client()
    ensure_collection(client, COLLECTION_NAME)
    point_ids = {"primary": upsert_record(client, COLLECTION_NAME, record, _embed_text_builder, ID_FIELD)}

    compare_name = collection_name_for(COLLECTION_NAME, EMBEDDING_MODEL_COMPARISON)
    ensure_collection(client, compare_name)
    point_ids["comparison"] = upsert_record(
        client, compare_name, record, _embed_text_builder, ID_FIELD, model_name=EMBEDDING_MODEL_COMPARISON
    )

    log.info(f"Historical Case 추가: {record['case_id']} (JSONL + Qdrant {len(point_ids)}개 모델)")
    return {"jsonl_path": str(JSONL_PATH), "point_ids": point_ids}
