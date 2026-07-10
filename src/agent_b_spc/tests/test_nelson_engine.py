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


from src.agent_b_spc.nelson_rules import RULES

_N1_ONLY = [r for r in RULES if r.id == "N1"]


def _feed_seq(eng, values, ver="v1", pm=1, base_min=0):
    """값 시퀀스를 시간 증가시키며 feed, 마지막 반환값을 돌려준다."""
    out = []
    for i, v in enumerate(values):
        ts = f"2026-07-13T10:{base_min + i:02d}:00.000Z"
        out = eng.feed(_pt(v, wafer=f"W{i}", ts=ts, pm=pm, ver=ver))
    return out


def test_buffer_accumulates_and_evaluates():
    eng = NelsonEngine(limits=LIMITS, whitelist=WL)
    out = eng.feed(_pt(3.5))
    assert len(out) == 1 and out[0]["rule_id"] == "N1"


def test_n1_level_trigger_fires_every_point():
    # 기획서 4-3: 3σ 밖 연속 3장 → 3건 모두 발행 (level). N1만 활성화해 N5 오염 격리.
    eng = NelsonEngine(limits=LIMITS, whitelist=WL, active_rules=_N1_ONLY)
    counts = [len(_feed_seq(eng, [v], base_min=i)) for i, v in enumerate([3.5, 3.6, 3.7])]
    assert counts == [1, 1, 1]


def test_n2_edge_trigger_once_at_ninth():
    # 8점→미발행, 9점→N2 최초 1회 (edge)
    def n2_fired(n):
        out = _feed_seq(NelsonEngine(limits=LIMITS, whitelist=WL), [0.5] * n)
        return any(x["rule_id"] == "N2" for x in out)
    assert n2_fired(8) is False
    assert n2_fired(9) is True


def test_violation_fields_and_offending():
    eng = NelsonEngine(limits=LIMITS, whitelist=WL)
    out = _feed_seq(eng, [2.5, 2.5, 0.0])             # N5 발화 (무가드, 최신 정상점)
    v = next(x for x in out if x["rule_id"] == "N5")
    assert v["sensor_id"] == "C11"
    assert v["severity"] == "WARNING"
    assert v["control_limit_upper"] == 3.0
    assert v["limit_basis"] == "firm"
    assert len(v["offending"]) >= 2                   # 2σ 밖 점들 (귀속)


def test_description_carries_run_range():
    # N2/N3/N4는 offending 대신 description이 run 범위(첫..끝)를 담아야 자기완결
    eng = NelsonEngine(limits=LIMITS, whitelist=WL)
    out = _feed_seq(eng, [1, 2, 3, 4, 5, 6])          # N3 6점 단조↑
    v = next(x for x in out if x["rule_id"] == "N3")
    assert ".." in v["description"] and "W0" in v["description"]   # 예: "N3: 6점 창 (W0..W5)"


def test_sigma_zero_skips_zone_rules():
    # σ=0(붕괴 zone)에서 center를 크게 벗어나도 N1(3σ) 헛발동 안 함 (defense-in-depth)
    limits0 = {GK: {"center": 5.0, "sigma": 0.0, "ucl": 5.0, "lcl": 5.0, "limit_version": "v1"}}
    eng = NelsonEngine(limits=limits0, whitelist=WL)
    out = eng.feed(_pt(100.0))
    assert not any(x["rule_id"] == "N1" for x in out)
