"""B4-1 M4 — alert_seam.make_alert_collector 단위 테스트.

consumer 6-튜플 → build_joined → enrichment → context_score → is_crazy → publisher.process.
sqlite in-memory + fake producer/consumer — 브로커·Postgres 불요.
"""
from __future__ import annotations

import json

import pytest
from sqlalchemy import create_engine, text

from src.agent_b_spc.alert_seam import make_alert_collector
from src.common.context_score.config import ContextScoreConfig
from src.common.context_score.publisher import CrazyConfig, YThresholdCache

_DDL = """
CREATE TABLE spc_violations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id TEXT NOT NULL, incident_id TEXT,
    chamber_id TEXT NOT NULL, recipe_id TEXT, step INTEGER,
    sensor_window TEXT NOT NULL DEFAULT 'settled',
    rule_id TEXT NOT NULL, sensor_id TEXT NOT NULL, severity TEXT NOT NULL,
    current_value REAL, limit_version TEXT NOT NULL DEFAULT 'v1',
    control_limit_upper REAL, control_limit_lower REAL,
    context_score REAL, description TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
)
"""


@pytest.fixture()
def engine():
    eng = create_engine("sqlite://")
    with eng.begin() as conn:
        conn.execute(text(_DDL))
    return eng


class _Cache:
    def __init__(self, hits=None):
        self._h = hits or {}

    def get(self, wafer_id):
        return self._h.get(wafer_id)


class _Consumer:
    """SpcConsumer 흉내 — get_phase·prediction_cache만."""

    def __init__(self, cache, phase_value=None):
        self.prediction_cache = cache
        self._phase = _Phase(phase_value) if phase_value else None

    def get_phase(self, chamber_id):
        return self._phase


class _Phase:
    def __init__(self, value):
        self.value = value


class _Producer:
    def __init__(self):
        self.calls = []

    def produce(self, topic, key=None, value=None):
        self.calls.append({"topic": topic, "key": key, "value": value})


def _next_id(conn, chamber_id, date="20260728"):
    from src.common.context_score.publisher import _chamber_segment
    prefix = f"ALERT-{date}-{_chamber_segment(chamber_id)}-"
    ids = conn.execute(text("SELECT alert_id FROM spc_violations WHERE chamber_id=:c"),
                       {"c": chamber_id}).scalars().all()
    seqs = [int(i.rsplit("-", 1)[-1]) for i in ids if i.startswith(prefix)]
    return f"{prefix}{(max(seqs) + 1 if seqs else 1):04d}"


_CS = ContextScoreConfig.load()
_CZ = CrazyConfig.load()


def _v(rule_id="N1", sensor_id="C11"):
    return {"chamber_id": "SIM_CH_1", "recipe_id": "C6_0", "step": 4,
            "sensor_window": "settled", "sensor_id": sensor_id, "rule_id": rule_id,
            "severity": "CRITICAL", "current_value": -335.0,
            "control_limit_upper": -115.0, "control_limit_lower": -328.0,
            "limit_version": "v1", "description": "N1", "wafer_id": "C64_995",
            "member_wafers": ["C64_995"]}


def _payload(violations=None, tttm=None, recipe="C6_0"):
    return ("C64_995", "SIM_CH_1", "2026-07-28T01:00:00+00:00",
            violations if violations is not None else [_v()], tttm, recipe)


def _seam(engine, cache, producer=None, phase=None, publish=True, **over):
    from src.common.context_score.publisher import PublisherConfig
    y_cache = YThresholdCache(reader=lambda ch, rc: None)   # P99 없음 → crazy fallback 1572
    return make_alert_collector(
        _Consumer(cache, phase), engine, _CS, _CZ, y_cache,
        producer=producer,
        pub_cfg=PublisherConfig(publish_enabled=publish, y_threshold_cache_ttl_sec=600.0),
        next_id=_next_id, **over)


def _rows(engine):
    with engine.begin() as conn:
        return conn.execute(text("SELECT * FROM spc_violations")).mappings().all()


def test_nelson_wafer_records_and_publishes(engine):
    """위반 wafer → 조립·적재·발행 (score는 orchestrator 산출·int)."""
    prod = _Producer()
    collect = _seam(engine, _Cache(), producer=prod)
    collect(_payload(violations=[_v()]))
    rows = _rows(engine)
    assert len(rows) == 1 and rows[0]["rule_id"] == "N1"
    assert isinstance(rows[0]["context_score"], float)   # int→FLOAT 저장
    assert len(prod.calls) == 1


def test_crazy_only_wafer_fires_marker(engine):
    """위반 0 + 예측 극단(pc>1572) → B9 마커 alert."""
    prod = _Producer()
    cache = _Cache({"C64_995": {"pred": 9999.0, "anomaly": 0.01, "shap": ["C11"]}})
    collect = _seam(engine, cache, producer=prod)
    collect(_payload(violations=[]))
    rows = _rows(engine)
    assert len(rows) == 1 and rows[0]["rule_id"] == "B9"
    assert collect.counters.crazy_detected == 1


def test_is_qual_wafer_skips_publish(engine):
    """is_qual wafer → 발행 skip + qual_skipped 카운터(Q3 v0)."""
    cache = _Cache({"C64_995": {"pred": 100.0, "is_qual": True}})
    collect = _seam(engine, cache, producer=_Producer())
    collect(_payload(violations=[_v()]))
    assert _rows(engine) == [] and collect.counters.qual_skipped == 1


def test_prediction_absent_no_crash(engine):
    """예측 결측 → enrichment skip·crazy None·Nelson만 정상(무크래시)."""
    collect = _seam(engine, _Cache(), producer=_Producer())
    collect(_payload(violations=[_v()]))
    assert len(_rows(engine)) == 1
    assert collect.join_counter.misses == 1              # 예측 miss 계측


def test_switch_off_assembles_but_no_send(engine):
    """스위치 off → 적재는 되고 발행만 skip(dry-run, D-11)."""
    prod = _Producer()
    collect = _seam(engine, _Cache(), producer=prod, publish=False)
    collect(_payload(violations=[_v()]))
    assert len(_rows(engine)) == 1 and prod.calls == []


class _SpyYCache:
    """p95/p99 호출 추적 스텁 — enrichment이 p95를 쓰는지 검증용."""

    def __init__(self, p95=None, p99=None):
        self._p95, self._p99 = p95, p99
        self.p95_calls = self.p99_calls = 0

    def p95(self, ch, rc):
        self.p95_calls += 1
        return self._p95

    def p99(self, ch, rc):
        self.p99_calls += 1
        return self._p99

    def invalidate(self, *a, **k):
        pass


def test_pred_enrichment_uses_p95_not_p99(engine):
    """pred enrichment의 p95_threshold는 p95()에서 온다(p99 아님·방향 정합)."""
    from src.common.context_score.publisher import PublisherConfig
    spy = _SpyYCache(p95=1200.0, p99=1572.0)
    cache = _Cache({"C64_995": {"pred": 100.0, "anomaly": 0.01, "shap": ["C11"]}})
    collect = make_alert_collector(
        _Consumer(cache, "PHASE_1"), engine, _CS, _CZ, spy,
        producer=_Producer(),
        pub_cfg=PublisherConfig(publish_enabled=True, y_threshold_cache_ttl_sec=600.0),
        next_id=_next_id)
    collect(_payload(violations=[_v()]))
    assert spy.p95_calls == 1                            # enrichment이 p95 조회(p99 아님)


# ── Step 6 P0-1/P0-2 — 챔버별 wafer 순번 · joined 덤프 훅 ────────────────────

def test_chamber_wafer_index_increments_per_chamber(engine):
    """P0-1 — 챔버별 1-based 순번. 답안지(`injected_at_wafer_index`) 조인 키다."""
    collect = _seam(engine, _Cache(), producer=_Producer())
    for _ in range(3):
        collect(_payload(violations=[]))
    p2 = ("C64_995", "SIM_CH_2", "2026-07-28T01:00:00+00:00", [], None, "C6_0")
    collect(p2)
    assert collect.wafer_seq == {"SIM_CH_1": 3, "SIM_CH_2": 1}


def test_joined_dump_off_by_default(engine, tmp_path, monkeypatch):
    """env 미설정 → 덤프 파일 자체가 생기지 않는다(라이브 무영향)."""
    monkeypatch.delenv("SPC_JOINED_DUMP_PATH", raising=False)
    collect = _seam(engine, _Cache(), producer=_Producer())
    collect(_payload(violations=[_v()]))
    assert list(tmp_path.iterdir()) == []


def test_joined_dump_writes_index_and_covers_qual(engine, tmp_path, monkeypatch):
    """P0-2 — 덤프에 `chamber_wafer_index` 가 실리고, **is_qual wafer 도 남는다**.

    훅이 skip 이후였다면 Qual 억제 검증(T4)의 모집단이 통째로 비어버린다.
    ①(2026-07-30): is_qual 은 `skip_reason='is_qual'` + `score=None`(채점 안 함 — 기여도 로그 오염 방지).
    """
    p = tmp_path / "d" / "joined.jsonl"
    monkeypatch.setenv("SPC_JOINED_DUMP_PATH", str(p))
    cache = _Cache({"C64_995": {"pred": 100.0, "is_qual": True, "anomaly": 0.01}})
    collect = _seam(engine, cache, producer=_Producer())
    collect(_payload(violations=[_v()]))
    assert _rows(engine) == []                            # 알람은 skip
    rec = json.loads(p.read_text(encoding="utf-8").strip())
    assert rec["chamber_wafer_index"] == 1 and rec["is_qual"] is True
    assert rec["prediction"]["p95_threshold"] is not None or "p95_threshold" in rec["prediction"]
    assert rec["skip_reason"] == "is_qual"               # ① 억제 사유 기록(T4)
    assert rec["score"] is None                          # ① qual 은 채점 안 함(로그 오염 방지)
    assert rec["alert_ids"] == []


# ── ① 덤프 라이브 판정 캡처 (verdict·alert_ids — 사후 복구 불가) ────────────────
def test_dump_captures_live_decision_nonqual(engine, tmp_path, monkeypatch):
    """비-qual wafer 덤프 = joined(flat) + score(int)·verdict(None)·alert_ids·skip_reason(None)."""
    p = tmp_path / "j.jsonl"
    monkeypatch.setenv("SPC_JOINED_DUMP_PATH", str(p))
    cache = _Cache({"C64_995": {"pred": 100.0, "anomaly": 0.01, "shap": ["C11"]}})
    collect = _seam(engine, cache, producer=_Producer())
    collect(_payload(violations=[_v()]))
    rec = json.loads(p.read_text(encoding="utf-8").strip())
    assert isinstance(rec["score"], int)                 # 라이브 v0 점수(재현O지만 함께 기록)
    assert rec["verdict"] is None                        # crazy 아님
    assert rec["skip_reason"] is None
    assert len(rec["alert_ids"]) == 1                    # 발행(채번)된 alert_id — 재현X
    assert rec["wafer_id"] == "C64_995"                  # joined 필드 그대로(flat)


def test_dump_captures_verdict_on_crazy(engine, tmp_path, monkeypatch):
    """crazy wafer 덤프 = verdict dict(pred_hit 등) + alert_ids(B9 마커)."""
    p = tmp_path / "j.jsonl"
    monkeypatch.setenv("SPC_JOINED_DUMP_PATH", str(p))
    cache = _Cache({"C64_995": {"pred": 9999.0, "anomaly": 0.01, "shap": ["C11"]}})
    collect = _seam(engine, cache, producer=_Producer())
    collect(_payload(violations=[]))                     # 위반 0 + 극단 예측 → crazy
    rec = json.loads(p.read_text(encoding="utf-8").strip())
    assert rec["verdict"] is not None and rec["verdict"]["pred_hit"] is True
    assert len(rec["alert_ids"]) == 1                    # B9 마커 발행


def test_dump_still_consumable_by_mode_a(engine, tmp_path, monkeypatch):
    """enrich된 덤프를 rescore.load_joined→rescore 가 그대로 소비(flat 키 무시·스키마 무변경)."""
    p = tmp_path / "j.jsonl"
    monkeypatch.setenv("SPC_JOINED_DUMP_PATH", str(p))
    collect = _seam(engine, _Cache(), producer=_Producer())
    collect(_payload(violations=[_v()]))
    from src.common.context_score.analysis.step6 import rescore
    joined = rescore.load_joined(p)
    rows = rescore.rescore(joined, _CS, gate=31.0)
    assert len(rows) == 1 and rows[0]["wafer_id"] == "C64_995"


def test_joined_dump_failure_does_not_break_alert(engine, tmp_path, monkeypatch):
    """덤프 경로가 못 쓰는 곳이어도 알람은 정상 발행된다(side-channel 격리)."""
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv("SPC_JOINED_DUMP_PATH", str(blocker / "sub" / "j.jsonl"))
    prod = _Producer()
    collect = _seam(engine, _Cache(), producer=prod)
    collect(_payload(violations=[_v()]))
    assert len(_rows(engine)) == 1 and len(prod.calls) == 1
