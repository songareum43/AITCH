# -*- coding: utf-8 -*-
"""prediction_sink 방어 로직 테스트 (2026-07-28 코드리뷰 §1-1·1-3 대응).

검증 대상:
  · 비-dict 페이로드   : `json.loads` 성공 ≠ dict. 어떤 입력에도 예외를 던지지 않고
                         스킵한다 (헌법 6-2 — 한 건이 sink 프로세스를 죽이지 않는다).
  · actual 선행 도착   : 대상 행이 없으면 라벨을 버리지 않고 pending 보관 → 이후
                         prediction 적재 시 즉시 반영 (A안, 리뷰 §1-3).
  · pending 상한       : 건수 상한 초과분은 오래된 것부터 evict (메모리 무한 성장 차단).

실행: python -m pytest tests/test_prediction_sink.py -q
psycopg2·confluent_kafka 미설치 환경에서는 모듈 통째 SKIP.
"""

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src" / "agent_a_mlops"))

pytest.importorskip("psycopg2")
pytest.importorskip("confluent_kafka")
import prediction_sink as ps  # noqa: E402


# ── 테스트 더블 ────────────────────────────────────────────────────────────
class FakeCursor:
    """psycopg2 커서 최소 모사 — SELECT 결과와 rowcount 를 시나리오로 주입."""

    def __init__(self, select_row=None, update_rowcount=1):
        self._select_row = select_row          # SELECT id ... 결과 (None = 행 없음)
        self._update_rowcount = update_rowcount
        self.rowcount = 0
        self.statements = []                   # 실행된 SQL 앞부분 기록

    def execute(self, sql, params=None):
        self.statements.append((" ".join(sql.split())[:40], params))
        head = sql.strip().split()[0].upper()
        if head == "SELECT":
            self._last_select = self._select_row
            self.rowcount = 0 if self._select_row is None else 1
        else:
            self.rowcount = self._update_rowcount
            if head == "INSERT":               # 삽입 이후엔 행이 존재한다
                self._select_row = (1,)

    def fetchone(self):
        return self._select_row


@pytest.fixture(autouse=True)
def _clear_pending():
    """테스트 간 전역 pending 버퍼 격리."""
    ps.PENDING_ACTUALS.clear()
    yield
    ps.PENDING_ACTUALS.clear()


# ── ① 비-dict 페이로드 방어 (§1-1) ─────────────────────────────────────────
@pytest.mark.parametrize("bad", ["문자열", [1, 2], None, 123, 4.5, True])
def test_wafer_id_of_never_raises_on_non_dict(bad):
    """★ 로그 경로에서도 쓰이므로 어떤 입력에도 예외를 던지면 안 된다.

    구 코드는 `data.get("wafer_id")` 를 except 핸들러에서 다시 호출해 AttributeError 가
    루프 밖으로 탈출했다 — 즉 비정상 메시지 1건에 sink 프로세스가 죽었다.
    """
    assert ps.wafer_id_of(bad) is None


def test_wafer_id_of_extracts_and_stringifies():
    assert ps.wafer_id_of({"wafer_id": "C64_1_CH_1"}) == "C64_1_CH_1"
    assert ps.wafer_id_of({"wafer_id": 42}) == "42"
    assert ps.wafer_id_of({}) is None          # 필드 누락도 계약 위반 → None


@pytest.mark.parametrize("bad", [{"no_wafer_id": 1}, {"wafer_id": None}])
def test_upsert_skips_payload_without_wafer_id(bad):
    cur = FakeCursor()
    assert ps.upsert_prediction(cur, bad) == "skip_bad_payload"
    assert cur.statements == []                # DB 를 건드리지 않고 스킵


def test_update_actual_skips_payload_without_wafer_id():
    cur = FakeCursor()
    assert ps.update_actual(cur, {"actual_c65": 700.0}) == "skip_bad_payload"
    assert not ps.PENDING_ACTUALS              # 잘못된 페이로드는 보관도 하지 않는다


# ── ② actual 선행 도착 → pending 보관·반영 (§1-3, A안) ────────────────────
def test_actual_before_prediction_is_stashed_not_lost():
    """대상 행이 없으면 라벨을 버리지 않는다 (구: actual_no_row 로그 후 폐기)."""
    cur = FakeCursor(select_row=None, update_rowcount=0)     # UPDATE 매칭 0건
    assert ps.update_actual(cur, {"wafer_id": "W1", "actual_c65": 712.3,
                                  "measured_at": "2026-07-28T00:00:00Z"}) == "actual_pending"
    assert "W1" in ps.PENDING_ACTUALS


def test_pending_actual_applied_on_prediction_insert():
    """★ prediction 이 뒤늦게 도착하면 보관 라벨이 같은 트랜잭션에서 반영된다."""
    ps.stash_pending_actual("W1", {"actual_c65": 712.3, "measured_at": "2026-07-28T00:00:00Z"})
    cur = FakeCursor(select_row=None, update_rowcount=1)      # 행 없음 → INSERT 경로
    act = ps.upsert_prediction(cur, {"wafer_id": "W1", "predicted_c65": 700.0})

    assert act == "insert+pending_actual"
    assert "W1" not in ps.PENDING_ACTUALS                     # 반영 후 버퍼에서 제거
    assert any("actual_c65" in sql for sql, _ in cur.statements)


def test_pending_actual_applied_on_merge_path():
    ps.stash_pending_actual("W2", {"actual_c65": 88.0, "measured_at": None})
    cur = FakeCursor(select_row=(7,), update_rowcount=1)       # 기존 행 → merge 경로
    assert ps.upsert_prediction(cur, {"wafer_id": "W2", "drift_score": 0.3}) == "merge+pending_actual"
    assert "W2" not in ps.PENDING_ACTUALS


def test_pending_kept_when_update_matches_nothing():
    """★ 반영 UPDATE 가 0행이면 보관분을 지우지 않는다.

    `autocommit=True` 라 INSERT 는 이미 커밋된 상태 — 여기서 먼저 pop 해버리면 offset 을
    되감아 재소비해도 merge 경로로 흘러 라벨이 영구 유실된다.
    """
    ps.stash_pending_actual("W5", {"actual_c65": 1.0, "measured_at": None})
    cur = FakeCursor(select_row=(9,), update_rowcount=0)        # UPDATE 매칭 0건
    assert ps.upsert_prediction(cur, {"wafer_id": "W5", "predicted_c65": 1.0}) == "merge"
    assert "W5" in ps.PENDING_ACTUALS                            # 라벨 보존


def test_normal_order_does_not_touch_pending():
    """평시(prediction 선행)에는 pending 경로가 개입하지 않는다."""
    cur = FakeCursor(select_row=(3,), update_rowcount=1)
    assert ps.upsert_prediction(cur, {"wafer_id": "W3", "predicted_c65": 1.0}) == "merge"
    cur2 = FakeCursor(select_row=(3,), update_rowcount=1)
    assert ps.update_actual(cur2, {"wafer_id": "W3", "actual_c65": 1.0}) == "actual"
    assert not ps.PENDING_ACTUALS


# ── ③ pending 버퍼 상한 (메모리 가드) ─────────────────────────────────────
def test_pending_buffer_evicts_oldest_beyond_max(monkeypatch):
    monkeypatch.setattr(ps, "PENDING_ACTUAL_MAX", 3)
    for i in range(5):
        ps.stash_pending_actual(f"W{i}", {"actual_c65": float(i), "measured_at": None})
    assert len(ps.PENDING_ACTUALS) == 3
    assert list(ps.PENDING_ACTUALS) == ["W2", "W3", "W4"]     # 오래된 것부터 폐기


def test_pending_buffer_evicts_expired(monkeypatch):
    ps.stash_pending_actual("W9", {"actual_c65": 1.0, "measured_at": None})
    monkeypatch.setattr(ps, "PENDING_ACTUAL_TTL_SEC", -1.0)   # 즉시 만료 판정
    ps._evict_pending()
    assert "W9" not in ps.PENDING_ACTUALS
