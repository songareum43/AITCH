"""e2 오프라인 관측(run-length + 반사실) 단위 테스트 — 실행계획 R6 개정(2026-07-30).

핵심 계약 2가지:
  ① **정본 불변** — 관측 모듈은 `context_score()` 를 바꾸지 않는다.
  ② **반사실 정확성** — `final_with_e2` 는 "단순 +bonus" 가 아니라 스트림 max 재계산이다.
"""
from __future__ import annotations

import pytest

from src.common.context_score.analysis.step6 import persistence as P
from src.common.context_score.analysis.step6 import rescore as R
from src.common.context_score.config import ContextScoreConfig
from src.common.context_score.context_score import context_score

# 반사실(counterfactual) **로직**을 보는 테스트라 튜닝값에 흔들리면 안 된다.
#   `ContextScoreConfig.load()`(실 params)를 쓰면 `[가안 — Step6 Scorecard 확정]` 키가 바뀔 때마다
#   flip 수가 달라져 red 가 된다 — 런타임은 멀쩡한데 CI 만 더럽히는 형태다(헌법 7장.
#   실측: e4/e5 20/30→0 컷오버(#119) 후 flipped 2→0). 값을 고정해 hermetic 하게 둔다.
CFG = ContextScoreConfig.load().__class__(
    **{**ContextScoreConfig.load().__dict__,
       "tttm_warning_pts": 15.0, "tttm_critical_pts": 30.0, "reference_suspect_penalty": 20.0})


def _v(rule="N1", sensor="C11", cur=115.0, ucl=110.0, lcl=90.0, chamber="SIM_CH_1"):
    return {"chamber_id": chamber, "recipe_id": "C6_0", "step": 4,
            "sensor_window": "settled", "sensor_id": sensor, "rule_id": rule,
            "current_value": cur, "control_limit_upper": ucl, "control_limit_lower": lcl}


def _j(idx, violations, chamber="SIM_CH_1", tttm=None, pred=None, transient=False):
    return {"wafer_id": f"C64_{idx}", "chamber_id": chamber, "ts": "t",
            "chamber_wafer_index": idx, "violations": violations,
            "tttm": tttm, "prediction": pred, "is_transient": transient}


# ── run-length 계산 ─────────────────────────────────────────────────────────

def test_consecutive_wafers_accumulate_run():
    runs = P.compute_runs([_j(i, [_v()]) for i in (1, 2, 3)])
    assert [r["run_max"] for r in runs] == [1, 2, 3]


def test_gap_breaks_run():
    """인덱스가 건너뛰면 run 리셋 — 못 본 wafer 를 '지속'으로 세지 않는다."""
    runs = P.compute_runs([_j(1, [_v()]), _j(2, [_v()]), _j(5, [_v()])])
    assert [r["run_max"] for r in runs] == [1, 2, 1]


def test_quiet_wafer_breaks_run():
    """중간에 안 걸린 wafer 가 있으면 끊긴다."""
    runs = P.compute_runs([_j(1, [_v()]), _j(2, []), _j(3, [_v()])])
    assert [r["run_max"] for r in runs] == [1, 0, 1]


def test_different_rule_is_a_different_run():
    """N1 다음 N3 는 '지속'이 아니라 다른 현상 — 각각 1."""
    runs = P.compute_runs([_j(1, [_v("N1")]), _j(2, [_v("N3")])])
    assert [r["run_max"] for r in runs] == [1, 1]


def test_different_sensor_tracked_separately():
    runs = P.compute_runs([_j(1, [_v(sensor="C11")]),
                           _j(2, [_v(sensor="C11"), _v(sensor="C12")])])
    assert runs[1]["run_max"] == 2 and len(runs[1]["run_by_key"]) == 2


def test_chambers_are_independent():
    """챔버가 섞여 들어와도 각자 센다."""
    runs = P.compute_runs([_j(1, [_v()], "SIM_CH_1"), _j(1, [_v(chamber="SIM_CH_2")], "SIM_CH_2"),
                           _j(2, [_v()], "SIM_CH_1")])
    assert [r["run_max"] for r in runs] == [1, 1, 2]


def test_arrival_order_does_not_matter():
    """덤프는 도착 순서라 인덱스가 뒤섞일 수 있다 — 정렬 후 계산."""
    shuffled = [_j(3, [_v()]), _j(1, [_v()]), _j(2, [_v()])]
    assert [r["run_max"] for r in P.compute_runs(shuffled)] == [3, 1, 2]


def test_missing_index_gets_zero_run():
    """인덱스 결측은 판정 불가 → run 0. 정상(=지속 아님)으로 **간주하지 않는다**."""
    j = _j(1, [_v()]); j["chamber_wafer_index"] = None
    r = P.compute_runs([j])[0]
    assert r["run_max"] == 0 and r["persistent"] is False


def test_min_run_threshold_controls_persistent_flag():
    runs2 = P.compute_runs([_j(i, [_v()]) for i in (1, 2)], min_run=2)
    runs3 = P.compute_runs([_j(i, [_v()]) for i in (1, 2)], min_run=3)
    assert runs2[1]["persistent"] is True and runs3[1]["persistent"] is False


def test_duplicate_violation_in_one_wafer_counts_once():
    runs = P.compute_runs([_j(1, [_v(), _v()])])
    assert runs[0]["run_max"] == 1


# ── 반사실 — 정본 불변이 최우선 ──────────────────────────────────────────────

def test_baseline_final_equals_orchestrator():
    """반사실 모듈이 내는 `final`(정본)은 `context_score()` 와 **반드시** 같다."""
    evts = [_j(1, [_v("N3")], tttm={"score": 2.5}),
            _j(2, [_v("N3")], tttm={"score": 2.5}, pred={"anomaly_score": 0.5}),
            _j(3, [_v("N1")], transient=True)]
    rows = P.apply_counterfactual(evts, CFG, gate=31.0)
    for j, r in zip(evts, rows):
        assert r["final"] == pytest.approx(context_score(j, CFG))


def test_baseline_final_matches_rescore_harness():
    """모드 A 하네스와도 일치 — 두 경로가 갈라지지 않는다."""
    evts = [_j(i, [_v("N3")], tttm={"score": 2.5}) for i in (1, 2)]
    a = [r["final"] for r in R.rescore(evts, CFG, gate=31.0)]
    b = [r["final"] for r in P.apply_counterfactual(evts, CFG, gate=31.0)]
    assert a == pytest.approx(b)


def test_first_wafer_gets_no_bonus():
    rows = P.apply_counterfactual([_j(1, [_v()])], CFG, gate=31.0, bonus=10.0)
    assert rows[0]["e2_applied"] == 0.0


def test_second_wafer_gets_bonus():
    rows = P.apply_counterfactual([_j(1, [_v()]), _j(2, [_v()])], CFG, gate=31.0, bonus=10.0)
    assert rows[1]["e2_applied"] == pytest.approx(10.0)


def test_bonus_defaults_to_params_key():
    """bonus 미지정 → params 선등재 값(`persistence_bonus`) 사용."""
    rows = P.apply_counterfactual([_j(1, [_v()]), _j(2, [_v()])], CFG, gate=31.0)
    assert rows[1]["e2_applied"] == pytest.approx(CFG.persistence_bonus)


def test_transient_discount_applies_to_bonus_too():
    """과도 할인은 **합산 후** ×0.5 (D-3) — 보너스도 같이 깎인다."""
    evts = [_j(1, [_v()], transient=True), _j(2, [_v()], transient=True)]
    for e in evts:
        e["violations"][0]["sensor_window"] = "transient"
    rows = P.apply_counterfactual(evts, CFG, gate=31.0, bonus=10.0)
    assert rows[1]["e2_applied"] == pytest.approx(5.0)


def test_bonus_can_change_which_stream_wins():
    """**단순 +bonus 가 아니다** — 지속 중인 약한 스트림이 대표를 뺏을 수 있다.

    비지속 N3(15) vs 지속 N1(10). 정본 SPC = 15.
    e2 10 을 켜면 N1 스트림이 20 이 되어 대표가 바뀐다 → SPC 20, 증가분은 **5**(10 아님).
    최종점수에 bonus 를 그냥 더하는 구현이면 이 테스트가 깨진다.
    """
    strong = _v("N3", sensor="C12", cur=100.0)          # 초과 0 → e1 15, e3 0
    weak = _v("N1", sensor="C11", cur=110.0)            # 초과 0 → e1 10, e3 0
    rows = P.apply_counterfactual([_j(1, [weak]), _j(2, [weak, strong])],
                                  CFG, gate=31.0, bonus=10.0)
    assert rows[1]["final"] == pytest.approx(15.0)
    assert rows[1]["final_with_e2"] == pytest.approx(20.0)
    assert rows[1]["e2_applied"] == pytest.approx(5.0)


def test_bonus_applied_once_per_stream_even_with_two_rules():
    """한 스트림에 지속 룰이 2개여도 가산은 1회(이중계상 방지)."""
    a, b = _v("N1", cur=110.0), _v("N2", cur=110.0)     # 같은 센서·같은 스트림
    rows = P.apply_counterfactual([_j(1, [a, b]), _j(2, [a, b])],
                                  CFG, gate=31.0, bonus=10.0)
    assert rows[1]["e2_applied"] == pytest.approx(10.0)


def test_flipped_marks_new_gate_crossings():
    """`flipped` = e2 **때문에** 게이트를 새로 넘은 건 = R6 재검토 핵심 지표."""
    rows = P.apply_counterfactual([_j(1, [_v("N3", cur=100.0)], tttm={"score": 2.5}),
                                   _j(2, [_v("N3", cur=100.0)], tttm={"score": 2.5})],
                                  CFG, gate=31.0, bonus=10.0)
    assert rows[0]["final"] == pytest.approx(30.0) and rows[0]["flipped"] is False
    assert rows[1]["final_with_e2"] == pytest.approx(40.0) and rows[1]["flipped"] is True


def test_summarize_reports_flip_count():
    rows = P.apply_counterfactual([_j(i, [_v("N3", cur=100.0)], tttm={"score": 2.5})
                                   for i in (1, 2, 3)], CFG, gate=31.0, bonus=10.0)
    s = P.summarize(rows)
    assert s["n"] == 3 and s["flipped"] == 2 and s["run_max_overall"] == 3
    assert s["gate_open"] == 0 and s["gate_open_with_e2"] == 2


def test_summarize_empty():
    assert P.summarize([])["n"] == 0
