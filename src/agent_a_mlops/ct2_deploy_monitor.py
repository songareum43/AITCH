# -*- coding: utf-8 -*-
"""ct2_deploy_monitor.py — CT²(AE) 배포 후 감시·자동 롤백 (WP-C / 헌법 3-3 ③ ⓔ).

**왜 필요한가**: 자동 검증 게이트(validate_bundle)는 배포 **전** 문지기이지만, 프로브는
합성 교란이라 실제 장비 이상과 모양이 다를 수 있다(대리 지표). 게이트를 통과한 번들이
실서빙에서 조용히 실명(失明)할 잔여 위험은 **배포 후 감시**가 갚는다. 헌법 3-3 ③ ⓓ가
`ct2_auto_promote: true`의 개통 조건 ②로 "감시·자동 롤백 실증 + Scorecard 미탐 0건"을 건
이유다 — 이 모듈이 그 실증 대상이다.

감시 2종 (설계 v2 §2 도표):
  ① **SPC↑ / AE 침묵 교차** — 창 K wafer에서 SPC(B의 Nelson 판정)가 이상을 잡았는데 같은
     wafer에서 AE가 조용(score < qual)한 비율. 새 번들이 SPC가 보는 걸 못 보면 = 미탐.
  ② **점수 분포 붕괴** — 배포 후 P95가 배포 전 대비 급락하거나 전 0 근접. 침묵화 신호.

**데이터 소스 (db/init.sql 정본 — H3 정합)**: `wafer_predictions` 단일 테이블.
  · 점수 = **`anomaly_score`** (계약 §2 `fdc.prediction` 필드명. consumer가 `ae_score`를 이
    이름으로 발행·적재한다 — `ae_score` 컬럼은 존재하지 않는다).
  · SPC 플래그 = **같은 행 `spc_flags`(JSONB)**. `spc_violations`에는 `wafer_id`가 없어
    (alert 단위) wafer 조인이 불가하다.

⚠️ **감시 ①의 현재 가동 조건 (A3-2 의존)**: `consumer.build_message`가 `spc_flags`를 아직
빈 배열로 발행한다(TODO A3-2 — Nelson 병렬 채널 미구현). 그동안 창 내 SPC 발화가 0건이라
**①은 판정 유예로 비활성**이고 ②만 유효하다. S3 개통 조건(감시 2종 실증)은 A3-2 착지 후에야
완결된다 — `_fetch_window`가 이 상태를 경고 로그로 노출한다.

발화 시 (`ct2_watch_auto_rollback: true`): **직전 정상 번들로 promote 신호 재드롭** — 배포와
같은 관리형 리로드 채널(§8-E, `control/ct2/promote_*.json`)을 재사용한다. 구 기준선 복귀 =
보수 방향이라 자동이 정당하다(헌법 3-3 ③ ⓔ). `ct_decisions(ROLLED_BACK)` + `approval_records`
(감사) + `CHANGELOG` 3중 기록. 재배포는 게이트 재통과 필수.

**소유·경계**: 본 파일은 src/agent_a_mlops/ (A 소유 — 신호 정의). promote 신호 형식은 계약
§8-E이고 그 소비자(consumer._check_ct2_promote)도 A 소유이므로, 롤백 신호를 A가 쓰는 것은
purview 내다. ct_id·신호 규약은 값 계약(§8-E)만 공유하고 orchestrator 모듈을 import하지 않는다
(프로세스 간 결합 회피 — ct2_deploy_approval과 동일 원칙).

**임계 단일 소스** = `WATCH_DEFAULTS` (아래) + `config/params.yaml` `ct.ct2_watch_*` override.
값은 REPORT_05 기반 출발값 — WP-D 스윕에서 재산정.

⚠️ **개통 전 기본 off** (`ct2_watch_enabled: false`): 감시·롤백 실증(시뮬 Scorecard 프로브
미탐 0건) 전에는 판정만 하고 자동 롤백을 실행하지 않는다. 미탐 1건 발생 시 즉시 사람
게이트로 회귀(헌법 3-3 ③ ⓓ).

실행: python -m ct2_deploy_monitor --chamber SIM_CH_1 --incident INC-... [--apply]
"""
from __future__ import annotations

import argparse
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import numpy as np

log = logging.getLogger("ct2.monitor")

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTROL_DIR = REPO_ROOT / "control" / "ct2"            # promote 신호 채널 (§8-E — consumer가 스캔)
BUNDLE_ROOT = REPO_ROOT / "models" / "anomaly_ae"
ROLLBACK_APPROVER = "ct2_deploy_monitor"               # 감사 주체 (자동 롤백)
ROLLBACK_APPROVER_ROLE = "system"
# consumer 더미 폴백 대역 (consumer.DUMMY_ANOMALY_RANGE 와 같은 값 — 프로세스 경계라 복제).
# 더미 식별은 근사일 뿐이므로 판정이 아니라 **의심 지표**로만 쓴다 (_dummy_suspect_rate).
DUMMY_ANOMALY_RANGE = (0.01, 0.15)
DUMMY_SUSPECT_WARN = 0.30                              # 이 비율 초과면 창이 더미 구간과 겹침 경고

# 임계 기본값 (params `ct.ct2_watch_*` 로 override — 6-1). 출발값 근거는 docstring.
WATCH_DEFAULTS = {
    "enabled": False,
    "window_wafers": 200,
    "min_wafers": 100,               # 창 최소 충전 — 미달이면 판정 유예 (조기 오발화 방지)
    "cross_silence_min_events": 10,  # SPC 위반 최소 건수 — 미만이면 교차 판정 불가(표본 부족)
    "cross_silence_max": 0.5,        # SPC 위반 wafer 중 AE 침묵 비율 상한 — 초과 시 미탐 발화
    "p95_drop_ratio": 0.3,           # 배포 후 P95 < 배포 전 P95 × 이 비율이면 붕괴 발화
    "p95_floor": 0.02,               # 배포 후 P95가 이 값 미만(전 0 근접)이면 붕괴 발화
    "auto_rollback": False,          # 발화 시 자동 롤백 실행 여부 (false = 발화만 기록)
}


def load_watch_params(params_path=None) -> dict:
    """`ct.ct2_watch_*` 로 WATCH_DEFAULTS override (validate_bundle.load_gate_params와 동일 패턴).

    수치 키는 float 강제(YAML 인용부호 방어), 로드 실패 시 기본값 유지(+경고).
    """
    p = dict(WATCH_DEFAULTS)
    path = Path(params_path) if params_path else REPO_ROOT / "config" / "params.yaml"
    try:
        import yaml
        with open(path, encoding="utf-8") as f:
            ct = (yaml.safe_load(f) or {}).get("ct") or {}
    except Exception as e:                                   # noqa: BLE001
        log.warning("params.yaml 로드 실패 → 감시 기본값 사용: %s", e)
        return p
    for key in WATCH_DEFAULTS:
        cfg_key = f"ct2_watch_{key}"
        if ct.get(cfg_key) is not None:
            p[key] = ct[cfg_key]
    for key in ("window_wafers", "min_wafers", "cross_silence_min_events",
                "cross_silence_max", "p95_drop_ratio", "p95_floor"):
        try:
            p[key] = float(p[key])
        except (TypeError, ValueError):
            log.warning("ct2_watch_%s 값 %r 수치 아님 → 기본값 %s", key, p[key], WATCH_DEFAULTS[key])
            p[key] = float(WATCH_DEFAULTS[key])
    # ★표본 하한 캡 — 0 이 들어오면 감시가 **조용히 죽는다** (헌법 7장 "분모가 되는
    #   baseline·임계를 검증 없이 사용"). `cross_silence_min_events: 0` 이면 SPC 발화
    #   0건일 때 표본 부족 가드(`n_spc < min_events`)를 지나쳐 `silent / n_spc` 가
    #   ZeroDivisionError 를 내고, 판정이 아니라 실행 오류(exit 1)로 끝난다 — 사람은
    #   감시가 도는 줄 안다. `min_wafers`·`window_wafers` 0 도 같은 계열(창 충전 유예가
    #   사라져 빈 창에서 오발화 / LIMIT 0 조회).
    for key in ("cross_silence_min_events", "min_wafers", "window_wafers"):
        if p[key] < 1:
            log.warning("★감시 무력화 감지 — ct2_watch_%s=%s < 1 → 1 로 캡. "
                        "임계 완화는 PM 승인 사항 (헌법 3-3 ③ ⓑ 준용).", key, p[key])
            p[key] = 1.0
    if p["cross_silence_max"] <= 0:                          # 0 이하면 rate>=0 이 항상 참 = 상시 발화
        log.warning("★감시 오발화 위험 — ct2_watch_cross_silence_max=%s ≤ 0 이면 "
                    "SPC 발화가 있는 모든 창에서 미탐으로 판정된다. 기본값 %s 로 되돌린다.",
                    p["cross_silence_max"], WATCH_DEFAULTS["cross_silence_max"])
        p["cross_silence_max"] = float(WATCH_DEFAULTS["cross_silence_max"])
    return p


# ── 감시 신호 (순수 함수 — DB·파일 무의존, 단위 테스트 대상) ──────────────────
def cross_silence(ae_scores, spc_flags, qual: float, params: dict) -> tuple[bool, dict]:
    """① SPC↑ / AE 침묵 교차. (발화, 상세) 반환.

    SPC(B Nelson)가 위반을 낸 wafer 중, 같은 wafer에서 AE가 침묵(ae_score < qual)한 비율.
    SPC 위반 건수가 `cross_silence_min_events` 이상일 때만 판정한다 — 표본이 적으면 비율이
    불안정해 오발화한다. 침묵 비율이 `cross_silence_max` 이상이면 미탐 발화.
    """
    ae = np.asarray(ae_scores, float)
    spc = np.asarray(spc_flags, bool)
    if len(ae) != len(spc):
        raise ValueError(f"ae_scores({len(ae)})·spc_flags({len(spc)}) 길이 불일치")
    n_spc = int(spc.sum())
    # `n_spc == 0` 을 **명시 조건으로** 둔다 — 호출자가 캡을 거치지 않고 params 를 직접
    # 넘기는 경로(테스트·타 모듈)에서도 0 분모가 성립하지 않게 하는 2층 방어.
    if n_spc == 0 or n_spc < params["cross_silence_min_events"]:
        return False, {"n_spc": n_spc, "silent_rate": None,
                       "note": "SPC 위반 표본 부족 — 판정 유예"}
    silent = int((spc & (ae < qual)).sum())
    rate = silent / n_spc
    return (rate >= params["cross_silence_max"],
            {"n_spc": n_spc, "silent": silent, "silent_rate": round(rate, 4),
             "qual": qual, "threshold": params["cross_silence_max"]})


def distribution_collapse(current_scores, baseline_p95, params: dict) -> tuple[bool, dict]:
    """② ae_score 분포 붕괴. (발화, 상세) 반환.

    배포 후 P95가 ⓐ 배포 전 P95 × `p95_drop_ratio` 미만(급락)이거나 ⓑ `p95_floor` 미만(전 0
    근접)이면 발화. baseline이 없으면(첫 배포) 급락 판정은 생략하고 floor만 본다.
    """
    cur = np.asarray(current_scores, float)
    cur_p95 = float(np.percentile(cur, 95)) if len(cur) else 0.0
    floor_fired = cur_p95 < params["p95_floor"]
    drop_fired = bool(baseline_p95 is not None and baseline_p95 > 0
                      and cur_p95 < baseline_p95 * params["p95_drop_ratio"])
    return (floor_fired or drop_fired,
            {"cur_p95": round(cur_p95, 4),
             "baseline_p95": None if baseline_p95 is None else round(float(baseline_p95), 4),
             "floor_fired": floor_fired, "drop_fired": drop_fired,
             "p95_floor": params["p95_floor"], "p95_drop_ratio": params["p95_drop_ratio"]})


def evaluate(ae_scores, spc_flags, qual: float, baseline_p95, params: dict) -> dict:
    """감시 2종 종합 판정. verdict 딕셔너리 (`rollback`이 최종 신호).

    창 충전 미달이면 판정 유예(rollback=False, deferred=True). 두 신호 중 하나라도 발화하면
    rollback=True. 어느 것도 사후 게이트만으로 못 막는 잔여 위험을 잡는다.
    """
    ae = np.asarray(ae_scores, float)
    n = len(ae)
    if n < params["min_wafers"]:
        return {"rollback": False, "deferred": True, "n": n,
                "reason": f"창 충전 미달 ({n} < {params['min_wafers']}) — 판정 유예",
                "signals": {}}
    cs_fired, cs = cross_silence(ae_scores, spc_flags, qual, params)
    dc_fired, dc = distribution_collapse(ae_scores, baseline_p95, params)
    reasons = []
    if cs_fired:
        reasons.append(f"SPC↑/AE침묵 {cs['silent_rate']} ≥ {cs['threshold']}")
    if dc_fired:
        reasons.append(f"분포붕괴 P95={dc['cur_p95']}"
                       + (f"<{dc['baseline_p95']}×{dc['p95_drop_ratio']}" if dc["drop_fired"]
                          else f"<floor {dc['p95_floor']}"))
    return {"rollback": bool(cs_fired or dc_fired), "deferred": False, "n": n,
            "reason": " · ".join(reasons) if reasons else "정상 — 발화 없음",
            "signals": {"cross_silence": cs, "distribution_collapse": dc}}


# ── 롤백 대상 해석 + 신호 드롭 + 기록 (DB·파일 — conn 주입으로 테스트) ──────────
def _ct_id_for(incident_id: str) -> str:
    """ct_decisions 연동 키 — orchestrator/ct2_deploy_approval과 동일 규약 (§8-E 값 계약)."""
    return f"CT-{incident_id[4:]}-AE" if incident_id.startswith("INC-") else f"CT-{incident_id}-AE"


def _current_bundle_for(conn, incident_id: str) -> Optional[str]:
    """이 Incident가 배포한 번들명 (ct_decisions.model_version_after) — 롤백 FROM 대상.

    `--current-bundle` 미지정 시 이 값으로 현 배포분을 특정한다. 이게 없으면 롤백 대상
    해석이 현 배포분 자신을 고를 수 있어(자기 롤백) 위험하므로, 미상이면 에스컬레이션한다.
    """
    with conn.cursor() as cur:
        cur.execute("SELECT model_version_after FROM ct_decisions WHERE ct_id=%s",
                    (_ct_id_for(incident_id),))
        row = cur.fetchone()
    return row[0] if row and row[0] else None


def resolve_rollback_target(conn, exclude_bundle: str) -> Optional[str]:
    """직전 정상 번들(롤백 대상) 해석 — 승격분 중 현 배포분(`exclude_bundle`)을 뺀 최신.

    반환은 번들 **이름**(model_version_after). 없으면 None(롤백 대상 부재 — 에스컬레이션).
    `exclude_bundle`은 **반드시 현 배포 번들**이어야 한다 — 빈값이면 현 배포분(나쁜 번들)을
    그대로 반환해 자기 롤백이 된다. 호출자(trigger_rollback)가 현 배포분을 먼저 특정한다.
    ⚠️ 챔버 스코프(WP-E) 미해결 상태에서는 공용 모델 1개라 챔버 무관 최신 승격분을 쓴다.
    WP-E 착지 시 챔버 필터(`model_version_after LIKE 'ae_ct2_<chamber>_%'`)를 추가한다.
    """
    with conn.cursor() as cur:
        cur.execute(
            """SELECT model_version_after FROM ct_decisions
                WHERE ct_type='ct2_ae'
                  AND retrain_status IN ('PROMOTED','AUTO_PROMOTED')
                  AND model_version_after IS NOT NULL
                  AND model_version_after <> %s
                ORDER BY created_at DESC LIMIT 1""",
            (exclude_bundle,))
        row = cur.fetchone()
    return row[0] if row else None


def drop_rollback_signal(incident_id: str, to_bundle_path: str) -> Path:
    """직전 번들로 promote 신호 재드롭 (§8-E — consumer가 관리형 리로드 + DriftTracker 리셋).

    파일명은 `promote_<incident>-rollback.json` — consumer의 `promote_*.json` glob에 매칭되면서
    전방 배포 신호와 구분된다. 원자 교체(.tmp → os.replace)로 부분 읽기 방지.
    """
    CONTROL_DIR.mkdir(parents=True, exist_ok=True)
    sig = CONTROL_DIR / f"promote_{incident_id}-rollback.json"
    tmp = sig.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({
        "incident_id": incident_id,
        "bundle": str(Path(to_bundle_path).resolve()),       # consumer가 이 번들로 리로드
        "rollback": True,
        "ct_id": _ct_id_for(incident_id),
        "promoted_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
        ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, sig)
    return sig


def record_rollback(conn, incident_id: str, to_bundle: str, reason: str) -> None:
    """**실제 롤백** 3중 기록 — ct_decisions(ROLLED_BACK) + approval_records(감사) + CHANGELOG.

    복귀 대상(`to_bundle`)이 실존해 신호를 드롭한 경우에만 부른다. 감사는 면제되지 않는다
    (헌법 1-1). 자동 롤백도 approver='ct2_deploy_monitor'로 남긴다.
    """
    ct_id = _ct_id_for(incident_id)
    name = Path(to_bundle).name
    with conn.cursor() as cur:
        cur.execute(
            """UPDATE ct_decisions SET retrain_status='ROLLED_BACK', model_version_before=%s
                WHERE ct_id=%s""", (name, ct_id))
        cur.execute(
            """INSERT INTO approval_records
                   (incident_id, request_type, status, selected_option,
                    decision_reason, approver, approver_role, decided_at)
               VALUES (%s, 'ct2_rollback', 'APPROVED', %s, %s, %s, %s, NOW())""",
            (incident_id, name, f"자동 롤백 (배포 후 감시 발화): {reason}",
             ROLLBACK_APPROVER, ROLLBACK_APPROVER_ROLE))
    conn.commit()
    _append_changelog(incident_id, f"ROLLED_BACK → `{name}`", reason)


def record_watch_escalation(conn, incident_id: str, reason: str) -> None:
    """**롤백 불가**(대상 부재) 시 에스컬레이션 기록 — approval_records(ESCALATED) + CHANGELOG.

    감시는 발화했지만 복귀할 정상 번들이 없어 롤백을 못 한 경우다. 이때 `ct_decisions`
    상태는 **바꾸지 않는다** — 나쁜 번들이 여전히 서빙 중이라 ROLLED_BACK은 사실이 아니다.
    감사·알림만 남기고 사람 개입을 부른다 (서빙 보호 우선 + 정확한 상태 기록).
    """
    with conn.cursor() as cur:
        cur.execute(
            """INSERT INTO approval_records
                   (incident_id, request_type, status, decision_reason,
                    approver, approver_role, decided_at)
               VALUES (%s, 'ct2_rollback', 'ESCALATED', %s, %s, %s, NOW())""",
            (incident_id, f"감시 발화·롤백 불가(사람 개입 필요): {reason}",
             ROLLBACK_APPROVER, ROLLBACK_APPROVER_ROLE))
    conn.commit()
    _append_changelog(incident_id, "ESCALATED (롤백 대상 부재)", reason)


def _append_changelog(incident_id: str, action: str, reason: str) -> None:
    """models/CHANGELOG.md 감시 조치 기록 (실패해도 흐름은 계속, 로그만)."""
    try:
        line = (f"\n- {datetime.now(timezone.utc):%Y-%m-%d} CT²(AE) {action} — "
                f"incident {incident_id} · 배포 후 감시 발화 · 사유: {reason} "
                f"(재배포는 게이트 재통과 필수)\n")
        with open(REPO_ROOT / "models" / "CHANGELOG.md", "a", encoding="utf-8") as f:
            f.write(line)
    except Exception as e:                                   # noqa: BLE001
        log.warning("CHANGELOG 기록 실패(흐름 계속): %s", e)


def trigger_rollback(conn, incident_id: str, verdict: dict,
                     current_bundle: Optional[str] = None) -> dict:
    """발화 verdict → 롤백 실행. 결과 딕셔너리 반환.

    롤백 대상이 없으면(직전 승격분 부재) 신호를 드롭하지 않고 에스컬레이션만 기록한다 —
    복귀할 곳이 없는데 현 번들을 지우면 서빙이 더미로 떨어진다(서빙 보호 우선).
    """
    if not verdict.get("rollback"):
        return {"action": "none", "reason": "발화 없음"}
    # 현 배포 번들을 먼저 특정한다 — 없으면 자기 롤백 위험이라 에스컬레이션 (서빙 보호).
    current = current_bundle or _current_bundle_for(conn, incident_id)
    if not current:
        log.error("현 배포 번들 미상 — 자기 롤백 위험으로 에스컬레이션. incident=%s", incident_id)
        record_watch_escalation(conn, incident_id, f"{verdict['reason']} / 현 배포 번들 미상")
        return {"action": "escalated", "reason": "현 배포 번들 미상"}
    target = resolve_rollback_target(conn, exclude_bundle=current)
    if not target or target == current:
        log.error("롤백 대상 없음/자기 자신 (현=%s) — 에스컬레이션만. incident=%s", current, incident_id)
        record_watch_escalation(conn, incident_id, f"{verdict['reason']} / 롤백 대상 부재")
        return {"action": "escalated", "reason": "롤백 대상 부재", "verdict": verdict["reason"]}
    target_path = BUNDLE_ROOT / target
    if not target_path.exists():
        log.error("롤백 대상 번들 폴더 없음: %s — 에스컬레이션만", target_path)
        record_watch_escalation(conn, incident_id, f"{verdict['reason']} / 번들 폴더 부재 {target}")
        return {"action": "escalated", "reason": f"번들 폴더 부재: {target}"}
    # 감사 먼저(헌법 1-1 — 감사 보장), 그 다음 보호 조치(신호 드롭). 신호가 실패해도 감사는
    # 남고, 다음 감시 주기가 재발화해 재드롭한다(자기 치유). 순서를 뒤집으면 신호는 나갔는데
    # 감사가 없는 '무감사 롤백'이 생긴다.
    record_rollback(conn, incident_id, target, verdict["reason"])
    sig = drop_rollback_signal(incident_id, str(target_path))
    log.warning("ROLLED_BACK %s → %s (신호 %s) · 사유: %s",
                current, target, sig.name, verdict["reason"])
    return {"action": "rolled_back", "from_bundle": current, "to_bundle": target,
            "signal": str(sig), "reason": verdict["reason"]}


# ── CLI (수동/주기 실행 — 창 데이터는 DB에서, 판정은 순수 함수) ─────────────────
def _fetch_window(conn, chamber: str, n: int, since=None,
                  exclude_dummy: bool = True) -> tuple[list, list, dict]:
    """최근 n wafer의 (anomaly_score, spc_flag, 메타). `wafer_predictions` **단일 테이블**.

    스키마 정합 (db/init.sql 정본 대조 — H3 수정):
      · AE 점수 컬럼은 `ae_score` 가 아니라 **`anomaly_score`** 다 (consumer 발행 시
        `ae_score` → `anomaly_score` 로 매핑됨. 계약 §2 `fdc.prediction` 필드명).
      · SPC 플래그는 **같은 행의 `spc_flags`(JSONB)** 로 판정한다. `spc_violations` 에는
        `wafer_id` 컬럼이 아예 없어(alert 단위 테이블) wafer 조인이 성립하지 않는다.
        → 조인 제거로 쿼리가 단순해지고 wafer 단위 정합도 정확해진다.

    **더미 폴백 배제** (`exclude_dummy`): AE 미가동·번들 로드 실패 구간에는 `anomaly_score`
    에 난수 더미가 적재된다(consumer 더미 폴백). 더미 위에서 분포 붕괴를 판정하면 무의미하다.
    현 스키마에는 AE 전용 버전 컬럼이 없어 **행 단위로 AE 더미를 식별할 수 없다** — 그래서
    ⓐ `model_version='dummy'`(파이프라인 전체 더미) 행을 제외하고 ⓑ `since`(배포 시각) 로
    창을 배포 이후로 제한하며 ⓒ 남은 더미 혼입 가능성을 **의심 지표로 리포트**한다
    (`dummy_suspect_rate` — 더미 구간과 겹치면 판정을 신뢰하지 말라는 신호).
    근본 해결은 `wafer_predictions` 에 AE 버전/실값 여부 컬럼 추가(계약 2-2 + 헌법 3-2 PM 승인).

    Returns:
        (scores, spc_flags, meta) — meta 는 표본 수·더미 의심률 등 진단 정보.
    """
    sql = ["""SELECT p.anomaly_score, p.spc_flags, p.model_version
                FROM wafer_predictions p
               WHERE p.chamber_id = %s AND p.anomaly_score IS NOT NULL"""]
    args: list = [chamber]
    if exclude_dummy:
        sql.append("AND (p.model_version IS NULL OR p.model_version <> 'dummy')")
    if since is not None:
        sql.append("AND p.created_at >= %s")
        args.append(since)
    sql.append("ORDER BY p.created_at DESC LIMIT %s")
    args.append(int(n))
    with conn.cursor() as cur:
        cur.execute(" ".join(sql), tuple(args))
        rows = cur.fetchall()

    scores, flags = [], []
    for score, spc_flags, _mv in rows:
        scores.append(float(score))
        flags.append(_spc_flag_truthy(spc_flags))
    meta = {"n": len(scores), "spc_true": int(sum(flags)),
            "dummy_suspect_rate": _dummy_suspect_rate(scores),
            "source": "wafer_predictions(anomaly_score, spc_flags)",
            "excluded_dummy_model": exclude_dummy, "since": str(since) if since else None}
    if meta["dummy_suspect_rate"] > DUMMY_SUSPECT_WARN:
        log.warning("더미 의심률 %.2f — 창이 AE 미가동 구간과 겹칠 수 있다. "
                    "분포 붕괴 판정을 신뢰하지 말고 --since 로 배포 이후로 제한하라.",
                    meta["dummy_suspect_rate"])
    if meta["spc_true"] == 0:
        log.warning("창 내 spc_flags 발화 0건 — 교차침묵 신호는 판정 유예된다. "
                    "`spc_flags` 병렬 채널이 아직 빈 배열로 발행되면(A3-2 미구현) "
                    "감시 ①은 구조적으로 비활성이다.")
    return scores, flags, meta


def _spc_flag_truthy(spc_flags) -> bool:
    """`wafer_predictions.spc_flags`(JSONB) → SPC 위반 여부.

    계약상 Nelson 위반 센서 목록(배열)이며, 비어 있지 않으면 위반으로 본다. psycopg2가
    JSONB를 list/dict로 돌려주고, 드라이버 설정에 따라 문자열일 수도 있어 둘 다 받는다.
    """
    if spc_flags is None:
        return False
    if isinstance(spc_flags, str):
        try:
            spc_flags = json.loads(spc_flags)
        except Exception:                                    # noqa: BLE001 — 파싱 불능 = 미판정
            return False
    if isinstance(spc_flags, dict):                          # {"violations": [...]} 변형 대비
        spc_flags = spc_flags.get("violations", spc_flags.get("flags", []))
    return bool(spc_flags) if isinstance(spc_flags, (list, tuple)) else bool(spc_flags)


def _dummy_suspect_rate(scores) -> float:
    """더미 폴백 의심률 — 값이 더미 난수 대역이고 소수 2자리로 반올림된 비율.

    consumer 더미는 `round(uniform(0.01, 0.15), 2)`, 실값은 `round(ae_score, 4)`다. 완전한
    식별은 불가(실값도 우연히 2자리일 수 있음)하므로 **의심 지표**로만 쓴다 — 임계 판정에
    쓰지 않고 리포트·경고로 노출한다(정직한 한계).
    """
    if not scores:
        return 0.0
    lo, hi = DUMMY_ANOMALY_RANGE
    suspect = sum(1 for s in scores
                  if lo <= s <= hi and abs(s * 100 - round(s * 100)) < 1e-9)
    return round(suspect / len(scores), 4)


def build_argparser():
    """CLI 파서 구성 (배포 후 감시 실행)."""
    ap = argparse.ArgumentParser(
        prog="ct2_deploy_monitor",
        description="CT² 배포 후 감시·자동 롤백 (헌법 3-3 ③ ⓔ)")
    ap.add_argument("--chamber", required=True, help="감시 대상 챔버 (SIM_CH_1 등)")
    ap.add_argument("--incident", required=True, help="배포 Incident ID (INC-...)")
    ap.add_argument("--qual", type=float, default=0.2, help="AE qual 임계 (침묵 판정)")
    ap.add_argument("--baseline-p95", type=float, default=None, help="배포 전 ae_score P95 (급락 기준)")
    ap.add_argument("--current-bundle", default=None,
                    help="현 배포 번들명 (롤백 FROM·제외 대상). 생략 시 incident의 "
                         "ct_decisions.model_version_after로 자동 해석 — 미상이면 자기 롤백 위험이라 에스컬레이션")
    ap.add_argument("--since", default=None,
                    help="감시 창 시작 시각 ISO (배포 시각 권장) — 배포 이전·AE 더미 구간 배제. "
                         "생략 시 최근 N wafer 전체를 보므로 더미 혼입 위험 (경고로 표시)")
    ap.add_argument("--include-dummy", action="store_true",
                    help="model_version='dummy' 행도 포함 (기본 제외 — 더미 위 판정은 무의미)")
    ap.add_argument("--apply", action="store_true",
                    help="발화 시 자동 롤백 실행 (미지정 = 판정만, dry-run)")
    ap.add_argument("--params", default=None)
    return ap


def main(argv=None) -> int:
    """CLI — 창 조회 → 판정 → (apply면) 롤백. exit 0=정상 · 3=발화(롤백/에스컬레이션) · 1=오류."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s │ %(levelname)-7s │ [ct2.monitor] %(message)s")
    args = build_argparser().parse_args(argv)
    params = load_watch_params(args.params)

    import psycopg2
    from dotenv import load_dotenv
    load_dotenv()
    try:
        conn = psycopg2.connect(os.environ["DATABASE_URL"])
    except Exception as e:                                   # noqa: BLE001
        log.error("DB 접속 실패: %s", e)
        return 1
    try:
        ae, spc, wmeta = _fetch_window(conn, args.chamber, int(params["window_wafers"]),
                                       since=args.since,
                                       exclude_dummy=not args.include_dummy)
        log.info("창 조회: %s", wmeta)
        verdict = evaluate(ae, spc, args.qual, args.baseline_p95, params)
        verdict["window_meta"] = wmeta                        # 리포트에 데이터 출처·더미 의심률 동봉
        log.info("판정: %s (n=%s) — %s", "발화" if verdict["rollback"] else
                 ("유예" if verdict.get("deferred") else "정상"), verdict["n"], verdict["reason"])
        if not verdict["rollback"]:
            return 0
        # 발화 — apply + auto_rollback 스위치 둘 다 true 여야 실행 (개통 전 이중 잠금)
        if args.apply and params.get("auto_rollback"):
            result = trigger_rollback(conn, args.incident, verdict, args.current_bundle)
            log.warning("롤백 결과: %s", result)
        else:
            log.warning("발화했으나 자동 롤백 미실행 (apply=%s·auto_rollback=%s) — 사람 게이트로. "
                        "미탐 1건 = 헌법 3-3 ③ ⓓ 회귀 신호", args.apply, params.get("auto_rollback"))
        return 3
    except Exception as e:                                   # noqa: BLE001
        log.error("감시 실행 오류: %s", e)
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    import sys
    sys.exit(main())
