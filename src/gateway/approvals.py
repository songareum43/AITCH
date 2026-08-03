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


def has_resume_point(graph_app, thread_id: str) -> bool | None:
    """이 thread에 **재개 지점이 남아 있는가** (interrupt 대기 중 = True).

    🔴 닫힌 thread(승인 완료)·미접촉 thread는 `get_state().next` 가 비어 있다. LangGraph 는
    재개 지점이 없는 thread 에 `Command(resume)` 을 보내도 **예외 없이 조용히 통과**하고
    과거 상태를 그대로 돌려준다 (C 진단 프로브 실증 — PR #71, 2026-07-30). 따라서
    예외 기반 가드(`except -> 409`)로는 못 잡는다. "에러가 안 나는 것"이 증상이다.

    조회 자체가 실패하면 None — 호출자가 판정을 보류한다 (가드가 정상 승인을 막지 않도록).
    """
    try:
        st = graph_app.get_state({"configurable": {"thread_id": thread_id}})
    except Exception:                                  # noqa: BLE001 — 판정 보류(가드 fail-open)
        return None
    return bool(getattr(st, "next", ()) or ())


def fetch_pending(conn, pending_timeout_sec: float | None = None) -> list:
    """대시보드 승인 대기 목록 — approval_records PENDING + incidents 조인 (우선순위순).

    P6-1 에이징(2026-07-28, PM 결정: **표시만·자동 조치 없음** — 1-1 HITL): 각 행에
    `age_sec`(요청 후 경과 초)와, pending_timeout_sec 주입 시 `is_aged`(초과 여부)를 동봉.
    UI(S3)가 배지로 노출 — 상태 전이·자동 escalate는 하지 않는다.
    incident_type(P6-1)도 동봉 — S3/S6 분기 소스(crazy_spot=처분 건).

    2026-07-31 추가 — 표시 정합 2종 (리허설 실측: S4 가 score 2100/1072 를 보여줌):
    · `context_score` = incident_alerts max — 화면의 score 는 이걸 쓴다. 구 폴백이던
      priority_score 는 정렬용 합성값(100 초과)이라 점수 자리에 노출되면 오독된다.
    · `brief_*` = agent_reports 최신 SUP 행 LATERAL — 경로③이 죽어 있던 구간(2026-07-31
      이전 게이트웨이 pool 빌드)의 PENDING 은 original_value 가 {} 라, 카드 제목뿐 아니라
      상세 패널(02 판정·03 옵션)도 이 동봉분으로 S4 가 Brief 를 재조립한다.
      brief_selected = supervisor_recommendation 컬럼(선택 옵션명 — verdict 아님).
    """
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT ar.incident_id, i.chamber_id, i.incident_type, ar.request_type,
                   ar.selected_option, ar.requested_at, i.priority_score, i.severity_max,
                   ar.original_value,
                   EXTRACT(EPOCH FROM (NOW() - ar.requested_at)) AS age_sec,
                   COALESCE((SELECT max(ia.context_score) FROM incident_alerts ia
                              WHERE ia.incident_id = ar.incident_id), 0) AS context_score,
                   sup.supervisor_reason         AS brief_reason,
                   sup.supervisor_recommendation AS brief_selected,
                   sup.supervisor_confidence     AS brief_confidence,
                   sup.recipe_option             AS brief_recipe_option,
                   sup.limit_option              AS brief_limit_option,
                   sup.manual_option             AS brief_manual_option,
                   sup.supervisor_verdict        AS brief_verdict,
                   sup.supervisor_evidence      AS brief_evidence,
                   sup.supervisor_counter        AS brief_counter
              FROM approval_records ar
              JOIN incidents i ON i.incident_id = ar.incident_id
              LEFT JOIN LATERAL (SELECT ar2.supervisor_reason, ar2.supervisor_recommendation,
                                        ar2.supervisor_confidence, ar2.recipe_option,
                                        ar2.limit_option, ar2.manual_option,
                                        ar2.supervisor_verdict, ar2.supervisor_evidence,
                                        ar2.supervisor_counter
                                   FROM agent_reports ar2
                                  WHERE ar2.incident_id = ar.incident_id
                                    AND ar2.report_id LIKE 'SUP-%'
                                  ORDER BY ar2.id DESC LIMIT 1) sup ON TRUE
             WHERE ar.status = 'PENDING'
             ORDER BY i.priority_score DESC NULLS LAST, ar.requested_at
            """
        )
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, row)) for row in cur.fetchall()]
    for r in rows:
        r["age_sec"] = float(r["age_sec"]) if r.get("age_sec") is not None else None
        if pending_timeout_sec is not None and r["age_sec"] is not None:
            r["is_aged"] = r["age_sec"] >= float(pending_timeout_sec)
    return rows


# APPLY_FAILED 재처리 (P6-1 — B5-1 스펙 §5-3 "재처리 규약"의 오케스트레이터 몫)
_RETRY_UPDATE_SQL = """
    UPDATE limit_corrections
       SET center_modified = COALESCE(%(center)s, center_modified),
           ucl_modified    = COALESCE(%(ucl)s,    ucl_modified),
           lcl_modified    = COALESCE(%(lcl)s,    lcl_modified),
           status = 'PROPOSED'
     WHERE correction_id = %(cid)s AND status = 'APPLY_FAILED'
 RETURNING incident_id, chamber_id, sensor_id, limit_version_before
"""


def retry_failed_correction(conn, correction_id: str, modified_value: dict,
                            approver: str, approver_role: str | None = None,
                            reason: str | None = None) -> dict | None:
    """APPLY_FAILED correction 재처리 — [*_modified 갱신 + status→PROPOSED + 감사 행] 단일 트랜잭션.

    B5-1 스펙 §5-3 규약(2026-07-24 PM 확정)의 오케스트레이터 구현: 엔지니어가 값을 재입력하면
    되돌리고, **호출자가 fdc.correction을 재발행**한다(B는 PROPOSED+*_modified를 다시 읽어
    재검증 — B 코드 무변경). 감사: approval_records에 MODIFIED 행 추가(재입력도 승인 행위 —
    헌법 1-1). 대상이 APPLY_FAILED가 아니면 None(멱등·경합 안전 — 라우트가 409로 변환).
    commit은 호출자(라우트) 몫이 아니라 여기서 즉시(conn.autocommit 아님 전제 → with conn).
    """
    mv = modified_value or {}
    bad = [k for k, v in mv.items()
           if k not in ("center", "ucl", "lcl") or isinstance(v, bool) or not isinstance(v, (int, float))]
    if bad or not mv:
        raise ValueError(f"modified_value는 {{center|ucl|lcl: 숫자}} 1개 이상: {bad or 'empty'}")
    if not approver:
        raise ValueError("approver required (감사 추적, 헌법 1-1)")
    import json                                       # 표준 lib — 감사 스냅샷 직렬화
    with conn:
        with conn.cursor() as cur:
            cur.execute(_RETRY_UPDATE_SQL, {"cid": correction_id,
                                            "center": mv.get("center"),
                                            "ucl": mv.get("ucl"), "lcl": mv.get("lcl")})
            row = cur.fetchone()
            if row is None:
                return None                            # APPLY_FAILED 아님 (이미 처리/오타)
            incident_id, chamber_id, sensor_id, ver = row
            cur.execute(
                """INSERT INTO approval_records
                       (incident_id, request_type, status, selected_option,
                        modified_value, decision_reason, approver, approver_role, decided_at)
                   VALUES (%s, 'correction', 'MODIFIED', 'limit_option', %s::jsonb, %s, %s, %s, NOW())""",
                (incident_id or correction_id, json.dumps(mv),
                 reason or f"APPLY_FAILED 재입력 ({correction_id})", approver, approver_role))
    return {"correction_id": correction_id, "incident_id": incident_id,
            "chamber_id": chamber_id, "sensor_id": sensor_id, "limit_version": ver}
