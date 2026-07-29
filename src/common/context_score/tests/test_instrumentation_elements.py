"""P0-1 계측 element 확장 단위 테스트 (Step 6).

스펙: 카탈로그 v1 P0-1 · 실행계획 B_v1 §3 W1.

핵심 계약 3가지:
  ① **재구성 일치** — element 합이 축 함수 반환값과 같아야 한다. 어긋나면 element 로
     한 모든 분석(T11·T18·T3·T5)이 무효다. `explain_*` 는 산식을 복제하지 않고 축 함수와
     같은 내부 헬퍼(`_stream_parts`·`_parts`)를 쓰므로 구조적으로 어긋날 수 없지만,
     리팩토링 회귀를 막기 위해 테스트로 고정한다.
  ② **스키마 드리프트 가드** — `LOG_FIELDS` 와 `build_record` 키가 일치.
  ③ **점수 무영향** — explain 추가가 축 반환값을 바꾸지 않는다(계약 §4-② 시그니처 불변).
"""
from __future__ import annotations

import json

import pytest

from src.common.context_score.axes.score_ae import explain_ae, score_ae
from src.common.context_score.axes.score_spc import explain_spc, score_spc
from src.common.context_score.axes.score_tttm import explain_tttm, score_tttm
from src.common.context_score.config import ContextScoreConfig
from src.common.context_score.instrumentation import LOG_FIELDS, build_record, log_contribution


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


def _v(rule_id="N1", current_value=100.0, ucl=110.0, lcl=90.0,
       sensor_id="C11", step=4, window="settled"):
    return {"rule_id": rule_id, "current_value": current_value,
            "control_limit_upper": ucl, "control_limit_lower": lcl,
            "chamber_id": "SIM_CH_1", "recipe_id": "C6_0", "step": step,
            "sensor_window": window, "sensor_id": sensor_id}


# ── ① 재구성 일치 — element 합 == 축 반환값 ─────────────────────────────────

@pytest.mark.parametrize("violations", [
    [],
    [_v("N1", 100.0)],
    [_v("N1", 115.0)],                                    # e3 발생(1.5σ 초과)
    [_v("N1", 100.0), _v("N3", 100.0)],                   # 동일 스트림 다중 룰
    [_v("N1", 120.0, sensor_id="C11"), _v("N3", 100.0, sensor_id="C15")],   # 다중 스트림
])
def test_spc_elements_reconstruct_axis(violations):
    """e1 + e3 == score_spc — 대표 스트림 기준."""
    cfg = _cfg()
    ex = explain_spc(violations, cfg)
    assert ex["e1"] + ex["e3"] == pytest.approx(score_spc(violations, cfg))


@pytest.mark.parametrize("tttm", [
    None, {}, {"score": 1.0}, {"score": 2.3}, {"score": 3.5},
    {"score": 2.3, "reference_suspect": True},
    {"score": 3.5, "reference_suspect": True},
])
def test_tttm_elements_reconstruct_axis(tttm):
    """e4 − e5 == score_tttm (e5는 **양수 크기**로 기록)."""
    cfg = _cfg()
    ex = explain_tttm(tttm, cfg)
    assert ex["e4"] - ex["e5"] == pytest.approx(score_tttm(tttm, cfg))


@pytest.mark.parametrize("pred", [
    None, {}, {"anomaly_score": 0.1}, {"anomaly_score": 0.5},
    {"drift_score": 0.9}, {"anomaly_score": 1.0, "drift_score": 0.9},
    {"anomaly_score": float("nan")},                      # 계약 위반 → 0
])
def test_ae_elements_reconstruct_axis(pred):
    """max(e6, e7) == score_ae — **합산 아님**(이중계상 금지)."""
    cfg = _cfg()
    ex = explain_ae(pred, cfg)
    assert max(ex["e6"], ex["e7"]) == pytest.approx(score_ae(pred, cfg))


def test_ae_elements_kept_separate_not_summed():
    """e6·e7을 따로 남긴다 — 동시 발화 여부가 T12의 관심사."""
    ex = explain_ae({"anomaly_score": 1.0, "drift_score": 0.9}, _cfg())
    assert ex["e6"] == 30.0 and ex["e7"] == 20.0          # 합산 50이 아니라 둘 다 보존


# ── 대표 스트림 메타 ─────────────────────────────────────────────────────────

def test_spc_meta_points_to_representative_stream():
    """메타는 **점수를 견인한 스트림**의 것 — 다른 스트림 것이 섞이면 안 됨."""
    cfg = _cfg()
    vs = [_v("N1", 120.0, sensor_id="C11", step=4),        # 25점(견인)
          _v("N3", 100.0, sensor_id="C15", step=5)]        # 15점
    ex = explain_spc(vs, cfg)
    assert ex["top_sensor_id"] == "C11" and ex["top_step"] == 4
    assert ex["top_rule_id"] == "N1"


def test_spc_top_rule_is_max_base_within_stream():
    """대표 룰 = 그 스트림에서 e1(최대 기본점)을 달성한 룰."""
    ex = explain_spc([_v("N1", 100.0), _v("N3", 100.0)], _cfg())
    assert ex["e1"] == 15.0 and ex["top_rule_id"] == "N3"  # N3(15) > N1(10)


def test_spc_rule_ids_span_all_streams():
    """rule_ids는 대표 스트림이 아니라 **전체 위반** — T11 공발화 매트릭스 입력."""
    vs = [_v("N1", 120.0, sensor_id="C11"), _v("N3", 100.0, sensor_id="C15")]
    assert explain_spc(vs, _cfg())["rule_ids"] == ["N1", "N3"]


def test_spc_empty_returns_neutral_meta():
    """위반 0 → element 0 · 메타 None · 빈 목록."""
    ex = explain_spc([], _cfg())
    assert ex["e1"] == 0.0 and ex["top_rule_id"] is None and ex["rule_ids"] == []


def test_spc_all_polluted_returns_neutral():
    """비-dict만 있으면 중립 반환(크래시 없음 — total 계약)."""
    assert explain_spc([None, 42], _cfg())["e1"] == 0.0


def test_tttm_meta_carries_raw_and_flag():
    """원값·대표 센서·플래그를 함께 — T5(감점 양방향) 추적용."""
    ex = explain_tttm({"score": 3.5, "top_gap_sensor": "C11", "reference_suspect": True}, _cfg())
    assert ex["tttm_score"] == 3.5 and ex["tttm_top_sensor"] == "C11"
    assert ex["reference_suspect"] is True and ex["e5"] == 20.0


def test_ae_meta_carries_raw_values():
    """밴드 경계 튜닝 입력으로 원값 보존."""
    ex = explain_ae({"anomaly_score": 0.42, "drift_score": 0.55}, _cfg())
    assert ex["ae_anomaly_raw"] == 0.42 and ex["ae_drift_raw"] == 0.55


# ── ② 스키마 드리프트 가드 ───────────────────────────────────────────────────

def _joined(**over):
    j = {"wafer_id": "C64_1", "chamber_id": "SIM_CH_1", "ts": "2026-07-29T01:00:00+00:00",
         "violations": [_v("N3", 115.0)], "tttm": {"score": 2.5},
         "prediction": {"anomaly_score": 0.5, "drift_score": 0.0},
         "is_transient": False, "chamber_wafer_index": 4612}
    j.update(over)
    return j


def test_record_schema_matches_log_fields():
    """build_record 키 집합·순서 == LOG_FIELDS (두 곳 동시 수정 강제)."""
    assert tuple(build_record(_joined(), {}, 0.0, 0.0, _cfg())) == LOG_FIELDS


def test_record_schema_stable_without_cfg():
    """cfg 미주입에도 키 집합은 동일 — element만 None."""
    r = build_record(_joined(), {}, 0.0, 0.0)
    assert tuple(r) == LOG_FIELDS and r["e1"] is None


def test_record_fills_elements_when_cfg_given():
    """cfg 주입 시 element가 채워지고 축 값과 정합."""
    # N3(15) + e3: σ=(110−90)/(2×3)=3.333 → 초과 5/3.333=1.5σ → 1.5×5=7.5 ⇒ s_spc 22.5
    r = build_record(_joined(), {"spc": 22.5, "tttm": 15.0, "ae": 20.0, "pred": 0.0},
                     57.5, 57.5, _cfg())
    assert r["e1"] == 15.0 and r["e3"] == pytest.approx(7.5)
    assert r["e1"] + r["e3"] == pytest.approx(r["s_spc"])
    assert r["e4"] == 15.0 and r["e5"] == 0.0
    assert max(r["e6"], r["e7"]) == pytest.approx(r["s_ae"])


# ── chamber_wafer_index (R2 매핑) ────────────────────────────────────────────

def test_record_carries_chamber_wafer_index():
    """라벨 매핑의 유일한 수단 — joined에서 승계."""
    assert build_record(_joined(), {}, 0.0, 0.0, _cfg())["chamber_wafer_index"] == 4612


def test_record_index_none_when_seam_absent():
    """seam 미주입이면 None — 채점기가 그 행을 제외(조용한 오라벨 방지)."""
    j = _joined()
    del j["chamber_wafer_index"]
    assert build_record(j, {}, 0.0, 0.0, _cfg())["chamber_wafer_index"] is None


def test_jsonl_roundtrip_with_elements(tmp_path):
    """확장 스키마가 JSONL 왕복 가능(rule_ids 리스트 포함)."""
    p = tmp_path / "c.jsonl"
    log_contribution(_joined(), {"spc": 20.0}, 20.0, 20.0, path=p, cfg=_cfg())
    row = json.loads(p.read_text(encoding="utf-8").splitlines()[0])
    assert row["rule_ids"] == ["N3"] and row["chamber_wafer_index"] == 4612


# ── ③ 점수 무영향 (계약 §4-② 시그니처 불변) ────────────────────────────────

def test_explain_does_not_mutate_input():
    """explain은 순수 — 입력 변이 없음."""
    import copy

    vs = [_v("N1", 115.0)]
    snap = copy.deepcopy(vs)
    explain_spc(vs, _cfg())
    assert vs == snap


def test_axis_functions_still_return_float():
    """축 함수 반환 타입 불변 — explain 추가가 계약을 안 바꿨다."""
    cfg = _cfg()
    assert isinstance(score_spc([_v()], cfg), float)
    assert isinstance(score_tttm({"score": 2.5}, cfg), float)
    assert isinstance(score_ae({"anomaly_score": 0.5}, cfg), float)


def test_explain_runs_with_live_config():
    """실 params.yaml 로도 동작(키 부재 회귀 가드)."""
    cfg = ContextScoreConfig.load()
    assert explain_spc([_v("N1", 115.0)], cfg)["e1"] == 10.0
