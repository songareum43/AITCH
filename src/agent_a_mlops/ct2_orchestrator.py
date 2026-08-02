# -*- coding: utf-8 -*-
"""CT²(AE) 오케스트레이터 — ChamberRequalified 하류 자동 생성·검증·배포 코어 (배선 설계 v2 §1).

역할: `fdc.agent`에서 ChamberRequalified(§8-C)를 구독해 가드를 평가하고,
  · dry-run(기본, `ct.ct2_auto_generate: false`): 후보 감지 리포트 + `ct_decisions` 기록만
  · auto(true): 학습셋 조립(scripts/ct2_assemble_trainset.py) → retrain 서브프로세스(본선 격리)
    → challenger 번들(미배포) → **자동 검증 게이트**(ae_pipeline.validate_bundle)
    → PASS면 `ct2_auto_promote` 에 따라 자동 promote 또는 파생 thread 승인 오픈 /
      FAIL이면 BLOCKED (보존·미배포, 승인 요청도 열지 않음)

소유·리뷰: 본 파일은 src/agent_a_mlops/ (A 소유) — PM 대행 구현, **A 리뷰 필수** (헌법 3-1).
승인·promote 오픈은 subprocess 경계로만 호출한다 (orchestrator 직접 import 금지 — 소유권
경계 유지. `approval_records`·promote 신호 write 는 전부 PM 소유 모듈에 남는다).

헌법 정합:
  3-3 ② — 생성 자동(조건 ⓐ~ⓔ). `ct2_auto_generate` 기본 false.
  3-3 ③ (2026-07-30) — 배포는 **자동 검증 게이트 전 항목 PASS**가 선행 조건. 게이트 항목·
        임계의 단일 소스는 `ae_pipeline/validate_bundle.py` + `ct.ct2_gate_*` (본 파일 아님).
  1-4 — 파생 thread(<incident_id>-CT2)는 게이트 FAIL 후 **수동 재요청** 및 `auto_promote=false`
        구간의 PASS 회귀용. 동일 Incident pending 체크는 ct2_deploy_approval 쪽 멱등이 담당.
  6-1 — 값은 config/params.yaml `ct.*`. 6-2 — 역직렬화 실패 skip+로그, graceful shutdown.

가드 (설계 D2·D8, 순서대로 — 첫 실패 사유를 ct_decisions에 기록):
  g1 auto_generate off        → DRYRUN (기록 후 종료 — 후보 감지 리포트)
  g2 멱등 (ct_id 기존 존재)    → skip (재수신 — §8-C 멱등 키 incident_id)
  g3 R9 승인 실존              → consent 승계 v1 (Brief `ct2_consent` 필드는 §8-D 확장 후속)
  g4 converged                → limit_corrections.settle_converged AND — False/조회불가 = 미생성
  g5 retrain_cmd·validate_cmd 미등재 → IFACE_WAIT (게이트 없이 배포 금지 — 3-3 ③ ⓑ)

⚠️ retrain·validate 서브프로세스는 인터랙티브 콘솔 계열에서 실행할 것 — Windows WDAC가
   detached 프로세스의 torch DLL을 차단한 실측 사고 있음 (docs/adr/TSR-0001).
"""

from __future__ import annotations

import json
import logging
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOPIC_IN = "fdc.agent"
CONSUMER_GROUP = "consumer-group-ct2-orchestrator"          # 6-4 케밥 표기
EVENT_TYPE = "ChamberRequalified"                            # §8-C — 타 이벤트는 skip (필터 관례)
# 번들 폴더명은 `approval_records.selected_option`·`ct_decisions.model_version_after`
# (둘 다 VARCHAR(32), db/init.sql)에 그대로 들어간다. 초과하면 감사 행 INSERT 가
# DataError 로 죽는데, 그 시점은 커밋 이후·신호 드롭 이전이라 반쪽 상태가 된다.
BUNDLE_NAME_MAX = 32
VALIDATION_REPORT_NAME = "validation.json"                   # = validate_bundle.VALIDATION_REPORT
#   (프로세스 경계라 import 하지 않는다 — 값 규약만 계약 §8-E 로 고정)
ASSEMBLE_TIMEOUT_SEC = 600
RETRAIN_TIMEOUT_SEC = 7200
VALIDATE_TIMEOUT_SEC = 1800
APPROVAL_TIMEOUT_SEC = 120
# 처리 상한(조립+학습+검증+승인) + 10분 여유 — 블로킹 중 max.poll.interval 초과 리밸런스 방지 (WP-B1)
MAX_POLL_INTERVAL_MS = (ASSEMBLE_TIMEOUT_SEC + RETRAIN_TIMEOUT_SEC
                        + VALIDATE_TIMEOUT_SEC + APPROVAL_TIMEOUT_SEC + 600) * 1000
# handle_event 실패 후 seek 되감기 재시도 간 대기 (H1). DB 다운 등 일시 장애에서 바쁜 루프를
# 막는다. 기본값이며 `ct.ct2_retry_backoff_sec` 로 override (6-1).
RETRY_BACKOFF_SEC_DEFAULT = 30.0
RETRY_BACKOFF_SEC = RETRY_BACKOFF_SEC_DEFAULT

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

    3-3② ⓒ '매 실행 기록'의 구현. retrain_status ≤16자 (계약 §8-E 목록이 정본):
    DRYRUN/SKIP/GATED/IFACE_WAIT/FAILED/BLOCKED/RUNNING/SHADOW/AUTO_PROMOTED/PROMOTED/REJECTED.
    ※ 최장값 'AUTO_PROMOTED' = 13자 — VARCHAR(16) 한계 내 (db/init.sql).

    dry-run(auto_generate=false) 경로 전용 — auto 경로는 claim_running/finalize_decision을
    쓴다 (멱등 창을 '이벤트 수신 시점'으로 좁히기 위해 — WP-B1).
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


def claim_running(conn, ct_id: str, qual_id: str | None = None) -> bool:
    """RUNNING 행 원자 선점 (auto 경로 g2 — WP-B1). 새로 만들었으면 True, 이미 있으면 False.

    멱등 창을 **이벤트 수신 시점**으로 좁힌다: 이 행을 심는 순간부터, retrain(최대 2h)이
    도는 동안 같은 이벤트가 재전달돼도 기존 행을 보고 skip 한다. 구 g2(run_generation
    완료 후 SELECT)는 학습 중 재전달에 이중 생성 여지가 있었다.

    ON CONFLICT rowcount가 스모크에서 불신 관측되어(record_decision 주석) 명시 SELECT로
    승패를 판정한다. DB 최종 방어선은 B7 유니크 인덱스(마이그레이션 별도, 미적용).
    """
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM ct_decisions WHERE ct_id=%s", (ct_id,))
        if cur.fetchone() is not None:
            return False                              # 이미 처리 중/완료 — 재전달 skip
        cur.execute(
            """INSERT INTO ct_decisions
                   (ct_id, ct_type, trigger_reason, qual_id, retrain_status)
               VALUES (%s, 'ct2_ae', 'chamber_requalified', %s, 'RUNNING')
               ON CONFLICT (ct_id) DO NOTHING""",
            (ct_id, qual_id))
    conn.commit()
    return True


def finalize_decision(conn, ct_id: str, status: str, after: str | None = None,
                      reason: str | None = None) -> bool:
    """선점한 RUNNING 행을 종결 상태로 전이 (auto 경로 — WP-B1).

    `model_version_after`·`trigger_reason`은 값이 있을 때만 덮어쓴다(COALESCE). 0행이면
    경고한다 — RUNNING 선점 없이 불렸다는 뜻이라 로직 오류 신호다.
    """
    with conn.cursor() as cur:
        cur.execute(
            """UPDATE ct_decisions
                  SET retrain_status=%s,
                      model_version_after=COALESCE(%s, model_version_after),
                      trigger_reason=COALESCE(%s, trigger_reason)
                WHERE ct_id=%s""",
            (status, after, reason[:64] if reason else None, ct_id))
        hit = cur.rowcount > 0
    conn.commit()
    if not hit:
        log.warning("finalize 0행 (ct_id=%s, status=%s) — RUNNING 선점이 선행되지 않음", ct_id, status)
    return hit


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


def _render_cmd(tpl: str, **kw) -> list[str]:
    """config 명령 템플릿 → argv. `python` 선두 토큰은 현재 인터프리터로 치환.

    이유: 오케스트레이터가 venv 안에서 돌 때 PATH 의 `python` 이 다른 해석기일 수 있다
    (torch 미설치 → 학습이 조용히 실패). sys.executable 로 고정한다.
    """
    argv = [c.format(**kw) for c in tpl.split()]
    if argv and argv[0] in ("python", "python3", "py"):
        argv[0] = sys.executable
    return argv


def run_generation(evt: dict, p: dict) -> tuple[str, str, str | None]:
    """auto 경로 — 조립 → retrain → **검증 게이트** → (자동 promote | 승인 오픈).

    Returns:
        (status, detail, bundle_name) — bundle_name 은 번들이 만들어진 뒤의 단계에서만
        채워진다. handle_event가 RUNNING 행을 선점해 두므로 자동 promote 경로의
        mark_ct_decision UPDATE는 그 행을 맞춘다(1행). 호출자는 이 값을
        `finalize_decision(after=...)`로 재확인해 `model_version_after`를 확정한다.

    각 단계는 subprocess (본선인 이 컨슈머 루프를 학습이 막지 않도록 — 여기서는
    순차 대기하되, 이 프로세스 자체가 판정 본선이 아니므로 M8 무관. A 리뷰 포인트)

    게이트 (헌법 3-3 ③ ⓑ · 2026-07-30): validate_bundle 이 **유일한 문지기**다.
      FAIL(rc=2) → BLOCKED. challenger 보존·미배포, 승인 요청도 열지 않는다
                   (게이트 FAIL 상태의 파생 thread 자동 오픈 금지 — 1-4 역할 조정).
                   재요청 발의는 사람.
      PASS(rc=0) → `ct2_auto_promote` 에 따라 자동 promote(AUTO_PROMOTED) 또는
                   파생 thread 승인 오픈(SHADOW — 차단기 모드).
      실행오류(rc=1) → FAILED (판정 불가를 PASS 로 오해하지 않는다).
    """
    inc, ch = evt["incident_id"], evt["chamber_id"]
    until = evt.get("requalified_at") or datetime.now(timezone.utc).isoformat()
    hours = float(p.get("ct2_backfill_hours", 24))           # D10 근사 창 — 실측 후 조정
    since = (datetime.fromisoformat(until.replace("Z", "+00:00"))
             - timedelta(hours=hours)).isoformat()
    # 번들명 길이는 **가장 먼저** 본다 — 설정 문제이므로 되감기·학습을 태우기 전에
    # 실패시켜야 하고, "GATED"(표본 대기)로 잘못 보고되면 원인 오진을 유발한다.
    bundle_name = f"ae_ct2_{ch}_{datetime.now():%Y%m%d_%H%M%S}"
    if len(bundle_name) > BUNDLE_NAME_MAX:                    # DB 컬럼 폭 선제 검사
        return "FAILED", (f"번들명 {len(bundle_name)}자 > {BUNDLE_NAME_MAX} — "
                          f"chamber_id '{ch}' 가 길어 감사 컬럼에 안 들어간다. "
                          "명명 규칙 재설계 필요 (WP-5 챔버 스코프와 함께)"), None

    # 설정 미비(retrain·validate 명령)는 **되감기·학습 전에** 실패시킨다 (WP-B3 — 구현이
    # 2단계로 흩어져 있던 g5를 한 곳으로 호이스트). 게이트 없이는 배포 불가이므로 게이트
    # 명령이 없으면 학습 자체를 시작하지 않는다.
    retrain_tpl = p.get("ct2_retrain_cmd")
    validate_tpl = p.get("ct2_validate_cmd")
    missing = [k for k, v in (("ct2_retrain_cmd", retrain_tpl),
                              ("ct2_validate_cmd", validate_tpl)) if not v]
    if missing:
        return ("IFACE_WAIT",
                f"{', '.join(missing)} 미등재 — 게이트 없이 배포 금지 (3-3 ③ ⓑ)", None)

    out_dir = REPO_ROOT / "Data" / "ct2"
    limits_json = out_dir / f"firm_limits_{ch}.json"          # B firm 한계 덤프 (배선 확정 항목)
    if not limits_json.exists():
        return "GATED", f"firm limits 파일 없음: {limits_json.name} (소급 필터 입력 — 스모크 절차 참조)", None

    asm = [sys.executable, str(REPO_ROOT / "scripts" / "ct2_assemble_trainset.py"),
           "--from-kafka", "--bootstrap", os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092"),
           "--chamber", ch, "--since", since, "--until", until,
           "--limits-json", str(limits_json), "--out", str(out_dir)]
    r = subprocess.run(asm, capture_output=True, text=True, timeout=ASSEMBLE_TIMEOUT_SEC)
    if r.returncode == 2:
        return "GATED", "표본 게이트 미달 — 전방 연장 적재 대기 (만료 = 다음 요란 PM, D7)", None
    if r.returncode != 0:
        return "FAILED", f"조립 실패 rc={r.returncode}: {(r.stderr or '')[-300:]}", None
    produced = sorted(out_dir.glob(f"ct2_trainset_{ch}_*.csv"))
    if not produced:                                          # rc=0 인데 산출물 없음
        return "FAILED", (f"조립 rc=0 이지만 산출 CSV 없음 (glob ct2_trainset_{ch}_*.csv). "
                          "조립 스크립트 출력 경로를 확인하세요"), None
    trainset = produced[-1]

    cwd = REPO_ROOT / p.get("ct2_cmd_cwd", "src/agent_a_mlops/Autoencoder")
    bundle_out = REPO_ROOT / "models" / "anomaly_ae" / bundle_name
    report = bundle_out / VALIDATION_REPORT_NAME
    cmd = _render_cmd(retrain_tpl, data=trainset, out=bundle_out, bundle=bundle_out)
    r2 = subprocess.run(cmd, capture_output=True, text=True,
                        timeout=RETRAIN_TIMEOUT_SEC, cwd=cwd)          # TSR-0001
    if r2.returncode != 0:
        return "FAILED", f"retrain 실패 rc={r2.returncode}: {(r2.stderr or '')[-300:]}", None

    # ── 자동 검증 게이트 (WP-2, 명령 존재는 함수 첫머리 WP-B3에서 확인 완료) ──────
    # `out` 은 **파일** 경로다 (validate_bundle 이 write_text 한다) — 폴더를 넘기면
    # 템플릿에 {out} 이 등장하는 순간 IsADirectoryError 로 전 건이 FAILED 가 된다.
    vcmd = _render_cmd(validate_tpl, bundle=bundle_out, data=trainset, out=report)
    r3 = subprocess.run(vcmd, capture_output=True, text=True,
                        timeout=VALIDATE_TIMEOUT_SEC, cwd=cwd)
    if r3.returncode == 2:
        log.error("게이트 FAIL — 배포 봉인. incident=%s bundle=%s report=%s "
                  "(알림 채널은 WP-3 — 현재는 로그 + ct_decisions(BLOCKED))",
                  inc, bundle_name, report)
        return "BLOCKED", (f"게이트 FAIL — challenger 보존·미배포 ({bundle_name}). "
                           f"리포트={report}. 재요청 발의는 엔지니어(1-4 역할 조정)"), bundle_name
    if r3.returncode != 0:
        return ("FAILED", f"게이트 실행 오류 rc={r3.returncode}: {(r3.stderr or '')[-300:]}",
                bundle_name)

    # ── PASS 경로 — 자동 promote 또는 승인 회귀 (헌법 3-3 ③) ────────────────
    auto = bool(p.get("ct2_auto_promote", False))
    opener = [sys.executable, "-m", "src.orchestrator.ct2_deploy_approval", inc,
              "--bundle", str(bundle_out), "--report", str(report)]
    if auto:
        opener.append("--auto-promote")
    r4 = subprocess.run(opener, capture_output=True, text=True,
                        timeout=APPROVAL_TIMEOUT_SEC, cwd=REPO_ROOT)
    if r4.returncode != 0:
        verb = "자동 promote" if auto else "승인 오픈"
        return "FAILED", f"{verb} 실패: {(r4.stderr or '')[-300:]}", bundle_name
    if auto:
        return "AUTO_PROMOTED", (f"게이트 PASS → 자동 배포 {bundle_name} "
                                 f"(리로드 신호 드롭 · 리포트={report})"), bundle_name
    return "SHADOW", (f"게이트 PASS → 배포 승인 PENDING (파생 thread, "
                      f"ct2_auto_promote=false 회귀) challenger={bundle_name}"), bundle_name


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
        if not claim_running(conn, cid, evt.get("qual_id")):     # g2 — RUNNING 원자 선점
            log.info("멱등 skip %s (이미 처리 중/완료)", cid)
            return
        # ── 선점 이후: 어떤 실패든 RUNNING을 종결 상태로 남긴다 (claim 불변식 = 항상 terminal).
        #    이 블록이 통째로 예외를 낼 경우(g3/g4/finalize의 DB 오류 등), 아래 except가
        #    FAILED로 종결을 시도하고 재-raise한다 → main이 커밋 보류(재처리) → 재처리 시
        #    g2가 이 행(FAILED)을 보고 skip → 커밋. '기록 없이 사라짐'이 구조적으로 불가능.
        try:
            if not guard_r9_approved(conn, inc):             # g3
                finalize_decision(conn, cid, "SKIP",
                                  reason="chamber_requalified/r9_consent_missing")
                return
            conv = guard_converged(conn, inc)                # g4
            if conv is not True and p.get("ct2_require_converged", True):
                suffix = "converged_false" if conv is False else "converged_unknown"
                finalize_decision(conn, cid, "SKIP", reason=f"chamber_requalified/{suffix}")
                log.info("미수렴/조회불가 → 생성 금지·에스컬레이션 (3-3② ⓐ): %s", inc)
                return
            try:
                status, detail, bundle_name = run_generation(evt, p)     # g5 포함
            except Exception as e:                                       # noqa: BLE001
                log.exception("CT² 생성 중 예외 — FAILED 로 기록: %s", inc)
                status, detail, bundle_name = "FAILED", f"예외: {e}", None
            # auto promote 경로는 이 UPDATE 전에 ct2_deploy_approval의 mark_ct_decision이
            # 같은 RUNNING 행을 AUTO_PROMOTED+번들명으로 이미 전이한다. 여기 finalize는
            # 동일 값 재확인(COALESCE로 번들명 보존) + trigger_reason 분류자 병기(B9).
            suffix = "" if status in ("AUTO_PROMOTED", "SHADOW") else f"/{status.lower()}"
            finalize_decision(conn, cid, status, after=bundle_name,
                              reason=f"chamber_requalified{suffix}")
            log.info("CT² %s → %s: %s", inc, status, detail)
        except Exception:                                    # g3/g4/finalize 자체 실패
            log.exception("post-claim 처리 실패 — FAILED 종결 시도 후 재처리: %s", inc)
            try:
                finalize_decision(conn, cid, "FAILED", reason="chamber_requalified/handler_error")
            except Exception:                                # noqa: BLE001 — DB 다운 등
                log.error("FAILED 종결마저 실패 — RUNNING 잔류 가능 (DB 확인 필요): %s", cid)
            raise                                            # main 커밋 보류 → 재처리
    finally:
        conn.close()


def _shutdown(signum, frame):
    """SIGINT/SIGTERM graceful (6-2)."""
    global running
    running = False
    log.info("종료 신호 %s", signum)


def main() -> None:
    """구독 루프 — ChamberRequalified 외 이벤트는 event_type 필터로 skip (§8-B 관례).

    커밋 전략 (WP-B1 — 헌법 7장 '장시간 subprocess consumer'): **수동 커밋**이다.
      · `enable.auto.commit=False` — retrain(최대 2h) 중 크래시해도 offset이 앞서가지 않는다.
      · 처리 성공(handle_event 정상 반환) 후에만 커밋. handle_event는 RUNNING 선점 + 종결
        기록을 내부에서 하므로 '커밋만 나가고 기록 없음'이 구조적으로 불가능하다.
      · 우리 이벤트가 아니거나 파싱 불능(poison)이면 커밋해 offset을 전진 (재처리 무의미).
      · handle_event가 예외(DB 장애 등 일시적)면 **커밋 안 함** → 재기동 시 재처리 (그때
        RUNNING 선점이 이미 있으면 g2 skip → 무한 재시도 방지).
      · `max.poll.interval.ms`를 처리 상한 이상으로 확대 — 블로킹 중 그룹 리밸런스 소음 방지.
    """
    from confluent_kafka import Consumer
    global RETRY_BACKOFF_SEC
    p = _params()
    try:                                                 # 6-1 — 매직넘버는 params 경유
        RETRY_BACKOFF_SEC = float(p.get("ct2_retry_backoff_sec", RETRY_BACKOFF_SEC_DEFAULT))
    except (TypeError, ValueError):
        log.warning("ct2_retry_backoff_sec 수치 아님 → 기본 %ss", RETRY_BACKOFF_SEC_DEFAULT)
        RETRY_BACKOFF_SEC = RETRY_BACKOFF_SEC_DEFAULT
    c = Consumer({"bootstrap.servers": os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092"),
                  "group.id": CONSUMER_GROUP, "auto.offset.reset": "latest",
                  "enable.auto.commit": False,
                  "max.poll.interval.ms": MAX_POLL_INTERVAL_MS})
    c.subscribe([TOPIC_IN])
    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    log.info("구독 시작: %s (auto_generate=%s → %s 모드, 수동 커밋)", TOPIC_IN,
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
            try:
                evt = json.loads(msg.value().decode("utf-8"))
                if not isinstance(evt, dict):                # §7 — json.loads 성공 ≠ dict
                    raise ValueError(f"이벤트가 객체 아님: {type(evt).__name__}")
            except Exception as e:                           # 6-2 — poison: 로그 + offset 전진
                log.warning("역직렬화 실패 skip(커밋): %s", e)
                c.commit(msg, asynchronous=False)
                continue
            if evt.get("event_type") != EVENT_TYPE:          # 우리 이벤트 아님 → 전진
                c.commit(msg, asynchronous=False)
                continue
            try:
                handle_event(evt, p)
                c.commit(msg, asynchronous=False)            # 처리 성공 후에만 커밋
            except Exception as e:                           # 일시 장애 → seek 되감기 후 재시도
                # ★커밋 보류만으로는 부족하다: confluent-kafka는 poll 직후 **인메모리
                # position이 전진**하므로 seek 없이는 같은 메시지가 다시 오지 않는다. 게다가
                # `fdc.agent`에는 타 event_type도 흐르므로, 실패한 offset N 직후의 다른
                # 이벤트(N+1)가 위에서 정상 커밋되며 **N을 지나쳐** 영구 유실된다
                # (pre-claim 실패면 ct_decisions 행조차 없어 무기록 유실 — 헌법 7장 자기 위반).
                # 그래서 실패 offset으로 되감고 backoff 후 재시도한다.
                # 무한 재시도 방지: g2(claim_running) 선점 행이 남아 있으면 재처리가 skip으로
                # 끝나고 그 경로는 정상 커밋된다. pre-claim 실패(DB 다운)는 복구까지 되감기가
                # 유지되므로 유실이 없다 — 의도된 정지(fail-stop).
                log.exception("handle_event 실패 — offset %s seek 되감기 후 재시도: %s",
                              msg.offset(), e)
                try:
                    from confluent_kafka import TopicPartition
                    c.seek(TopicPartition(msg.topic(), msg.partition(), msg.offset()))
                except Exception as se:                      # noqa: BLE001 — 되감기 자체 실패
                    log.error("seek 실패 — 이 이벤트는 재기동 시 재처리 필요 "
                              "(offset=%s): %s", msg.offset(), se)
                time.sleep(RETRY_BACKOFF_SEC)
    finally:
        c.close()
        log.info("종료 완료")


if __name__ == "__main__":
    main()
