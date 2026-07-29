"""G1 도달 격자(`analysis/step6/lattice.py`) 단위 테스트.

스펙: 카탈로그 v1 §3-6 G1 · 실행계획 B_v1 §4 B0.
격자는 **분석 도구**이므로, 산식 정본(`context_score.py`)과 **결과가 일치하는지**를
가장 중요하게 본다 — 격자가 정본과 어긋나면 그 위의 모든 판단이 무효다.
"""
from __future__ import annotations

import pytest

from src.common.context_score.analysis.step6 import lattice as L
from src.common.context_score.config import ContextScoreConfig
from src.common.context_score.context_score import context_score


def _cfg(**over) -> ContextScoreConfig:
    """테스트용 cfg — test_axes/test_orchestrator와 동일 골격(값 독립 검증)."""
    base = dict(
        rule_base={"N1": 10.0, "N2": 12.0, "N3": 15.0, "N4": 12.0,
                   "N5": 12.0, "N6": 12.0, "N7": 12.0, "N8": 12.0},
        size_per_sigma=5.0, persistence_bonus=10.0,
        tttm_warning=2.0, tttm_critical=3.0,
        tttm_warning_pts=15.0, tttm_critical_pts=30.0,
        reference_suspect_penalty=20.0, transient_discount=0.5,
        k_sigma=3.0, clip_min=0.0, clip_max=100.0,
        ae_band_edges=(0.2, 0.5, 1.0), ae_band_pts=(10.0, 20.0, 30.0),
        ae_drift_lo=0.3, ae_drift_hi=0.7,
        ae_pts_drift_lo=10.0, ae_pts_drift_hi=20.0, ae_aggregate="max",
    )
    base.update(over)
    return ContextScoreConfig(**base)


# ── Combo 산식 — 정본 정합 ───────────────────────────────────────────────────

def test_combo_axes_follow_grouping_rules():
    """축 집계가 그룹핑 규칙대로 — SPC=e1+e3 · TTTM=net(음수 허용) · AE=max(합산 금지)."""
    c = L.Combo(e1=15.0, e3=5.0, e4=15.0, e5=-20.0, e6=30.0, e7=20.0, is_transient=False)
    assert c.spc == 20.0
    assert c.tttm == -5.0                       # net 음수 허용
    assert c.ae == 30.0                         # max(30,20) — 합산 50 아님


def test_active_axes_counts_positive_only():
    """수렴 판정은 **양수 기여** 축만 — TTTM net이 음수면 미계상."""
    c = L.Combo(15.0, 0.0, 0.0, -20.0, 10.0, 0.0, False)
    assert c.tttm == -20.0 and c.active_axes == 2   # spc·ae만


def test_score_matches_orchestrator_normal():
    """격자 점수 == 정본 `context_score()` — 정상 구간."""
    cfg = _cfg()
    c = L.Combo(e1=15.0, e3=0.0, e4=15.0, e5=0.0, e6=10.0, e7=0.0, is_transient=False)
    joined = {"violations": [{"rule_id": "N3", "current_value": 100.0,
                              "control_limit_upper": 110.0, "control_limit_lower": 90.0,
                              "sensor_window": "settled", "sensor_id": "C11"}],
              "tttm": {"score": 2.5, "reference_suspect": False},
              "prediction": {"anomaly_score": 0.2, "drift_score": 0.0},
              "is_transient": False}
    assert c.score(cfg) == pytest.approx(context_score(joined, cfg))


def test_score_matches_orchestrator_transient():
    """과도 할인도 정본과 일치 — combine 前 전 축 ×discount(D-3)."""
    cfg = _cfg()
    c = L.Combo(e1=15.0, e3=0.0, e4=15.0, e5=0.0, e6=10.0, e7=0.0, is_transient=True)
    joined = {"violations": [{"rule_id": "N3", "current_value": 100.0,
                              "control_limit_upper": 110.0, "control_limit_lower": 90.0,
                              "sensor_window": "transient", "sensor_id": "C11"}],
              "tttm": {"score": 2.5, "reference_suspect": False},
              "prediction": {"anomaly_score": 0.2, "drift_score": 0.0},
              "is_transient": True}
    assert c.score(cfg) == pytest.approx(context_score(joined, cfg))


def test_score_clipped_by_config_bounds():
    """clip 경계는 cfg 경유 — 0·100 하드코딩 아님."""
    cfg = _cfg(clip_max=25.0)
    c = L.Combo(15.0, 15.0, 30.0, 0.0, 30.0, 0.0, False)
    assert c.score(cfg) == 25.0


# ── 열거 제약 ────────────────────────────────────────────────────────────────

def test_no_violation_means_no_size_term():
    """위반 없으면(e1=0) e3도 0 — '위반 없는데 초과σ만 있는' 불가능 조합 배제."""
    combos = L.enumerate_combos(_cfg())
    assert all(c.e3 == 0.0 for c in combos if c.e1 == 0.0)


def test_grid_built_from_config_not_hardcoded():
    """배점을 바꾸면 격자도 따라 바뀐다 — params 경유 확인(6-1)."""
    base = {c.score(_cfg()) for c in L.enumerate_combos(_cfg())}
    hi = {c.score(_cfg(tttm_critical_pts=99.0))
          for c in L.enumerate_combos(_cfg(tttm_critical_pts=99.0))}
    assert base != hi


# ── 분석 함수 ────────────────────────────────────────────────────────────────

def test_solo_axis_reach_uses_single_axis_only():
    """단독 축 도달 — 축 1개만 양수인 조합에서 산출."""
    cfg = _cfg()
    solo = L.solo_axis_reach(L.enumerate_combos(cfg), cfg)
    assert set(solo) == {"SPC", "TTTM", "AE"}
    assert solo["TTTM"] == 30.0                 # critical 단독 = tttm_critical_pts
    assert solo["AE"] == 30.0                   # 최고 밴드 단독


def test_effective_gate_detects_hole():
    """명목 임계가 도달 불가면 실효값이 달라진다 — Q0의 핵심 판정."""
    cfg = _cfg()
    combos = L.enumerate_combos(cfg)
    assert L.effective_gate(combos, cfg, 31.0, transient=False) == 32.0   # 31은 구멍
    assert L.effective_gate(combos, cfg, 30.0, transient=False) == 30.0   # 30은 도달


def test_reachable_scores_excludes_gate_value_when_hole():
    """정상 구간 도달 점수 목록에 31이 없다(구멍 실증)."""
    cfg = _cfg()
    near = L.reachable_scores(L.enumerate_combos(cfg), cfg, False, 26.0, 36.0)
    assert 31.0 not in near and 30.0 in near and 32.0 in near


def test_just_below_gate_returns_converged_combos():
    """게이트 바로 아래에 축 2개 이상 수렴 조합이 존재 — Q1."""
    cfg = _cfg()
    edge = L.just_below_gate(L.enumerate_combos(cfg), cfg, 31.0)
    assert edge and all(c.active_axes >= 2 for c in edge)
    assert all(c.score(cfg) == 30.0 for c in edge)


def test_just_below_gate_dedups_axis_shape():
    """축 구성(spc·tttm·ae)이 같으면 element가 달라도 1건 — 같은 사건이므로."""
    edge = L.just_below_gate(L.enumerate_combos(_cfg()), _cfg(), 31.0)
    shapes = [(c.spc, c.tttm, c.ae) for c in edge]
    assert len(shapes) == len(set(shapes))


def test_minimal_passing_is_above_gate():
    """최소 통과 조합은 전부 게이트 이상이고 동일 점수."""
    cfg = _cfg()
    m = L.minimal_passing(L.enumerate_combos(cfg), cfg, 31.0)
    assert m and len({c.score(cfg) for c in m}) == 1
    assert m[0].score(cfg) >= 31.0


def test_near_gate_histogram_covers_window():
    """히스토그램이 게이트 ±window를 덮는다."""
    cfg = _cfg()
    h = L.near_gate_histogram(L.enumerate_combos(cfg), cfg, 31.0, window=5)
    assert h and all(26 <= k <= 36 for k in h)


# ── 카탈로그 G1 손계산 재현 ─────────────────────────────────────────────────
# 카탈로그 §3-6 G1의 "선행 손계산(착수 시 검증할 가설)" 6종.

@pytest.mark.parametrize("spc,tttm,ae,expected,passes", [
    (15.0, 15.0, 0.0, 30.0, False),   # N3 + TTTM warning     — 2축인데 1점 차 탈락
    (10.0, 0.0, 20.0, 30.0, False),   # N1 + AE 중간밴드       — 동일 패턴
    (0.0, 30.0, 0.0, 30.0, False),    # TTTM critical 단독
    (0.0, 0.0, 30.0, 30.0, False),    # AE 최고밴드 단독
    (15.0, 0.0, 20.0, 35.0, True),    # N3 + AE 중간밴드
    (15.0, 30.0, 0.0, 45.0, True),    # N3 + TTTM critical
])
def test_catalog_g1_handcalc(spc, tttm, ae, expected, passes):
    """카탈로그 손계산 6종이 격자와 일치."""
    cfg = _cfg()
    c = L.Combo(e1=spc, e3=0.0, e4=tttm, e5=0.0, e6=ae, e7=0.0, is_transient=False)
    assert c.score(cfg) == pytest.approx(expected)
    assert (c.score(cfg) >= 31.0) is passes


# ── 리포트 ───────────────────────────────────────────────────────────────────

def test_report_contains_all_sections():
    """리포트에 Q0~Q4·판단 섹션이 모두 포함."""
    r = L.build_report(_cfg(), 31.0)
    for k in ("Q0.", "Q2.", "Q1.", "Q3.", "Q4.", "판단"):
        assert k in r


def test_report_flags_hole_when_gate_unreachable():
    """구멍 위 임계면 경고 문구가 나온다."""
    assert "구멍 위" in L.build_report(_cfg(), 31.0)


def test_report_runs_with_live_params():
    """실 params.yaml 로드로도 리포트 생성(하드코딩·키 부재 회귀 가드)."""
    assert "G1 도달 격자" in L.build_report(ContextScoreConfig.load(), L._load_gate())
