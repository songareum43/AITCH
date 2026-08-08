"""
validate_bundle.py — CT² challenger 번들 자동 검증 게이트 (WP-2 / 헌법 3-3 ③ ⓑ).

**이 모듈이 게이트 항목·임계의 단일 소스다** (헌법은 수치를 규정하지 않는다 — 위임 서술).
임계 기본값은 아래 상수이며 `config/params.yaml` `ct.ct2_gate_*` 로 덮어쓴다 (6-1).
항목 추가·임계 강화는 여기/config 변경만으로 가능하고, **항목 삭제·완화는 PM 승인 필수**.

검증 4군 (설계 v2 §2):
  A. 무결성   7파일 완결·manifest sha256(항목 수 포함)·세트 해시·채널가중·세트 행 실존
  B. 정상조용 recon RMSE 상한 · L5 오경보율 · calib ①(평균) · ②(P95)
              ★**calib 미적합 홀드아웃**에서 측정한다 — 적합 표본에서 재면 앵커 산식상
              결과가 고정돼(L5≈1.5% 등) 모델 품질과 무관한 항진명제가 된다
  C. 이상검출 합성 프로브 주입 채점 — 정상 VAL 피처에 ±kσ 교란 → ae_score > qual 검출률
  D. 임계건전 표본 하한 · anchors_x 인접 간격 비율(뭉침 = 소표본 붕괴) · 홀드아웃 실존

프로브 격리 (불가침 2 — 평가 전용): 주입은 **TRAIN에서 분리된 VAL 행에만** 하고 결과를
어디에도 영속화하지 않는다. 학습셋에 프로브가 섞이면 미탐의 자기실현이 된다.

왜 C군이 필요한가: B·D만 보면 "전부 0점을 내는 깡통 모델"이 만점으로 통과한다. 조용함과
민감함을 **동시에** 요구해야 게이트가 문지기 역할을 한다.

exit code: 0 = PASS · 2 = FAIL(게이트 판정) · 1 = 실행 오류 (조립 스크립트 0/2 관례 정합).

CLI:
  python -m ae_pipeline.validate_bundle \
      --bundle ../../../../models/anomaly_ae/ae_ct2_SIM_CH_1_20260730_120000 \
      --data ../../../../Data/ct2/ct2_trainset_SIM_CH_1_20260730_120000.csv \
      --out <bundle>/validation.json
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .constants import CH_SETTLE_CONT, feat_weight_vector, sha1_8
from .calibration import apply_calibration, false_alarm_rate
from .features import prepare_frame, extract_features
from . import io_bundle

# `.model` 은 torch module-level import → 여기서는 지연 import 한다 (validate() 안).
# 덕분에 임계 로드·검사 조립·프로브 채점 로직을 torch 없이 단위 테스트할 수 있다
# (스코어러는 `ae_raw`/`recon_rmse`/`w_vec` 만 요구하는 덕타이핑 경계).

log = logging.getLogger("ae.validate")

REPO_ROOT = Path(__file__).resolve().parents[4]      # AITCH/ (…/src/agent_a_mlops/Autoencoder/ae_pipeline)
VALIDATION_REPORT = "validation.json"               # 리포트 파일명 (7파일 세트 아님)

# ── 게이트 임계 기본값 (params.yaml `ct.ct2_gate_*` 로 override — 6-1) ──────────
# 출발값 근거: 원 학습 REPORT_05 실측 (L5 1.53% · VAL 평균 0.05 · P95 < 0.2 · VAL ~980장).
# ⚠️ 스윕 확정값이 아니다 — WP-4(N 스윕)에서 재산정 대상 (합의안 16차 등재 대기).
DEFAULTS = {
    "l5_max": 0.02,                 # B: VAL ae_score > qual 비율 상한 (DoD5)
    "recon_rmse_max": 1.0,          # B: 채널가중 재구성 RMSE 상한 (정상화 실패 = 1.046 → 0.332 실측)
    "calib_mean": 0.05,             # B: calib ① 목표 VAL 평균
    "calib_mean_tol": 0.02,         # B: calib ① 허용 편차 (±)
    "val_p95_max": 0.2,             # B: calib ② VAL P95 상한 (= qual 임계)
    "min_val_wafers": 100,          # D: calib·scorer 적합 표본 하한 (앵커 분위수 안정)
    "min_gate_wafers": 100,         # D: B군 홀드아웃 하한. l5_max 0.02 를 **측정 가능**하게 하는 값 —
                                    #    50장이면 오경보 1건이 이미 2% 라 임계 해상도가 임계보다 거칠다
    "anchor_gap_min_ratio": 0.01,   # D: 인접 앵커 간격 / 전체 폭 하한 (뭉침 차단)
    "probe_sigma": 4.0,             # C: 채점 σ 배수 (게이트 판정 기준점)
    "probe_min_detect": 0.90,       # C: probe_sigma 에서 요구 검출률
    "probe_sigma_grid": [1.0, 2.0, 3.0, 4.0, 6.0],   # C: 리포트용 그리드 (판정은 probe_sigma)
}


def load_gate_params(params_path=None) -> dict:
    """`ct.ct2_gate_*` 로 DEFAULTS override. 로드 실패 시 DEFAULTS 유지(+경고).

    키 규약: params 의 `ct2_gate_l5_max` → DEFAULTS 의 `l5_max` (접두 제거).

    **완화 방향 override 는 경고한다** (§7 "분모가 되는 baseline·임계를 검증 없이 사용"
    취지): 오타 하나로 게이트가 조용히 무력화되는 것을 막기 위해, 항목을 사실상 끄는
    값(검출률 하한 0, 상한을 무한대로 벌리기 등)은 로그로 드러낸다. 값 자체는 존중한다 —
    조정 권한은 A이고 완화의 승인 책임은 헌법 3-3 ③ ⓑ가 PM에게 둔다.
    """
    p = dict(DEFAULTS)
    path = Path(params_path) if params_path else REPO_ROOT / "config" / "params.yaml"
    try:
        import yaml
        with open(path, encoding="utf-8") as f:
            ct = (yaml.safe_load(f) or {}).get("ct") or {}
    except Exception as e:                                    # noqa: BLE001
        log.warning("params.yaml 로드 실패 → 게이트 기본값 사용: %s", e)
        return p
    for key in DEFAULTS:
        cfg_key = f"ct2_gate_{key}"
        if ct.get(cfg_key) is not None:
            p[key] = ct[cfg_key]

    grid = p["probe_sigma_grid"]                              # 스칼라 오기재 → TypeError 방어
    if not isinstance(grid, (list, tuple)) or not grid:
        log.warning("ct2_gate_probe_sigma_grid 형식 오류(%r) → 기본 그리드 사용", grid)
        grid = list(DEFAULTS["probe_sigma_grid"])
    # 수치 키는 여기서 한 번에 강제 변환한다 — YAML 에 `"4.0"` 처럼 인용부호가 붙으면
    # 문자열이 되고, 나중에 `f"{x:g}"` 포매팅이 ValueError 로 터져 판정이 실행 오류로
    # 강등된다 (리포트 미기록). 변환 불가면 기본값으로 되돌린다.
    for key in DEFAULTS:
        if key == "probe_sigma_grid":
            continue
        try:
            p[key] = float(p[key])
        except (TypeError, ValueError):
            log.warning("ct2_gate_%s 값 %r 를 수치로 못 읽음 → 기본값 %s 사용",
                        key, p[key], DEFAULTS[key])
            p[key] = float(DEFAULTS[key])
    try:
        p["probe_sigma_grid"] = [float(k) for k in grid]
    except (TypeError, ValueError):
        log.warning("ct2_gate_probe_sigma_grid 원소가 수치 아님(%r) → 기본 그리드 사용", grid)
        p["probe_sigma_grid"] = list(DEFAULTS["probe_sigma_grid"])
    for key, floor in (("probe_min_detect", 0.5), ("l5_max", 0.0)):
        if float(p[key]) <= floor:
            log.warning("★게이트 완화 감지 — %s=%s (기본 %s). 항목이 사실상 무력화될 수 있다. "
                        "완화는 PM 승인 사항 (헌법 3-3 ③ ⓑ).", key, p[key], DEFAULTS[key])
    return p


# ── VAL 세트 복원 ──────────────────────────────────────────────────────────
def resolve_val_wafers(bundle_dir: Path, df, val_frac=None) -> tuple[list, list, str]:
    """VAL(적합) + 게이트 홀드아웃 목록 복원. (val, gate, source) 반환.

    ① 사이드카 `val_wafers.json`(run_ct2 산출) — 정확·우선. `gate` 는 홀드아웃(미적합).
    ② 폴백: manifest `selection` 으로 재유도 (사이드카 유실 시). 홀드아웃은 복원 불가라
       빈 목록 — 그 사실은 D3 검사로 드러난다. explicit_wafers 였다면 재현 자체가 불가해
       예외 (조용한 근사 금지).
    """
    from .retrain import VAL_WAFERS_SIDECAR, select_normal_wafers, time_split

    side = bundle_dir / VAL_WAFERS_SIDECAR
    if side.exists():
        s = io_bundle.load_json(side)
        return ([str(w) for w in s.get("val", [])],
                [str(w) for w in (s.get("gate") or [])], "sidecar")

    man = io_bundle.read_manifest(bundle_dir)
    sel = man.get("selection", {})
    if sel.get("explicit_wafers"):
        raise RuntimeError(
            f"{VAL_WAFERS_SIDECAR} 없음 + 학습이 --wafers-file 경로였음 → VAL 재현 불가. "
            "사이드카를 복구하거나 재학습하세요 (근사 검증 금지).")
    if sel.get("split_mode") == "chamber":
        # 아래 폴백은 전역 `time_split` 이다 — chamber 분할 번들에 쓰면 **다른 세트**를
        # VAL 이라 부르며 통과/실패시킨다. A3 세트 해시가 잡아주지만, manifest 에 해시가
        # 없는 번들에서는 조용히 새어나간다. 재현 불가는 명시적 오류로 환원한다.
        raise RuntimeError(
            f"{VAL_WAFERS_SIDECAR} 없음 + split_mode='chamber' → VAL 재현 불가 "
            "(폴백은 전역 시간순 분할이라 다른 세트가 된다). 사이드카를 복구하거나 재학습하세요.")
    ordered = select_normal_wafers(df, sel.get("regime"), sel.get("normal_col"),
                                   sel.get("normal_value"), None)
    _, val_w = time_split(ordered, val_frac if val_frac is not None
                          else float(sel.get("val_frac", 0.2)))
    return [str(w) for w in val_w], [], "rederived"


# ── 검사 레코드 ────────────────────────────────────────────────────────────
def _c(name: str, passed: bool, detail: str, critical: bool = False) -> dict:
    """단일 검사 결과 레코드. critical=True 는 계약·무결성 위반(설명이 곧 차단 사유)."""
    return {"check": name, "pass": bool(passed), "detail": detail, "critical": critical}


# ── A. 무결성 (스코어링·세트 복원보다 **먼저** — 아래 주석 참조) ───────────────
def check_bundle_files(bundle_dir: Path) -> list[dict]:
    """7파일 완결성 + manifest sha256 — 데이터/manifest 를 읽기 **전에** 도는 검사.

    순서가 중요한 이유: manifest 누락·파손은 A1·A2가 잡아야 할 critical FAIL 인데,
    세트 복원(`resolve_val_wafers`)이 먼저 `read_manifest` 를 호출하면 예외가 터져
    게이트가 **판정(exit 2) 대신 실행 오류(exit 1)** 로 끝난다 — 리포트 파일조차 남지
    않는다. 그래서 파일 존재·해시를 선행시킨다.
    """
    A = io_bundle.ARTIFACT_NAMES
    missing = [n for k, n in A.items() if not (bundle_dir / n).exists()]
    checks = [_c("A1_번들_7파일_완결", not missing, f"누락 {missing}" if missing else "7/7",
                 critical=True)]
    if missing:
        return checks                                   # 이후 검사는 의미 없음

    n_expected = len(A) - 1                             # manifest 자신은 해시 대상 아님
    try:
        ver = io_bundle.verify_bundle(bundle_dir)
    except Exception as e:                              # noqa: BLE001 — manifest 파손
        return checks + [_c("A2_manifest_sha256", False, f"manifest 판독 실패: {e}",
                            critical=True)]
    bad = [n for n, v in ver.items() if not v["ok"]]
    # 해시 항목 수도 함께 본다 — manifest 에 sha256 키가 없으면 verify_bundle 이 빈 dict 를
    # 돌려주고 "불일치 0건"으로 통과한다 (무결성 검사가 조용히 사라지는 형태의 실패).
    ok = (not bad) and len(ver) == n_expected
    checks.append(_c("A2_manifest_sha256", ok,
                     f"불일치 {bad}" if bad else f"{len(ver)}/{n_expected}건 일치"
                     + (" — sha256 항목 부족(make_drift 재생성 필요)"
                        if len(ver) != n_expected else ""),
                     critical=True))
    return checks


def check_set_hashes(bundle_dir: Path, val_wafers, gate_wafers, gate: dict) -> list[dict]:
    """VAL·게이트 홀드아웃 세트 해시 대조 + 홀드아웃 실존 (A3·D3)."""
    man = io_bundle.read_manifest(bundle_dir)
    hashes = man.get("set_hashes") or {}
    exp, got = hashes.get("val"), sha1_8(val_wafers)
    checks = [_c("A3_VAL_세트_해시", exp is None or exp == got,
                 f"got={got} exp={exp}"
                 + (" (manifest 미기재 — 검사 생략)" if exp is None else ""),
                 critical=True)]

    exp_g = hashes.get("gate")
    if gate_wafers:
        checks.append(_c("A5_게이트_세트_해시", exp_g is None or exp_g == sha1_8(gate_wafers),
                         f"got={sha1_8(gate_wafers)} exp={exp_g}", critical=True))
    # D3 — 홀드아웃 실존. 없으면 B군이 calib 적합 표본에서 측정돼 항진명제가 된다
    # (retrain._carve_gate_holdout docstring). **하드 FAIL 이다** — B군을 신뢰할 수 없는
    # 번들은 배포하지 않는다. 자동 경로는 `ct2_min_train_wafers`(1000) 게이트를 이미
    # 통과했으므로 홀드아웃이 없을 수 없고, 없다면 표본 설계가 어긋난 것이다.
    # 퇴화 경로(on_holdout=False)는 **PASS 용이 아니라** B군 수치를 진단용으로 리포트에
    # 남기기 위한 것이다 — 그 상태로 gate_pass 가 참이 되는 일은 없다.
    checks.append(_c("D3_게이트_홀드아웃", bool(gate_wafers),
                     f"{len(gate_wafers)}장 (calib 미적합)" if gate_wafers
                     else "없음 — B군이 calib 적합 표본에서 측정됨(항진명제). "
                          "재학습 시 --gate-holdout-frac 로 확보 필요 (배포 불가)"))
    # D4 — calib·scorer 적합 표본 하한. 앵커(P98.5·P99.5)의 분위수 안정성이 걸린다.
    checks.append(_c("D4_적합_표본_하한", len(val_wafers) >= gate["min_val_wafers"],
                     f"{len(val_wafers)} ≥ {gate['min_val_wafers']} (calib·scorer 적합)"))
    return checks


# ── D. 캘리 구조 (스코어링 선행 — 깨진 계약은 예외가 아니라 FAIL) ─────────────
def check_calib_contract(calib: dict, gate: dict) -> tuple[list[dict], bool]:
    """앵커 구조·간격 검사. (checks, 스코어링_가능) 반환.

    왜 스코어링보다 먼저인가: `apply_calibration` 은 `anchors_x`/`anchors_y` 길이가
    어긋나면 예외를 던진다. 그대로 두면 게이트가 **판정(FAIL) 대신 실행 오류(exit 1)** 로
    끝나 "무엇이 문제였는지"가 리포트에 남지 않는다. 깨진 계약은 명시적 FAIL로 잡는다.

    D2 = 인접 앵커 간격 / 전체 폭. 소표본이면 상위 분위수가 뭉쳐 캘리 곡선이 계단이 되고,
    그 상태의 임계는 신뢰할 수 없다 (앵커 뭉침 = 소표본 붕괴 신호).
    """
    ax = [float(x) for x in calib.get("anchors_x", [])]
    ay = list(calib.get("anchors_y", []))

    if len(ax) < 2 or len(ax) != len(ay):
        return ([_c("D2_앵커_간격_비율", False,
                    f"앵커 구조 위반 — anchors_x {len(ax)}개 / anchors_y {len(ay)}개 "
                    "(2개 이상·동일 길이 필요)", critical=True)], False)

    span = ax[-1] - ax[0]
    gaps = [ax[i + 1] - ax[i] for i in range(len(ax) - 1)]
    ratio = (min(gaps) / span) if span > 0 else 0.0
    return ([_c("D2_앵커_간격_비율", ratio >= gate["anchor_gap_min_ratio"],
                f"min_gap/span={ratio:.4f} ≥ {gate['anchor_gap_min_ratio']}"
                + (" (span≤0 = 앵커 붕괴)" if span <= 0 else ""))], True)


# ── B·D. 정상 조용 + 임계 건전 ──────────────────────────────────────────────
def check_quiet_and_thresholds(scorer, X_val, calib: dict, gate: dict,
                               n_val: int, on_holdout: bool = True) -> tuple[list[dict], dict]:
    """정상 표본에서 조용한지 + 임계(앵커·표본)가 건전한지. (checks, metrics) 반환.

    Args:
        n_val: 채점에 쓴 표본 수.
        on_holdout: True면 calib 미적합 홀드아웃(정상 경로), False면 적합 표본으로 퇴화한
            상태. 하한 기준이 달라진다 — 홀드아웃은 `min_gate_wafers`(L5 측정 가능성),
            적합 표본은 `min_val_wafers`(앵커 분위수 안정).

    캘리 구조가 깨져 있으면 스코어링을 시도하지 않고 그 사실만 FAIL로 돌려준다.
    """
    calib_checks, scorable = check_calib_contract(calib, gate)
    floor_key = "min_gate_wafers" if on_holdout else "min_val_wafers"
    n_check = _c("D1_B군_표본_하한", n_val >= gate[floor_key],
                 f"{n_val} ≥ {gate[floor_key]} ({floor_key}"
                 + (", 홀드아웃)" if on_holdout else ", 적합 표본으로 퇴화)"))
    if not scorable:
        return calib_checks + [n_check], {"n_val": n_val, "scored": False}

    raw = scorer.ae_raw(X_val)
    sc = apply_calibration(raw, calib)
    qual = float(calib.get("qual_threshold", gate["val_p95_max"]))

    l5 = false_alarm_rate(sc, qual)
    recon = scorer.recon_rmse(X_val)
    mean_, p95 = float(sc.mean()), float(np.percentile(sc, 95))

    checks = [
        _c("B1_L5_오경보율", l5 <= gate["l5_max"], f"{l5:.4f} ≤ {gate['l5_max']}"),
        _c("B2_recon_RMSE", recon <= gate["recon_rmse_max"],
           f"{recon:.4f} ≤ {gate['recon_rmse_max']}"),
        _c("B3_calib①_VAL평균", abs(mean_ - gate["calib_mean"]) <= gate["calib_mean_tol"],
           f"{mean_:.4f} = {gate['calib_mean']}±{gate['calib_mean_tol']}"),
        _c("B4_calib②_VAL_P95", p95 < gate["val_p95_max"], f"{p95:.4f} < {gate['val_p95_max']}"),
        n_check,
    ] + calib_checks

    return checks, {"l5": round(l5, 4), "recon_rmse": round(recon, 4),
                    "val_mean": round(mean_, 4), "val_p95": round(p95, 4),
                    "qual_threshold": qual, "n_val": n_val, "scored": True}


# ── C. 합성 프로브 주입 채점 ────────────────────────────────────────────────
def probe_detection(scorer, scaler, feats_val, feat_cols, calib: dict,
                    gate: dict) -> tuple[list[dict], dict]:
    """정상 VAL 피처에 ±kσ 단일채널 교란 주입 → 검출률 (불가침 2 — 평가 전용).

    설계 의도:
      · **원 피처 공간에 주입**한 뒤 번들 scaler 로 변환한다 — 실제 물리 이탈이 집계
        피처를 밀어내는 경로와 같다(스케일 후 주입은 스케일러 특성을 우회해 과대평가).
      · σ = VAL 피처 표준편차. 채널당 ±양방향 주입 후 평균 → **난수 없음(결정적)** 이라
        시드 간 변동이 원리적으로 0이다.
      · 대상 = 부록 A 정착 연속 채널의 `<ch>_s_mean` 컬럼 (물리 이탈의 1차 반영면).

    Returns:
        (checks, detail) — detail 은 σ 그리드별·채널별 검출률 (리포트/Brief 근거).
    """
    qual = float(calib.get("qual_threshold", gate["val_p95_max"]))
    targets = [f"{ch}_s_mean" for ch in CH_SETTLE_CONT if f"{ch}_s_mean" in feats_val.columns]
    if not targets:
        return ([_c("C1_프로브_검출률", False,
                    "주입 대상 채널 0 — feature_spec 이 부록 A와 어긋남", critical=True)],
                {"targets": []})

    sd = feats_val[targets].std(ddof=0).replace(0.0, np.nan)
    grid = [float(k) for k in gate["probe_sigma_grid"]]
    if gate["probe_sigma"] not in grid:
        grid = sorted(grid + [float(gate["probe_sigma"])])

    by_sigma: dict[str, float] = {}
    by_channel: dict[str, float] = {}
    for k in grid:
        rates = []
        for col in targets:
            s = sd.get(col)
            if s is None or not np.isfinite(s):
                continue                                  # 상수 채널 = 교란 정의 불가 → 제외
            hits = []
            for sign in (+1.0, -1.0):
                F = feats_val.copy()
                F[col] = F[col] + sign * k * float(s)
                X = scaler.transform(F.reindex(columns=feat_cols, fill_value=0.0))
                sc = apply_calibration(scorer.ae_raw(X), calib)
                hits.append(float(np.mean(sc > qual)))
            rate = float(np.mean(hits))
            rates.append(rate)
            if k == float(gate["probe_sigma"]):
                by_channel[col] = round(rate, 4)
        by_sigma[f"{k:g}sigma"] = round(float(np.mean(rates)), 4) if rates else 0.0

    at_gate = by_sigma[f"{float(gate['probe_sigma']):g}sigma"]
    hi, lo = max(grid), min(grid)
    monotone = by_sigma[f"{hi:g}sigma"] >= by_sigma[f"{lo:g}sigma"]

    checks = [
        _c("C1_프로브_검출률", at_gate >= gate["probe_min_detect"],
           f"{at_gate:.4f} @ {gate['probe_sigma']:g}σ ≥ {gate['probe_min_detect']}"),
        _c("C2_프로브_단조성", monotone,
           f"{hi:g}σ {by_sigma[f'{hi:g}sigma']:.4f} ≥ {lo:g}σ {by_sigma[f'{lo:g}sigma']:.4f}"),
    ]
    detail = {"targets": targets, "by_sigma": by_sigma,
              "by_channel_at_gate": by_channel,
              "note": "평가 전용 주입(불가침 2) — 학습셋 미유입·주입본 미영속"}
    return checks, detail


# ── 판정 조립 ──────────────────────────────────────────────────────────────
def validate(bundle_dir, data_path, params_path=None, val_frac=None,
             device=None, input_schema="auto") -> dict:
    """번들 + 학습 데이터 → 게이트 리포트 딕셔너리 (`gate_pass` 가 최종 판정)."""
    from .retrain import load_data, prepare_input   # torch 무의존 (numpy·pandas 만)

    bundle_dir = Path(bundle_dir)
    gate = load_gate_params(params_path)
    A = io_bundle.ARTIFACT_NAMES

    # ① 파일·해시 무결성 — manifest/데이터를 읽기 전에 (check_bundle_files docstring)
    checks = check_bundle_files(bundle_dir)
    metrics: dict = {}
    probe: dict = {}
    val_src, adaptation = "n/a", {}
    val_wafers: list = []
    gate_wafers: list = []

    if all(c["pass"] for c in checks):
        df_raw = load_data(data_path)
        df_raw, adaptation = prepare_input(df_raw, input_schema)
        df, _ = prepare_frame(df_raw)
        try:
            val_wafers, gate_wafers, val_src = resolve_val_wafers(bundle_dir, df, val_frac)
        except Exception as e:                            # noqa: BLE001 — 판정으로 환원
            checks.append(_c("A3_VAL_세트_해시", False, f"VAL 복원 실패: {e}", critical=True))
            val_wafers = []
        if val_wafers:
            checks += check_set_hashes(bundle_dir, val_wafers, gate_wafers, gate)
        else:
            # ★fail-open 봉인: VAL 0장(사이드카 빈 목록·재유도 0장)이면 아래 채점 블록이
            # 통째로 건너뛰어져 A1·A2만 통과한 상태로 `gate_pass=True` 가 됐다. 배포 결정의
            # 단일 소스(3-3 ③)가 조용히 열리는 경로라, 채점 불가를 **명시적 배포 불가**로
            # 환원한다. 게이트는 "정상 생산자 가정"이 아니라 자체로 닫혀 있어야 한다.
            if all(c["pass"] for c in checks):            # 복원 실패 FAIL이 이미 없을 때만 추가
                checks.append(_c("A3_VAL_세트_해시", False,
                                 "VAL 0장 — 사이드카/재유도 결과 빈 목록 (채점 불가 = 배포 불가)",
                                 critical=True))

    if val_wafers and all(c["pass"] or c["check"] == "D3_게이트_홀드아웃" for c in checks):
        # torch 의존은 **실제 스코어링 직전에만** 건다. 함수 최상단에 두면, 채점에 도달하지
        # 않는 경로(A군 무결성 FAIL · VAL 0장 봉인)까지 torch 를 요구해 **판정(exit 2) 대신
        # 실행 오류(exit 1)로 강등**되고 리포트조차 남지 않는다 — `check_bundle_files` 가
        # 파일·해시 검사를 앞으로 당긴 것과 같은 논리다. torch 로드 차단은 이 팀에서 실제로
        # 일어난 사고다(WDAC/detached — docs/adr/TSR-0001).
        from .model import load_model, Scorer
        spec = io_bundle.load_json(bundle_dir / A["feature_spec"])
        feat_cols = spec["columns"]
        model = load_model(bundle_dir / A["model"],
                          d=int(spec.get("n_features", len(feat_cols))), device=device)
        scorer = Scorer.load_stats(bundle_dir / A["scorer"], model, device=device)
        scaler = io_bundle.load_scaler(bundle_dir / A["scaler"])
        calib = io_bundle.load_json(bundle_dir / A["calib"])

        def _feats(wafers):
            """wafer 목록 → 피처 행. 데이터에 없는 wafer 를 0행으로 합성하지 않는다.

            `reindex(...).fillna(0)` 만 쓰면 `--data` 가 다른/절단된 CSV일 때 전부 0인
            가짜 정상 행이 만들어져 그대로 채점된다 (진단 불가능한 통과/실패).
            """
            sub = df[df["C64"].astype(str).isin(set(wafers))]
            F = extract_features(sub)
            present = [w for w in wafers if w in F.index]
            return F.reindex(present).fillna(0.0), [w for w in wafers if w not in F.index]

        feats_val, miss_val = _feats(val_wafers)
        feats_gate, miss_gate = _feats(gate_wafers) if gate_wafers else (None, [])
        missing = miss_val + miss_gate
        checks.append(_c("A6_세트_행_실존", not missing,
                         f"{len(missing)}장 데이터에 없음 (예: {missing[:3]}) — "
                         "--data 가 학습 입력과 다르거나 절단됨" if missing
                         else f"VAL {len(feats_val)}장" +
                              (f" + 홀드아웃 {len(feats_gate)}장" if gate_wafers else ""),
                         critical=True))

        if not missing:
            X_val = scaler.transform(feats_val.reindex(columns=feat_cols, fill_value=0.0))
            # B군은 **calib 미적합 홀드아웃**에서 잰다 (있으면). 없으면 VAL 로 퇴화하며
            # 그 사실은 D3가 FAIL 로 드러낸다 — 조용한 항진명제 금지.
            if gate_wafers:
                X_b = scaler.transform(feats_gate.reindex(columns=feat_cols, fill_value=0.0))
                n_b, b_src, on_hold = len(gate_wafers), "holdout", True
            else:
                X_b, n_b, b_src, on_hold = X_val, len(val_wafers), "val(적합 표본 — 퇴화)", False
            qd_checks, metrics = check_quiet_and_thresholds(scorer, X_b, calib, gate, n_b,
                                                            on_holdout=on_hold)
            metrics["b_group_sample"] = b_src
            checks += qd_checks
            # 프로브는 적합 표본(VAL)에 주입한다 — 홀드아웃보다 표본이 크고, C군은
            # "임계 대비 민감도"라 적합 여부에 영향받지 않는다.
            # ⚠️ 캘리 구조가 깨졌으면 **건너뛴다** — probe_detection 도 apply_calibration 을
            # 호출하므로, 여기서 막지 않으면 D2 가 잡아낸 계약 위반이 np.interp 예외로
            # 새어나가 판정(exit 2)이 실행 오류(exit 1)로 강등된다 (리포트 미기록).
            if metrics.get("scored"):
                pr_checks, probe = probe_detection(scorer, scaler, feats_val, feat_cols,
                                                   calib, gate)
                checks += pr_checks
            else:
                checks.append(_c("C1_프로브_검출률", False,
                                 "캘리 구조 위반으로 채점 불가 (D2 참조)", critical=True))
            # w_vec 정합 — scorer 통계와 부록 A 가중이 어긋나면 점수 계약이 흔들린다.
            w_ok = np.allclose(scorer.w_vec, feat_weight_vector(feat_cols))
            checks.append(_c("A4_채널가중_정합", bool(w_ok),
                             "scorer.w_vec == feat_weight_vector(부록 A)" if w_ok
                             else "불일치 — 세트 동기 확인(불가침 12)", critical=True))

    failed = [c["check"] for c in checks if not c["pass"]]
    return {
        "gate_pass": not failed,
        "failed_checks": failed,
        "checks": checks,
        "metrics": metrics,
        "probe": probe,
        "bundle": str(bundle_dir),
        "bundle_name": bundle_dir.name,
        "data_path": str(data_path),
        "val_source": val_src,
        "set_sizes": {"val": len(val_wafers), "gate_holdout": len(gate_wafers)},
        "input_adaptation": adaptation,
        "gate_params": gate,
        "validated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "gate_source": "ae_pipeline/validate_bundle.py (헌법 3-3 ③ ⓑ 위임 — 항목·임계 단일 소스)",
    }


# ── 리포트 영속화 (프로세스 간 공유 JSON — 헌법 7장) ──────────────────────────
def _json_safe(obj):
    """비유한 수치(NaN/Inf)를 `None` 으로 정규화 — 표준 JSON 보장 (헌법 7장).

    `metrics` 의 `recon_rmse`·`val_mean`·`val_p95` 는 전부 `float(np.…)` 산출이라
    표본이 퇴화하면 NaN 이 될 수 있다. 그대로 두면 `json.dumps` 가 비표준 리터럴
    `NaN` 을 쓰고, 배포 판정 근거 파일이 소비자(JS `JSON.parse`)에서 깨진다.
    `allow_nan=False` 만 걸면 이번엔 리포트 쓰기 자체가 ValueError 로 죽으므로,
    **먼저 정규화하고 그 다음 엄격 직렬화**한다 (consumer.`_finite` 와 같은 처방).
    """
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, bool) or obj is None:
        return obj
    if isinstance(obj, (int, float)):
        return obj if math.isfinite(float(obj)) else None
    return obj


REPLACE_ATTEMPTS = 5          # Windows 잠금 대비 재시도 횟수 (헌법 7장)
REPLACE_BACKOFF_SEC = 0.05    # 초기 대기 — 시도마다 2배 (총 ≈0.75s 상한)


def _replace_with_retry(tmp: Path, out: Path,
                        attempts: int = REPLACE_ATTEMPTS,
                        backoff: float = REPLACE_BACKOFF_SEC) -> None:
    """`os.replace` + **짧은 backoff 재시도** (헌법 7장 — "Windows는 잠금 대비 필요").

    POSIX 에서 `os.replace` 는 원자적이지만, Windows 는 **대상 파일에 열린 핸들이
    있으면 `PermissionError`(WinError 5)** 를 낸다. 읽는 쪽
    (`ct2_deploy_approval.validate_gate_report`)이 리포트를 여는 순간과 겹치면
    교체가 실패하고, 그러면 게이트가 판정을 내고도 근거 파일을 갱신하지 못한다.
    실운영이 Windows 이므로 짧게 여러 번 시도한다.

    `PermissionError` 만 재시도한다 — 다른 `OSError`(경로 오류·디스크 등)는 기다려도
    풀리지 않으므로 즉시 올린다(무의미한 지연 방지).
    """
    for i in range(attempts):
        try:
            os.replace(tmp, out)
            return
        except PermissionError:
            if i == attempts - 1:
                raise
            log.warning("리포트 교체 잠금 — %.2fs 후 재시도 (%d/%d): %s",
                        backoff * (2 ** i), i + 1, attempts, out)
            time.sleep(backoff * (2 ** i))


def write_report(report: dict, out) -> Path:
    """게이트 리포트를 **원자 교체**로 저장 (같은 디렉토리 tmp → `os.replace`).

    이 파일은 프로세스 간 공유물이다 — `ct2_orchestrator` 가 존재를 확인하고
    `ct2_deploy_approval.validate_gate_report()` 가 읽어 배포를 판정한다. 제자리
    덮어쓰기는 읽는 쪽에 **부분 쓰기**를 노출시켜, PASS 리포트가 파손 판정으로
    둔갑할 수 있다 (헌법 7장 "공유 JSON 을 열어놓고 제자리 덮어쓰기 금지" — tmp +
    `os.replace` + Windows 잠금 backoff 재시도).
    """
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")       # 같은 디렉토리 = 같은 파일시스템
    tmp.write_text(json.dumps(_json_safe(report), ensure_ascii=False, indent=2,
                              allow_nan=False), encoding="utf-8")
    try:
        _replace_with_retry(tmp, out)
    except OSError:
        tmp.unlink(missing_ok=True)                 # 잔여 tmp 청소 (다음 실행 혼선 방지)
        raise
    return out


# ── CLI ───────────────────────────────────────────────────────────────────
def build_argparser():
    """CLI 파서 구성 (게이트 실행 인자)."""
    ap = argparse.ArgumentParser(
        prog="ae_pipeline.validate_bundle",
        description="CT² challenger 번들 자동 검증 게이트 (exit 0=PASS / 2=FAIL)")
    ap.add_argument("--bundle", required=True, help="challenger 번들 폴더")
    ap.add_argument("--data", required=True, help="학습에 쓴 데이터 (VAL 복원용)")
    ap.add_argument("--out", default=None,
                    help=f"리포트 JSON 경로 (기본 <bundle>/{VALIDATION_REPORT})")
    ap.add_argument("--params", default=None, help="params.yaml 경로 override")
    ap.add_argument("--val-frac", type=float, default=None,
                    help="사이드카 없을 때 재유도용 VAL 비율 (기본 manifest 값)")
    ap.add_argument("--input-schema", choices=["auto", "merged", "ct2"], default="auto")
    ap.add_argument("--device", default=None)
    return ap


def main(argv=None) -> int:
    """CLI 진입점 — 리포트 저장 후 게이트 판정을 exit code 로 반환."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s │ %(levelname)-7s │ [ae.validate] %(message)s")
    args = build_argparser().parse_args(argv)

    try:
        report = validate(args.bundle, args.data, params_path=args.params,
                          val_frac=args.val_frac, device=args.device,
                          input_schema=args.input_schema)
    except Exception as e:                                 # noqa: BLE001 — 실행 오류는 1로 구분
        log.error("게이트 실행 오류(판정 불가): %s", e)
        return 1

    out = write_report(report, args.out or Path(args.bundle) / VALIDATION_REPORT)

    for c in report["checks"]:
        log.info("  %s %-22s %s", "OK " if c["pass"] else "★FAIL", c["check"], c["detail"])
    if report["gate_pass"]:
        log.info("게이트 PASS — %d개 항목 전부 통과 → %s", len(report["checks"]), out)
        return 0
    log.error("게이트 FAIL — %s → %s (challenger 보존·미배포)",
              ", ".join(report["failed_checks"]), out)
    return 2


if __name__ == "__main__":
    sys.exit(main())
