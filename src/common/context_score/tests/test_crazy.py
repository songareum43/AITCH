"""B4-1 Step5b — B9 crazy 판정(detect 코어) + y_thresholds 캐시 단위 테스트.

스펙: Docs/B4-1_Step4_5_5b_통합구현계획서_v2.md (원 스펙은 Docs/spec/_archive/B4-1_Step5b_B9_crazy_wafer_스펙플랜.md §3·§5·§6).
순수 함수·주입식(fake reader/clock/y_cache) — 브로커·DB 불요. 발행(step4~6)은 회신 대기 스텁.
"""
from __future__ import annotations

import pytest

from src.common.context_score.publisher import (
    CrazyConfig, CrazyVerdict, YThresholdCache, _anomaly_is_crazy, is_crazy,
    build_crazy_violation, insert_spc_violation, publish_crazy_alert,
)

# CrazyConfig: predicted fallback 1572 · anomaly cut = 3.0 × 0.2 = 0.6
_CFG = CrazyConfig(predicted_c65_threshold=1572.0, anomaly_multiplier=3.0, ae_anomaly_threshold=0.2)


class _FakeYCache:
    """y_cache 스텁 — p99(ch, rc) 고정값 반환 + 호출 기록."""

    def __init__(self, value):
        self._v = value
        self.calls: list = []

    def p99(self, chamber_id, recipe_id):
        self.calls.append((chamber_id, recipe_id))
        return self._v


def _pred(pc=None, an=None):
    return {"predicted_c65": pc, "anomaly_score": an, "shap_top3": [["C11", 0.9]]}


# ── CrazyConfig ──────────────────────────────────────────────────────────────
def test_crazy_config_anomaly_cut_is_product():
    """anomaly 컷 = multiplier × C6 (매직넘버 아님·D2). 3.0×0.2=0.6."""
    assert _CFG.anomaly_cut == pytest.approx(0.6)


def test_crazy_config_load_from_params():
    """params.yaml 실로드 — predicted fallback 1572 · cut 0.6 (합의안 값)."""
    cfg = CrazyConfig.load()
    assert cfg.predicted_c65_threshold == pytest.approx(1572.0)
    assert cfg.anomaly_cut == pytest.approx(0.6)


# ── predicted arm ────────────────────────────────────────────────────────────
def test_predicted_arm_hit_uses_y_p99():
    """pc > 챔버×recipe P99 → crazy(pred_hit). threshold = P99."""
    yc = _FakeYCache(1572.0)
    v = is_crazy(_pred(pc=1600.0), "SIM_CH_1", "C6_0", _CFG, yc)
    assert isinstance(v, CrazyVerdict) and v.pred_hit and not v.an_hit
    assert v.threshold == 1572.0 and v.predicted_c65 == 1600.0
    assert yc.calls == [("SIM_CH_1", "C6_0")]


def test_predicted_arm_below_p99_none():
    """pc ≤ P99 → 미발동(anomaly도 없으면 None)."""
    assert is_crazy(_pred(pc=1500.0), "SIM_CH_1", "C6_0", _CFG, _FakeYCache(1572.0)) is None


def test_predicted_arm_falls_back_to_config_when_no_threshold():
    """y_thresholds 부재(P99 None) → config fallback 1572 사용."""
    v = is_crazy(_pred(pc=1600.0), "SIM_CH_1", "C6_0", _CFG, _FakeYCache(None))
    assert isinstance(v, CrazyVerdict) and v.pred_hit and v.threshold == 1572.0


def test_predicted_arm_fallback_when_y_cache_none():
    """y_cache 미주입(None)이어도 fallback 경로로 무크래시."""
    v = is_crazy(_pred(pc=1600.0), "SIM_CH_1", "C6_0", _CFG, None)
    assert isinstance(v, CrazyVerdict) and v.threshold == 1572.0


# ── anomaly arm ──────────────────────────────────────────────────────────────
def test_anomaly_arm_hit_above_cut():
    """an > 0.6 → crazy(an_hit). predicted 없어도 OR로 발동."""
    v = is_crazy(_pred(an=0.7), "SIM_CH_1", "C6_0", _CFG, _FakeYCache(None))
    assert isinstance(v, CrazyVerdict) and v.an_hit and not v.pred_hit and v.anomaly_score == 0.7


def test_anomaly_arm_dummy_below_cut_none():
    """현 라이브 dummy(0.15) < 0.6 → 무발동(구조적 오발동 불가·A3-3 후 실동작)."""
    assert is_crazy(_pred(an=0.15), "SIM_CH_1", "C6_0", _CFG, _FakeYCache(None)) is None


def test_anomaly_is_crazy_helper_strict_gt():
    """_anomaly_is_crazy 격리 — 컷 경계(0.6)는 strict >(FAIL 아님)."""
    assert _anomaly_is_crazy(0.7, _CFG) is True
    assert _anomaly_is_crazy(0.6, _CFG) is False       # 경계 미포함
    assert _anomaly_is_crazy(0.5, _CFG) is False
    assert _anomaly_is_crazy(None, _CFG) is False
    assert _anomaly_is_crazy("x", _CFG) is False        # 비수치 → False(raise 금지)


# ── OR 결합 ──────────────────────────────────────────────────────────────────
def test_or_both_arms_hit():
    """둘 다 충족 → pred_hit·an_hit 모두 True."""
    v = is_crazy(_pred(pc=1600.0, an=0.7), "SIM_CH_1", "C6_0", _CFG, _FakeYCache(1572.0))
    assert v.pred_hit and v.an_hit


# ── total (무크래시) ──────────────────────────────────────────────────────────
def test_total_prediction_none():
    """예측 결측(None) → None(무크래시)."""
    assert is_crazy(None, "SIM_CH_1", "C6_0", _CFG, _FakeYCache(1572.0)) is None


def test_total_non_numeric_prediction_values():
    """pc·an 비수치 → 각 arm False, raise 금지(total)."""
    assert is_crazy(_pred(pc="high", an=None), "SIM_CH_1", "C6_0", _CFG, _FakeYCache(1572.0)) is None
    assert is_crazy({"predicted_c65": None, "anomaly_score": None}, "SIM_CH_1", "C6_0",
                    _CFG, _FakeYCache(1572.0)) is None


# ── YThresholdCache ──────────────────────────────────────────────────────────
class _Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class _FakeReader:
    def __init__(self, value):
        self._v = value
        self.calls = 0

    def __call__(self, chamber_id, recipe_id):
        self.calls += 1
        return self._v


def test_y_cache_delegates_and_caches():
    """첫 조회는 reader 호출, TTL 내 재조회는 캐시(호출 1회)."""
    r = _FakeReader(1572.0)
    cache = YThresholdCache(r, ttl_seconds=600.0, clock=_Clock())
    assert cache.p99("SIM_CH_1", "C6_0") == 1572.0
    assert cache.p99("SIM_CH_1", "C6_0") == 1572.0
    assert r.calls == 1                                # 캐시 hit — reader 재호출 없음


def test_y_cache_ttl_expiry_refetches():
    """TTL 초과 → reader 재호출(out-of-consumer 재수립·재시작 backstop)."""
    r = _FakeReader(1572.0)
    clk = _Clock()
    cache = YThresholdCache(r, ttl_seconds=600.0, clock=clk)
    cache.p99("SIM_CH_1", "C6_0")
    clk.t = 601.0
    cache.p99("SIM_CH_1", "C6_0")
    assert r.calls == 2


def test_y_cache_invalidate_key_and_all():
    """재수립 시 무효화 — (ch,rc) 단건 or 전체."""
    r = _FakeReader(1572.0)
    cache = YThresholdCache(r, ttl_seconds=600.0, clock=_Clock())
    cache.p99("SIM_CH_1", "C6_0")
    cache.invalidate("SIM_CH_1", "C6_0")
    cache.p99("SIM_CH_1", "C6_0")
    assert r.calls == 2
    cache.invalidate()                                 # 전체 clear
    cache.p99("SIM_CH_1", "C6_0")
    assert r.calls == 3


def test_y_cache_recipe_none_returns_none_no_read():
    """recipe 결측(None) → None(호출부 fallback), reader 미호출."""
    r = _FakeReader(1572.0)
    cache = YThresholdCache(r, ttl_seconds=600.0, clock=_Clock())
    assert cache.p99("SIM_CH_1", None) is None
    assert r.calls == 0


# ── 발행 스텁 (PM/C 회신 대기) ────────────────────────────────────────────────
def test_publish_stubs_not_implemented_pending_reply():
    """step4·5·6 발행은 마커 형태 회신 확정 전까진 미구현 스텁(NotImplementedError)."""
    with pytest.raises(NotImplementedError):
        build_crazy_violation()
    with pytest.raises(NotImplementedError):
        insert_spc_violation()
    with pytest.raises(NotImplementedError):
        publish_crazy_alert()
