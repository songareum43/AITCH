# -*- coding: utf-8 -*-
"""자기상관 후보 마스크(`autocorr_mask.py`) 단위 테스트 — T18 prep.

전 스트림 lag-1 자기상관 산출 → 자기상관 높은 스트림의 런 룰을 **감점/드롭 후보**로 표시.
N1은 항상 유지(K1). 확정(감점/드롭/유지)은 T18에서 라벨로 K1 검증 후.
"""
from __future__ import annotations

from src.common.context_score.analysis.step6 import autocorr_mask

_S_HI = ("CH1", "C6_0", 1, "settled", "C61")
_S_LO = ("CH1", "C6_0", 4, "settled", "C17")
_S_NEG = ("CH1", "C6_0", 1, "settled", "C63")


# ── lag-1 자기상관 산출 ─────────────────────────────────────────────────────────
def test_stream_autocorr_lag1_positive_and_negative():
    """단조 증가 = 강한 양의 자기상관 · 교대 = 음의 자기상관."""
    out = autocorr_mask.stream_autocorr({
        _S_HI: [float(i) for i in range(1, 21)],           # 단조 → ~+1
        _S_NEG: [1.0, -1.0] * 10,                          # 교대 → ~−1
    })
    assert out[_S_HI] > 0.9
    assert out[_S_NEG] < -0.9


def test_stream_autocorr_none_for_short_or_constant():
    """표본 부족(<MIN_N) 또는 분산 0 → None(판정 불가)."""
    out = autocorr_mask.stream_autocorr({"short": [1.0, 2.0, 3.0], "flat": [5.0] * 20})
    assert out["short"] is None
    assert out["flat"] is None


def test_aggregate_autocorr_median_ignores_none():
    """레짐별 lag-1 을 집계 — 정의된 값들의 median, 전부 None 이면 None.

    cross-regime 이어붙이기는 PM 리셋 레벨차가 lag-1 을 가짜로 부풀리므로, 반드시
    레짐(정상상태 구간)별로 산출 후 집계해야 한다(caveat 인코딩).
    """
    out = autocorr_mask.aggregate_autocorr({"s": [0.6, 0.8, None], "t": [None, None]})
    assert out["s"] == 0.7        # median([0.6, 0.8])
    assert out["t"] is None       # 전부 판정 불가


# ── 후보 마스크 생성 ────────────────────────────────────────────────────────────
def test_build_mask_high_autocorr_flags_run_rules_keeps_n1():
    """임계 초과 스트림 → 런 룰(N2·N5~N8) 후보 · N1 절대 제외 · 낮으면 keep_all."""
    mask = autocorr_mask.build_mask({_S_HI: 0.69, _S_LO: 0.07, _S_NEG: -0.27}, threshold=0.3)
    hi = mask[_S_HI]
    assert hi["decision"] == "downweight_candidate"
    assert hi["recommended_action"] == "downweight"        # 보수적 기본(님 우려 반영)
    assert set(hi["candidate_rules"]) == {"N2", "N5", "N6", "N7", "N8"}
    assert "N1" not in hi["candidate_rules"]               # N1 항상 유지(K1)
    assert mask[_S_LO]["decision"] == "keep_all"
    assert mask[_S_LO]["candidate_rules"] == []
    assert mask[_S_NEG]["decision"] == "keep_all"          # 음의 자기상관 → 후보 아님


def test_build_mask_none_autocorr_keeps_all():
    """자기상관 판정 불가(None) → 보수적으로 전부 유지."""
    mask = autocorr_mask.build_mask({"s": None}, threshold=0.3)
    assert mask["s"]["decision"] == "keep_all"
    assert mask["s"]["lag1"] is None


def test_build_mask_filters_candidates_to_firing_rules():
    """fire_rates 주면 후보를 그 스트림에서 실제 발화하는 런 룰로 좁힌다."""
    mask = autocorr_mask.build_mask({_S_HI: 0.69}, threshold=0.3, fire_rates={_S_HI: {"N6", "N1"}})
    assert mask[_S_HI]["candidate_rules"] == ["N6"]        # 발화 런 룰만(N1 제외)


def test_build_mask_high_autocorr_but_no_firing_run_rule_keeps_all():
    """자기상관 높아도 발화 런 룰이 없으면 감점할 게 없음 → keep_all."""
    mask = autocorr_mask.build_mask({_S_HI: 0.69}, threshold=0.3, fire_rates={_S_HI: {"N1", "N3"}})
    assert mask[_S_HI]["decision"] == "keep_all"
    assert mask[_S_HI]["candidate_rules"] == []


# ── 요약(리포트용) ─────────────────────────────────────────────────────────────
def test_mask_summary_counts_candidate_streams():
    """요약 = 전체/후보 스트림 수 + 룰별 후보 스트림 수."""
    mask = autocorr_mask.build_mask({_S_HI: 0.69, _S_LO: 0.07}, threshold=0.3)
    s = autocorr_mask.mask_summary(mask)
    assert s["n_streams"] == 2
    assert s["n_candidate_streams"] == 1
    assert s["rule_candidate_counts"]["N6"] == 1
    assert "N1" not in s["rule_candidate_counts"]
