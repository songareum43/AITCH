# -*- coding: utf-8 -*-
"""CT²(AE) 배포 승인 — 파생 thread 미니 그래프 (배선 설계 v1 D3·D4, 2026-07-29).

왜 별도 그래프인가: 본편 Incident 그래프(approval_graph)는 R9 종결에서 END에 도달했고,
종결 thread의 연장·재invoke는 불가/복잡 판정(C 확인 7/29). CT² 배포 승인은 **모델 게이트
승인**으로 분류해 파생 thread(`<incident_id>-CT2`)에서 **새 그래프를 일반 invoke** 한다
(헌법 1-4 개정 각주). 감사 정본은 `approval_records`(incident_id 참조 — 1-1).

구조:  gate(PENDING 오픈+interrupt) ──approve──▶ promote(신호 파일+기록) ─▶ END
                                    └─reject───▶ reject(보존·미배포 기록) ─▶ END
  · PENDING 오픈은 **Incident 기준 동시 1건 체크** 포함 (파생이어도 원 incident_id로 검사).
  · 본편 store.open_pending과 달리 **incidents.lifecycle을 건드리지 않는다** — 종결된
    Incident를 되살리면 P6-1 lifecycle 상태기계·사이클 정의(종결=R9 완료)와 충돌하므로.
  · promote = 배포 "실행"이 아니라 **관리형 리로드 신호** 드롭(`control/ct2/promote_*.json`)
    — consumer가 신호를 보고 스스로 번들 재적재+DriftTracker 리셋 (InjectControl 패턴).
  · modify는 불허 (번들은 수정 대상이 아님 — approve/reject 2지선다. gateway에서 400).

CLI (오케스트레이터가 subprocess로 호출 — 소유권 경계):
    python -m src.orchestrator.ct2_deploy_approval INC-... --bundle models/anomaly_ae/ae_ct2_... \
        --report Data/ct2/ct2_trainset_....meta.json
resume은 gateway `POST /approvals/{incident_id}` — pending row의 request_type='ct2_deploy'를
보고 ct2 그래프 + thread `<incident_id>-CT2`로 라우팅한다 (main.py 패치 참조).
"""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, TypedDict

REPO_ROOT = Path(__file__).resolve().parents[2]
REQUEST_TYPE = "ct2_deploy"
PROMOTE_DIR = REPO_ROOT / "control" / "ct2"                  # consumer 리로드 신호 채널
THREAD_SUFFIX = "-CT2"                                       # 파생 thread 규약 (1-4 개정)

log = logging.getLogger("ct2_deploy_approval")


class Ct2State(TypedDict, total=False):
    """파생 thread 상태 — 체크포인터 저장 대상 (thread_id=<incident_id>-CT2)."""
    incident_id: str
    bundle: str
    report: dict
    decision: Optional[str]
    reason: Optional[str]
    approver: Optional[str]


def thread_id_for(incident_id: str) -> str:
    """파생 thread ID (1-4 개정 규약의 단일 소스)."""
    return incident_id + THREAD_SUFFIX


def ct_id_for(incident_id: str) -> str:
    """ct_decisions 연동 키 — agent_a ct2_orchestrator.ct_id_for와 동일 규약 (중복 정의는
    소유권 경계상 의도적: 프로세스 간 import 없음. 값 규약만 계약 §8-E로 고정)."""
    return f"CT-{incident_id[4:]}-AE" if incident_id.startswith("INC-") else f"CT-{incident_id}-AE"


# ── DB 헬퍼 (pool 주입 — 본편 ApprovalStore 미사용: lifecycle 무접촉 원칙) ────────

def open_ct2_pending(conn, incident_id: str, bundle: str, report: dict) -> bool:
    """PENDING 오픈 (멱등 + Incident 기준 동시 1건). incidents.lifecycle 무접촉."""
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM approval_records WHERE incident_id=%s AND status='PENDING'",
                    (incident_id,))
        if cur.fetchone():
            return False                                     # 동시 pending 1건 (Incident 기준)
        cur.execute(
            """INSERT INTO approval_records
                   (incident_id, request_type, status, selected_option, original_value)
               VALUES (%s, %s, 'PENDING', %s, %s::jsonb)""",
            (incident_id, REQUEST_TYPE, Path(bundle).name,
             json.dumps({"bundle": bundle, "report": report}, ensure_ascii=False)))
    conn.commit()
    return True


def close_ct2_pending(conn, incident_id: str, status: str, reason: Optional[str],
                      approver: Optional[str], role: Optional[str]) -> bool:
    """PENDING → Approved/Rejected (ct2_deploy 행 한정, 멱등 가드)."""
    with conn.cursor() as cur:
        cur.execute(
            """UPDATE approval_records
                  SET status=%s, decision_reason=%s, approver=%s, approver_role=%s,
                      decided_at=NOW()
                WHERE incident_id=%s AND request_type=%s AND status='PENDING'""",
            (status, reason, approver, role, incident_id, REQUEST_TYPE))
        won = cur.rowcount > 0
    conn.commit()
    return won


def mark_ct_decision(conn, incident_id: str, status: str, bundle: Optional[str]) -> None:
    """ct_decisions 상태 전이 (PROMOTED/REJECTED — 3-3② ⓒ 기록)."""
    with conn.cursor() as cur:
        cur.execute(
            """UPDATE ct_decisions SET retrain_status=%s, model_version_after=%s
                WHERE ct_id=%s""",
            (status, Path(bundle).name if bundle else None, ct_id_for(incident_id)))
    conn.commit()


def drop_promote_signal(incident_id: str, bundle: str) -> Path:
    """관리형 리로드 신호 파일 드롭 — consumer가 감지해 번들 재적재+Drift 리셋."""
    PROMOTE_DIR.mkdir(parents=True, exist_ok=True)
    sig = PROMOTE_DIR / f"promote_{incident_id}.json"
    tmp = sig.with_suffix(".json.tmp")                       # 원자 교체 (부분 읽기 방지)
    tmp.write_text(json.dumps({
        "incident_id": incident_id,
        "bundle": str(Path(bundle).resolve()),           # 절대경로 — consumer cwd 무관 (스모크 교훈)
        "ct_id": ct_id_for(incident_id),
        "promoted_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
        ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, sig)
    return sig


def append_changelog(incident_id: str, bundle: str, approver: Optional[str]) -> None:
    """models/CHANGELOG.md 승격 기록 (3-3 — 실패해도 배포 흐름은 계속, 로그만)."""
    try:
        line = (f"\n- {datetime.now(timezone.utc):%Y-%m-%d} CT²(AE) promote: `{Path(bundle).name}` "
                f"— incident {incident_id}, 승인 {approver or '-'} "
                f"(파생 thread, 검증 리포트는 ct_decisions·meta.json 참조)\n")
        with open(REPO_ROOT / "models" / "CHANGELOG.md", "a", encoding="utf-8") as f:
            f.write(line)
    except Exception as e:                                   # noqa: BLE001
        log.warning("CHANGELOG 기록 실패(흐름 계속): %s", e)


# ── 그래프 ─────────────────────────────────────────────────────────────────

def build_ct2_graph(pool, checkpointer):
    """미니 그래프 컴파일 — gateway startup·CLI 공용. checkpointer는 caller 관리(본편 규약)."""
    from langgraph.graph import StateGraph, START, END       # 지연 import
    from langgraph.types import interrupt

    def _conn():
        return pool.getconn()

    def _put(c):
        pool.putconn(c)

    def gate(s: Ct2State) -> dict:
        c = _conn()
        try:
            opened = open_ct2_pending(c, s["incident_id"], s.get("bundle", ""),
                                      s.get("report", {}))
            log.info("CT² 배포 승인 %s — PENDING %s", s["incident_id"],
                     "오픈" if opened else "기존 유지(멱등)")
        finally:
            _put(c)
        rv = interrupt({"type": "approval", "incident_id": s["incident_id"],
                        "report": {"request_type": REQUEST_TYPE, "bundle": s.get("bundle"),
                                   "meta": s.get("report", {})}})
        rv = rv or {}
        return {"decision": rv.get("action"), "reason": rv.get("reason"),
                "approver": rv.get("approver")}

    def promote(s: Ct2State) -> dict:
        c = _conn()
        try:
            if close_ct2_pending(c, s["incident_id"], "Approved", s.get("reason"),
                                 s.get("approver"), None):
                mark_ct_decision(c, s["incident_id"], "PROMOTED", s.get("bundle"))
                sig = drop_promote_signal(s["incident_id"], s.get("bundle", ""))
                append_changelog(s["incident_id"], s.get("bundle", ""), s.get("approver"))
                log.info("PROMOTED %s → 리로드 신호 %s", s.get("bundle"), sig.name)
        finally:
            _put(c)
        return {}

    def reject(s: Ct2State) -> dict:
        c = _conn()
        try:
            if close_ct2_pending(c, s["incident_id"], "Rejected", s.get("reason"),
                                 s.get("approver"), None):
                mark_ct_decision(c, s["incident_id"], "REJECTED", s.get("bundle"))
                log.info("REJECTED — challenger 보존·미배포 (%s)", s.get("bundle"))
        finally:
            _put(c)
        return {}

    g = StateGraph(Ct2State)
    g.add_node("gate", gate)
    g.add_node("promote", promote)
    g.add_node("reject", reject)
    g.add_edge(START, "gate")
    g.add_conditional_edges("gate", lambda s: "promote" if s.get("decision") == "approve"
                            else "reject", {"promote": "promote", "reject": "reject"})
    g.add_edge("promote", END)
    g.add_edge("reject", END)
    return g.compile(checkpointer=checkpointer)


def main() -> None:
    """CLI — 승인 요청 오픈 (interrupt에서 멈춤 = PENDING). resume은 gateway 몫."""
    import argparse
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description="CT2 배포 승인 오픈 (파생 thread)")
    ap.add_argument("incident_id")
    ap.add_argument("--bundle", required=True, help="challenger 번들 폴더")
    ap.add_argument("--report", default=None, help="조립 meta.json (검증 리포트 소스)")
    a = ap.parse_args()
    if not a.incident_id.startswith("INC-"):
        raise SystemExit("incident_id는 INC- 형식")
    if not Path(a.bundle).exists():
        raise SystemExit(f"번들 폴더 없음: {a.bundle}")
    report: dict = {}
    if a.report and Path(a.report).exists():
        report = json.loads(Path(a.report).read_text(encoding="utf-8"))

    import psycopg2
    from psycopg2.pool import ThreadedConnectionPool
    from langgraph.checkpoint.postgres import PostgresSaver
    from dotenv import load_dotenv
    load_dotenv()
    dsn = os.environ["DATABASE_URL"]

    chk = psycopg2.connect(dsn)                              # INC 실존 가드 (7/26 사고 재발 방지)
    try:
        with chk.cursor() as cur:
            cur.execute("SELECT 1 FROM incidents WHERE incident_id=%s", (a.incident_id,))
            if cur.fetchone() is None:
                raise SystemExit(f"Incident 미존재: {a.incident_id} — 오픈하지 않음 (유령 방지)")
    finally:
        chk.close()

    pool = ThreadedConnectionPool(1, 2, dsn)
    try:
        with PostgresSaver.from_conn_string(dsn) as cp:
            cp.setup()
            app = build_ct2_graph(pool, cp)
            app.invoke({"incident_id": a.incident_id, "bundle": a.bundle, "report": report},
                       {"configurable": {"thread_id": thread_id_for(a.incident_id)}})
            print(f"PENDING 오픈: {a.incident_id} (thread={thread_id_for(a.incident_id)}) "
                  f"— resume은 POST /approvals/{a.incident_id}")
    finally:
        pool.closeall()


if __name__ == "__main__":
    main()
