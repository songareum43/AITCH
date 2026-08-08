# -*- coding: utf-8 -*-
"""B3 모드 B — 오프라인 엔진 리런(`replay.py`) 단위 테스트.

지시서 완료기준 7: 합성 CSV 소량 왕복 + 레짐 분할 + 룰 필터 + 레짐 경계 flush.
DB·Kafka 불요(모드 B 원칙). 실데이터(synthetic_1y)·R1 대조는 별도 gated 테스트.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.common.context_score.analysis.step6 import rescore

from src.agent_b_spc.initial_limits import (
    SENSORS_SETTLED, SENSORS_TRANSIENT_ONLY, LimitConfig, compute_group_limits,
)
from src.common.context_score.analysis.step6 import replay

_LIMITS_ROOT = Path("src/agent_b_spc/limits")
_LIMITS_CSV = _LIMITS_ROOT / "initial_limits_v1.csv"
_WHITELIST_CSV = _LIMITS_ROOT / "monitoring_whitelist_v1.csv"
_TRAIN_CSV = Path("Data/문제1(하)/train_data.csv")   # anchor 출처 (R1 대조 기준)


def _cfg(seasoning=2, rolling_n=500, min_trim_n=1, resolution_deadband_k=0.0):
    """테스트용 LimitConfig — seasoning 등 소량으로 (params.yaml 불요·hermetic).

    `resolution_deadband_k=0.0` = 분해능 dead-band **비활성**(#117 신설 필드). 리플레이는 구·신
    관리선 비교가 목적이라 밴드 floor 가 끼면 대조가 흐려진다 — 필요한 테스트만 값을 준다.
    """
    return LimitConfig(k_sigma=3.0, rolling_n=rolling_n, seasoning_wafers=seasoning,
                       trim_quantile=0.0, false_alarm_warn_pct=5.0, cv_warn=1.0,
                       q_low=0.003, q_high=0.997, min_trim_n=min_trim_n,
                       resolution_deadband_k=resolution_deadband_k)


# ── 합성 df 빌더 ──────────────────────────────────────────────────────────────
def _wafer_rows(wafer_id, t0, c33, recipe="C6_0", step=4, transient=False, n=3, **sensors):
    """한 wafer의 raw 행 n개 (C코드 평면 — synthetic_1y 형식). 센서는 kwargs로 주입."""
    base = {"C11": -100.0, "C15": 60.0, "C16": 530.0, "C17": 247.0, "C31": 100.0,
            "C32": 17.0, "C61": -390.0, "C62": -1600.0, "C63": 340.0, "C9": 46.0,
            "C57": 11.0, "C58": 12.0, "C12": -5.0}
    base.update(sensors)
    rows = []
    for i in range(n):
        rows.append({"C24": "C24_0", "C64": wafer_id, "C10": t0 + i, "C33": c33,
                     "C6": recipe, "C7": step, "C42": 1 if transient else 0, **base})
    return rows


def _df(specs):
    """specs = [(wafer_id, t0, c33, recipe?), ...] → 합성 df."""
    rows = []
    for spec in specs:
        wid, t0, c33 = spec[0], spec[1], spec[2]
        recipe = spec[3] if len(spec) > 3 else "C6_0"
        rows += _wafer_rows(wid, t0, c33, recipe=recipe)
    return pd.DataFrame(rows)


# ── ① 레짐 분할 ───────────────────────────────────────────────────────────────
def test_split_regimes_by_c33_reset():
    """C33 하락 = 레짐 경계. 3레짐(R0/R1/R2)으로 갈린다."""
    df = _df([("w0", 100, 10), ("w1", 200, 20), ("w2", 300, 30),   # R0
              ("w3", 400, 5),  ("w4", 500, 15), ("w5", 600, 25),   # R1 (5<30 리셋)
              ("w6", 700, 8),  ("w7", 800, 18), ("w8", 900, 28)])  # R2 (8<25 리셋)
    regimes = replay.split_regimes(df)
    assert [r["index"] for r in regimes] == [0, 1, 2]
    assert regimes[0]["wafer_ids"] == ["w0", "w1", "w2"]
    assert regimes[1]["wafer_ids"] == ["w3", "w4", "w5"]
    assert regimes[2]["wafer_ids"] == ["w6", "w7", "w8"]
    assert regimes[0]["reset_wafer"] is None       # R0 앞엔 리셋 없음
    assert regimes[1]["reset_wafer"] == "w3"        # 리셋 직후 wafer


def test_split_regimes_single_when_no_reset():
    """리셋 없으면 단일 레짐 R0."""
    df = _df([("w0", 100, 10), ("w1", 200, 20), ("w2", 300, 30)])
    regimes = replay.split_regimes(df)
    assert len(regimes) == 1 and regimes[0]["index"] == 0
    assert regimes[0]["wafer_ids"] == ["w0", "w1", "w2"]


def test_split_regimes_orders_by_t0_not_row_order():
    """행 순서가 섞여도 t0(C10 min) 시간순으로 레짐·wafer를 잡는다."""
    df = _df([("w2", 300, 30), ("w0", 100, 10), ("w1", 200, 20)])  # 행은 뒤죽박죽
    regimes = replay.split_regimes(df)
    assert regimes[0]["wafer_ids"] == ["w0", "w1", "w2"]           # t0 순 정렬


# ── 표본 선택 (determine_sample_wafers 규칙 재현, §4-1) ────────────────────────
def test_select_regime_sample_excludes_experiment_and_seasoning():
    """C6_1 실험 + 실험前 C6_0 제외, 복귀블록 C6_0 − seasoning 만 표본."""
    df = _df([("w0", 100, 50, "C6_0"), ("w1", 200, 50, "C6_0"),        # 실험前 C6_0
              ("w2", 300, 50, "C6_1"), ("w3", 400, 50, "C6_1"),        # 실험
              ("w4", 500, 50, "C6_0"), ("w5", 600, 50, "C6_0"),        # 복귀블록
              ("w6", 700, 50, "C6_0"), ("w7", 800, 50, "C6_0"),
              ("w8", 900, 50, "C6_0"), ("w9", 1000, 50, "C6_0")])
    sample, meta = replay.select_regime_sample(df, _cfg(seasoning=2))
    assert sample == ["w6", "w7", "w8", "w9"]        # 복귀 6장 − seasoning 2
    assert meta["mode"] == "strict"                  # 단일블록 → strict
    assert meta["return_block_wafers"] == 6
    assert meta["excluded_experimental"]["C6_1"] == 2
    assert meta["excluded_experimental"]["C6_0_pre_experiment"] == 2
    assert meta["sample_wafers"] == 4


def test_select_regime_sample_no_experiment():
    """C6_1 없으면 전체 C6_0 − seasoning (strict)."""
    df = _df([("w0", 100, 50), ("w1", 200, 50), ("w2", 300, 50), ("w3", 400, 50)])
    sample, meta = replay.select_regime_sample(df, _cfg(seasoning=1))
    assert sample == ["w1", "w2", "w3"] and meta["mode"] == "strict"
    assert meta["excluded_experimental"]["C6_1"] == 0


def test_select_regime_sample_noncontiguous_falls_back_to_lenient():
    """C6_1 비연속(에피소드 사이 C6_0) → ⓒ lenient 폴백: C6_1 전부 제외·C6_0 전체."""
    df = _df([("w0", 100, 50, "C6_1"), ("w1", 200, 50, "C6_0"),       # 에피소드1 + 사이 C6_0
              ("w2", 300, 50, "C6_1"), ("w3", 400, 50, "C6_0")])      # 에피소드2 + 복귀
    sample, meta = replay.select_regime_sample(df, _cfg(seasoning=1))
    assert meta["mode"] == "lenient"                 # 다중에피소드 → 폴백
    assert sample == ["w3"]                          # C6_0 전체(w1,w3) − seasoning 1
    assert meta["excluded_experimental"]["C6_1"] == 2  # C6_1 은 여전히 제외


# ── 오프라인 anchor (initial_limits ⋈ monitoring_whitelist) ────────────────────
def test_load_anchor_monitored_groups_with_method():
    """실 CSV 2종 조인 → 감시 대상(KEEP/KEEP*)만, 각 그룹에 method + 활성 밴드."""
    anchor = replay.load_anchor(_LIMITS_CSV, _WHITELIST_CSV)
    assert anchor                                                    # 비어있지 않음
    for gk, lim in anchor.items():
        assert gk[0] == "C24_0"                                      # C24_0 원본(무오프셋)
        assert set(lim) >= {"center", "sigma", "ucl", "lcl", "method"}
        assert lim["method"] in ("sigma", "quantile")
    assert any(l["method"] == "quantile" for l in anchor.values())   # KEEP* 분위수 그룹 존재


# ── 레짐별 관리선 산출 + method overlay + version ──────────────────────────────
def test_compute_regime_limits_overlay_and_version():
    """감시 그룹만 산출 · method overlay(quantile→q밴드) · limit_version 부여."""
    method_map = {("C6_0", 4, "settled", "C11"): "sigma",
                  ("C6_0", 4, "settled", "C17"): "quantile"}
    c17 = [240.0, 245.0, 247.0, 249.0, 255.0]
    df = pd.concat([_df([(f"w{i}", 100 * i, 50, "C6_0")]).assign(C17=c17[i]) for i in range(5)],
                   ignore_index=True)
    limits, whitelist, _ = replay.compute_regime_limits(
        df, _cfg(seasoning=0, min_trim_n=1), method_map, "v3")

    gk_c11 = ("C24_0", "C6_0", 4, "settled", "C11")
    gk_c17 = ("C24_0", "C6_0", 4, "settled", "C17")
    assert set(limits) == {gk_c11, gk_c17} == whitelist              # 감시 그룹만
    assert limits[gk_c11]["method"] == "sigma" and limits[gk_c17]["method"] == "quantile"
    assert limits[gk_c11]["limit_version"] == "v3"                   # 레짐 버전
    assert set(limits[gk_c11]) >= {"center", "sigma", "ucl", "lcl", "method", "limit_version"}

    # overlay 검증: quantile 그룹 ucl/lcl == q밴드 (σ밴드 아님)
    expected = compute_group_limits(np.array(c17), _cfg(min_trim_n=1))
    assert limits[gk_c17]["ucl"] == pytest.approx(expected["q_ucl"])
    assert limits[gk_c17]["lcl"] == pytest.approx(expected["q_lcl"])


# ── R1 대조 비교 함수 (§4-2) ──────────────────────────────────────────────────
def test_compare_to_anchor_reports_field_diffs():
    """공통 그룹의 필드별 최대 오차 + 편차 그룹(only_*) 리포트."""
    gk = ("C24_0", "C6_0", 4, "settled", "C11")
    gk2 = ("C24_0", "C6_0", 5, "settled", "C11")
    computed = {gk: {"center": 100.0, "sigma": 2.0, "ucl": 106.0, "lcl": 94.0}}
    anchor = {gk: {"center": 100.5, "sigma": 2.0, "ucl": 106.0, "lcl": 94.0},
              gk2: {"center": 50.0, "sigma": 1.0, "ucl": 53.0, "lcl": 47.0}}
    d = replay.compare_to_anchor(computed, anchor)
    assert d["n_common"] == 1
    assert d["max_center_abs"] == pytest.approx(0.5)
    assert d["max_sigma_abs"] == pytest.approx(0.0)
    assert d["only_anchor"] == [str(gk2)] and d["only_computed"] == []


# ── ★ R1 대조 자기검증 (§4-2 · 완료기준 3) — 실데이터 gated ────────────────────
@pytest.mark.skipif(not _TRAIN_CSV.exists(), reason="train_data.csv 없음(anchor 출처)")
def test_r1_reconstruction_matches_anchor():
    """train_data(anchor 출처) 재구성 == initial_limits_v1.csv — 파이프 자기검증.

    R1 이 anchor 의 출처 레짐이므로 같은 LimitConfig 산출은 같은 값이어야 한다(§4-2). 허용
    오차는 **부동소수점 노이즈**(~1e-13, CSV round-trip)로, 1e-9 이면 실질 정확 일치다.
    anchor(=DB 시딩 원본, offset 없는 C24_0)와 대조 — 사용자 결정 옵션A(2026-07-30).
    ⚠️ synthetic_1y R1 은 C6_1 6에피소드(비연속)라 strict 규칙이 정산 에러 → 대조는 단일블록
    train_data 로 한다(§4-1 정산 무결성 가드는 의도된 동작 — 다중에피소드 표본선택은 별도 결정).
    """
    cfg = LimitConfig.load()
    anchor = replay.load_anchor(_LIMITS_CSV, _WHITELIST_CSV)
    mmap = replay.method_map_from_anchor(anchor)
    cols = set(["C24", "C64", "C10", "C33", "C6", "C7", "C42", "C12"]
               + SENSORS_SETTLED + SENSORS_TRANSIENT_ONLY)
    df = pd.read_csv(_TRAIN_CSV, usecols=lambda c: c in cols)

    regimes = replay.split_regimes(df)
    assert len(regimes) == 2                                  # R0(pre-reset) + R1(post-reset)
    r1_df = df[df["C64"].isin(set(regimes[1]["wafer_ids"]))]
    sample, _ = replay.select_regime_sample(r1_df, cfg)
    assert len(sample) == 6814                               # meta.json sample_wafers (§4-2)

    limits, _, sm = replay.compute_regime_limits(r1_df, cfg, mmap, "v2")
    assert sm["mode"] == "strict"                            # train_data R1 = 단일블록
    diff = replay.compare_to_anchor(limits, anchor)
    assert diff["only_anchor"] == [] and diff["only_computed"] == []   # 45그룹 전부 커버
    assert diff["n_common"] == len(anchor)
    for field in ("center", "sigma", "ucl", "lcl"):
        assert diff[f"max_{field}_abs"] < 1e-9, f"{field} 오차 {diff[f'max_{field}_abs']}"


# ── ⑤ 오케스트레이터 run_replay (완료기준 1·2·4·5) ────────────────────────────
def _method_anchor(*pairs):
    """테스트용 anchor — (gk, method) 만 (값은 무의미, 레짐서 재산출)."""
    return {gk: {"center": 0.0, "sigma": 1.0, "ucl": 0.0, "lcl": 0.0, "method": m}
            for gk, m in pairs}


_GK_C11 = ("C24_0", "C6_0", 4, "settled", "C11")


def test_run_replay_roundtrip_and_mode_a_consumes(tmp_path):
    """2레짐 → joined JSONL 생성 → rescore.load_joined 가 그대로 소비 (완료기준 1·2·4)."""
    df = _df([(f"w{i}", 100 * i, 50) for i in range(5)]           # R0
             + [(f"w{i}", 100 * i, 10) for i in range(5, 10)])    # R1 (10<50 리셋)
    anchor = _method_anchor((_GK_C11, "sigma"))
    out = tmp_path / "d" / "joined.jsonl"
    meta = replay.run_replay(df, _cfg(seasoning=0, min_trim_n=1), anchor, out)

    joined = rescore.load_joined(out)
    assert len(joined) == 10                                      # wafer당 1 joined
    assert all(set(j) >= {"wafer_id", "chamber_id", "ts", "violations", "is_transient"}
               for j in joined)
    assert {j["chamber_id"] for j in joined} == {"C24_0"}         # D4 원본 챔버
    # 모드 A 가 실제로 소비(점수 재산출) 가능
    from src.common.context_score.config import ContextScoreConfig
    rows = rescore.rescore(joined, ContextScoreConfig.load(), gate=31.0)
    assert len(rows) == 10
    # 레짐 2개 · 버전 v1/v2 (완료기준 4 — 갈아끼움)
    assert [r["limit_version"] for r in meta["regimes"]] == ["v1", "v2"]
    assert (out.parent / "joined.jsonl.meta.json").exists()       # 실행 메타(§4-5)


def test_run_replay_active_rules_reduce_violations(tmp_path):
    """active_rules 필터(N1 제외) → 위반 감소 (완료기준 5 · T18 준비)."""
    # 20 정상(100) + 1 이상치(200) → N1(level, 3σ 초과) 발화
    df = pd.concat(
        [_df([(f"w{i}", 100 * i, 50)]).assign(C11=(200.0 if i == 20 else 100.0)) for i in range(21)],
        ignore_index=True)
    anchor = _method_anchor((_GK_C11, "sigma"))
    cfg = _cfg(seasoning=0, min_trim_n=1)

    out_all = tmp_path / "all.jsonl"
    replay.run_replay(df, cfg, anchor, out_all)
    v_all = sum(len(j["violations"]) for j in rescore.load_joined(out_all))

    from src.agent_b_spc.nelson_engine import RULES
    no_n1 = [s for s in RULES if s.id != "N1"]
    out_off = tmp_path / "off.jsonl"
    replay.run_replay(df, cfg, anchor, out_off, active_rules=no_n1)
    v_off = sum(len(j["violations"]) for j in rescore.load_joined(out_off))

    assert v_all >= 1                                             # N1 발화(이상치)
    assert v_off < v_all                                          # N1 끄면 감소


def test_run_replay_multiepisode_regime_uses_lenient(tmp_path):
    """다중에피소드 레짐도 ⓒ lenient 로 **처리**(skip 안 함) — 메타에 mode 기록 (완료기준 6)."""
    df = _df([("w0", 100, 50, "C6_1"), ("w1", 200, 50, "C6_0"),   # C6_1 흩어짐
              ("w2", 300, 50, "C6_1"), ("w3", 400, 50, "C6_0"), ("w4", 500, 50, "C6_0")])
    anchor = _method_anchor((_GK_C11, "sigma"))
    out = tmp_path / "j.jsonl"
    meta = replay.run_replay(df, _cfg(seasoning=0, min_trim_n=1), anchor, out)
    assert meta["regimes"][0]["mode"] == "lenient"                # 폴백 발동·기록
    assert "skipped" not in meta["regimes"][0]                    # skip 안 함
    assert meta["n_joined"] == 5                                  # 전체 wafer feed
