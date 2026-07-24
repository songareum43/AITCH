# -*- coding: utf-8 -*-
"""P4-1 승인 API 코어 (gateway) — 결정 검증 + 그래프 재개(resume) + pending 목록.

fastapi 무의존(라우트는 main.py). langgraph는 resume에서 지연 import → `validate_decision`은
무의존 단위 테스트 가능. psycopg2 conn은 주입받는다(크로스-프로세스 resume = 공유 체크포인터).

흐름: UI → POST /approvals/{incident_id} → validate_decision → resume_decision(그래프 재개)
      → approval_gate의 interrupt가 그 자리에서 이어짐 → apply/reject/escalate 노드.
"""

from ..orchestrator.approval_graph import VALID_ACTIONS   # 4액션 단일 소스(approve/modify/reject/escalate)


def validate_decision(body: dict) -> dict:
    """승인 요청 body → Command(resume) 페이로드. 잘못되면 ValueError (라우트가 400으로 변환).

    필수: action ∈ VALID_ACTIONS, approver(감사 추적·헌법 1-1). modify는 modified_value 동반.
    """
    body = body or {}
    action = body.get("action")
    if action not in VALID_ACTIONS:
        raise ValueError(f"action must be one of {sorted(VALID_ACTIONS)} (got {action!r})")
    if not body.get("approver"):
        raise ValueError("approver required (감사 추적, 헌법 1-1)")
    if action == "modify":
        mv = body.get("modified_value")
        if mv is None:
            raise ValueError("modify requires modified_value")
        if isinstance(mv, bool) or not isinstance(mv, (int, float, dict)):
            raise ValueError("modified_value는 숫자(center 절대값) 또는 {center|ucl|lcl: 숫자} (B5-1 필드규칙)")
        if isinstance(mv, dict):
            bad = [k for k, v in mv.items()
                   if k not in ("center", "ucl", "lcl") or isinstance(v, bool) or not isinstance(v, (int, float))]
            if bad:
                raise ValueError(f"modified_value 허용 키 center/ucl/lcl·값 숫자만: {bad}")
    if action == "reject" and not body.get("reason"):
        raise ValueError("reject requires reason (거부 사유 필수 — 엔지니어 주도)")
    payload = {"action": action, "approver": body.get("approver"),
               "approver_role": body.get("approver_role"), "reason": body.get("reason")}
    if action == "modify":
        payload["modified_value"] = body.get("modified_value")
    if action == "reject":
        payload["reanalyze"] = bool(body.get("reanalyze", True))   # 재분석/종료 = 엔지니어 선택
    return payload


def resume_decision(graph_app, incident_id: str, resume_payload: dict) -> dict:
    """그래프를 thread_id=incident_id로 재개(Command(resume)). 공유 체크포인터라 시작 프로세스와 달라도 OK."""
    from langgraph.types import Command                 # 지연 import
    cfg = {"configurable": {"thread_id": incident_id}}
    return graph_app.invoke(Command(resume=resume_payload), cfg)


def fetch_pending(conn) -> list:
    """대시보드 승인 대기 목록 — approval_records PENDING + incidents 조인 (우선순위순)."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT ar.incident_id, i.chamber_id, ar.request_type, ar.selected_option,
                   ar.requested_at, i.priority_score, i.severity_max,
                   ar.original_value
              FROM approval_records ar
              JOIN incidents i ON i.incident_id = ar.incident_id
             WHERE ar.status = 'PENDING'
             ORDER BY i.priority_score DESC NULLS LAST, ar.requested_at
            """
        )
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
