"""spc_consumer 테스트 (D0-2 — fdc.raw 컨슈머 배선).

전부 순수(DB·Kafka 없이): FakeConsumer/주입 clock으로 poll 루프·집계 브리지·팬아웃을 검증한다.
confluent_kafka 미설치 환경에서도 돌아야 하므로 프로덕션 코드의 Kafka import는 지연(lazy)이다.
"""
from __future__ import annotations

import json

import pytest

from src.agent_b_spc import spc_consumer as sc


# ── 테스트 더블 (confluent_kafka Message/Consumer API 미러) ──────────

class FakeMsg:
    """confluent_kafka Message 미러 — value()/topic()/offset()/error()."""

    def __init__(self, value, topic="fdc.raw", offset=0, err=None):
        self._value = value if isinstance(value, (bytes, type(None))) else \
            json.dumps(value).encode("utf-8")
        self._topic, self._offset, self._err = topic, offset, err

    def value(self):
        return self._value

    def topic(self):
        return self._topic

    def offset(self):
        return self._offset

    def partition(self):
        return 0

    def error(self):
        return self._err


class FakeConsumer:
    """poll()로 준비된 메시지를 순서대로 뱉고, 소진되면 on_exhausted 콜백."""

    def __init__(self, msgs=(), on_exhausted=None):
        self.msgs = list(msgs)
        self.on_exhausted = on_exhausted
        self.subscribed: list = []
        self.committed: list = []
        self.closed = False

    def subscribe(self, topics):
        self.subscribed = list(topics)

    def poll(self, timeout=None):
        if self.msgs:
            return self.msgs.pop(0)
        if self.on_exhausted:
            self.on_exhausted()
        return None

    def commit(self, offsets=None, asynchronous=False):
        self.committed.append(offsets)

    def close(self):
        self.closed = True


def _row(**over):
    """유효한 fdc.raw row 1건 (필수 필드 전부)."""
    row = {
        "wafer_id": "W1_CH_SIM_CH_1", "chamber_id": "SIM_CH_1", "recipe_id": "C6_0",
        "step": 4, "stabilization_flag": 0, "pm_count": 3,
        "timestamp": "2026-07-20T01:00:00.000Z",
        "sensors": {"C11": 100.0, "C12": 1.0},
    }
    row.update(over)
    return row


def _make(msgs=(), **kw):
    """SpcConsumer + FakeConsumer 조립 — 메시지 소진 시 루프 정지."""
    holder = {}
    fake = FakeConsumer(msgs, on_exhausted=lambda: holder["c"].request_stop())
    holder["c"] = sc.SpcConsumer(consumer=fake, **kw)
    return holder["c"], fake


# ── D0-2-1: _valid (H2) ─────────────────────────────────────────────

def test_valid_accepts_complete_row():
    """필수 필드가 전부 있는 정상 row는 통과."""
    assert sc._valid(_row()) is True


@pytest.mark.parametrize("field", [
    "wafer_id", "chamber_id", "recipe_id", "step",
    "stabilization_flag", "pm_count", "sensors", "timestamp",
])
def test_valid_rejects_missing_required_field(field):
    """H2: 집계·Point가 하드 요구하는 필드 결측 → skip."""
    row = _row()
    del row[field]
    assert sc._valid(row) is False


@pytest.mark.parametrize("field", ["step", "chamber_id", "pm_count", "stabilization_flag"])
def test_valid_rejects_none_valued_field(field):
    """None은 '있음'이 아니다 — 시뮬레이터가 NaN을 None으로 실어 보낼 수 있음."""
    assert sc._valid(_row(**{field: None})) is False


def test_valid_rejects_empty_sensors():
    """sensors가 비면 집계할 값이 없음 → skip."""
    assert sc._valid(_row(sensors={})) is False


def test_valid_rejects_unparseable_timestamp():
    """ISO-8601 파싱 불가 timestamp → skip."""
    assert sc._valid(_row(timestamp="어제")) is False


def test_valid_accepts_z_suffix_timestamp():
    """'Z' 접미 timestamp는 정규화 후 파싱되므로 유효 (C3 — <3.11 대비)."""
    assert sc._valid(_row(timestamp="2026-07-20T01:00:00.000Z")) is True


# ── D0-2-1: 역직렬화 방어 · 디스패치 · shutdown (헌법 6-2) ───────────

def test_broken_json_is_skipped_and_loop_survives():
    """깨진 JSON → skip+로그, 루프는 죽지 않고 다음 메시지 처리."""
    c, fake = _make([FakeMsg(b"{not json"), FakeMsg(_row())])
    c.run()
    assert c.stats["skipped_deserialize"] == 1
    assert c.stats["handled"] == 1          # 뒤 메시지는 정상 처리
    assert fake.closed is True


def test_invalid_row_is_skipped_not_handled():
    """필수 필드 결측 row는 핸들러까지 못 감."""
    bad = _row()
    del bad["recipe_id"]
    c, _ = _make([FakeMsg(bad)])
    c.run()
    assert c.stats["skipped_invalid"] == 1 and c.stats["handled"] == 0


def test_subscribes_raw_topic():
    """구독 목록에 fdc.raw 포함 (B5-1a에서 fdc.correction 추가 — 아래 별도 테스트)."""
    c, fake = _make([])
    c.run()
    assert "fdc.raw" in fake.subscribed


def test_unknown_topic_is_ignored():
    """디스패치 뼈대 — 미등록 토픽은 조용히 무시(핸들러 미호출)."""
    c, _ = _make([FakeMsg(_row(), topic="fdc.prediction")])
    c.run()
    assert c.stats["handled"] == 0


def test_kafka_error_message_is_skipped():
    """msg.error() 있는 메시지는 skip (파티션 EOF 등)."""
    c, _ = _make([FakeMsg(_row(), err="EOF")])
    c.run()
    assert c.stats["handled"] == 0


def test_request_stop_closes_consumer():
    """graceful shutdown — 루프 종료 시 consumer.close() (헌법 6-2)."""
    c, fake = _make([])
    c.run()
    assert fake.closed is True


# ── D0-2-2: 버퍼링 · 완성 트리거 ─────────────────────────────────────

class FakeClock:
    """주입 clock — 테스트가 시간을 직접 전진시킨다(sleep 없는 결정론적 tail 검증)."""

    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class RecordingConsumer(sc.SpcConsumer):
    """flush된 웨이퍼의 rows를 기록 — 집계·팬아웃(D0-2-3/4) 자리의 관측 seam."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.flushed: list = []

    def _process_wafer(self, rows):
        self.flushed.append(list(rows))


def _rec(msgs=(), clock=None, idle=30.0):
    holder = {}
    fake = FakeConsumer(msgs, on_exhausted=lambda: holder["c"].request_stop())
    holder["c"] = RecordingConsumer(
        consumer=fake, idle_flush_sec=idle, clock=clock or FakeClock(),
        offset_factory=lambda t, p, o: [(t, p, o + 1)])
    return holder["c"], fake


def test_config_key_wafer_idle_flush_sec_is_loaded():
    """헌법 6-1 — 매직넘버 금지, params.yaml `spc.wafer_idle_flush_sec`에서 로드."""
    assert sc.load_idle_flush_sec() > 0


def test_new_wafer_id_boundary_flushes_previous_wafer():
    """결정 2 — 같은 챔버에서 wafer_id가 바뀌면 직전 웨이퍼 완성 → flush."""
    c, _ = _rec([FakeMsg(_row(wafer_id="W1"), offset=0),
                 FakeMsg(_row(wafer_id="W1"), offset=1),
                 FakeMsg(_row(wafer_id="W2"), offset=2)])
    c.run()
    # W1(2건) flush, W2는 shutdown flush
    assert [len(f) for f in c.flushed] == [2, 1]
    assert {r["wafer_id"] for r in c.flushed[0]} == {"W1"}


def test_same_wafer_does_not_flush():
    """웨이퍼 진행 중에는 flush 없음 — 버퍼에 누적만."""
    c, _ = _rec([FakeMsg(_row(wafer_id="W1"), offset=i) for i in range(3)])
    c._install_signals()
    c._running = True
    for i in range(3):
        c._handle_raw(_row(wafer_id="W1"), FakeMsg(_row(), offset=i))
    assert c.flushed == []
    assert len(c.buffers["SIM_CH_1"]["rows"]) == 3


def test_idle_timeout_flushes_tail_wafer():
    """결정 2 — 마지막 웨이퍼는 경계 신호가 안 오므로 idle tail로 flush."""
    clock = FakeClock()
    c, _ = _rec(clock=clock, idle=30.0)
    c._handle_raw(_row(wafer_id="W1"), FakeMsg(_row(), offset=7))
    clock.t += 10
    c._sweep_idle()
    assert c.flushed == []                      # 아직 idle 아님
    clock.t += 25                               # 총 35s > 30s
    c._sweep_idle()
    assert len(c.flushed) == 1


def test_shutdown_flushes_remaining_buffers():
    """헌법 6-2 — 종료 시 남은 버퍼 전부 flush (in-flight 웨이퍼 유실 방지)."""
    c, fake = _rec([FakeMsg(_row(wafer_id="W1"), offset=3)])
    c.run()
    assert len(c.flushed) == 1 and fake.closed is True


def test_multichamber_buffers_are_independent():
    """멀티챔버 인터리브 — 챔버별 버퍼 분리로 서로 섞이지 않는다."""
    c, _ = _rec()
    c._handle_raw(_row(chamber_id="CH1", wafer_id="A1"), FakeMsg(_row(), offset=0))
    c._handle_raw(_row(chamber_id="CH2", wafer_id="B1"), FakeMsg(_row(), offset=1))
    c._handle_raw(_row(chamber_id="CH1", wafer_id="A1"), FakeMsg(_row(), offset=2))
    assert len(c.buffers["CH1"]["rows"]) == 2 and len(c.buffers["CH2"]["rows"]) == 1
    c._handle_raw(_row(chamber_id="CH1", wafer_id="A2"), FakeMsg(_row(), offset=3))
    assert [len(f) for f in c.flushed] == [2]   # CH1만 경계 flush, CH2 무영향


def test_commit_only_after_flush_with_next_offset():
    """M1 — flush된 웨이퍼의 마지막 offset+1(다음 읽을 위치)까지만 커밋."""
    c, fake = _rec()
    c._handle_raw(_row(wafer_id="W1"), FakeMsg(_row(), offset=41))
    assert fake.committed == []                 # flush 전에는 커밋 없음
    c._flush("SIM_CH_1")
    assert fake.committed == [[("fdc.raw", 0, 42)]]


def test_flush_exception_still_resets_buffer():
    """P3 — 집계 예외에도 finally reset → 다음 웨이퍼에 이전 rows가 안 섞인다."""
    c, fake = _rec()

    def boom(rows):
        raise RuntimeError("집계 실패")

    c._process_wafer = boom
    c._handle_raw(_row(wafer_id="W1"), FakeMsg(_row(), offset=5))
    c._flush("SIM_CH_1")                        # 예외를 삼키고 루프 생존
    assert c.buffers["SIM_CH_1"]["rows"] == []
    assert fake.committed == []                 # 처리 실패 → 미커밋(재전달 창)


def test_flush_empty_buffer_is_noop():
    """빈 버퍼 flush는 무해 — 집계·커밋 모두 없음."""
    c, fake = _rec()
    c._flush("없는챔버")
    assert c.flushed == [] and fake.committed == []


# ── D0-2-3: 집계 브리지 (§5) ────────────────────────────────────────

_GK_C11 = ("SIM_CH_1", "C6_0", 4, "settled", "C11")
_GK_DVDC = ("SIM_CH_1", "C6_0", 4, "settled", "D_VDC_RES")


def _limits(*gks):
    """감시 대상 그룹의 관리선 — control_limits_loader가 싣는 6키와 동일 형태."""
    return {gk: {"center": 100.0, "sigma": 10.0 / 3, "ucl": 110.0, "lcl": 90.0,
                 "method": "sigma", "limit_version": "v1"} for gk in gks}


def _wafer_rows(n=3, **over):
    """같은 웨이퍼의 raw 샘플 n건 — C11은 100,101,102 / C12는 1.0 고정."""
    return [_row(wafer_id="W1", timestamp=f"2026-07-20T01:00:0{i}.000Z",
                 sensors={"C11": 100.0 + i, "C12": 1.0}, **over) for i in range(n)]


def test_bridge_matches_batch_aggregation():
    """결정 3 — 브리지 value가 배치(add_derived_features+build_wafer_summaries)와 동일.

    산식이 어긋나면 관리선과 사과-오렌지 비교가 되어 판정이 붕괴한다.
    """
    import pandas as pd
    from src.agent_b_spc.initial_limits import add_derived_features, build_wafer_summaries

    rows = _wafer_rows(3)
    points = sc._aggregate_to_points(rows, _limits(_GK_C11, _GK_DVDC))

    # 배치 경로: 같은 데이터를 C컬럼 df로 손수 구성
    df = pd.DataFrame([{"C24": "SIM_CH_1", "C6": "C6_0", "C7": 4, "C42": 0,
                        "C64": "W1", "C10": r["timestamp"],
                        "C11": r["sensors"]["C11"], "C12": r["sensors"]["C12"],
                        **{s: float("nan") for s in
                           ["C9", "C15", "C16", "C17", "C18", "C27", "C31", "C32",
                            "C54", "C56", "C57", "C58", "C61", "C62", "C63"]}}
                       for r in rows])
    batch = build_wafer_summaries(add_derived_features(df))
    expect = {r["sensor_id"]: r["value"] for _, r in batch.iterrows()}

    got = {p.group_key[-1]: p.value for p in points}
    assert got == pytest.approx(expect)
    assert got["C11"] == pytest.approx(101.0)          # (100+101+102)/3


def test_bridge_produces_derived_feature_point():
    """C1 — add_derived_features 선행 필수. D_VDC_RES(=C11−C12) Point가 나와야 한다."""
    points = sc._aggregate_to_points(_wafer_rows(3), _limits(_GK_C11, _GK_DVDC))
    dv = [p for p in points if p.group_key[-1] == "D_VDC_RES"]
    assert len(dv) == 1
    assert dv[0].value == pytest.approx(100.0)         # 101 − 1


def test_bridge_group_key_is_normalized_with_int_step():
    """결정 4 — group_key는 normalize(step=int). 타입 어긋나면 전 그룹 조용히 skip."""
    points = sc._aggregate_to_points(_wafer_rows(2, step="4"), _limits(_GK_C11, _GK_DVDC))
    assert points, "step이 str로 와도 int 정규화되어 매칭돼야 한다"
    assert all(isinstance(p.group_key[2], int) for p in points)
    assert points[0].group_key[:3] == ("SIM_CH_1", "C6_0", 4)


def test_bridge_timestamp_is_normalized_str_t0():
    """C3 — timestamp는 웨이퍼 t0의 'Z'→'+00:00' 정규화 **str**(datetime 아님)."""
    from datetime import datetime as _dt

    p = sc._aggregate_to_points(_wafer_rows(3), _limits(_GK_C11, _GK_DVDC))[0]
    assert isinstance(p.timestamp, str) and not p.timestamp.endswith("Z")
    assert p.timestamp == "2026-07-20T01:00:00.000+00:00"   # t0 = min
    _dt.fromisoformat(p.timestamp)                          # 엔진이 파싱 가능


def test_bridge_carries_pm_count_and_limit_version():
    """M2 — pm_count는 버퍼에서 별도 추출(요약이 안 실어나름) · limit_version은 limits에서."""
    p = sc._aggregate_to_points(_wafer_rows(2, pm_count=7), _limits(_GK_C11, _GK_DVDC))[0]
    assert p.pm_count == 7 and p.limit_version == "v1"
    assert p.wafer_id == "W1"


def test_bridge_omits_points_without_limits():
    """M3 — 비화이트리스트 그룹은 Point 생략(KeyError로 브리지가 먼저 죽지 않는다)."""
    points = sc._aggregate_to_points(_wafer_rows(3), _limits(_GK_C11))   # D_VDC_RES 미등록
    assert {p.group_key[-1] for p in points} == {"C11"}


def test_bridge_tolerates_missing_sensor_columns():
    """방어 — fdc.raw에 일부 센서가 없어도 KeyError 전면 실패 없이 있는 그룹만 산출.

    build_wafer_summaries가 센서 컬럼 전체를 하드 요구(.agg)하므로 결측 컬럼을 NaN으로
    채워야 한다. C1(D_VDC_RES 누락)과 같은 '0 point 무음 실패' 부류를 원천 차단.
    """
    rows = [_row(wafer_id="W1", sensors={"C11": 100.0}) for _ in range(2)]   # C12 없음
    points = sc._aggregate_to_points(rows, _limits(_GK_C11, _GK_DVDC))
    assert {p.group_key[-1] for p in points} == {"C11"}   # D_VDC_RES는 NaN → 자연 탈락


def test_bridge_transient_window_routing():
    """window=stabilization_flag — flag=1은 transient, 과도전용 센서만 살아남는다."""
    gk_t = ("SIM_CH_1", "C6_0", 4, "transient", "C18")
    rows = [_row(wafer_id="W1", stabilization_flag=1,
                 sensors={"C18": 5.0, "C11": 100.0}) for _ in range(2)]
    points = sc._aggregate_to_points(rows, _limits(gk_t, _GK_C11))
    assert {p.group_key[-1] for p in points} == {"C18"}   # C11(정착센서)은 transient서 제외


def test_bridge_empty_rows_returns_empty():
    """빈 입력 방어 — 예외 없이 빈 리스트."""
    assert sc._aggregate_to_points([], _limits(_GK_C11)) == []


# ── D0-2-4: 팬아웃 · seam (H1) ──────────────────────────────────────

class FakeNelson:
    """feed 반환 = 위반 목록 (Nelson 계약)."""

    def __init__(self, violations=None, boom=False):
        self.violations, self.boom, self.fed = violations or [], boom, []

    def feed(self, point):
        if self.boom:
            raise RuntimeError("nelson 폭발")
        self.fed.append(point)
        return list(self.violations)

    def update_whitelist(self, new_set):
        self.whitelist = new_set


class FakeTTTM:
    """feed 반환 = 텔레메트리(위반 아님) · 판정은 chamber_rollup (H1 비대칭)."""

    def __init__(self, rollup=None, boom=False):
        self.rollup, self.boom, self.fed = rollup, boom, []

    def feed(self, point):
        if self.boom:
            raise RuntimeError("tttm 폭발")
        self.fed.append(point)
        return [{"sensor_id": "C99", "rule_id": "TTTM_TELEMETRY"}]   # 섞이면 안 되는 반환

    def chamber_rollup(self, chamber_id):
        return self.rollup


def _fan(nelson=None, tttm=None, limits=None, **kw):
    """팬아웃 검증용 조립 — 수집 seam(collector)에 결과를 모은다."""
    collected: list = []
    fake = FakeConsumer()
    c = sc.SpcConsumer(consumer=fake, idle_flush_sec=30.0, clock=FakeClock(),
                       offset_factory=lambda t, p, o: [(t, p, o + 1)],
                       limits=limits if limits is not None else _limits(_GK_C11, _GK_DVDC),
                       nelson=nelson or FakeNelson(), tttm=tttm or FakeTTTM(),
                       collector=collected.append, **kw)
    return c, collected


_VIOL = {"sensor_id": "C11", "rule_id": "N1", "severity": "critical"}
_TTTM_OBJ = {"reference": "fleet_median", "score": 3.4, "top_gap_sensor": "C11",
             "reference_suspect": False}


def test_nelson_violations_become_spc_flags():
    """계약 — Nelson 위반 → spc_flags [{sensor, rule}]."""
    c, collected = _fan(nelson=FakeNelson([_VIOL]))
    c._process_wafer(_wafer_rows(3))
    wafer_id, spc_flags, _ = collected[0]
    assert wafer_id == "W1"
    assert {"sensor": "C11", "rule": "N1"} in spc_flags


def test_tttm_feed_return_is_not_mixed_into_spc_flags():
    """H1 — TTTM feed 반환은 텔레메트리라 spc_flags에 섞이면 안 된다."""
    c, collected = _fan(nelson=FakeNelson([]), tttm=FakeTTTM(rollup=_TTTM_OBJ))
    c._process_wafer(_wafer_rows(3))
    _, spc_flags, tttm_obj = collected[0]
    assert spc_flags == []                          # Nelson 위반 0 → 비어야 함
    assert tttm_obj == _TTTM_OBJ                    # 판정은 chamber_rollup에서만


def test_both_engines_receive_every_point():
    """팬아웃 — 웨이퍼의 모든 그룹 Point가 두 엔진에 동일하게 들어간다."""
    nelson, tttm = FakeNelson(), FakeTTTM()
    c, _ = _fan(nelson=nelson, tttm=tttm)
    c._process_wafer(_wafer_rows(3))
    assert len(nelson.fed) == len(tttm.fed) == 2    # C11 · D_VDC_RES
    assert {p.group_key[-1] for p in nelson.fed} == {"C11", "D_VDC_RES"}


def test_nelson_failure_does_not_stop_tttm():
    """엔진 격리 — 한쪽 예외가 다른 엔진·루프를 죽이지 않는다 (헌법 6-2)."""
    tttm = FakeTTTM(rollup=_TTTM_OBJ)
    c, collected = _fan(nelson=FakeNelson(boom=True), tttm=tttm)
    c._process_wafer(_wafer_rows(3))
    assert len(tttm.fed) == 2                       # TTTM은 정상 수급
    assert collected[0][2] == _TTTM_OBJ


def test_tttm_failure_does_not_stop_nelson():
    """엔진 격리 — 역방향."""
    nelson = FakeNelson([_VIOL])
    c, collected = _fan(nelson=nelson, tttm=FakeTTTM(boom=True))
    c._process_wafer(_wafer_rows(3))
    assert len(nelson.fed) == 2
    assert collected[0][1]                          # spc_flags 정상 산출


def test_no_findings_does_not_emit_to_collector():
    """위반도 rollup도 없으면 수집 seam 미호출 (소음 방지)."""
    c, collected = _fan(nelson=FakeNelson([]), tttm=FakeTTTM(rollup=None))
    c._process_wafer(_wafer_rows(3))
    assert collected == []


def test_flush_drives_fanout_end_to_end():
    """_flush → 브리지 → 팬아웃 → 수집까지 관통."""
    c, collected = _fan(nelson=FakeNelson([_VIOL]), tttm=FakeTTTM(rollup=_TTTM_OBJ))
    for r in _wafer_rows(3):
        c._handle_raw(r, FakeMsg(r, offset=1))
    c._flush("SIM_CH_1")
    assert len(collected) == 1 and collected[0][0] == "W1"


def test_reload_limits_seam_updates_engines():
    """결정 5 — 리로드 seam. 실제 fdc.correction 구독 트리거는 B5-1a 이월."""
    nelson, tttm = FakeNelson(), FakeTTTM()
    c, _ = _fan(nelson=nelson, tttm=tttm)
    new_limits = _limits(_GK_C11)
    c.reload_limits(new_limits)
    assert c.limits == new_limits
    assert nelson.limits == new_limits and tttm.limits == new_limits


def test_reload_limits_keeps_whitelist_startup_only():
    """whitelist는 startup-only(운영 중 불변) — 리로드는 관리선 값만 바꾼다."""
    nelson = FakeNelson()
    nelson.whitelist = {"기존"}
    c, _ = _fan(nelson=nelson)
    c.reload_limits(_limits(_GK_C11))
    assert nelson.whitelist == {"기존"}


# ── D0-2-5: 실엔진 관통 · 진입점 ────────────────────────────────────

def test_bootstrap_env_missing_fails_loudly(monkeypatch):
    """헌법 6-1 — bootstrap 미설정 시 조용한 기본값 없이 명시적 실패."""
    monkeypatch.delenv("KAFKA_BOOTSTRAP_SERVERS", raising=False)
    with pytest.raises(RuntimeError, match="KAFKA_BOOTSTRAP_SERVERS"):
        sc._bootstrap()


def test_bootstrap_env_present(monkeypatch):
    monkeypatch.setenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
    assert sc._bootstrap() == "localhost:9092"


def test_real_engines_end_to_end_nelson_fires():
    """관통(실엔진) — raw 스트림 → 집계 → 실 NelsonEngine → N1 위반 수집.

    관리선 밖(200 vs UCL 110) 웨이퍼가 들어오면 N1이 떠야 한다. 엔진을 stub이 아닌
    실물로 돌려 Point 계약(group_key 타입·timestamp 파싱·limit_version)을 함께 검증.
    """
    collected: list = []
    limits = _limits(_GK_C11)                       # C11만 감시 (D_VDC_RES 비대상)
    msgs = []
    for w, val in [("W1", 100.0), ("W2", 200.0)]:   # W2가 UCL 초과
        for i in range(2):
            msgs.append(FakeMsg(_row(wafer_id=w, sensors={"C11": val, "C12": 1.0},
                                     timestamp=f"2026-07-20T01:0{len(msgs)}:00.000Z")))
    holder = {}
    fake = FakeConsumer(msgs, on_exhausted=lambda: holder["c"].request_stop())
    holder["c"] = sc.SpcConsumer(consumer=fake, limits=limits, whitelist=set(limits),
                                 collector=collected.append, idle_flush_sec=30.0,
                                 clock=FakeClock(),
                                 offset_factory=lambda t, p, o: [(t, p, o + 1)])
    holder["c"].run()

    flags = [f for _, sf, _ in collected for f in sf]
    assert {"sensor": "C11", "rule": "N1"} in flags
    assert fake.closed is True


# ── 통합(skipif): 실제 Kafka 브로커 관통 ─────────────────────────────

def _kafka_available() -> bool:
    """로컬 브로커 접속 가능 여부 — 미가동/미설치면 통합 테스트 skip."""
    try:
        from confluent_kafka.admin import AdminClient

        import os
        from dotenv import load_dotenv
        load_dotenv()
        bootstrap = os.environ.get("KAFKA_BOOTSTRAP_SERVERS")
        if not bootstrap:
            return False
        AdminClient({"bootstrap.servers": bootstrap}).list_topics(timeout=5)
        return True
    except Exception:  # noqa: BLE001
        return False


@pytest.mark.skipif(not _kafka_available(), reason="Kafka 브로커 미접속 — 통합테스트 skip")
def test_live_kafka_end_to_end_nelson_fires():
    """통합 — 실제 브로커로 fdc.raw 발행 → 실 Consumer 구독 → 집계 → Nelson N1.

    가짜 컨슈머가 못 잡는 것을 잡는다: 실제 Consumer/Message API 정합, JSON 왕복,
    수동 커밋(TopicPartition offset+1) 호출 성공, idle tail flush의 실시간 동작.
    """
    import threading
    import time as _time

    from confluent_kafka import Producer

    bootstrap = sc._bootstrap()
    topic = "test.fdc.raw.d02"
    group = f"test-spc-{_time.time_ns()}"        # 매 실행 새 그룹 → earliest 재현성

    # ① 발행: W1(정상) → W2(UCL 초과). 실제 파티셔닝과 동일하게 wafer_id를 키로.
    producer = Producer({"bootstrap.servers": bootstrap})
    for i, (w, val) in enumerate([("LW1", 100.0), ("LW1", 101.0),
                                  ("LW2", 200.0), ("LW2", 201.0)]):
        row = _row(wafer_id=w, chamber_id="LIVE_CH", sensors={"C11": val, "C12": 1.0},
                   timestamp=f"2026-07-20T02:0{i}:00.000Z")
        producer.produce(topic, key=w.encode(), value=json.dumps(row).encode())
    producer.flush(10)

    # ② 구독: 실 Consumer + 실 엔진
    gk = ("LIVE_CH", "C6_0", 4, "settled", "C11")
    collected: list = []
    consumer = sc.make_consumer(bootstrap, group=group, auto_offset_reset="earliest")
    c = sc.SpcConsumer(consumer=consumer, limits=_limits(gk), whitelist={gk},
                       collector=collected.append, idle_flush_sec=3.0,
                       topic_raw=topic)

    t = threading.Thread(target=c.run, daemon=True)
    t.start()
    # W1은 관리선 내 정상이라 수집 대상이 아니다 — 위반은 W2에서만 나온다.
    deadline = _time.time() + 45                 # 미도달 시 무한대기 방지
    while not collected and _time.time() < deadline:
        _time.sleep(0.3)
    c.request_stop()
    t.join(timeout=15)

    flags = [f for _, sf, _ in collected for f in sf]
    assert {"sensor": "C11", "rule": "N1"} in flags, f"수집 결과: {collected}"
    assert c.stats["flushed"] >= 2               # W1 경계 flush + W2 tail/shutdown flush


# ── B5-1a-L1: 토픽 인지형 라우팅(C1) · fdc.correction 구독 · engine 주입(M2) ──

def _corr(correction_type="limit", **over):
    """fdc.correction 메시지 payload — wafer_id 없음(raw _valid에 걸리면 안 됨)."""
    row = {"incident_id": "INC-20260721-SIM_CH_3-01", "correction_type": correction_type,
           "sensor": "C11", "limit_version": "v5", "correction_id": "LIM-20260721-SIM_CH_3-01"}
    row.update(over)
    return row


class FakeEngine:
    """sqlalchemy Engine 미러 — begin() 컨텍스트매니저만 (apply_approved는 mock)."""

    def __init__(self):
        self.begins = 0

    def begin(self):
        self.begins += 1
        return _FakeTxn()


class _FakeTxn:
    def __enter__(self):
        return "CONN"

    def __exit__(self, *a):
        return False


def test_subscribes_both_raw_and_correction():
    """§12-3 — 구독 확장: fdc.raw + fdc.correction 둘 다."""
    c, fake = _make([])
    c.run()
    assert fake.subscribed == [sc.TOPIC_RAW, sc.TOPIC_CORRECTION]


def test_engine_is_stored_for_apply():
    """M2 — apply_approved·loader가 쓸 engine을 __init__에서 보유."""
    eng = FakeEngine()
    c, _ = _make([], engine=eng)
    assert c.engine is eng


def test_engine_defaults_none_when_not_injected():
    """engine 미주입(순수 raw 경로) 시 None — 기존 D0-2 테스트 무영향."""
    c, _ = _make([])
    assert c.engine is None


def test_correction_bypasses_valid_and_reaches_handler():
    """C1 — correction은 raw _valid(wafer_id 요구)를 우회하고 _handle_correction 도달.

    과거엔 run()이 전건 _valid를 강제해 correction(=wafer_id 없음)을 전부 폐기했다.
    """
    called = []
    c, _ = _make([FakeMsg(_corr(), topic=sc.TOPIC_CORRECTION)])
    c._handle_correction = lambda row: called.append(row) or True
    c.run()
    assert len(called) == 1                       # 핸들러 도달
    assert c.stats["skipped_invalid"] == 0        # _valid에 폐기 안 됨


def test_correction_commits_when_handler_returns_true():
    """①(b) — 핸들러 True(성공·skip) → 오프셋 커밋."""
    c, fake = _make([FakeMsg(_corr(), topic=sc.TOPIC_CORRECTION, offset=7)],
                    offset_factory=lambda t, p, o: [(t, p, o + 1)])
    c._handle_correction = lambda row: True
    c.run()
    assert fake.committed == [[(sc.TOPIC_CORRECTION, 0, 8)]]


def test_correction_not_committed_when_handler_returns_false():
    """①(b) — 핸들러 False(apply 예외) → 커밋 보류(재전달 재시도)."""
    c, fake = _make([FakeMsg(_corr(), topic=sc.TOPIC_CORRECTION)])
    c._handle_correction = lambda row: False
    c.run()
    assert fake.committed == []


def test_raw_path_still_validated_after_split():
    """C1 — raw 경로는 불변: _valid 통과 후 _dispatch (correction 분기가 raw를 안 건드림)."""
    bad = _row()
    del bad["recipe_id"]                           # raw _valid 실패 유도
    c, _ = _make([FakeMsg(bad, topic=sc.TOPIC_RAW)])
    c.run()
    assert c.stats["skipped_invalid"] == 1 and c.stats["handled"] == 0


def test_raw_message_does_not_reach_correction_handler():
    """라우팅 격리 — raw 메시지는 _handle_correction으로 새지 않는다."""
    called = []
    c, _ = _make([FakeMsg(_row(), topic=sc.TOPIC_RAW)])
    c._handle_correction = lambda row: called.append(row) or True
    c.run()
    assert called == []


# ── B5-1a-L2: _handle_correction (correction_id gate·apply·reload·(b)커밋) ──

def _corr_consumer(monkeypatch, *, apply_side_effect=None, new_limits=None):
    """_handle_correction 검증용 — apply_approved·loader를 mock한 SpcConsumer."""
    apply_calls, load_calls = [], []

    def fake_apply(conn, cid):
        apply_calls.append((conn, cid))
        if apply_side_effect:
            apply_side_effect()

    def fake_load(engine):
        load_calls.append(engine)
        return (new_limits if new_limits is not None else {"GK": 1}, {"WL"})

    monkeypatch.setattr(sc, "apply_approved", fake_apply)
    monkeypatch.setattr(sc.control_limits_loader, "load", fake_load)
    c, _ = _make([], engine=FakeEngine())
    return c, apply_calls, load_calls


def test_correction_limit_applies_and_reloads(monkeypatch):
    """정상 경로 — limit correction → apply_approved(cid) → 전체 리로드 → True."""
    new_limits = {("SIM_CH_3", "C6_0", 4, "settled", "C11"): {"limit_version": "v7"}}
    c, apply_calls, load_calls = _corr_consumer(monkeypatch, new_limits=new_limits)
    ok = c._handle_correction(_corr(correction_id="LIM-X-1"))
    assert ok is True
    assert apply_calls == [("CONN", "LIM-X-1")]   # engine.begin() conn으로 apply
    assert load_calls == [c.engine]               # apply 커밋 후 전체 리로드
    assert c.limits == new_limits                 # reload_limits 반영


def test_correction_recipe_is_skipped(monkeypatch):
    """correction_type='recipe' → 시뮬레이터 몫, skip + 커밋(True), apply 미호출."""
    c, apply_calls, _ = _corr_consumer(monkeypatch)
    ok = c._handle_correction(_corr(correction_type="recipe"))
    assert ok is True and apply_calls == []


def test_correction_missing_id_skips_with_commit(monkeypatch):
    """② correction_id 부재(과도기) → skip+로그, apply 미호출, 커밋(True — 재시도 X)."""
    c, apply_calls, _ = _corr_consumer(monkeypatch)
    row = _corr()
    del row["correction_id"]
    ok = c._handle_correction(row)
    assert ok is True and apply_calls == []


def test_correction_apply_failure_holds_commit(monkeypatch):
    """①(b) — apply 예외 → False(커밋 보류=재전달), 루프 생존(예외 삼킴)."""
    def boom():
        raise RuntimeError("DB 충돌")

    c, apply_calls, _ = _corr_consumer(monkeypatch, apply_side_effect=boom)
    ok = c._handle_correction(_corr())
    assert ok is False and len(apply_calls) == 1   # 시도는 함, 실패로 미커밋


def test_correction_reload_only_after_apply(monkeypatch):
    """③ — apply가 예외면 reload 안 함(옛 관리선 유지)."""
    def boom():
        raise RuntimeError("apply 실패")

    c, _, load_calls = _corr_consumer(monkeypatch, apply_side_effect=boom)
    c._handle_correction(_corr())
    assert load_calls == []                         # apply 실패 → 리로드 미실행


def test_correction_uses_transaction(monkeypatch):
    """원자성 — apply_approved는 engine.begin() 트랜잭션 안에서 호출(commit=호출자)."""
    c, apply_calls, _ = _corr_consumer(monkeypatch)
    c._handle_correction(_corr())
    assert c.engine.begins == 1                     # begin() 한 번 (한 트랜잭션)


def test_correction_handles_full_orchestrator_payload(monkeypatch):
    """실 orchestrator 페이로드(build_correction_payload limit형) 관통 — PM correction_id 반영(2026-07-22).

    correction_type·correction_id만 쓰고 나머지(sensor·limit_version·effective_from·delta_pct)는
    .get()으로 무시 → 실제 페이로드 형태에 견고. gate 점등 실증.
    """
    c, apply_calls, _ = _corr_consumer(monkeypatch)
    payload = {"incident_id": "INC-20260722-SIM_CH_3-01", "correction_type": "limit",
               "effective_from": None, "sensor": "C11", "limit_version": "v5",
               "correction_id": "LIM-20260722-SIM_CH_3-01",
               "parameter_id": None, "delta_pct": None}   # 계약 §6 limit형 전체 형태
    ok = c._handle_correction(payload)
    assert ok is True
    assert apply_calls == [("CONN", "LIM-20260722-SIM_CH_3-01")]   # correction_id 정확 추출


# ── B5-1a-L3: 실 DB commit→reload 왕복 (skipif) ─────────────────────
# ⚠️ 이 테스트만 commit 함 — reload_limits가 loader.load(engine)로 새 커넥션 재로드라
#    apply가 commit돼야 새 버전이 가시(READ COMMITTED). teardown으로 시드 행 삭제.

def _db_available() -> bool:
    import os

    from dotenv import load_dotenv
    from sqlalchemy import create_engine, text
    try:
        load_dotenv()
        url = os.environ.get("DATABASE_URL")
        if not url:
            return False
        probe = create_engine(url, connect_args={"connect_timeout": 3})
        try:
            with probe.connect() as c:
                return c.execute(text(
                    "SELECT count(*) FROM information_schema.columns WHERE "
                    "table_name='limit_corrections' AND column_name='delta_sigma'")).scalar() == 1
        finally:
            probe.dispose()
    except Exception:  # noqa: BLE001
        return False


_L3_CH = "TEST_CH_CORR_L3"
_L3_GK = (_L3_CH, "C6_0", 4, "settled", "C11")
_L3_CID = "LIM-TESTL3-0001"


@pytest.mark.skipif(not _db_available(), reason="DATABASE_URL 미접속/미sync — 통합테스트 skip")
def test_correction_e2e_applies_and_reloads():
    """관통: fdc.correction → apply_approved(실 DB) → control_limits 새 버전 → reload 반영.

    스펙 §12-7 — commit→reload 왕복. 롤백하면 reload가 옛 값을 읽어 검증이 헛돎.
    """
    from sqlalchemy import text

    from src.agent_b_spc.seed_control_limits import make_engine

    engine = make_engine()
    ins_cl = text(
        "INSERT INTO control_limits (chamber_id, recipe_id, step, sensor_window, sensor_id, "
        "limit_version, method, center, sigma, ucl, lcl, k_sigma, q_low, q_high, trigger_type, "
        "is_active) VALUES (:ch,'C6_0',4,'settled','C11','v1','sigma',100.0,10.0,130.0,70.0,"
        "3.0,NULL,NULL,'initial',true)")
    ins_lc = text(
        "INSERT INTO limit_corrections (correction_id, chamber_id, recipe_id, step, sensor_window, "
        "sensor_id, limit_version_before, center_before, center_after, ucl_after, lcl_after, "
        "delta_sigma, trigger_type, calc_window_n, status) VALUES (:cid,:ch,'C6_0',4,'settled',"
        "'C11','v1',100.0,106.0,136.0,76.0,0.6,'periodic',500,'PROPOSED')")
    try:
        with engine.begin() as conn:                # 시드 커밋 (가시성 필요)
            conn.execute(ins_cl, {"ch": _L3_CH})
            conn.execute(ins_lc, {"cid": _L3_CID, "ch": _L3_CH})

        c = sc.SpcConsumer(consumer=FakeConsumer([]), engine=engine,
                           limits={_L3_GK: {"center": 100.0, "sigma": 10.0, "ucl": 130.0,
                                            "lcl": 70.0, "method": "sigma", "limit_version": "v1"}},
                           whitelist={_L3_GK})
        ok = c._handle_correction({"correction_type": "limit", "correction_id": _L3_CID})
        assert ok is True

        with engine.connect() as conn:
            active = conn.execute(text(
                "SELECT limit_version FROM control_limits WHERE chamber_id=:ch AND is_active"),
                {"ch": _L3_CH}).scalar_one()
            assert active == "v2"                    # 새 버전 적용 (v1 → v2)
            status = conn.execute(text(
                "SELECT status FROM limit_corrections WHERE correction_id=:cid"),
                {"cid": _L3_CID}).scalar_one()
            assert status == "APPROVED_APPLIED"      # 상태 전이

        assert c.limits[_L3_GK]["limit_version"] == "v2"   # reload가 새 버전 반영
        assert c.limits[_L3_GK]["center"] == 106.0
    finally:
        with engine.begin() as conn:                # teardown — 시드·적용 행 제거
            conn.execute(text("DELETE FROM control_limits WHERE chamber_id=:ch"), {"ch": _L3_CH})
            conn.execute(text("DELETE FROM limit_corrections WHERE chamber_id=:ch"), {"ch": _L3_CH})
        engine.dispose()


@pytest.mark.skipif(not (_kafka_available() and _db_available()),
                    reason="Kafka 브로커/DB 미접속 — 관통 통합테스트 skip")
def test_live_kafka_correction_e2e():
    """관통(실 브로커+실 DB): Producer가 fdc.correction 발행 → 실 Consumer가 받아
    apply_approved → reload까지 정말 도는지 확인. correction_id는 이 테스트가 생성.

    FakeConsumer가 못 잡는 것을 잡는다: 실 Consumer 2토픽 구독·correction 라우팅·
    수동 커밋·실제 메시지 왕복. PM 페이로드 미배선 상태를 우회해 라이브 경로만 검증.
    """
    import threading
    import time as _time

    from confluent_kafka import Producer
    from confluent_kafka.admin import AdminClient, NewTopic
    from sqlalchemy import text

    from src.agent_b_spc.seed_control_limits import make_engine

    bootstrap = sc._bootstrap()
    ns = _time.time_ns()
    corr_topic = f"test.fdc.correction.{ns}"
    raw_topic = f"test.fdc.raw.{ns}"                 # 빈 토픽 (구독만, 메시지 없음)
    ch, cid = f"TEST_CH_KFK_{ns}", f"LIM-KFK-{ns}"
    gk = (ch, "C6_0", 4, "settled", "C11")

    admin = AdminClient({"bootstrap.servers": bootstrap})
    for _t, f in admin.create_topics([NewTopic(corr_topic, 1, 1),
                                      NewTopic(raw_topic, 1, 1)]).items():
        try:
            f.result()
        except Exception:  # noqa: BLE001 — 이미 존재 등
            pass
    _time.sleep(2)

    engine = make_engine()
    ins_cl = text(
        "INSERT INTO control_limits (chamber_id, recipe_id, step, sensor_window, sensor_id, "
        "limit_version, method, center, sigma, ucl, lcl, k_sigma, q_low, q_high, trigger_type, "
        "is_active) VALUES (:ch,'C6_0',4,'settled','C11','v1','sigma',100.0,10.0,130.0,70.0,"
        "3.0,NULL,NULL,'initial',true)")
    ins_lc = text(
        "INSERT INTO limit_corrections (correction_id, chamber_id, recipe_id, step, sensor_window, "
        "sensor_id, limit_version_before, center_before, center_after, ucl_after, lcl_after, "
        "delta_sigma, trigger_type, calc_window_n, status) VALUES (:cid,:ch,'C6_0',4,'settled',"
        "'C11','v1',100.0,106.0,136.0,76.0,0.6,'periodic',500,'PROPOSED')")
    c = None
    t = None
    try:
        with engine.begin() as conn:
            conn.execute(ins_cl, {"ch": ch})
            conn.execute(ins_lc, {"cid": cid, "ch": ch})

        # 실 Consumer (2토픽 구독) 기동
        c = sc.SpcConsumer(
            consumer=sc.make_consumer(bootstrap, group=f"corr-e2e-{ns}",
                                      auto_offset_reset="earliest"),
            engine=engine, topic_raw=raw_topic, topic_correction=corr_topic,
            limits={gk: {"center": 100.0, "sigma": 10.0, "ucl": 130.0, "lcl": 70.0,
                         "method": "sigma", "limit_version": "v1"}}, whitelist={gk})
        t = threading.Thread(target=c.run, daemon=True)
        t.start()
        _time.sleep(5)                              # 구독·파티션 배정 대기

        # 실 Producer로 fdc.correction 발행 (correction_id 포함)
        p = Producer({"bootstrap.servers": bootstrap})
        p.produce(corr_topic, value=json.dumps(
            {"correction_type": "limit", "correction_id": cid}).encode())
        p.flush(10)

        # reload가 v2를 반영할 때까지 대기
        deadline = _time.time() + 45
        while _time.time() < deadline and c.limits.get(gk, {}).get("limit_version") != "v2":
            _time.sleep(0.3)
        c.request_stop()
        t.join(timeout=15)

        # 검증: 실제 관통
        assert c.limits[gk]["limit_version"] == "v2", "reload가 새 버전 반영 실패"
        assert c.limits[gk]["center"] == 106.0
        with engine.connect() as conn:
            assert conn.execute(text(
                "SELECT limit_version FROM control_limits WHERE chamber_id=:ch AND is_active"),
                {"ch": ch}).scalar_one() == "v2"
            assert conn.execute(text(
                "SELECT status FROM limit_corrections WHERE correction_id=:cid"),
                {"cid": cid}).scalar_one() == "APPROVED_APPLIED"
    finally:
        if c is not None:
            c.request_stop()
        if t is not None:
            t.join(timeout=10)
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM control_limits WHERE chamber_id=:ch"), {"ch": ch})
            conn.execute(text("DELETE FROM limit_corrections WHERE chamber_id=:ch"), {"ch": ch})
        engine.dispose()
        try:
            admin.delete_topics([corr_topic, raw_topic])
        except Exception:  # noqa: BLE001
            pass


# ── B4-2 라이브 배선: _persist_tttm (tttm_comparisons 적재) ──────────

def _rollup(**over):
    """엔진 chamber_rollup 산출 dict (7키 — rollups_to_rows가 요구)."""
    r = {"reference": "fleet_median", "chamber_id": "SIM_CH_1", "reference_id": "v1",
         "score": 3.4, "top_gap_sensor": "C11", "gap_pct": 12.5, "reference_suspect": False}
    r.update(over)
    return r


def test_persist_calls_writer_in_transaction(monkeypatch):
    """정상 rollup → rollups_to_rows → write_comparisons를 engine.begin() 트랜잭션에서."""
    calls = []
    monkeypatch.setattr(sc, "write_comparisons", lambda conn, rows: calls.append((conn, rows)))
    c, _ = _make([], engine=FakeEngine())
    c._persist_tttm(_rollup())
    assert c.engine.begins == 1                       # 호출자=commit 트랜잭션
    assert len(calls) == 1
    conn, rows = calls[0]
    assert conn == "CONN" and len(rows) == 1
    assert rows[0]["chamber_id"] == "SIM_CH_1" and rows[0]["tttm_score"] == 3.4


def test_persist_skips_when_engine_none(monkeypatch):
    """L2 — engine 미주입(순수 테스트) → skip, write 미호출(DB 없이 기존 테스트 통과)."""
    calls = []
    monkeypatch.setattr(sc, "write_comparisons", lambda conn, rows: calls.append(1))
    c, _ = _make([])                                  # engine=None 기본
    c._persist_tttm(_rollup())
    assert calls == []


def test_persist_skips_when_tttm_obj_none():
    """평가불가(None) → 적재할 것 없음, 트랜잭션 안 엶."""
    c, _ = _make([], engine=FakeEngine())
    c._persist_tttm(None)
    assert c.engine.begins == 0


def test_persist_swallows_write_exception(monkeypatch):
    """L1 best-effort — write 실패 삼킴(예외 전파 X). 적재 실패 ≠ 판정 실패."""
    def boom(conn, rows):
        raise RuntimeError("DB down")

    monkeypatch.setattr(sc, "write_comparisons", boom)
    c, _ = _make([], engine=FakeEngine())
    c._persist_tttm(_rollup())                        # raise 안 하면 통과


def test_collector_runs_before_persist(monkeypatch):
    """L4 — 실시간 alert(collector) 먼저, 이력 적재(persist) 마지막."""
    order = []
    c, _ = _fan(nelson=FakeNelson([]), tttm=FakeTTTM(rollup=_rollup()))
    c.collector = lambda x: order.append("collector")
    c._persist_tttm = lambda obj: order.append("persist")
    c._process_wafer(_wafer_rows(3))
    assert order == ["collector", "persist"]


def test_persist_failure_still_commits_offset(monkeypatch):
    """L1 헤드라인 — persist 실패해도 _flush가 오프셋 커밋에 도달(로그가 SPC 소비 안 막음)."""
    def boom(conn, rows):
        raise RuntimeError("DB down")

    monkeypatch.setattr(sc, "write_comparisons", boom)
    fake = FakeConsumer()
    c = sc.SpcConsumer(consumer=fake, engine=FakeEngine(), nelson=FakeNelson([]),
                       tttm=FakeTTTM(rollup=_rollup()), idle_flush_sec=30.0,
                       clock=FakeClock(), offset_factory=lambda t, p, o: [(t, p, o + 1)])
    c._handle_raw(_row(wafer_id="W1"), FakeMsg(_row(), offset=5))
    c._flush("SIM_CH_1")
    assert fake.committed == [[("fdc.raw", 0, 6)]]    # persist 실패해도 커밋


# ── 실 DB (skipif) — ⚠️ commit + teardown (Task 3 롤백 트릭 불가) ────

_TTTM_TEST_CH = "TEST_CH_TTTM_PERSIST"


@pytest.mark.skipif(not _db_available(), reason="DATABASE_URL 미접속/미sync — 통합테스트 skip")
def test_persist_tttm_e2e_writes_row():
    """관통: _persist_tttm → tttm_comparisons 실제 1행 적재(값·bool 왕복). commit → DELETE 청소."""
    from sqlalchemy import text

    from src.agent_b_spc.seed_control_limits import make_engine

    engine = make_engine()
    ch = _TTTM_TEST_CH
    rollup = {"reference": "fleet_median", "chamber_id": ch, "reference_id": "v3",
              "score": 4.1, "top_gap_sensor": "C17", "gap_pct": None, "reference_suspect": True}
    try:
        with engine.begin() as conn:                  # DELETE-before (직전 크래시 잔여 청소)
            conn.execute(text("DELETE FROM tttm_comparisons WHERE chamber_id=:ch"), {"ch": ch})
            cl_before = conn.execute(text("SELECT count(*) FROM control_limits")).scalar()

        c = sc.SpcConsumer(consumer=FakeConsumer([]), engine=engine)
        c._persist_tttm(rollup)

        with engine.connect() as conn:
            rows = conn.execute(text(
                "SELECT chamber_id, reference_type, reference_id, tttm_score, top_gap_sensor, "
                "gap_pct, is_reference_suspect FROM tttm_comparisons WHERE chamber_id=:ch"),
                {"ch": ch}).mappings().all()
            assert len(rows) == 1
            r = rows[0]
            assert r["reference_type"] == "fleet_median" and r["reference_id"] == "v3"
            assert r["tttm_score"] == 4.1 and r["top_gap_sensor"] == "C17"
            assert r["gap_pct"] is None                # None → NULL → None 왕복
            assert r["is_reference_suspect"] is True    # bool 왕복
            cl_after = conn.execute(text("SELECT count(*) FROM control_limits")).scalar()
            assert cl_after == cl_before                # control_limits 무변경
    finally:
        with engine.begin() as conn:                  # DELETE-after (성공·실패 무관)
            conn.execute(text("DELETE FROM tttm_comparisons WHERE chamber_id=:ch"), {"ch": ch})
        engine.dispose()


@pytest.mark.skipif(not _db_available(), reason="DATABASE_URL 미접속/미sync — 통합테스트 skip")
def test_persist_tttm_appends_across_calls():
    """L5 append-only — 웨이퍼마다 rollup 1개(chamber_rollup=최악 1건)라 호출당 1행이지만,
    여러 웨이퍼(여러 호출)에 걸쳐 누적된다(덮어쓰기 아님).
    """
    from sqlalchemy import text

    from src.agent_b_spc.seed_control_limits import make_engine

    engine = make_engine()
    ch = _TTTM_TEST_CH
    try:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tttm_comparisons WHERE chamber_id=:ch"), {"ch": ch})

        c = sc.SpcConsumer(consumer=FakeConsumer([]), engine=engine)
        for score in (3.4, 4.1, 2.9):                 # 웨이퍼 3장 상당 (호출 3회)
            c._persist_tttm({"reference": "fleet_median", "chamber_id": ch,
                             "reference_id": "v1", "score": score, "top_gap_sensor": "C11",
                             "gap_pct": 10.0, "reference_suspect": False})

        with engine.connect() as conn:
            scores = [r[0] for r in conn.execute(text(
                "SELECT tttm_score FROM tttm_comparisons WHERE chamber_id=:ch ORDER BY id"),
                {"ch": ch}).all()]
        assert scores == [3.4, 4.1, 2.9]              # 3행 누적 (append-only, 순서 보존)
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tttm_comparisons WHERE chamber_id=:ch"), {"ch": ch})
        engine.dispose()
