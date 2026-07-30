"""P0-2 재채점 하네스(모드 A) + 채점기 골격 단위 테스트 (Step 6).

스펙: 카탈로그 v1 P0-2 · 실행계획 B_v1 §3 W2·W3 · 설계메모 v1 §4.

최우선 계약: **하네스 점수 == 정본 `context_score()`**. 어긋나면 재채점 위에서 내린
모든 판정(T1·T16·G2·G8)이 무효다. 하네스는 축·중간값을 함께 얻기 위해 산식을 재현하되
정본과 **같은 헬퍼**를 쓰므로, 그 일치를 테스트로 못박는다.
"""
from __future__ import annotations

import json

import pytest

from src.common.context_score.analysis.step6 import rescore as R
from src.common.context_score.analysis.step6 import scorer as S
from src.common.context_score.config import ContextScoreConfig
from src.common.context_score.context_score import context_score


def _cfg(**over) -> ContextScoreConfig:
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


def _v(rule="N3", cur=100.0, ucl=110.0, lcl=90.0, sensor="C11", win="settled"):
    return {"rule_id": rule, "current_value": cur, "control_limit_upper": ucl,
            "control_limit_lower": lcl, "chamber_id": "SIM_CH_1", "recipe_id": "C6_0",
            "step": 4, "sensor_window": win, "sensor_id": sensor}


def _j(v=None, t=None, p=None, tr=False, idx=100, chamber="SIM_CH_1"):
    return {"wafer_id": "C64_1", "chamber_id": chamber, "ts": "2026-07-29T00:00:00+00:00",
            "violations": v if v is not None else [_v()], "tttm": t, "prediction": p,
            "is_transient": tr, "chamber_wafer_index": idx}


# ── 최우선: 정본 정합 ────────────────────────────────────────────────────────

@pytest.mark.parametrize("joined", [
    _j([]),
    _j([_v("N1", 115.0)]),
    _j([_v("N3")], {"score": 2.5}),
    _j([_v("N3")], {"score": 3.5, "reference_suspect": True}),
    _j([_v("N1", 120.0)], {"score": 2.3}, {"anomaly_score": 0.5, "drift_score": 0.9}),
    _j([_v("N1", 115.0, win="transient")], None, None, tr=True),
    _j([_v("N3")], {"score": 2.3}, {"anomaly_score": 1.0}, tr=True),
])
def test_rescore_matches_orchestrator(joined):
    """하네스 final == 정본 context_score — **모든 판정의 전제**."""
    cfg = _cfg()
    assert R.score_one(joined, cfg)["final"] == pytest.approx(context_score(joined, cfg))


def test_rescore_matches_with_live_config():
    """실 params.yaml 로도 일치."""
    cfg = ContextScoreConfig.load()
    j = _j([_v("N3", 115.0)], {"score": 2.5}, {"anomaly_score": 0.5})
    assert R.score_one(j, cfg)["final"] == pytest.approx(context_score(j, cfg))


def test_axis_breakdown_sums_to_raw():
    """축 합 == raw_combined (naive_sum · 할인 반영 후)."""
    r = R.score_one(_j([_v("N3")], {"score": 2.5}, {"anomaly_score": 0.5}), _cfg())
    assert r["s_spc"] + r["s_tttm"] + r["s_ae"] + r["s_pred"] == pytest.approx(r["raw_combined"])


# ── cfg 오버라이드 — 정본 보호 ──────────────────────────────────────────────

def test_override_returns_new_config_without_mutating():
    """override 는 사본 — 원본 cfg 불변(params.yaml 정본 보호·§7-5)."""
    cfg = _cfg()
    c2 = R.override(cfg, size_per_sigma=99.0)
    assert c2.size_per_sigma == 99.0 and cfg.size_per_sigma == 5.0


def test_override_changes_score():
    """오버라이드가 실제로 점수에 반영."""
    cfg = _cfg()
    j = _j([_v("N3", 115.0)])
    base = R.score_one(j, cfg)["final"]
    hi = R.score_one(j, R.override(cfg, size_per_sigma=20.0))["final"]
    assert hi > base


def test_override_still_validates():
    """사본에도 `__post_init__` 검증이 걸린다(오설정 즉시 실패)."""
    with pytest.raises(ValueError):
        R.override(_cfg(), ae_band_edges=(0.5, 0.2), ae_band_pts=(10.0, 20.0))


# ── 게이트·요약 ─────────────────────────────────────────────────────────────

def test_gate_open_uses_explicit_threshold():
    """게이트는 명시 인자 — 같은 점수도 임계에 따라 갈린다."""
    rows_lo = R.rescore([_j([_v("N3")], {"score": 2.5})], _cfg(), gate=25.0)
    rows_hi = R.rescore([_j([_v("N3")], {"score": 2.5})], _cfg(), gate=40.0)
    assert rows_lo[0]["gate_open"] is True and rows_hi[0]["gate_open"] is False


def test_summarize_reports_distribution():
    """요약이 분포·통과 건수를 낸다(라벨 불요 — 오탐/미탐은 scorer 몫)."""
    # N3 15 + TTTM warning 15 = 30 — 게이트 31 은 **못 넘는다**(G1: 31 은 구멍 위).
    rows = R.rescore([_j([_v("N3")], {"score": 2.5}), _j([])], _cfg(), gate=30.0)
    s = R.summarize(rows, 30.0)
    assert s["n"] == 2 and s["gate_open"] == 1 and s["with_violation"] == 1


def test_sweep_compares_candidates_on_same_data():
    """스윕 — 같은 joined 에 여러 cfg."""
    cfg = _cfg()
    j = [_j([_v("N3", 115.0)], {"score": 2.5})]
    out = R.sweep(j, cfg, {"base": {}, "hi": {"tttm_warning_pts": 40.0}}, 31.0)
    assert out["hi"]["final_max"] > out["base"]["final_max"]


def test_with_elements_adds_breakdown():
    """with_elements=True 면 element 도 포함(T11·T18 입력)."""
    r = R.score_one(_j([_v("N3", 115.0)]), _cfg(), with_elements=True)
    assert r["e1"] == 15.0 and r["rule_ids"] == ["N3"]


# ── joined 덤프 로드 ────────────────────────────────────────────────────────

def test_load_joined_skips_corrupt_lines(tmp_path):
    """손상 행은 스킵 — 전체가 죽지 않는다(6-2 정신)."""
    p = tmp_path / "j.jsonl"
    p.write_text('{"wafer_id":"A"}\n{bad json\n\n"not a dict"\n{"wafer_id":"B"}\n',
                 encoding="utf-8")
    out = R.load_joined(p)
    assert [o["wafer_id"] for o in out] == ["A", "B"]


def test_load_joined_roundtrip(tmp_path):
    """덤프 → 로드 → 재채점 왕복."""
    p = tmp_path / "j.jsonl"
    p.write_text(json.dumps(_j([_v("N3")], {"score": 2.5})) + "\n", encoding="utf-8")
    rows = R.rescore(R.load_joined(p), _cfg(), gate=31.0)
    assert len(rows) == 1 and rows[0]["s_spc"] == 15.0


# ── 채점기 — 구간 분류 ──────────────────────────────────────────────────────

def _inj(pattern="drift", start=200, dur=300, mag=2.5, chamber="SIM_CH_1"):
    return S.Injection(scenario_id="SC-T", chamber_id=chamber, sensors=("C11",),
                       pattern=pattern, start_index=start, duration=dur,
                       magnitude_sigma=mag, ground_truth={"type": "baseline_shift"})


def test_grace_zero_for_spike():
    """spike 는 즉시 최대치 → 유예 0."""
    assert _inj("spike", dur=1, mag=6.0).grace_len() == 0


def test_grace_proportional_for_drift():
    """drift 유예 = 램프가 누적 1σ 에 닿는 지점 — 2.5σ/300장 → 120장."""
    assert _inj("drift", dur=300, mag=2.5).grace_len() == 120


def test_grace_capped_when_magnitude_small():
    """1σ 미만 램프면 구간 전체가 유예(감지 불가)."""
    assert _inj("drift", dur=100, mag=0.5).grace_len() == 100


def test_classify_four_phases():
    """pre / grace / injected / none 분류."""
    inj = [_inj("drift", start=200, dur=300, mag=2.5)]      # grace 120
    for idx, want in ((150, S.PHASE_NONE), (250, S.PHASE_GRACE),
                      (400, S.PHASE_INJECTED), (600, S.PHASE_NONE)):
        ph, _, _ = S.classify({"chamber_wafer_index": idx, "chamber_id": "SIM_CH_1"}, inj)
        assert ph == want, f"idx {idx}"


def test_classify_respects_chamber():
    """다른 챔버는 주입 무관."""
    ph, _, _ = S.classify({"chamber_wafer_index": 400, "chamber_id": "SIM_CH_2"},
                          [_inj(chamber="SIM_CH_1")])
    assert ph == S.PHASE_NONE


def test_classify_none_chamber_matches_all():
    """chamber_id=None(합성 소스 이벤트)은 전 챔버 대조 — 4챔버 복제 특성."""
    ph, _, _ = S.classify({"chamber_wafer_index": 400, "chamber_id": "SIM_CH_3"},
                          [_inj(chamber=None)])
    assert ph == S.PHASE_INJECTED


def test_missing_index_is_excluded_not_ok():
    """인덱스 결측 → **채점 제외**. 정상으로 간주하면 조용한 오라벨."""
    row = {"chamber_wafer_index": None, "chamber_id": "SIM_CH_1", "gate_open": True}
    assert S.judge(row, S.PHASE_NONE) == S.VERDICT_EXCLUDED


# ── 채점기 — 판정·집계 ─────────────────────────────────────────────────────

@pytest.mark.parametrize("phase,opened,want", [
    (S.PHASE_NONE, False, S.VERDICT_OK),
    (S.PHASE_NONE, True, S.VERDICT_FALSE_ALARM),
    (S.PHASE_INJECTED, True, S.VERDICT_DETECTED),
    (S.PHASE_INJECTED, False, S.VERDICT_MISS),
    (S.PHASE_GRACE, True, S.VERDICT_EXCLUDED),
    (S.PHASE_GRACE, False, S.VERDICT_EXCLUDED),
])
def test_judge_matrix(phase, opened, want):
    assert S.judge({"chamber_wafer_index": 1, "gate_open": opened}, phase) == want


def test_summarize_counts_and_delay():
    """집계 — 미탐·오탐·탐지지연(첫 통과 offset)."""
    inj = [_inj("spike", start=100, dur=10, mag=6.0)]       # grace 0
    rows = [{"chamber_wafer_index": i, "chamber_id": "SIM_CH_1",
             "gate_open": i >= 103} for i in (50, 100, 101, 103, 105)]
    s = S.summarize(S.score_rows(rows, inj))
    t = s["total"]
    assert t["misses"] == 2 and t["detected"] == 2      # 100·101 미탐 / 103·105 탐지
    assert s["by_scenario"]["SC-T"]["first_detect_offset"] == 3
    assert t["k1_pass"] is False


def test_summarize_k1_pass_when_no_miss():
    inj = [_inj("spike", start=100, dur=2, mag=6.0)]
    rows = [{"chamber_wafer_index": i, "chamber_id": "SIM_CH_1", "gate_open": True}
            for i in (100, 101)]
    assert S.summarize(S.score_rows(rows, inj))["total"]["k1_pass"] is True


def test_compare_rejects_when_miss_increases():
    """K1 우선 규약 — 오탐이 줄어도 미탐이 늘면 기각."""
    base = {"total": {"misses": 0, "false_alarms": 100, "false_alarm_rate": 0.1}}
    cand = {"total": {"misses": 1, "false_alarms": 10, "false_alarm_rate": 0.01}}
    c = S.compare(base, cand)
    assert c["accept"] is False and "미탐 증가" in c["reason"]


def test_compare_accepts_when_false_alarms_drop_with_zero_miss():
    base = {"total": {"misses": 0, "false_alarms": 100, "false_alarm_rate": 0.1}}
    cand = {"total": {"misses": 0, "false_alarms": 40, "false_alarm_rate": 0.04}}
    c = S.compare(base, cand)
    assert c["accept"] is True and c["false_alarm_delta"] == -60


def test_compare_rejects_when_no_improvement():
    base = {"total": {"misses": 0, "false_alarms": 40, "false_alarm_rate": 0.04}}
    cand = {"total": {"misses": 0, "false_alarms": 40, "false_alarm_rate": 0.04}}
    assert S.compare(base, cand)["accept"] is False


# ── 라벨 로더 ────────────────────────────────────────────────────────────────

def test_load_events_ledger(tmp_path):
    """events_ledger.csv → Injection (synthetic_1y 보조 라벨)."""
    p = tmp_path / "e.csv"
    p.write_text("event_id,kind,sensor,wafer_start,wafer_end,magnitude_sigma,note\n"
                 "EV-001,gradual_rise,C11,4579,4727,2.36,x\n", encoding="utf-8")
    inj = S.load_events_ledger(p)
    assert len(inj) == 1 and inj[0].duration == 149 and inj[0].end_index == 4727
    assert inj[0].chamber_id is None            # 전 챔버(복제 특성)


def test_load_sim_events_needs_yaml_for_duration(tmp_path):
    """duration 은 답안지에 없어 시나리오 YAML 로 보충 — 미제공 시 1(spike 취급)."""
    p = tmp_path / "s.jsonl"
    p.write_text(json.dumps({"scenario_id": "SC1", "chamber_id": "SIM_CH_3",
                             "sensor_ids": ["C11"], "pattern": "drift",
                             "injected_at_wafer_index": 200, "magnitude_sigma": 2.5,
                             "ground_truth": {"type": "baseline_shift"}}) + "\n",
                 encoding="utf-8")
    assert S.load_sim_events(p)[0].duration == 1
    assert S.load_sim_events(p, {"SC1": {"duration_wafers": 300}})[0].duration == 300
