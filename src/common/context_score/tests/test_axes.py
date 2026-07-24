"""축별 순수 서브함수 단위 테스트 (B 담당: score_spc · score_tttm).

순수 함수(부작용 0)라 Kafka/DB 불필요 — joined 부분 dict + cfg만 주입. 매직넘버는
ScoreConfig(cfg)로 주입(하드코딩 금지, 계획서 §4-②·test_axes 가이드). 배점은 §4 가안을
B가 확정한 값(params.yaml `spc.context_score_weights`)이며, 테스트는 값 독립(주입식)이다.
"""
from __future__ import annotations

import pytest

from src.common.context_score.config import ScoreConfig
from src.common.context_score.axes.score_spc import score_spc
from src.common.context_score.axes.score_tttm import score_tttm


def _cfg(**over) -> ScoreConfig:
    """테스트용 ScoreConfig — 계산 검증하기 쉬운 정수 배점(실 params와 무관)."""
    base = dict(
        rule_base={"N1": 10.0, "N2": 12.0, "N3": 15.0, "N4": 12.0,
                   "N5": 12.0, "N6": 12.0, "N7": 12.0, "N8": 12.0},
        persistence_rules=frozenset({"N2", "N3", "N4", "N5", "N6", "N7", "N8"}),
        persistence_bonus=10.0,
        size_per_sigma=5.0,
        sigma_k=3.0,
        tttm_warning_threshold=2.0,
        tttm_critical_threshold=3.0,
        tttm_warning_points=15.0,
        tttm_critical_points=30.0,
        tttm_reference_suspect_penalty=-20.0,
    )
    base.update(over)
    return ScoreConfig(**base)


def _v(rule_id, current_value, ucl=110.0, lcl=90.0, sensor_id="C11"):
    """Nelson 위반 dict 최소본 (score_spc가 읽는 필드만 — nelson_engine _make_violation 정합).

    sensor_id는 스트림(챔버×센서×step×window) 키 일부 — 기본 단일 센서(C11)라 미지정 시
    한 스트림으로 묶인다(멀티센서 케이스는 명시 지정).
    """
    return {"rule_id": rule_id, "current_value": current_value,
            "control_limit_upper": ucl, "control_limit_lower": lcl, "sensor_id": sensor_id}


# ── score_tttm ────────────────────────────────────────────────────────────

def test_score_tttm_none_returns_zero():
    """tttm 결측(None) → 0.0 (warmup 미충전 챔버는 rollup None)."""
    assert score_tttm(None, _cfg()) == 0.0


def test_score_tttm_below_warning_zero():
    """score < warning(2.0)·suspect 아님 → 0."""
    assert score_tttm({"score": 1.5, "reference_suspect": False}, _cfg()) == 0.0


def test_score_tttm_warning_band():
    """warning ≤ score < critical → +warning_points(15)."""
    assert score_tttm({"score": 2.5, "reference_suspect": False}, _cfg()) == 15.0


def test_score_tttm_critical_band():
    """score ≥ critical(3.0) → +critical_points(30)."""
    assert score_tttm({"score": 3.5, "reference_suspect": False}, _cfg()) == 30.0


def test_score_tttm_reference_suspect_penalty():
    """critical + reference_suspect → 30 + (−20) = 10 (기준 오염 감점, §4)."""
    assert score_tttm({"score": 3.5, "reference_suspect": True}, _cfg()) == 10.0


def test_score_tttm_suspect_only_negative():
    """저 score라도 reference_suspect=true면 감점 반영(−20) — 독립 감점항 (combine이 0 floor 책임)."""
    assert score_tttm({"score": 1.0, "reference_suspect": True}, _cfg()) == -20.0


def test_score_tttm_empty_dict_zero():
    """빈 dict({}, score 키 없음) → 0 (None과 동일 결측 취급)."""
    assert score_tttm({}, _cfg()) == 0.0


# ── score_spc ─────────────────────────────────────────────────────────────

def test_score_spc_empty_returns_zero():
    """위반 없음 → 0."""
    assert score_spc([], _cfg()) == 0.0


def test_score_spc_single_n1_base_plus_size():
    """N1 단발(ucl 110·current 115, band 20·k3→σ3.333·초과5→1.5σ): base10 + size(5×1.5)=17.5."""
    assert score_spc([_v("N1", 115.0)], _cfg()) == pytest.approx(17.5)


def test_score_spc_persistence_bonus_for_run_rule():
    """N2(run 룰)·current 밴드 내(100): base12 + persistence10 + size0 = 22."""
    assert score_spc([_v("N2", 100.0)], _cfg()) == pytest.approx(22.0)


def test_score_spc_base_is_max_not_sum():
    """N1+N3 동시 발동 → base=max(10,15)=15 (합산 금지, 그룹핑 A1). N3 run→+10. current 밴드 내→size0 = 25."""
    assert score_spc([_v("N1", 100.0), _v("N3", 100.0)], _cfg()) == pytest.approx(25.0)


def test_score_spc_no_cross_stream_modifier_mixing():
    """멀티 센서 — modifier가 스트림을 넘나들면 안 됨(그룹핑 A1: 스트림별 집계 후 스트림 간 max).

    C11: N1 스파이크(초과 10→3σ, base10+size15=25, 지속성 없음)
    C15: N3 밴드 내 추세(base15+persistence10=25, 크기 없음)
    flat 집계면 base15+persist10+size15=40(가짜 super-event, 게이트 31 초과) → 잘못.
    스트림별 = max(25, 25) = 25.
    """
    vs = [_v("N1", 120.0, sensor_id="C11"), _v("N3", 100.0, sensor_id="C15")]
    assert score_spc(vs, _cfg()) == pytest.approx(25.0)


def test_score_spc_size_monotone_in_exceedance():
    """이탈폭 클수록 점수 증가(단조) — 같은 N1, 초과 5 < 초과 10."""
    small = score_spc([_v("N1", 115.0)], _cfg())
    large = score_spc([_v("N1", 120.0)], _cfg())
    assert large > small


def test_score_spc_lower_exceedance_symmetric():
    """하한 이탈도 대칭 계산 (lcl 90·current 85 → 초과 5 = 상한 115와 동일 점수)."""
    up = score_spc([_v("N1", 115.0)], _cfg())
    down = score_spc([_v("N1", 85.0)], _cfg())
    assert down == pytest.approx(up)


def test_score_spc_degenerate_band_size_zero():
    """퇴화 밴드(ucl==lcl) → 초과σ 계산 0으로 방어(0 나눗셈 회피). base만 남음."""
    assert score_spc([_v("N1", 115.0, ucl=100.0, lcl=100.0)], _cfg()) == pytest.approx(10.0)


def test_score_spc_quantile_band_monotone():
    """분위수 그룹(비대칭 q-컷)도 밴드폭 대비라 단조 유지 — 초과 클수록 점수↑."""
    small = score_spc([_v("N1", 130.0, ucl=125.0, lcl=80.0)], _cfg())   # 초과 5
    large = score_spc([_v("N1", 140.0, ucl=125.0, lcl=80.0)], _cfg())   # 초과 15
    assert large > small


def test_score_spc_unknown_rule_id_scores_base_zero():
    """미등록 rule_id → 기본점 0(경고 로그)·크래시 없음. 밴드 내면 총 0."""
    assert score_spc([_v("N9_TYPO", 100.0)], _cfg()) == pytest.approx(0.0)


def test_score_spc_pure_same_input_same_output():
    """순수성 — 같은 입력 2회 호출 동일 결과·입력 불변."""
    vs = [_v("N1", 115.0), _v("N3", 100.0)]
    r1 = score_spc(vs, _cfg())
    r2 = score_spc(vs, _cfg())
    assert r1 == r2 and len(vs) == 2


# ── ScoreConfig.load (실 params 배선·doc-code sync) ─────────────────────────

def test_scoreconfig_load_reads_params():
    """실 params.yaml `spc.context_score_weights` 로드 — 확정 배점·doc-code sync 확인."""
    cfg = ScoreConfig.load()
    assert cfg.rule_base["N1"] == 10.0 and cfg.rule_base["N3"] == 15.0
    assert cfg.tttm_reference_suspect_penalty == -20.0
    assert "N2" in cfg.persistence_rules and "N1" not in cfg.persistence_rules


def test_axes_run_with_loaded_config():
    """실 config 주입 시 두 축 함수 정상 동작(계약 정합)."""
    cfg = ScoreConfig.load()
    assert score_spc([_v("N1", 115.0)], cfg) == pytest.approx(17.5)   # 10 + 5×1.5
    assert score_tttm({"score": 3.5, "reference_suspect": True}, cfg) == 10.0
