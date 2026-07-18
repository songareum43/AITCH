"""recalc_engine 유닛테스트 (B4-3 실력치 재산정 엔진).

Task 0: RecalcConfig 로드 (LimitConfig 합성 + 신규 2키 + q↔k 가드).
"""
from pathlib import Path

import pytest
import yaml

from src.agent_b_spc import recalc_engine as re


def _write_cfg(tmp_path: Path, spc: dict | None = None, limit_engine: dict | None = None) -> Path:
    """테스트용 최소 params.yaml 작성 (hermetic) — limit_engine + spc 절."""
    cfg = {
        "limit_engine": {
            "control_limit_k_sigma": 3.0,
            "rolling_window_n": 500,
            "seasoning_exclude_wafers": 10,
            "reset_delta_max_sigma": 0.5,
            "reset_cum_max_sigma_per_cycle": 1.0,
            "recalc_interval_wafers": 500,
            "recalc_deadband_k_se": 2,
            **(limit_engine or {}),
        },
        "spc": {
            "trim_quantile": 0.01,
            "false_alarm_warn_pct": 2.0,
            "cv_warn": 0.5,
            "q_low": 0.00135,
            "q_high": 0.99865,
            "min_trim_n": 100,
            "min_group_n": 30,
            **(spc or {}),
        },
    }
    p = tmp_path / "params.yaml"
    p.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    return p


def test_recalcconfig_composes_limitconfig(tmp_path):
    """RecalcConfig는 LimitConfig를 합성으로 품는다 (M1 — 산식 파라미터 단일 소스)."""
    cfg = re.RecalcConfig.load(_write_cfg(tmp_path))
    # 합성된 LimitConfig 접근 — 속성명(k_sigma)이지 config 키명(control_limit_k_sigma)이 아님
    assert cfg.limit.k_sigma == 3.0
    assert cfg.limit.q_high == 0.99865


def test_recalcconfig_reads_reset_caps(tmp_path):
    """A2/A3 σ 상한을 limit_engine 절에서 로드."""
    cfg = re.RecalcConfig.load(_write_cfg(tmp_path))
    assert cfg.reset_delta_max_sigma == 0.5
    assert cfg.reset_cum_max_sigma_per_cycle == 1.0


def test_recalcconfig_reads_deadband_k_se(tmp_path):
    """신규 키 recalc_deadband_k_se → deadband_k_se (dead_band = k×SE)."""
    cfg = re.RecalcConfig.load(_write_cfg(tmp_path))
    assert cfg.deadband_k_se == 2


def test_recalcconfig_reads_min_group_n(tmp_path):
    """소표본 가드 임계 (spc 절, 재산정 소표본 가드로 용도 재활용)."""
    cfg = re.RecalcConfig.load(_write_cfg(tmp_path))
    assert cfg.min_group_n == 30


def test_recalcconfig_missing_deadband_key_names_it(tmp_path):
    """신규 키 부재 시 조용한 기본값 없이 명시적 실패 (헌법 6-1, H-C)."""
    p = _write_cfg(tmp_path)
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    del data["limit_engine"]["recalc_deadband_k_se"]
    p.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(KeyError, match="recalc_deadband_k_se"):
        re.RecalcConfig.load(p)


def test_recalcconfig_q_k_mismatch_raises(tmp_path):
    """q_high의 Φ⁻¹ ≠ k_sigma면 로드 시 즉시 실패 (σ_ref 역산 정합 #12)."""
    # q_high를 0.975(≈1.96σ)로 변조 — k_sigma=3.0과 어긋남
    p = _write_cfg(tmp_path, spc={"q_high": 0.975})
    with pytest.raises(ValueError, match="q_high"):
        re.RecalcConfig.load(p)
