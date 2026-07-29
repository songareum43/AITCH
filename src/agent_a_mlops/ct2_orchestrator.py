# -*- coding: utf-8 -*-
"""CT²(AE) 오케스트레이터 — ChamberRequalified 하류 자동 생성 코어 (배선 설계 v1 §2).

역할: `fdc.agent`에서 ChamberRequalified(§8-C)를 구독해 가드를 평가하고,
  · dry-run(기본, `ct.ct2_auto_generate: false`): 후보 감지 리포트 + `ct_decisions` 기록만
  · auto(true): 학습셋 조립(scripts/ct2_assemble_trainset.py) → retrain 서브프로세스(본선 격리)
    → challenger 번들(미배포) → 배포 승인 오픈(src/orchestrator/ct2_deploy_approval — 파생 thread)

소유·리뷰: 본 파일은 src/agent_a_mlops/ (A 소유) — PM 대행 구현, **A 리뷰 필수** (헌법 3-1).
승인 오픈은 subprocess 경계로만 호출한다 (orchestrator 직접 import 금지 — 소유권 경계 유지).

헌법 정합:
  1-1/3-3② 개정안 — 생성 자동(조건 ⓐ~ⓔ)·배포는 승인 게이트. `ct2_auto_generate` 기본 false.
  1-4 — 배포 승인은 파생 thread(<incident_id>-CT2), 오픈 전 동일 Incident pending 체크는
        ct2_deploy_approval 쪽 open_pending 멱등이 담당.
  6-1 — 값은 config/params.yaml `ct.*` (아래 _P 참조). 6-2 — 역직렬화 실패 skip+로그, graceful.

가드 (설계 D2·D8, 순서대로 — 첫 실패 사유를 ct_decisions에 기록):
  g1 auto_generate off        → DRYRUN (기록 후 종료 — 후보 감지 리포트)
  g2 멱등 (ct_id 기존 존재)    → skip (재수신 — §8-C 멱등 키 incident_id)
  g3 R9 승인 실존              → consent 승계 v1 (Brief `ct2_consent` 필드는 §8-D 확장 후속)
  g4 converged                → limit_corrections.settle_converged AND — False/조회불가 = 미생성
  g5 retrain_cmd 미등재        → IFACE_WAIT (A 인터페이스 확정 대기 — 생성 불가)

⚠️ retrain 서브프로세스는 인터랙티브 콘솔 계열에서 실행할 것 — Windows WDAC가 detached
   프로세스의 torch DLL을 차단한 실측 사고 있음 (docs/adr/TSR-0001).
"""

from __future__ import annotations

import json
import logging
import os
import signal
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOPIC_IN = "fdc.agent"
CONSUMER_GROUP = "consumer-group-ct2-orchestrator"          # 6-4 케밥 표기
EVENT_TYPE = "ChamberRequalified"                            # §8-C — 타 이벤트는 skip (필터 관례)

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s [ct2-orch] %(message)s")
log = logging.getLogger("ct2_orchestrator")

running = True


def _params() -> dict:
    """config/params.yaml `ct:` 절 로드 (6-1 — 실패 시 안전 기본값: 전부 잠금)."""
    try:
        import yaml
        with open(REPO_ROOT / "config" / "params.yaml", encoding="utf-8") as f:
            return (yaml.safe_load(f) or {}).get("ct") or {}
    except Exception as e:
        log.warning("params.yaml 로드 실패 → 전 가드 잠금 기본값: %s", e)
        return {}


def _db():
    """DATABASE_URL 접속 (지연 import — dry-run 로직 테스트 시 무의존)."""
    import psycopg2
    return psycopg2.connect(os.environ["DATABASE_URL"])


def ct_id_for(incident_id: str) -> str:
    """ct_decisions.ct_id — CT 프리픽스 승계 + AE 접미 (CT①과 충돌 방지, 6-4)."""
    return f"CT-{incident_id[4:]}-AE" if incident_id.startswith("INC-") else f"CT-{incident_id}-AE"


def record_decision(conn, ct_id: str, status: str, reason: str,
                    qual_id: str | None = None, after: str | None = None) -> bool:
    """ct_decisions 기록 (멱등 — ct_id UNIQUE, 기존 행 존재 시 False).

    3-3② ⓒ '매 실행 기록'의 구현. retrain_status ≤16자: DRYRUN/SKIP/GATED/SHADOW/
    IFACE_WAIT/FAILED/PROMOTED/REJECTED.
    """
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM ct_decisions WHERE ct_id=%s", (ct_id,))
        existed = cur.fetchone() is not None          # rowcount 대신 명시 조회 — 스모크에서
        cur.execute(                                   # ON CONFLICT rowcount가 신뢰 불가로 관측됨
            """INSERT INTO ct_decisions
                   (ct_id, ct_type, trigger_reason, qual_id, retrain_status, model_version_after)
               VALUES (%s, 'ct2_ae', %s, %s, %s, %s)
               ON CONFLICT (ct_id) DO NOTHING""",
            (ct_id, reason[:64], qual_id, status, after))
    conn.commit()
    return not existed


def guard_r9_approved(conn, incident_id: str) -> bool:
    """g3 — R9(requalify) 승인 실존 = CT² 생성 동의 승계 (v1, 설계 D2)."""
    with conn.cursor() as cur:
        cur.execute("""SELECT 1 FROM approval_records
                       WHERE incident_id=%s AND request_type='requalify'
                         AND status IN ('Approved','APPROVED') LIMIT 1""", (incident_id,))
        return cur.fetchone() is not None


def guard_converged(conn, incident_id: str) -> bool | None:
    """g4 — limit_corrections.settle_converged 패키지 AND (§8-D). 조회 불가 = None(미생성)."""
    try:
        with conn.cursor() as cur:
            cur.execute("""SELECT bool_and(settle_converged) FROM limit_corrections
                           WHERE incident_id=%s AND settle_converged IS NOT NULL""",
                        (incident_id,))
            row = cur.fetchone()
            return None if row is None or row[0] is None else bool(row[0])
    except Exception as e:                                   # 컬럼/스키마 상이 → fail-safe
        log.warning("converged 조회 실패 (fail-safe 미생성): %s", e)
        return None


def run_generation(evt: dict, p: dict) -> tuple[str, str]:
    """auto 경로 — 조립 → retrain → 승인 오픈. (status, detail) 반환.

    각 단계는 subprocess (본선인 이 컨슈머 루프를 학습이 막지 않도록 — 여기서는
    순차 대기하되, 이 프로세스 자체가 판정 본선이 아니므로 M8 무관. A 리뷰 포인트)
    """
    inc, ch = evt["incident_id"], evt["chamber_id"]
    until = evt.get("requalified_at") or datetime.now(timezone.utc).isoformat()
    hours = float(p.get("ct2_backfill_hours", 24))           # D10 근사 창 — 실측 후 조정
    since = (datetime.fromisoformat(until.replace("Z", "+00:00"))
             - timedelta(hours=hours)).isoformat()
    out_dir = REPO_ROOT / "Data" / "ct2"
    limits_json = out_dir / f"firm_limits_{ch}.json"          # B firm 한계 덤프 (배선 확정 항목)
    if not limits_json.exists():
        return "GATED", f"firm limits 파일 없음: {limits_json.name} (소급 필터 입력 — 스모크 절차 참조)"

    asm = [sys.executable, str(REPO_ROOT / "scripts" / "ct2_assemble_trainset.py"),
           "--from-kafka", "--bootstrap", os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092"),
           "--chamber", ch, "--since", since, "--until", until,
           "--limits-json", str(limits_json), "--out", str(out_dir)]
    r = subprocess.run(asm, capture_output=True, text=True, timeout=600)
    if r.returncode == 2:
        return "GATED", "표본 게이트 미달 — 전방 연장 적재 대기 (만료 = 다음 요란 PM, D7)"
    if r.returncode != 0:
        return "FAILED", f"조립 실패 rc={r.returncode}: {(r.stderr or '')[-300:]}"
    trainset = sorted(out_dir.glob(f"ct2_trainset_{ch}_*.csv"))[-1]

    cmd_tpl = p.get("ct2_retrain_cmd")
    if not cmd_tpl:
        return "IFACE_WAIT", "ct.ct2_retrain_cmd 미등재 — A retrain 인터페이스 확정 대기"
    bundle_out = REPO_ROOT / "models" / "anomaly_ae" / f"ae_ct2_{ch}_{datetime.now():%Y%m%d_%H%M%S}"
    cmd = [c.format(data=trainset, out=bundle_out) for c in cmd_tpl.split()]
    r2 = subprocess.run(cmd, capture_output=True, text=True, timeout=7200)   # TSR-0001 주의
    if r2.returncode != 0:
        return "FAILED", f"retrain 실패 rc={r2.returncode}: {(r2.stderr or '')[-300:]}"

    opener = [sys.executable, "-m", "src.orchestrator.ct2_deploy_approval", inc,
              "--bundle", str(bundle_out), "--report", str(trainset) + ".meta.json"]
    r3 = subprocess.run(opener, capture_output=True, text=True, timeout=120, cwd=REPO_ROOT)
    if r3.returncode != 0:
        return "FAILED", f"승인 오픈 실패: {(r3.stderr or '')[-300:]}"
    return "SHADOW", f"challenger={bundle_out.name} — 배포 승인 PENDING (파생 thread)"


def handle_event(evt: dict, p: dict) -> None:
    """ChamberRequalified 1건 처리 — 가드 순서 g1~g5 (docstring 상단)."""
    inc = evt.get("incident_id")
    if not inc:
        log.warning("incident_id 없는 이벤트 skip")
        return
    cid = ct_id_for(inc)
    conn = _db()
    try:
        if not p.get("ct2_auto_generate", False):            # g1 — dry-run
            new = record_decision(conn, cid, "DRYRUN", "requalified_candidate",
                                  evt.get("qual_id"))
            log.info("[dry-run] CT² 후보 감지 %s (chamber=%s qual=%s) — 기록=%s",
                     inc, evt.get("chamber_id"), evt.get("qual_id"), new)
            return
        with conn.cursor() as cur:                           # g2 — 멱등
            cur.execute("SELECT retrain_status FROM ct_decisions WHERE ct_id=%s", (cid,))
            row = cur.fetchone()
        if row:
            log.info("멱등 skip %s (기존 상태=%s)", cid, row[0])
            return
        if not guard_r9_approved(conn, inc):                 # g3
            record_decision(conn, cid, "SKIP", "r9_consent_missing", evt.get("qual_id"))
            return
        conv = guard_converged(conn, inc)                    # g4
        if conv is not True and p.get("ct2_require_converged", True):
            record_decision(conn, cid, "SKIP",
                            "converged_false" if conv is False else "converged_unknown",
                            evt.get("qual_id"))
            log.info("미수렴/조회불가 → 생성 금지·에스컬레이션 (3-3② ⓐ): %s", inc)
            return
        status, detail = run_generation(evt, p)              # g5 포함
        record_decision(conn, cid, status, "chamber_requalified", evt.get("qual_id"))
        log.info("CT² %s → %s: %s", inc, status, detail)
    finally:
        conn.close()


def _shutdown(signum, frame):
    """SIGINT/SIGTERM graceful (6-2)."""
    global running
    running = False
    log.info("종료 신호 %s", signum)


def main() -> None:
    """구독 루프 — ChamberRequalified 외 이벤트는 event_type 필터로 skip (§8-B 관례)."""
    from confluent_kafka import Consumer
    p = _params()
    c = Consumer({"bootstrap.servers": os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092"),
                  "group.id": CONSUMER_GROUP, "auto.offset.reset": "latest"})
    c.subscribe([TOPIC_IN])
    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    log.info("구독 시작: %s (auto_generate=%s → %s 모드)", TOPIC_IN,
             p.get("ct2_auto_generate", False),
             "auto" if p.get("ct2_auto_generate", False) else "dry-run")
    try:
        while running:
            msg = c.poll(1.0)
            if msg is None:
                continue
            if msg.error():
                log.error("Kafka 에러: %s", msg.error())
                continue
            try:                                             # 6-2 — skip + 로그
                evt = json.loads(msg.value().decode("utf-8"))
                if evt.get("event_type") != EVENT_TYPE:
                    continue
                handle_event(evt, p)
            except Exception as e:
                log.warning("메시지 스킵: %s", e)
    finally:
        c.close()
        log.info("종료 완료")


if __name__ == "__main__":
    main()
