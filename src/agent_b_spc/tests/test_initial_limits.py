"""initial_limits 유닛테스트 (config 로드·주입·2-track·게이트)."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from src.agent_b_spc import initial_limits as il


def _write_cfg(tmp_path: Path, spc: dict | None = None, limit_engine: dict | None = None) -> Path:
    """테스트용 최소 params.yaml 작성 (hermetic)."""
    cfg = {
        "limit_engine": {
            "control_limit_k_sigma": 3.0,
            "rolling_window_n": 500,
            "seasoning_exclude_wafers": 10,
            **(limit_engine or {}),
        },
        "spc": {
            "trim_quantile": 0.01,
            "false_alarm_warn_pct": 2.0,
            "cv_warn": 0.5,
            "q_low": 0.00135,
            "q_high": 0.99865,
            **(spc or {}),
        },
    }
    p = tmp_path / "params.yaml"
    p.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    return p


def test_limitconfig_load_reads_both_sections(tmp_path):
    cfg = il.LimitConfig.load(_write_cfg(tmp_path))
    assert cfg.k_sigma == 3.0
    assert cfg.rolling_n == 500
    assert cfg.trim_quantile == 0.01
    assert cfg.false_alarm_warn_pct == 2.0
    assert cfg.cv_warn == 0.5


def test_limitconfig_loads_quantile_levels(tmp_path):
    cfg = il.LimitConfig.load(_write_cfg(tmp_path))
    assert cfg.q_low == 0.00135
    assert cfg.q_high == 0.99865


def test_limitconfig_missing_key_names_the_key(tmp_path):
    p = _write_cfg(tmp_path)
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    del data["spc"]["cv_warn"]
    p.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(KeyError, match="cv_warn"):
        il.LimitConfig.load(p)
