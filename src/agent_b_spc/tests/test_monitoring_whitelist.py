"""monitoring_whitelist 유닛테스트 (config·decision·method)."""
from pathlib import Path

import pandas as pd
import pytest
import yaml

from src.agent_b_spc import monitoring_whitelist as mw


def _write_cfg(tmp_path: Path, spc: dict | None = None) -> Path:
    cfg = {"spc": {"activity_min": 0.05, "mag_min": 0.10, "false_alarm_warn_pct": 2.0, **(spc or {})}}
    p = tmp_path / "params.yaml"
    p.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    return p


def test_whitelistconfig_load(tmp_path):
    cfg = mw.WhitelistConfig.load(_write_cfg(tmp_path))
    assert cfg.activity_min == 0.05
    assert cfg.mag_min == 0.10
    assert cfg.false_alarm_warn_pct == 2.0


def test_whitelistconfig_missing_key_names_it(tmp_path):
    p = _write_cfg(tmp_path)
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    del data["spc"]["mag_min"]
    p.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(KeyError, match="mag_min"):
        mw.WhitelistConfig.load(p)
