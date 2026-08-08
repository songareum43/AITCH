# -*- coding: utf-8 -*-
"""CT² 자동 검증 게이트 + 입력 어댑터 테스트 (WP-1·WP-2 DoD / 헌법 3-3 ③).

DoD 대응:
  · WP-1  입력 어댑터   : `_ts`→C10 매핑 · C46 합성 · 파싱 실패 행 스킵 · 시간축 부재 시 중단
                          · manifest 기록용 적용 내역 · `--input-schema merged` 오지정 방어
  · WP-2  게이트 PASS   : 정상(조용 + 민감) 스코어러 → 전 항목 통과
  · WP-2  게이트 FAIL   : ★S2 개통 조건 ①의 "막을 수 있음" 실증 — 3종 재현 케이스
                          ⓐ 깡통 모델(전부 0점 = 조용하지만 아무것도 못 잡음) → C1 차단
                          ⓑ 소표본 VAL → D1 차단
                          ⓒ 앵커 뭉침/붕괴 → D2 차단
  · 임계 로드           : `ct.ct2_gate_*` override 적용

설계 의도: 게이트 로직을 **torch 없이** 검증한다. `check_quiet_and_thresholds` ·
`probe_detection` 은 스코어러에서 `ae_raw`/`recon_rmse` 만 요구하는 덕타이핑 경계이므로
스텁으로 정상·깡통 모델을 재현할 수 있다. 결정적(난수 없음) 이라 재현성 100%.

실행: python -m pytest tests/test_ct2_gate.py -q
"""

import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("pandas")
pytest.importorskip("numpy")
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
AE_DIR = REPO_ROOT / "src" / "agent_a_mlops" / "Autoencoder"
sys.path.insert(0, str(AE_DIR))

from ae_pipeline import retrain as R                    # noqa: E402  (torch 무의존 — 지연 import)
from ae_pipeline import validate_bundle as V            # noqa: E402
from ae_pipeline.constants import CH_SETTLE_CONT        # noqa: E402


# ══════════════════════════════════════════════════════════════════════════
# WP-1 — 입력 스키마 어댑터
# ══════════════════════════════════════════════════════════════════════════

def _ct2_csv_frame(n_wafer=3, rows_per_step=2, bad_ts=0) -> pd.DataFrame:
    """조립 스크립트(Kafka 경로) 산출 형태 모사 — `_ts` 있고 C10·C46 없음."""
    recs = []
    t = pd.Timestamp("2026-07-30T00:00:00Z")
    for w in range(n_wafer):
        for step in (3, 4):
            for i in range(rows_per_step):
                t = t + pd.Timedelta(seconds=1)
                recs.append({"C64": f"W{w}", "C24": "SIM_CH_1", "C7": step,
                             "C42": 0 if step == 4 else 1, "C41": i, "C20": "LOT_1",
                             "_ts": t.isoformat(), "C11": 1.0 + i, "C33": 100.0})
    for _ in range(bad_ts):
        recs.append({"C64": "WX", "C24": "SIM_CH_1", "C7": 4, "C42": 0, "C41": 0,
                     "C20": "LOT_1", "_ts": "not-a-timestamp", "C11": 1.0, "C33": 100.0})
    return pd.DataFrame(recs)


def test_detect_input_schema():
    """C10·C46 동시 존재 = merged, 하나라도 없으면 ct2."""
    assert R.detect_input_schema(_ct2_csv_frame()) == "ct2"
    merged = _ct2_csv_frame().rename(columns={"_ts": "C10"}).assign(C46=0)
    assert R.detect_input_schema(merged) == "merged"


def test_adapter_maps_ts_and_synthesizes_c46():
    """`_ts`→C10(datetime, tz-naive) 매핑 + C46 합성 + 적용 내역 기록."""
    df, applied = R.adapt_ct2_trainset(_ct2_csv_frame(n_wafer=2, rows_per_step=3))

    assert "C10" in df.columns and "C46" in df.columns
    assert pd.api.types.is_datetime64_any_dtype(df["C10"])
    assert df["C10"].dt.tz is None, "merged 경로와 dtype 정합 — tz-naive 여야 함"

    # C46 = (C64, C7) 그룹 내 0-기반 순번
    for (w, s), g in df.groupby(["C64", "C7"]):
        assert sorted(g["C46"].tolist()) == list(range(len(g))), f"{w}/{s} 순번 불연속"

    assert "_ts->C10" in applied["mapped"]
    assert "C46" in applied["synthesized"]
    assert applied["schema"] == "ct2"
    # dedup 무력화 사실이 기록에 남아야 한다 (조용한 변환 금지)
    assert any("dedup" in n for n in applied["notes"])


def test_adapter_skips_unparsable_ts_and_records_count():
    """`_ts` 파싱 실패 행은 스킵 + 건수 기록 (헌법 6-2 준용)."""
    df, applied = R.adapt_ct2_trainset(_ct2_csv_frame(n_wafer=2, bad_ts=3))
    assert "WX" not in set(df["C64"]), "파싱 실패 행이 남아 있음"
    assert any("3행 스킵" in n for n in applied["notes"])


def test_adapter_raises_without_time_axis():
    """C10·_ts 둘 다 없으면 정렬 불가 → 조용히 진행하지 않고 중단."""
    df = _ct2_csv_frame().drop(columns=["_ts"])
    with pytest.raises(ValueError, match="시간축"):
        R.adapt_ct2_trainset(df)


def test_adapter_raises_when_all_rows_unparsable():
    """전 행 파싱 실패 → 빈 프레임으로 학습에 들어가지 않는다."""
    df = _ct2_csv_frame(n_wafer=0, bad_ts=4)
    with pytest.raises(ValueError, match="행 0"):
        R.adapt_ct2_trainset(df)


def test_prepare_input_merged_force_guard():
    """--input-schema merged 오지정 시 필수 컬럼 부재를 알려준다 (조용한 진행 금지)."""
    with pytest.raises(ValueError, match="merged"):
        R.prepare_input(_ct2_csv_frame(), input_schema="merged")


def test_holdout_carve_keeps_calib_fit_floor():
    """홀드아웃을 떼도 남는 적합 표본이 게이트 하한(D4) 이상이어야 한다.

    학습만 통과하고 게이트 D4가 매번 FAIL 하는 조합(적합 표본 20~99장)을 만들지 않는다.
    """
    g = V.load_gate_params()
    assert R.MIN_CALIB_FIT_WAFERS >= g["min_val_wafers"], \
        "retrain 의 적합 표본 하한이 게이트 D4 하한보다 낮다 (항상 FAIL 조합)"
    for n_val in (200, 260, 400):
        fit, hold = R._carve_gate_holdout([f"W{i}" for i in range(n_val)], R.GATE_HOLDOUT_FRAC)
        if hold:
            assert len(fit) >= R.MIN_CALIB_FIT_WAFERS, (n_val, len(fit))
            assert len(hold) >= R.MIN_GATE_HOLDOUT_WAFERS, (n_val, len(hold))


def test_holdout_carve_skips_when_too_small():
    """적합 표본 하한을 못 지키면 홀드아웃을 떼지 않는다 (calib 을 깎는 쪽이 더 위험)."""
    fit, hold = R._carve_gate_holdout([f"W{i}" for i in range(60)], R.GATE_HOLDOUT_FRAC)
    assert hold == [] and len(fit) == 60


def test_holdout_carve_disabled_by_zero_frac():
    fit, hold = R._carve_gate_holdout([f"W{i}" for i in range(400)], 0.0)
    assert hold == [] and len(fit) == 400


def test_prepare_input_merged_passthrough():
    """merged 입력은 손대지 않는다 (기존 재현 경로 무영향)."""
    merged = _ct2_csv_frame().rename(columns={"_ts": "C10"}).assign(C46=0)
    out, applied = R.prepare_input(merged, input_schema="auto")
    assert applied["schema"] == "merged" and not applied["mapped"]
    pd.testing.assert_frame_equal(out, merged)


# ══════════════════════════════════════════════════════════════════════════
# WP-2 — 게이트: 스텁 스코어러
# ══════════════════════════════════════════════════════════════════════════

class SubspaceScorer:
    """정상 스코어러 — AE의 동작 원리를 최소로 재현한 참조 구현 대역.

    실 AE가 "정상엔 조용, 이탈엔 민감"할 수 있는 이유는 정상 데이터가 **저차원 다양체**에
    놓여 있어 재구성이 되기 때문이다. 이 스텁은 그 구조만 남긴다: 정상 VAL의 주부분공간
    (rank k)을 기준으로 잡고, 잔차 r = 부분공간 직교성분으로 스코어를 만든다.
      · 정상 행 → r ≈ 관측노이즈(작음) → ae_raw 낮음
      · 단일채널 kσ 주입 → 주입분 대부분이 부분공간 밖 → r 급증 → ae_raw 높음
    단순 "평균으로부터의 거리"로 만들면 정상 산포와 주입분이 같은 축에 섞여 4σ 주입조차
    P98.5 문턱을 겨우 넘는다 — 그건 AE가 아니라 단순 이상치 탐지의 한계다.
    """

    def __init__(self, X_normal, w_vec, rank=3):
        X = np.asarray(X_normal, float)
        self.mu = X.mean(axis=0)
        _u, _s, vt = np.linalg.svd(X - self.mu, full_matrices=False)
        self.basis = vt[:rank]                        # 정상 다양체 (행 = 주방향)
        self.w_vec = np.asarray(w_vec, float)
        self.resid_sd = float(np.sqrt((self._resid(X) ** 2).mean())) + 1e-9

    def _resid(self, X):
        d = np.asarray(X, float) - self.mu
        return d - (d @ self.basis.T) @ self.basis    # 부분공간 직교성분

    def ae_raw(self, X):
        z = self._resid(X) / self.resid_sd
        return (self.w_vec * z ** 2).sum(axis=1)

    def recon_rmse(self, X):
        r = self._resid(X)
        return float(np.sqrt((self.w_vec * r ** 2).mean()))


class DeadScorer:
    """★깡통 모델 — 모든 입력에 동일 최저점. 조용하지만 아무것도 못 잡는다.

    B·D군(조용함)만 보는 게이트는 이 모델을 만점으로 통과시킨다. C군(프로브)의
    존재 이유를 실증하는 반례 케이스.
    """

    def ae_raw(self, X):
        return np.zeros(len(np.asarray(X, float)))

    def recon_rmse(self, X):
        return 0.01


class LoudScorer:
    """정상에서도 시끄러운 모델 — 기존 캘리 기준으로 전부 임계 초과."""

    def __init__(self, inner, factor=1e3):
        self.inner, self.factor = inner, float(factor)

    def ae_raw(self, X):
        return self.inner.ae_raw(X) * self.factor

    def recon_rmse(self, X):
        return self.inner.recon_rmse(X) * self.factor


class IdentityScaler:
    """번들 scaler 대역 — 컬럼 정렬만 하고 값은 그대로 (게이트 로직 격리 검증용)."""

    def __init__(self, cols):
        self.cols = list(cols)

    def transform(self, F):
        return np.asarray(pd.DataFrame(F).reindex(columns=self.cols, fill_value=0.0), float)


def _val_features(n=200, seed=7, latent=3, noise=0.05):
    """정상 VAL 피처 모사 — 부록 A 정착 연속 채널의 `_s_mean` 컬럼.

    저차원 잠재구조(latent) + 소량 관측노이즈 = 실 FDC 정상 데이터의 상관 구조.
    """
    rng = np.random.default_rng(seed)
    cols = [f"{ch}_s_mean" for ch in CH_SETTLE_CONT]
    A = rng.normal(size=(len(cols), latent))
    Z = rng.normal(size=(n, latent))
    X = Z @ A.T + rng.normal(scale=noise, size=(n, len(cols)))
    X = X + np.arange(10.0, 10.0 + len(cols))          # 채널별 오프셋 (물리량 대역)
    return pd.DataFrame(X, columns=cols)


def _gate(**over):
    g = dict(V.DEFAULTS)
    g.update(over)
    return g


def _calib_from(scorer, X, **over):
    """실 파이프라인과 동일하게 정상 VAL raw 분포에서 캘리를 산출 (ECDF 앵커).

    임계를 손으로 박으면 스텁 스케일에 맞춘 자기충족 테스트가 된다 — `fit_calibration`
    을 그대로 써서 "0.2 = VAL P98.5" 계약 위에서 게이트를 검증한다.
    """
    from ae_pipeline.calibration import fit_calibration
    c = fit_calibration(scorer.ae_raw(X))
    c.update(over)
    return c


def _healthy_setup(n=200):
    """(feats, cols, scaler, X, scorer, calib) — 정상 번들 대역 일습."""
    from ae_pipeline.constants import feat_weight_vector
    feats = _val_features(n)
    cols = list(feats.columns)
    scaler = IdentityScaler(cols)
    X = scaler.transform(feats)
    scorer = SubspaceScorer(X, feat_weight_vector(cols))
    return feats, cols, scaler, X, scorer, _calib_from(scorer, X)


# ── PASS 경로 ──────────────────────────────────────────────────────────────

def test_gate_passes_for_healthy_bundle():
    """정상 스코어러 + 충분한 VAL + 건전한 앵커 → B·C·D 전 항목 PASS."""
    feats, cols, scaler, X, scorer, calib = _healthy_setup()
    gate = _gate()

    qd, metrics = V.check_quiet_and_thresholds(scorer, X, calib, gate, len(feats))
    assert all(c["pass"] for c in qd), [c for c in qd if not c["pass"]]
    assert metrics["l5"] <= gate["l5_max"]
    # "0.2 = VAL P98.5" 계약 → L5 는 1.5% 근방에 앉는다 (REPORT_05 실측 1.53%와 동일 구조)
    assert metrics["l5"] == pytest.approx(0.015, abs=0.01)

    pr, detail = V.probe_detection(scorer, scaler, feats, cols, calib, gate)
    assert all(c["pass"] for c in pr), [c for c in pr if not c["pass"]]
    assert detail["by_sigma"]["4sigma"] >= gate["probe_min_detect"]


def test_probe_detection_is_monotone_in_sigma():
    """교란이 커지면 검출률이 떨어지지 않는다 (프로브 채점기 자체의 건전성)."""
    feats, cols, scaler, X, scorer, calib = _healthy_setup()
    _, detail = V.probe_detection(scorer, scaler, feats, cols, calib, _gate())
    rates = [detail["by_sigma"][f"{k:g}sigma"] for k in V.DEFAULTS["probe_sigma_grid"]]
    assert rates == sorted(rates), f"단조 아님: {rates}"


def test_probe_is_deterministic():
    """프로브 채점에 난수가 없다 — 같은 입력이면 같은 결과 (S2 조건 ③의 하한 보장)."""
    feats, cols, scaler, X, scorer, calib = _healthy_setup()
    a = V.probe_detection(scorer, scaler, feats, cols, calib, _gate())[1]["by_sigma"]
    b = V.probe_detection(scorer, scaler, feats, cols, calib, _gate())[1]["by_sigma"]
    assert a == b


def test_probe_does_not_mutate_input_features():
    """프로브 주입이 원본 VAL 피처를 오염시키지 않는다 (불가침 2 — 격리)."""
    feats, cols, scaler, X, scorer, calib = _healthy_setup()
    before = feats.copy(deep=True)
    V.probe_detection(scorer, scaler, feats, cols, calib, _gate())
    pd.testing.assert_frame_equal(feats, before)


# ── ★FAIL 재현 (S2 개통 조건 ①) ─────────────────────────────────────────────

def test_gate_blocks_dead_model():
    """ⓐ 깡통 모델 — 조용함(B)은 통과하지만 프로브 검출률 0 → C1 차단.

    ★게이트의 존재 이유를 실증하는 케이스: B·D군만으로는 막히지 않는다.
    """
    feats, cols, scaler, X, healthy, calib = _healthy_setup()
    dead = DeadScorer()
    gate = _gate()

    qd, _ = V.check_quiet_and_thresholds(dead, X, calib, gate, len(feats))
    quiet = {c["check"]: c["pass"] for c in qd}
    assert quiet["B1_L5_오경보율"] and quiet["B2_recon_RMSE"] and quiet["B4_calib②_VAL_P95"], \
        "깡통 모델은 조용함 항목을 통과한다 — 그래서 C군(프로브)이 필요하다"

    pr, detail = V.probe_detection(dead, scaler, feats, cols, calib, gate)
    failed = [c["check"] for c in pr if not c["pass"]]
    assert "C1_프로브_검출률" in failed, "깡통 모델이 게이트를 통과했다 (문지기 실패)"
    assert detail["by_sigma"]["6sigma"] == 0.0


def test_gate_blocks_small_val_sample():
    """ⓑ 소표본 VAL → D1 차단 (min_val_wafers 미달)."""
    feats, _cols, _scaler, X, scorer, calib = _healthy_setup(n=30)
    qd, _ = V.check_quiet_and_thresholds(scorer, X, calib, _gate(), len(feats))
    failed = [c["check"] for c in qd if not c["pass"]]
    assert "D1_B군_표본_하한" in failed


def test_gate_blocks_collapsed_anchors():
    """ⓒ 앵커 뭉침 → D2 차단 (소표본 붕괴 신호)."""
    feats, _cols, _scaler, X, scorer, calib = _healthy_setup()
    clumped = {**calib, "anchors_x": [1.0, 1.0001, 1.0002, 1.0003, 60.0]}
    qd, _ = V.check_quiet_and_thresholds(scorer, X, clumped, _gate(), len(feats))
    failed = [c["check"] for c in qd if not c["pass"]]
    assert "D2_앵커_간격_비율" in failed


def test_gate_blocks_zero_span_anchors():
    """앵커 전 구간 동일(span=0) → 분모 0을 예외 대신 FAIL로 처리."""
    feats, _cols, _scaler, X, scorer, calib = _healthy_setup()
    flat = {**calib, "anchors_x": [2.0] * 5}
    qd, _ = V.check_quiet_and_thresholds(scorer, X, flat, _gate(), len(feats))
    assert "D2_앵커_간격_비율" in [c["check"] for c in qd if not c["pass"]]


def test_gate_blocks_malformed_calib_without_crashing():
    """앵커 구조 위반(길이 불일치·1개) → 예외가 아니라 critical FAIL + 스코어링 미시도.

    `apply_calibration` 이 던지는 예외를 그대로 흘리면 게이트가 판정(exit 2) 대신
    실행 오류(exit 1)로 끝나 리포트에 사유가 남지 않는다.
    """
    feats, _cols, _scaler, X, scorer, calib = _healthy_setup()
    for bad in ([1.0], [1.0, 2.0, 3.0]):                  # anchors_y 는 5개 유지 → 길이 불일치
        qd, metrics = V.check_quiet_and_thresholds(scorer, X, {**calib, "anchors_x": bad},
                                                   _gate(), len(feats))
        d2 = next(c for c in qd if c["check"] == "D2_앵커_간격_비율")
        assert not d2["pass"] and d2["critical"], bad
        assert metrics["scored"] is False, "깨진 캘리로 스코어링을 시도했다"
        assert not any(c["check"].startswith("B") for c in qd), "B군은 산출되지 않아야 한다"


def test_calib_contract_accepts_healthy_anchors():
    """정상 캘리는 구조 검사를 통과하고 스코어링을 허용한다."""
    _f, _c2, _s, X, scorer, calib = _healthy_setup()
    checks, scorable = V.check_calib_contract(calib, _gate())
    assert scorable and all(c["pass"] for c in checks)


def test_gate_blocks_noisy_model():
    """ⓓ 정상에서 시끄러운 모델 → B1(L5)·B4(P95) 차단 (오경보 폭주 방어)."""
    feats, _cols, _scaler, X, healthy, calib = _healthy_setup()
    qd, _ = V.check_quiet_and_thresholds(LoudScorer(healthy), X, calib, _gate(), len(feats))
    failed = [c["check"] for c in qd if not c["pass"]]
    assert "B1_L5_오경보율" in failed and "B4_calib②_VAL_P95" in failed


def test_probe_fails_when_no_target_channels():
    """feature_spec 이 부록 A와 어긋나 주입 대상이 0이면 critical FAIL."""
    feats = pd.DataFrame({"junk_a": [1.0, 2.0], "junk_b": [3.0, 4.0]})
    cols = list(feats.columns)
    pr, detail = V.probe_detection(DeadScorer(), IdentityScaler(cols), feats, cols,
                                   _calib_from(DeadScorer(), np.zeros((2, 2))), _gate())
    assert not pr[0]["pass"] and pr[0]["critical"] and detail["targets"] == []


# ══════════════════════════════════════════════════════════════════════════
# 임계 로드 (6-1)
# ══════════════════════════════════════════════════════════════════════════

def test_load_gate_params_reads_repo_params():
    """리포 params.yaml 의 `ct.ct2_gate_*` 가 DEFAULTS 를 덮어쓴다.

    값은 **2026-08-06 기준 개정 v1** (`docs/CT2_게이트_기준_개정_v1_2026-08-06.md`):
      · l5_max 0.02 → **0.04** — 홀드아웃은 배회 포함 실운영 표본이고, 6라운드 실측 초과율이
        3.2~3.8% 에 안착하며 홀드아웃 구성 우연만으로 3.17↔6.67% 출렁였다(n=600 꼬리 분산).
      · probe_min_detect 0.90 → **0.875** — 4σ 검출률이 88.5~91.6% 진동으로 90% 경계 걸침.
    ⚠️ 값 자체를 못박는 테스트다 — params 를 다시 컷오버하면 **여기도 같은 PR 에서** 갱신할 것
    (7장 규칙: config→테스트 방향 표류는 런타임이 안 깨지고 CI 만 red 로 남는다).
    """
    p = V.load_gate_params()
    assert set(V.DEFAULTS) <= set(p), "DEFAULTS 키가 유실되면 게이트 항목이 조용히 빠진다"
    assert p["l5_max"] == pytest.approx(0.04)
    assert p["probe_min_detect"] == pytest.approx(0.875)


def test_load_gate_params_override(tmp_path):
    """override 적용 + 미기재 키는 DEFAULTS 유지."""
    y = tmp_path / "params.yaml"
    y.write_text("ct:\n  ct2_gate_l5_max: 0.05\n  ct2_gate_probe_sigma: 2.0\n",
                 encoding="utf-8")
    p = V.load_gate_params(y)
    assert p["l5_max"] == 0.05 and p["probe_sigma"] == 2.0
    assert p["min_val_wafers"] == V.DEFAULTS["min_val_wafers"]


def test_load_gate_params_survives_missing_file(tmp_path):
    """params 로드 실패 시 게이트가 죽지 않고 기본값으로 계속 (경고만)."""
    p = V.load_gate_params(tmp_path / "nope.yaml")
    assert p == V.DEFAULTS


def test_gate_params_present_in_repo_config():
    """params.yaml 에 ct2 게이트 키·스위치가 실제로 등재돼 있는지 (문서-코드 동기)."""
    import yaml
    ct = yaml.safe_load((REPO_ROOT / "config" / "params.yaml").read_text(encoding="utf-8"))["ct"]
    for k in ("ct2_auto_promote", "ct2_retrain_cmd", "ct2_validate_cmd", "ct2_cmd_cwd"):
        assert k in ct, f"params.yaml ct.{k} 미등재"
    assert ct["ct2_auto_promote"] is False, "자동 배포 스위치는 개통 조건 충족 전 false 여야 한다"
    assert ct["ct2_retrain_cmd"], "retrain 인터페이스 미등재면 오케스트레이터가 IFACE_WAIT"
    for k in V.DEFAULTS:
        assert f"ct2_gate_{k}" in ct, f"params.yaml ct.ct2_gate_{k} 미등재"


# ══════════════════════════════════════════════════════════════════════════
# 리포트 계약 (오케스트레이터·Brief 소비)
# ══════════════════════════════════════════════════════════════════════════

def test_check_record_shape():
    """검사 레코드 스키마 — 리포트 JSON 소비자(Brief·ct_decisions) 계약."""
    c = V._c("X1_테스트", False, "detail", critical=True)
    assert set(c) == {"check", "pass", "detail", "critical"}
    assert c["pass"] is False and c["critical"] is True
    json.dumps(c, ensure_ascii=False)          # 직렬화 가능해야 한다


def test_integrity_reports_missing_bundle_files(tmp_path):
    """번들 7파일 누락 → A1 critical FAIL 후 조기 반환 (해시 검사 무의미)."""
    checks = V.check_bundle_files(tmp_path)
    assert len(checks) == 1 and checks[0]["check"] == "A1_번들_7파일_완결"
    assert not checks[0]["pass"] and checks[0]["critical"]


def test_integrity_runs_before_manifest_read(tmp_path):
    """파일 검사가 manifest 판독보다 먼저 — 그래야 FAIL(2)이 실행오류(1)로 강등되지 않는다.

    manifest 없는 폴더에 `check_bundle_files` 를 걸어도 예외가 아니라 FAIL 레코드가 나온다.
    """
    for name in ("model_seed42.pt", "scaler.pkl", "scorer.npz", "calib.json",
                 "drift.json", "feature_spec.json"):
        (tmp_path / name).write_text("x", encoding="utf-8")   # manifest.json 만 누락
    checks = V.check_bundle_files(tmp_path)
    assert checks[0]["check"] == "A1_번들_7파일_완결" and not checks[0]["pass"]
    assert "manifest.json" in checks[0]["detail"]


def test_sha256_item_count_is_checked(tmp_path):
    """manifest 에 sha256 키가 없으면 '불일치 0건'으로 통과하던 구멍을 막는다."""
    import json as _json
    for name in ("model_seed42.pt", "scaler.pkl", "scorer.npz", "calib.json",
                 "drift.json", "feature_spec.json"):
        (tmp_path / name).write_text("x", encoding="utf-8")
    (tmp_path / "manifest.json").write_text(_json.dumps({"ae_model_version": "v"}),
                                            encoding="utf-8")
    checks = V.check_bundle_files(tmp_path)
    a2 = next(c for c in checks if c["check"] == "A2_manifest_sha256")
    assert not a2["pass"] and a2["critical"] and "부족" in a2["detail"]


def test_holdout_absence_is_surfaced(tmp_path):
    """홀드아웃이 없으면 D3 가 FAIL — B군의 항진명제화를 조용히 넘기지 않는다."""
    import json as _json
    (tmp_path / "manifest.json").write_text(
        _json.dumps({"set_hashes": {"val": None, "gate": None}}), encoding="utf-8")
    checks = V.check_set_hashes(tmp_path, ["W0", "W1"], [], _gate())
    d3 = next(c for c in checks if c["check"] == "D3_게이트_홀드아웃")
    assert not d3["pass"] and "항진명제" in d3["detail"] and "배포 불가" in d3["detail"]


def test_holdout_presence_passes(tmp_path):
    """홀드아웃이 있으면 D3 PASS + 게이트 세트 해시도 대조된다."""
    import json as _json
    from ae_pipeline.constants import sha1_8
    val = [f"W{i}" for i in range(120)]
    hold = [f"H{i}" for i in range(110)]
    (tmp_path / "manifest.json").write_text(
        _json.dumps({"set_hashes": {"val": sha1_8(val), "gate": sha1_8(hold)}}),
        encoding="utf-8")
    checks = V.check_set_hashes(tmp_path, val, hold, _gate())
    assert all(c["pass"] for c in checks), [c for c in checks if not c["pass"]]
    assert {"A3_VAL_세트_해시", "A5_게이트_세트_해시",
            "D3_게이트_홀드아웃", "D4_적합_표본_하한"} == {c["check"] for c in checks}


def test_small_calib_fit_sample_is_flagged(tmp_path):
    """적합 표본이 작으면 D4 FAIL — 앵커 분위수가 불안정해진다."""
    import json as _json
    (tmp_path / "manifest.json").write_text(_json.dumps({"set_hashes": {}}), encoding="utf-8")
    checks = V.check_set_hashes(tmp_path, ["W0", "W1"], [f"H{i}" for i in range(110)], _gate())
    d4 = next(c for c in checks if c["check"] == "D4_적합_표본_하한")
    assert not d4["pass"]


def test_set_hash_mismatch_is_critical(tmp_path):
    """VAL 세트 해시 불일치 = 다른 표본으로 검증 중 → critical FAIL."""
    import json as _json
    (tmp_path / "manifest.json").write_text(
        _json.dumps({"set_hashes": {"val": "deadbeef"}}), encoding="utf-8")
    a3 = V.check_set_hashes(tmp_path, ["W0"], [], _gate())[0]
    assert not a3["pass"] and a3["critical"]


def test_b_group_sample_floor_depends_on_source():
    """D1 하한은 표본 출처에 따라 다르다 — 홀드아웃 min_gate_wafers / 적합 min_val_wafers."""
    feats, _c2, _s, X, scorer, calib = _healthy_setup(n=200)
    g = _gate(min_gate_wafers=150, min_val_wafers=50)

    hold_fail = V.check_quiet_and_thresholds(scorer, X, calib, g, 100, on_holdout=True)[0]
    fit_pass = V.check_quiet_and_thresholds(scorer, X, calib, g, 100, on_holdout=False)[0]
    d1_hold = next(c for c in hold_fail if c["check"] == "D1_B군_표본_하한")
    d1_fit = next(c for c in fit_pass if c["check"] == "D1_B군_표본_하한")
    assert not d1_hold["pass"] and "홀드아웃" in d1_hold["detail"]
    assert d1_fit["pass"] and "퇴화" in d1_fit["detail"]


def test_l5_threshold_is_measurable_at_default_floor():
    """★L5 상한(2%)이 홀드아웃 하한에서 **측정 가능**해야 한다.

    표본이 작으면 오경보 1건의 기여가 임계보다 커져 항목이 사실상 이진 판정이 된다
    (50장 → 1건 = 2%). 기본값 조합이 이 함정을 피하는지 산술로 고정한다 —
    min_train_wafers(1000) × val_frac(0.2) × gate_holdout_frac(0.5) = 100장,
    1건 기여 = 1% ≤ l5_max(2%). 세 값 중 하나만 바꾸면 이 테스트가 깨진다.
    """
    import yaml
    from ae_pipeline.retrain import GATE_HOLDOUT_FRAC, MIN_GATE_HOLDOUT_WAFERS
    ct = yaml.safe_load((REPO_ROOT / "config" / "params.yaml").read_text(encoding="utf-8"))["ct"]
    g = V.load_gate_params()
    n_hold = int(ct["ct2_min_train_wafers"] * 0.2 * GATE_HOLDOUT_FRAC)
    assert n_hold >= g["min_gate_wafers"], (
        f"표본 설계 불일치 — 예상 홀드아웃 {n_hold}장 < 하한 {g['min_gate_wafers']}장. "
        "min_train_wafers·val_frac·gate_holdout_frac 를 함께 조정해야 한다")
    # ★carve 결정 상수도 같은 그물에 넣는다 — 위 3값은 **기본 경로**만 덮는다.
    #   `--gate-holdout-frac` 을 내리면(WP-D 스윕 항목) 3값 검사는 통과하는데 carve 가
    #   게이트 하한 미만의 홀드아웃을 만들어, 학습을 다 태운 뒤 D1 에서 떨어진다.
    assert MIN_GATE_HOLDOUT_WAFERS >= g["min_gate_wafers"], (
        f"carve 하한({MIN_GATE_HOLDOUT_WAFERS})이 게이트 하한({g['min_gate_wafers']})보다 "
        "느슨하다 — 게이트가 항상 FAIL 하는 홀드아웃이 만들어진다")
    assert 1.0 / g["min_gate_wafers"] <= g["l5_max"], (
        f"L5 상한 {g['l5_max']} 이 표본 해상도 {1.0 / g['min_gate_wafers']:.4f} 보다 촘촘해 "
        "오경보 1건이 곧 FAIL 이 된다 (임계 측정 불가)")


def test_probe_is_skipped_when_calib_broken():
    """★깨진 캘리로 probe_detection 을 호출하지 않는다.

    probe 도 `apply_calibration` 을 쓰므로, D2 가 잡은 계약 위반을 그대로 흘리면
    np.interp 예외가 새어 판정(exit 2)이 실행 오류(exit 1)로 강등된다 — 리포트 미기록.
    `validate()` 가 `metrics["scored"]` 로 막는지 계약 수준에서 고정한다.
    """
    feats, cols, scaler, X, scorer, calib = _healthy_setup()
    broken = {**calib, "anchors_x": [1.0]}                 # anchors_y 5개 → 길이 불일치
    _qd, metrics = V.check_quiet_and_thresholds(scorer, X, broken, _gate(), len(X))
    assert metrics["scored"] is False
    with pytest.raises(ValueError):                        # 막지 않으면 이렇게 터진다
        V.probe_detection(scorer, scaler, feats, cols, broken, _gate())


def test_gate_params_coerce_quoted_numbers(tmp_path):
    """YAML 에 인용부호가 붙어 문자열이 된 임계도 수치로 강제 변환한다.

    미변환 시 `f"{x:g}"` 포매팅이 ValueError 로 터져 판정이 실행 오류가 된다.
    """
    y = tmp_path / "params.yaml"
    y.write_text('ct:\n  ct2_gate_probe_sigma: "4.0"\n'
                 '  ct2_gate_probe_sigma_grid: ["1.0", "2.0"]\n', encoding="utf-8")
    p = V.load_gate_params(y)
    assert isinstance(p["probe_sigma"], float) and p["probe_sigma"] == 4.0
    assert p["probe_sigma_grid"] == [1.0, 2.0]
    assert f"{p['probe_sigma']:g}" == "4"                  # 포매팅이 터지지 않는다


def test_gate_params_bad_value_falls_back(tmp_path):
    """수치로 못 읽는 값은 기본값으로 되돌린다 (게이트가 죽지 않는다)."""
    y = tmp_path / "params.yaml"
    y.write_text("ct:\n  ct2_gate_l5_max: abc\n", encoding="utf-8")
    p = V.load_gate_params(y)
    assert p["l5_max"] == V.DEFAULTS["l5_max"]


def test_gate_params_load_rejects_scalar_grid(tmp_path):
    """probe_sigma_grid 가 스칼라로 오기재되면 기본 그리드로 복구 (TypeError 방어)."""
    y = tmp_path / "params.yaml"
    y.write_text("ct:\n  ct2_gate_probe_sigma_grid: 4.0\n", encoding="utf-8")
    p = V.load_gate_params(y)
    assert p["probe_sigma_grid"] == list(V.DEFAULTS["probe_sigma_grid"])


def test_gate_params_warn_on_weakening(tmp_path, caplog):
    """게이트를 사실상 끄는 override 는 경고로 드러난다 (§7 임계 무검증 사용 방지)."""
    y = tmp_path / "params.yaml"
    y.write_text("ct:\n  ct2_gate_probe_min_detect: 0.0\n", encoding="utf-8")
    with caplog.at_level("WARNING"):
        p = V.load_gate_params(y)
    assert p["probe_min_detect"] == 0.0
    assert any("게이트 완화" in r.message for r in caplog.records)


# ── PM 리뷰 대응 — torch 지연 import · 리포트 원자 쓰기 ────────────────────────
def test_validate_defers_torch_import_to_scoring():
    """★`.model`(torch) import 는 **스코어링 블록 안**에 있어야 한다.

    함수 최상단에 두면 채점에 도달하지 않는 경로(A군 무결성 FAIL·VAL 0장 봉인)까지
    torch 를 요구해 **판정(exit 2)이 실행 오류(exit 1)로 강등**되고 리포트조차 남지
    않는다 (CI torch 부재에서 H2 2건이 실패했던 회귀). torch 설치 여부에 결과가
    좌우되지 않도록 **소스 구조**로 고정한다.
    """
    import inspect
    import textwrap
    src = textwrap.dedent(inspect.getsource(V.validate)).splitlines()
    hits = [ln for ln in src if "from .model import" in ln]
    assert len(hits) == 1, f"`.model` import 가 {len(hits)}곳 — 단일 지점이어야 한다"
    assert hits[0].startswith("        "), (
        "validate() 의 `.model` import 가 함수 최상단에 있다 — 스코어링 블록 안으로 "
        "내려야 torch 없이도 무결성 판정이 리포트로 남는다")


def test_write_report_normalizes_nonfinite(tmp_path):
    """NaN/Inf → null · 표준 JSON (헌법 7장 — 비표준 리터럴 발행 금지)."""
    out = tmp_path / "sub" / V.VALIDATION_REPORT
    got = V.write_report({"gate_pass": True,
                          "metrics": {"recon_rmse": float("nan"), "val_p95": float("inf"),
                                      "nested": [float("-inf"), 1.0],
                                      "ok": True, "none": None}}, out)
    assert got == out and out.exists()
    assert not out.with_suffix(out.suffix + ".tmp").exists(), "tmp 파일 잔류"
    raw = out.read_text(encoding="utf-8")
    assert "NaN" not in raw and "Infinity" not in raw
    back = json.loads(raw)
    assert back["metrics"]["recon_rmse"] is None and back["metrics"]["val_p95"] is None
    assert back["metrics"]["nested"] == [None, 1.0] and back["metrics"]["ok"] is True


def test_write_report_failure_leaves_previous_intact(tmp_path, monkeypatch):
    """★교체 실패해도 기존 리포트가 파손되지 않는다 = 제자리 덮어쓰기가 아님의 증명.

    이 파일은 프로세스 간 공유물(`ct2_deploy_approval` 이 읽어 배포를 판정)이라
    부분 쓰기 노출이 PASS 리포트를 파손 판정으로 둔갑시킨다 (헌법 7장).
    """
    out = tmp_path / V.VALIDATION_REPORT
    V.write_report({"gate_pass": False, "failed_checks": ["A1_번들_7파일_완결"]}, out)
    monkeypatch.setattr(V.os, "replace",
                        lambda *a: (_ for _ in ()).throw(OSError("교체 실패")))
    with pytest.raises(OSError):
        V.write_report({"gate_pass": True, "failed_checks": []}, out)
    back = json.loads(out.read_text(encoding="utf-8"))
    assert back["gate_pass"] is False, "제자리 덮어쓰기였다면 기존 리포트가 파손된다"
    assert not out.with_suffix(out.suffix + ".tmp").exists(), "실패 후 tmp 잔류"


def test_write_report_retries_windows_lock(tmp_path, monkeypatch):
    """★Windows 잠금(PermissionError)은 짧은 backoff 로 재시도한다 (헌법 7장).

    읽는 쪽이 리포트를 여는 순간과 교체가 겹치면 Windows 는 WinError 5 를 낸다 —
    한 번에 포기하면 게이트가 판정을 내고도 근거 파일을 갱신하지 못한다.
    """
    out = tmp_path / V.VALIDATION_REPORT
    calls = {"n": 0}
    real = V.os.replace

    def flaky(src, dst):
        calls["n"] += 1
        if calls["n"] < 3:                      # 두 번 잠기고 세 번째 성공
            raise PermissionError(5, "다른 프로세스가 사용 중")
        return real(src, dst)

    monkeypatch.setattr(V.os, "replace", flaky)
    monkeypatch.setattr(V.time, "sleep", lambda s: None)     # 테스트 지연 제거
    V.write_report({"gate_pass": True}, out)
    assert calls["n"] == 3 and json.loads(out.read_text(encoding="utf-8"))["gate_pass"] is True


def test_write_report_gives_up_after_attempts(tmp_path, monkeypatch):
    """무한 재시도는 하지 않는다 — 상한 도달 시 예외 + tmp 청소."""
    out = tmp_path / V.VALIDATION_REPORT
    monkeypatch.setattr(V.os, "replace",
                        lambda *a: (_ for _ in ()).throw(PermissionError(5, "잠김")))
    monkeypatch.setattr(V.time, "sleep", lambda s: None)
    with pytest.raises(PermissionError):
        V.write_report({"gate_pass": True}, out)
    assert not out.with_suffix(out.suffix + ".tmp").exists(), "실패 후 tmp 잔류"


if __name__ == "__main__":                     # pragma: no cover
    sys.exit(pytest.main([__file__, "-q"]))
