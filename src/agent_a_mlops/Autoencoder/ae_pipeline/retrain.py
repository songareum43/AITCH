"""
retrain.py — CT② 전체 재학습 파이프라인 (계획 §10-4) + CLI.

트리거: 새 레짐 승인(대PM 등) 시 Qual 통과 후 재학습.

절차 (원 노트북 P6-5의 정상화 데모를 운영 CT②로 일반화):
  ① 새 정상셋 선택(레짐/필터/wafer 목록)
  ② dedup 가드 + split 드랍 → 피처 추출(D=83)
  ③ 시간순 TRAIN/VAL 80/20 (C64 그룹, 불가침 2·3)
  ④ QuantileTransformer(normal) **fit=TRAIN만** 재fit
  ⑤ MLP-AE 재학습 (동일 config)
  ⑥ 스코어러(μ·sd·조건화 정밀도 P) 재산출
  ⑦ calib 앵커 재산출(새 VAL 분포) · drift baseline B0 재산출
  ⑧ 버전 태깅 + 번들 통째 저장 (model·scaler·scorer·calib·drift·feature_spec·manifest)

주의: 재학습 = 세트 교체(버전 불일치 금지). seg1↔seg2 역방향 score 상승은
레짐 전환의 대칭성(정상 동작).

CLI 예:
  python -m ae_pipeline.retrain \
    --data ../Data/merged_data_v3.parquet --out ./bundle_seg2 \
    --regime seg2 --normal-col C6 --normal-value C6_0 \
    --model-version z16_rev3_seg2 --calib-version calib_v2
"""
from __future__ import annotations

import argparse
import logging
import platform
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import __version__
from .constants import (STR_COLS, CORRUPT_COL, SEED, seed_all,
                        feat_weight_vector, sha1_8)
from .features import prepare_frame, find_regime_boundary, extract_features, build_feature_spec
from .model import ADOPTED_CFG, train_ae, build_scorer
from .calibration import fit_calibration, apply_calibration, false_alarm_rate
from .drift import fit_drift_baseline
from . import io_bundle

log = logging.getLogger("ae.retrain")   # 헌법 6-1: print() 금지 — logging 사용

L5_FALSE_ALARM_MAX = 0.02      # DoD5 오경보 상한 (REPORT_05 실측 1.53%) — 헌법 6-1 매직넘버 금지
MIN_NORMAL_WAFERS = 20         # 재학습 가능 최소 정상셋 크기


# ── 데이터 로딩 ────────────────────────────────────────────────────────────
def load_data(path) -> pd.DataFrame:
    """parquet/csv 로딩 (문자열 컬럼 dtype 고정)."""
    path = Path(path)
    if path.suffix == ".parquet":
        return pd.read_parquet(path)
    dtypes = {c: "string" for c in STR_COLS}
    dtypes[CORRUPT_COL] = "string"
    return pd.read_csv(path, dtype=dtypes, low_memory=False)


# ── 정상셋 선택 ────────────────────────────────────────────────────────────
def select_normal_wafers(df, regime=None, normal_col=None, normal_value=None,
                         wafers=None) -> list:
    """새 정상 wafer 집합을 시간순으로 반환.

    우선순위: wafers(명시 목록) > regime(seg1/seg2) [+ normal_col==normal_value 필터].
    """
    if wafers:
        sub = df[df["C64"].isin(set(map(str, wafers)))]
    else:
        sub = df
        if regime in ("seg1", "seg2"):
            reg = find_regime_boundary(df)
            if "seg1_wafers" not in reg:
                raise ValueError("레짐 경계를 찾지 못함 (C33 리셋 없음). --wafers-file 사용.")
            keep = set(reg[f"{regime}_wafers"])
            sub = df[df["C64"].isin(keep)]
        if normal_col and normal_value is not None:
            sub = sub[sub[normal_col].astype(str) == str(normal_value)]
    order = sub.groupby("C64")["C10"].min().sort_values(kind="mergesort")
    return order.index.tolist()


def time_split(wafers_ordered, val_frac=0.2):
    """시간순 정렬된 wafer → TRAIN/VAL (앞 (1-val_frac), 뒤 val_frac)."""
    cut = int(len(wafers_ordered) * (1 - val_frac))
    return wafers_ordered[:cut], wafers_ordered[cut:]


def _transform(scaler, F, feat_cols):
    return scaler.transform(F.reindex(columns=feat_cols, fill_value=0.0))


# ── CT② 실행 ──────────────────────────────────────────────────────────────
def run_ct2(data_path, out_dir, regime=None, normal_col=None, normal_value=None,
            wafers=None, val_frac=0.2, seed=SEED,
            model_version="z16_rev3_seg2", calib_version="calib_v2",
            cfg_overrides=None, device=None, verbose=True) -> dict:
    """전체 CT② 재학습 → 번들 저장. summary 딕셔너리 반환."""
    import torch  # 지연 import

    t_start = time.time()
    seed_all(seed)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # ① 로딩 + 전처리
    df_raw = load_data(data_path)
    df, n_dedup = prepare_frame(df_raw)

    # ② 정상셋 선택 + 시간순 split
    normal_ordered = select_normal_wafers(df, regime, normal_col, normal_value, wafers)
    if len(normal_ordered) < MIN_NORMAL_WAFERS:
        raise ValueError(f"정상셋이 너무 작음(n={len(normal_ordered)} < {MIN_NORMAL_WAFERS}). 재학습 불가.")
    train_w, val_w = time_split(normal_ordered, val_frac)

    # ③ 피처 추출 (TRAIN 컬럼을 스펙 기준으로)
    feats_tr = extract_features(df[df["C64"].isin(set(train_w))]).reindex(train_w).fillna(0.0)
    feat_cols = list(feats_tr.columns)
    feats_val = extract_features(df[df["C64"].isin(set(val_w))]).reindex(val_w).fillna(0.0)

    # ④ QuantileTransformer(normal) fit=TRAIN만 (불가침 3)
    from sklearn.preprocessing import QuantileTransformer
    scaler = QuantileTransformer(
        output_distribution="normal",
        n_quantiles=min(1000, len(feats_tr)),
        subsample=10 ** 9, random_state=seed,
    ).fit(feats_tr)
    X_tr = _transform(scaler, feats_tr, feat_cols)
    X_val = _transform(scaler, feats_val, feat_cols)
    w_vec = feat_weight_vector(feat_cols)

    # ⑤ MLP-AE 재학습 (동일 config)
    cfg = dict(ADOPTED_CFG)
    if cfg_overrides:
        cfg.update({k: v for k, v in cfg_overrides.items() if v is not None})
    model, val_loss, n_ep = train_ae(X_tr, X_val, w_vec, seed=seed, device=device, **cfg)

    # ⑥ 스코어러 재산출 (조건화 정밀도)
    scorer = build_scorer(model, X_val, feat_cols, w_vec, device=device)
    recon_val = scorer.recon_rmse(X_val)

    # ⑦ calib · drift 재산출
    raw_val = scorer.ae_raw(X_val)
    calib = fit_calibration(raw_val)
    sc_val = apply_calibration(raw_val, calib)           # 시간순 VAL 스트림
    drift_cfg = fit_drift_baseline(sc_val)
    l5 = false_alarm_rate(sc_val, calib["qual_threshold"])

    # ⑧ 버전 태깅 + 번들 저장
    A = io_bundle.ARTIFACT_NAMES
    torch.save(model.state_dict(), out_dir / A["model"])
    io_bundle.save_scaler(scaler, out_dir / A["scaler"])
    scorer.save_stats(out_dir / A["scorer"])
    io_bundle.save_json(calib, out_dir / A["calib"])
    io_bundle.save_json(drift_cfg, out_dir / A["drift"])
    io_bundle.save_json(build_feature_spec(feat_cols), out_dir / A["feature_spec"])

    dt = time.time() - t_start
    meta = {
        "package_version": __version__,
        "ae_model_version": model_version,
        "ae_calib_version": calib_version,
        "arch": "MLP-AE D→64→32→z16→32→64→D (GELU·LayerNorm·dropout 0.05)",
        "score_contract": "conditioned residual Mahalanobis (단일 ae_raw, 불가침 12)",
        "train_config": cfg,
        "seed": seed,
        "device": scorer.device,
        "n_features": len(feat_cols),
        "set_sizes": {"train": len(train_w), "val": len(val_w), "dedup_removed": n_dedup},
        "set_hashes": {"train": sha1_8(train_w), "val": sha1_8(val_w)},
        "selection": {"regime": regime, "normal_col": normal_col,
                      "normal_value": normal_value, "explicit_wafers": bool(wafers)},
        "metrics": {"val_loss": round(float(val_loss), 6), "n_epoch": int(n_ep),
                    "recon_rmse_val": round(float(recon_val), 4),
                    "L5_false_alarm": round(float(l5), 4),
                    "val_score_mean": round(float(sc_val.mean()), 4),
                    "val_score_p95": round(float(np.percentile(sc_val, 95)), 4),
                    "scorer_eff_rank": None if scorer.eff_rank is None else round(scorer.eff_rank, 3),
                    "scorer_cond_used": None if scorer.cond_used is None else round(scorer.cond_used, 3),
                    "drift_baseline_B0": round(float(drift_cfg["baseline_B0"]), 4)},
        "retrain_seconds": round(dt, 1),
        "runtime": {"python": platform.python_version()},
        "note": "재학습 = 세트 교체. model/scaler/scorer/calib/drift 버전 동기(불가침 12).",
    }
    manifest = io_bundle.write_manifest(out_dir, meta)

    if verbose:
        log.info("── CT② 재학습 완료 (%.1fs · %dep · device=%s) ──", dt, n_ep, scorer.device)
        log.info("  정상셋: TRAIN %d / VAL %d (dedup -%d)", len(train_w), len(val_w), n_dedup)
        log.info("  VAL loss %.5f · recon RMSE %.3f · eff_rank %.2f · cond %.1f",
                 val_loss, recon_val, scorer.eff_rank, scorer.cond_used)
        log.info("  calib 앵커 raw=%s → %s",
                 [round(x, 1) for x in calib["anchors_x"]], calib["anchors_y"])
        log.info("  L5 오경보(VAL>%.1f) %.3f %s · drift B0 %.3f",
                 calib["qual_threshold"], l5,
                 "≤2% OK" if l5 <= L5_FALSE_ALARM_MAX else "★>2% 앵커 조정 검토",
                 drift_cfg["baseline_B0"])
        log.info("  번들: %s  (버전 %s / %s)", out_dir, model_version, calib_version)
        log.info("  ※ 다음: 새 정상 recon 정상화 확인 + Qual 5기준 재확인(REPORT 절차) 후 운영 승격.")
    # 헌법 3-3: 재학습 시 models/CHANGELOG.md 기록 의무 (7장 "자주 하는 실수" 등재 항목).
    # verbose 와 무관하게 항상 띄운다 — 기록 누락은 verbose 설정으로 면제되지 않는다.
    log.warning("⚠️ 잊지 말 것 — models/CHANGELOG.md 에 즉시 기록 (헌법 3-3): "
                "버전 %s | 날짜 %s | 담당 A | recon RMSE %.3f · L5 %.3f | 피처 %d개 | 변경 사유",
                model_version, time.strftime("%Y-%m-%d"), recon_val, l5, len(feat_cols))
    return {"out_dir": str(out_dir), "manifest": manifest}


# ── CLI ───────────────────────────────────────────────────────────────────
def _read_wafers_file(path):
    if not path:
        return None
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [ln.strip() for ln in lines if ln.strip()]


def build_argparser():
    ap = argparse.ArgumentParser(
        prog="ae_pipeline.retrain",
        description="ae_v3 AE — CT② 전체 재학습 파이프라인 (계획 §10-4)")
    ap.add_argument("--data", required=True, help="merged_data_v3.parquet/.csv 경로")
    ap.add_argument("--out", required=True, help="번들 출력 폴더")
    ap.add_argument("--regime", choices=["seg1", "seg2"], default=None,
                    help="C33 리셋 기준 레짐 선택")
    ap.add_argument("--normal-col", default=None, help="정상 필터 컬럼 (예: C6)")
    ap.add_argument("--normal-value", default=None, help="정상 필터 값 (예: C6_0)")
    ap.add_argument("--wafers-file", default=None,
                    help="정상 wafer(C64) 목록 파일 (한 줄 하나) — regime보다 우선")
    ap.add_argument("--val-frac", type=float, default=0.2, help="VAL 비율 (뒤쪽 시간)")
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--model-version", default="z16_rev3_seg2")
    ap.add_argument("--calib-version", default="calib_v2")
    ap.add_argument("--max-ep", type=int, default=None, help="학습 에폭 상한 override")
    ap.add_argument("--patience", type=int, default=None, help="조기종료 patience override")
    ap.add_argument("--device", default=None, help="cuda/cpu (기본 자동)")
    return ap


def main(argv=None):
    """CLI 진입점 — logging 구성 후 CT② 실행 (헌법 6-1: print 금지)."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s │ %(levelname)-7s │ [ae.retrain] %(message)s")
    args = build_argparser().parse_args(argv)
    run_ct2(
        data_path=args.data, out_dir=args.out,
        regime=args.regime, normal_col=args.normal_col, normal_value=args.normal_value,
        wafers=_read_wafers_file(args.wafers_file),
        val_frac=args.val_frac, seed=args.seed,
        model_version=args.model_version, calib_version=args.calib_version,
        cfg_overrides={"max_ep": args.max_ep, "patience": args.patience},
        device=args.device,
    )


if __name__ == "__main__":
    main()
