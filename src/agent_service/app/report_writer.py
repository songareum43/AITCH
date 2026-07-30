"""Supervisor Brief → agent_reports 적재 (계약 §5).

PM 승인 그래프와의 연결점. merge_reports(approval_graph.py) 경로③이 incident_id 로
agent_reports 의 최신 `SUP-%` 행을 읽어(fetch_bundle) 게이트로 넘긴다. 즉 **C 는 그래프를
직접 호출하지 않는다** — Brief 를 이 테이블에 써두면 PM 그래프가 알아서 집어간다(DB 경유 연결).

읽기(db.py)와 분리한다: db.py 는 "읽기 전용"으로 못박혀 있고(모듈 docstring), 적재는 성격이
다르다(쓰기·멱등·계약 §5 컬럼 매핑). 접속 정보(dsn)만 db.py 와 공유한다.

무중단 (헌법 6-2): 적재 실패는 예외를 삼키고 False + 경고. Postgres 가 없어도 리포트 생성
파이프라인은 살아야 한다 — 저장이 안 되면 그래프가 못 집어갈 뿐, alert 처리는 계속된다.

멱등 (헌법 1-2, at-least-once): report_id 는 UNIQUE 라 같은 Brief 재적재는 ON CONFLICT
DO NOTHING 으로 흡수한다. consumer 재전달·재처리에도 중복 행이 생기지 않는다.
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any, Optional

from .db import connect

if TYPE_CHECKING:
    from .schemas.report import SupervisorBrief

logger = logging.getLogger(__name__)

# fetch_bundle(supervisor_adapter) 이 읽는 순서와 정합해야 한다 — 컬럼을 * 로 긁지 않고 명시.
# agent_reports(db/init.sql): report_id UNIQUE · incident_id · chamber_id NOT NULL.
_INSERT = """
INSERT INTO agent_reports (
    report_id, incident_id, chamber_id, severity_score, suspected_root_causes,
    recipe_option, limit_option, manual_option,
    supervisor_recommendation, supervisor_reason, supervisor_confidence,
    supervisor_verdict, supervisor_evidence, supervisor_counter,
    disposition_recommendation
) VALUES (
    %(report_id)s, %(incident_id)s, %(chamber_id)s, %(severity_score)s, %(suspected_root_causes)s,
    %(recipe_option)s, %(limit_option)s, %(manual_option)s,
    %(supervisor_recommendation)s, %(supervisor_reason)s, %(supervisor_confidence)s,
    %(supervisor_verdict)s, %(supervisor_evidence)s, %(supervisor_counter)s,
    %(disposition_recommendation)s
)
ON CONFLICT (report_id) DO NOTHING
"""


def _jsonb(value: Any) -> Optional[str]:
    """dict/list → JSONB 문자열. None 은 SQL NULL 로 (빈 dict 를 만들지 않는다)."""
    return None if value is None else json.dumps(value, ensure_ascii=False)


def brief_to_row(brief: "SupervisorBrief") -> dict[str, Any]:
    """SupervisorBrief → agent_reports 행 (계약 §5 컬럼 매핑).

    fetch_bundle 이 되읽어 조립하는 형태와 정합한다:
      · parallel_options[recipe/limit/manual] → 각 *_option JSONB 컬럼
      · supervisor_recommendation.selected/reason/confidence → 개별 컬럼
      · wafer_disposition → disposition_recommendation JSONB
    """
    opts = brief.parallel_options or {}
    rec = brief.supervisor_recommendation

    def opt(name: str) -> Optional[str]:
        o = opts.get(name)
        return _jsonb(o.model_dump(mode="json")) if o is not None else None

    return {
        "report_id": brief.report_id,
        "incident_id": brief.incident_id,
        "chamber_id": brief.chamber_id,
        "severity_score": brief.context_score,
        "suspected_root_causes": _jsonb(brief.suspected_root_causes or []),
        "recipe_option": opt("recipe_option"),
        "limit_option": opt("limit_option"),
        "manual_option": opt("manual_option"),
        "supervisor_recommendation": rec.selected,
        "supervisor_reason": rec.reason,
        "supervisor_confidence": rec.confidence,
        # 2026-07-31 신설 — 종전에는 verdict·evidence·counter 가 적재에서 유실돼 S4 근거·반증이
        # 비었다 (구 주석 "verdict 는 옵션 JSONB 안에"는 오기 — 옵션 스키마에 그 필드가 없다).
        "supervisor_verdict": rec.verdict,
        "supervisor_evidence": _jsonb(list(rec.evidence or [])),
        "supervisor_counter": rec.counter_evidence,
        "disposition_recommendation": _jsonb(
            brief.wafer_disposition.model_dump(mode="json") if brief.wafer_disposition else None
        ),
    }


def save_brief(brief: "SupervisorBrief") -> bool:
    """Brief 1건을 agent_reports 에 적재. 성공/이미존재=True, 적재 실패=False (무중단).

    report_id 가 `SUP-` 로 시작해야 PM 그래프(fetch_bundle의 `report_id LIKE 'SUP-%'`)가
    집어간다 — Brief.report_id 는 SUP 접두 규칙(6-4)이라 자연히 충족된다.
    """
    row = brief_to_row(brief)
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(_INSERT, row)
            conn.commit()
    except Exception as exc:  # noqa: BLE001 — 파이프라인 생존 우선 (6-2)
        logger.warning("agent_reports 적재 실패 (스킵·무중단): report=%s: %s",
                       brief.report_id, exc)
        return False
    logger.info("agent_reports 적재: report=%s incident=%s selected=%s",
                brief.report_id, brief.incident_id, brief.supervisor_recommendation.selected)
    return True
