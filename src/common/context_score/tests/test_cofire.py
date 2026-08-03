# -*- coding: utf-8 -*-
"""T11 — Nelson 룰 공발화 분석(`cofire.py`) 단위 테스트."""
from __future__ import annotations

from src.common.context_score.analysis.step6 import cofire


def _viol(rule_id, sensor="C11", step=4, window="settled", chamber="C24_0", recipe="C6_0", lv="v1"):
    return {"rule_id": rule_id, "sensor_id": sensor, "step": step,
            "sensor_window": window, "chamber_id": chamber, "recipe_id": recipe,
            "limit_version": lv}


def _rec(*violations):
    return {"violations": list(violations)}


def _wrec(wafer_id, *violations):
    """wafer_id 포함 레코드 (발화율 분모 계산용)."""
    return {"wafer_id": wafer_id, "violations": list(violations)}


# ── stream 단위 룰 집합 ────────────────────────────────────────────────────────
def test_stream_rule_sets_groups_by_wafer_and_stream():
    """한 wafer: 같은 stream(C11) N1+N5 공발화 · 다른 stream(C17) N3 → 2 집합."""
    recs = [_rec(_viol("N1", "C11"), _viol("N5", "C11"), _viol("N3", "C17"))]
    sets = cofire.stream_rule_sets(recs)
    assert {frozenset(s) for s in sets} == {frozenset({"N1", "N5"}), frozenset({"N3"})}


def test_stream_rule_sets_empty_when_no_violations():
    assert cofire.stream_rule_sets([_rec(), {"violations": None}]) == []


def test_stream_regime_rule_sets_groups_across_wafers_in_regime():
    """다른 wafer라도 같은 stream·같은 레짐(limit_version)이면 한 집합으로 묶인다."""
    recs = [_rec(_viol("N1", "C11", lv="v1")),           # 같은 stream·레짐 (다른 wafer)
            _rec(_viol("N5", "C11", lv="v1")),
            _rec(_viol("N3", "C11", lv="v2"))]           # 다른 레짐 → 별개
    sets = cofire.stream_regime_rule_sets(recs)
    assert {frozenset(s) for s in sets} == {frozenset({"N1", "N5"}), frozenset({"N3"})}


# ── stream-regime 발화율 (포화 지표 대체 — 분모 기반 비율) ──────────────────────
def test_stream_regime_fire_rates_uses_wafer_denominator():
    """이진 포화(있음/없음)가 아니라 stream-regime당 웨이퍼 대비 실제 비율."""
    # C11/v1 stream-regime = 100장, 그 중 2장에서 N2 발화 → overall_rate 2%
    recs = [_wrec(f"W{i}", _viol("N2", "C11", lv="v1")) for i in range(2)]
    counts = {("C24_0", "C6_0", 4, "settled", "C11", "v1"): 100}
    out = cofire.stream_regime_fire_rates(recs, counts)
    assert out["N2"]["overall_rate"] == 0.02        # 2/100 — 100% 포화가 아님
    assert out["N2"]["max_rate"] == 0.02
    assert out["N2"]["presence_pct"] == 1.0         # (대조) 옛 포화 지표 = 여전히 100%


def test_stream_regime_fire_rates_mean_includes_zero_streams():
    """평균은 발화 0인 stream-regime도 분모에 포함 (전체 감시 스트림 기준)."""
    # 2개 stream-regime(각 10장), N2는 C11/v1에서만 1장 발화 · C17/v1은 0
    recs = [_wrec("W0", _viol("N2", "C11", lv="v1"))]
    counts = {("C24_0", "C6_0", 4, "settled", "C11", "v1"): 10,
              ("C24_0", "C6_0", 4, "settled", "C17", "v1"): 10}
    out = cofire.stream_regime_fire_rates(recs, counts)
    assert out["N2"]["overall_rate"] == 0.05        # 1/(10+10)
    assert out["N2"]["mean_rate"] == 0.05           # (0.1 + 0.0)/2
    assert out["N2"]["max_rate"] == 0.1             # C11/v1 = 1/10
    assert out["N2"]["presence_pct"] == 0.5         # 2개 중 1개에서만 발화 (옛 지표)


# ── 공발화 통계 ────────────────────────────────────────────────────────────────
def test_cofire_stats_counts_fire_cofire_unique_covered():
    sets = [{"N1", "N5"}, {"N1", "N5"}, {"N1"}, {"N3"}]
    st = cofire.cofire_stats(sets)
    assert st["n_events"] == 4
    assert st["fire_counts"] == {"N1": 3, "N5": 2, "N3": 1}
    assert st["cofire"][("N1", "N5")] == 2                    # 정렬쌍
    assert st["unique"] == {"N1": 1, "N3": 1}                 # 단독 발화 이벤트
    assert st["covered"]["N5"] == 1.0                         # N5는 늘 N1과 → 100% 흡수
    assert st["covered"]["N1"] == 2 / 3                       # 3중 2가 공발화


# ── 리포트 ────────────────────────────────────────────────────────────────────
def test_build_report_has_matrix_and_prunes():
    sets = [{"N1", "N5"}] * 10 + [{"N1"}] * 5 + [{"N3"}] * 3
    report = cofire.build_report(cofire.cofire_stats(sets), meta="테스트")
    assert "공발화 매트릭스" in report
    assert "N5" in report and "프루닝 후보" in report
    # N5는 타룰 커버율 100% → 프루닝 후보로 언급
    assert "N5" in report.split("프루닝 후보")[1]


def test_build_t11_report_has_both_views():
    """합본 리포트 = same-wafer + stream-regime 두 관점 + 프루닝."""
    sw = cofire.cofire_stats([{"N1", "N5"}] * 3)
    rg = cofire.cofire_stats([{"N1", "N5", "N6"}] * 3)
    report = cofire.build_t11_report(sw, rg, meta="테스트")
    assert "Same-wafer" in report and "Stream-regime" in report
    assert "T18 계획" in report and "backbone" in report      # 종합 결론
