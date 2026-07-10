"""NelsonEngine 상태 테스트 (합성 데이터, Kafka·DB 불필요)."""
import math

from src.agent_b_spc.nelson_engine import NelsonEngine, Point

GK = ("SIM_CH_1", "C6_0", 4, "settled", "C11")   # 표준 그룹 키
LIMITS = {GK: {"center": 0.0, "sigma": 1.0, "ucl": 3.0, "lcl": -3.0, "limit_version": "v1"}}
WL = {GK}


def _pt(value, wafer="W1", ts="2026-07-13T10:00:00.000Z", pm=1, ver="v1"):
    return Point(group_key=GK, wafer_id=wafer, timestamp=ts, value=value, pm_count=pm, limit_version=ver)


def test_non_whitelisted_group_skipped():
    eng = NelsonEngine(limits=LIMITS, whitelist=set())   # 빈 화이트리스트
    assert eng.feed(_pt(3.5)) == []


def test_nan_value_skipped_no_crash():
    eng = NelsonEngine(limits=LIMITS, whitelist=WL)
    assert eng.feed(_pt(math.nan)) == []


def test_out_of_order_timestamp_dropped():
    eng = NelsonEngine(limits=LIMITS, whitelist=WL)
    eng.feed(_pt(0.0, ts="2026-07-13T10:00:00.000Z"))
    # 더 과거 timestamp → 드롭 (버퍼 불변, 위반 없음)
    assert eng.feed(_pt(3.5, ts="2026-07-13T09:00:00.000Z")) == []


def test_malformed_timestamp_skipped():
    eng = NelsonEngine(limits=LIMITS, whitelist=WL)
    assert eng.feed(_pt(3.5, ts="not-a-timestamp")) == []   # 크래시 없이 스킵
