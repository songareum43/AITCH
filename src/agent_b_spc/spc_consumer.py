"""fdc.raw 컨슈머 — 라이브 스트림을 Nelson·TTTM 엔진에 배선한다 (D0-2, B쪽).

Nelson(B3-1)·TTTM(B4-2)은 주입식 순수 엔진이라 스스로 데이터를 받지 않는다. 이 모듈이
`fdc.raw` 3초 샘플을 구독해 **웨이퍼 단위로 버퍼링 → 요약 집계 → Point → 두 엔진 팬아웃**
한다. 어려운 건 Kafka가 아니라 집계다 — 배치(initial_limits)와 산식이 어긋나면 관리선과
사과-오렌지 비교가 되어 판정이 붕괴하므로, 브리지가 배치 함수를 그대로 재사용한다.

범위 경계(D0-2 결정 1): 위반을 **만들기만** 한다. `context_score` 계산과 `fdc.alert`
발행은 B4-1, `fdc.correction` 구독(리로드 트리거)은 B5-1a로 이월한다.

confluent_kafka import는 지연(lazy)이다 — 순수 로직 테스트가 Kafka 미설치 환경에서도
돌아야 하므로 실제 컨슈머를 만드는 `make_consumer()` 안에서만 import한다.
"""
from __future__ import annotations

import json
import logging
import os
import signal
import time
from datetime import datetime
from pathlib import Path

import yaml
from dotenv import load_dotenv

from src.agent_b_spc import control_limits_loader
from src.agent_b_spc.approval_apply import apply_approved
from src.agent_b_spc.config_util import _key, _section
from src.agent_b_spc.nelson_engine import NelsonEngine, Point
from src.agent_b_spc.tttm_engine import TTTMEngine
from src.agent_b_spc.tttm_writer import rollups_to_rows, write_comparisons

logger = logging.getLogger(__name__)

CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "params.yaml"
TOPIC_RAW = "fdc.raw"
TOPIC_CORRECTION = "fdc.correction"            # B5-1a 라이브 — 승인된 limit 재설정 유입
CONSUMER_GROUP = "consumer-group-spc"          # 헌법 6-4
POLL_TIMEOUT_SEC = 1.0

# H2 — 집계·Point화가 하드 요구하는 필드 (하나라도 없으면 skip)
REQUIRED_FIELDS = (
    "wafer_id", "chamber_id", "recipe_id", "step",
    "stabilization_flag", "pm_count", "timestamp", "sensors",
)


def load_idle_flush_sec(path: Path = CONFIG_PATH) -> float:
    """config `spc.wafer_idle_flush_sec`(웨이퍼 tail flush 임계, 초)를 로드한다.

    키 부재 시 매직넘버 대체 없이 명시적 실패(헌법 6-1). [잠정값] — dry-run 실측 후 확정.
    """
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    spc = _section(cfg, "spc", path)
    return float(_key(spc, "wafer_idle_flush_sec", "spc", path))


def _default_offset_factory(topic: str, partition: int, offset: int) -> list:
    """커밋할 오프셋 스펙 — Kafka 규약상 '다음 읽을 위치'라 +1 (lazy import)."""
    from confluent_kafka import TopicPartition

    return [TopicPartition(topic, partition, offset + 1)]


def _normalize_ts(ts: str) -> str:
    """ISO-8601 'Z' 접미를 '+00:00'으로 (C3). **str 유지** — 엔진 Point 계약이 str.

    `datetime.fromisoformat`은 Python 3.11 미만에서 'Z'를 못 읽는다. 엔진(nelson·tttm)이
    Point.timestamp를 fromisoformat으로 파싱하므로 유입 전에 여기서 정규화한다.
    """
    return ts[:-1] + "+00:00" if isinstance(ts, str) and ts.endswith("Z") else ts


def _valid(row: dict) -> bool:
    """fdc.raw row 필수 필드·timestamp 형식 검사 (H2). 실패 시 호출자가 skip+로그."""
    for f in REQUIRED_FIELDS:
        if row.get(f) is None:                 # 결측·None 동일 취급(시뮬레이터가 NaN→None)
            logger.warning("필수 필드 결측 — row skip: %s", f)
            return False
    if not row["sensors"]:                     # 빈 dict → 집계할 값 없음
        logger.warning("sensors 비어있음 — row skip")
        return False
    try:
        datetime.fromisoformat(_normalize_ts(row["timestamp"]))
    except (ValueError, TypeError):
        logger.warning("timestamp 형식 오류 — row skip: %r", row["timestamp"])
        return False
    return True


# fdc.raw 최상위 필드 → build_wafer_summaries가 요구하는 C컬럼 (§5 ①)
_TOPLEVEL_TO_C = {
    "chamber_id": "C24",          # groupby 축
    "recipe_id": "C6",            # groupby 축
    "step": "C7",                 # groupby 축
    "stabilization_flag": "C42",  # window(과도/정착)
    "wafer_id": "C64",            # groupby 축
    "timestamp": "C10",           # 정렬용 — agg("C10","min") = t0
}


def _to_spc_flags(violations: list) -> list:
    """Nelson 위반 → 계약 형태 `[{sensor, rule}]` (SHAP 순위 미개입 — 헌법 3-3)."""
    return [{"sensor": v["sensor_id"], "rule": v["rule_id"]} for v in violations]


def _aggregate_to_points(rows: list, limits: dict) -> list:
    """웨이퍼 raw rows → 배치와 동일 산식의 요약 Point 목록 (§5 브리지).

    `build_wafer_summaries`는 배치 산식이라 C코드 컬럼을 하드 요구한다. 라이브 `fdc.raw`는
    필드명이 다르고 파생 컬럼이 없으므로 여기서 배치와 동일한 형태로 재구성한다:
    역리네이밍+C10 주입 → `add_derived_features`(D_VDC_RES) → `build_wafer_summaries` → Point화.

    산식을 재구현하지 않고 배치 함수를 그대로 재사용하는 것이 핵심이다 — 어긋나면 관리선과
    사과-오렌지 비교가 되어 판정이 붕괴한다(결정 3).
    """
    if not rows:
        return []
    import pandas as pd

    from src.agent_b_spc.initial_limits import (
        SENSORS_SETTLED, SENSORS_TRANSIENT_ONLY,
        add_derived_features, build_wafer_summaries,
    )
    from src.agent_b_spc.qual_snapshot_loader import normalize_group_key

    # ① 역리네이밍 + C10 주입 + 센서 펼치기 (계약 원본 불변 — 로컬 df 사본에서만, 헌법 2-1)
    recs = [{**{c: r[k] for k, c in _TOPLEVEL_TO_C.items()}, **r["sensors"]} for r in rows]
    df = pd.DataFrame(recs)

    # 결측 센서 컬럼 방어 — build_wafer_summaries의 .agg가 컬럼 전체를 하드 요구한다.
    # 하나라도 없으면 KeyError로 매 flush가 0 point 무음 실패(C1과 동종). NaN은 melt 뒤
    # dropna로 자연 탈락하므로 채워두는 편이 항상 안전하다.
    for col in SENSORS_SETTLED + SENSORS_TRANSIENT_ONLY + ["C12"]:
        if col not in df.columns:
            df[col] = float("nan")

    # ② 파생 선행 (C1) — build_wafer_summaries가 D_VDC_RES를 무조건 참조
    df = add_derived_features(df)

    # ③ 배치와 동일한 step×window×sensor 평균
    summaries = build_wafer_summaries(df)

    # ④ 요약 행 → Point
    pm_count = rows[-1]["pm_count"]              # M2 — 웨이퍼 상수, 요약이 안 실어나름
    points = []
    for rec in summaries.to_dict("records"):
        gk = normalize_group_key(rec["C24"], rec["C6"], rec["C7"],
                                 rec["sensor_window"], rec["sensor_id"])
        lim = limits.get(gk)                     # M3 — 비화이트리스트 그룹은 생략
        if lim is None:
            continue
        points.append(Point(
            group_key=gk,
            wafer_id=rec["C64"],
            timestamp=_normalize_ts(rec["t0"]),  # C3 — str 유지(엔진 계약)
            value=float(rec["value"]),
            pm_count=pm_count,
            limit_version=lim["limit_version"],
        ))
    return points


class SpcConsumer:
    """fdc.raw 구독 → 집계 → 팬아웃 서비스. consumer는 주입(테스트는 FakeConsumer)."""

    def __init__(self, *, consumer, engine=None, limits: dict | None = None, whitelist=None,
                 nelson=None, tttm=None, collector=None,
                 idle_flush_sec: float | None = None, topic_raw: str = TOPIC_RAW,
                 topic_correction: str = TOPIC_CORRECTION,
                 clock=time.monotonic, offset_factory=_default_offset_factory) -> None:
        """Kafka consumer를 주입받는다. 실제 구동은 `make_consumer()` 산출물을 넘긴다.

        `nelson`/`tttm` 미지정 시 `limits`·`whitelist`로 실 엔진을 만든다(운영 경로).
        `collector`는 판정 결과 수집 seam — **B4-1**이 여기서 context_score 합산·
        `fdc.alert` 발행을 이어받는다(D0-2는 발행하지 않는다, 헌법 1-2).

        `idle_flush_sec` 미지정 시 config에서 로드(헌법 6-1, 호출 시점 로드). `clock`·
        `offset_factory`는 테스트가 시간·Kafka 타입 없이 돌게 하는 주입점(Nelson 패턴).
        """
        self.consumer = consumer
        self.engine = engine                    # M2 — apply_approved·loader용 (correction 경로)
        self.topic_raw = topic_raw
        self.topic_correction = topic_correction
        self.limits = limits or {}
        self.whitelist = set(whitelist) if whitelist is not None else set(self.limits)
        self.nelson = nelson if nelson is not None else NelsonEngine(self.limits, self.whitelist)
        self.tttm = tttm if tttm is not None else TTTMEngine(self.limits, self.whitelist)
        self.collector = collector
        self.idle_flush_sec = (idle_flush_sec if idle_flush_sec is not None
                               else load_idle_flush_sec())
        self.clock = clock
        self.offset_factory = offset_factory
        self._running = False
        self.buffers: dict[str, dict] = {}      # chamber_id → 진행 중 웨이퍼 버퍼
        self.stats = {"handled": 0, "skipped_deserialize": 0, "skipped_invalid": 0,
                      "flushed": 0}

    # ── 수명주기 ────────────────────────────────────────────────────
    def request_stop(self, *_args) -> None:
        """루프 정지 요청 — SIGINT/SIGTERM 핸들러가 호출 (헌법 6-2)."""
        self._running = False

    def _install_signals(self) -> None:
        """graceful shutdown 시그널 등록. 메인 스레드가 아니면 조용히 건너뛴다."""
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                signal.signal(sig, self.request_stop)
            except (ValueError, OSError):      # 비메인 스레드·미지원 플랫폼
                logger.debug("시그널 등록 skip: %s", sig)

    def run(self) -> None:
        """메인 루프 — poll → 역직렬화 → 검증 → 토픽 디스패치. 종료 시 close."""
        self._install_signals()
        self._running = True
        self.consumer.subscribe([self.topic_raw, self.topic_correction])   # B5-1a — 2토픽
        try:
            while self._running:
                msg = self.consumer.poll(POLL_TIMEOUT_SEC)
                self._sweep_idle()               # tail 상시 점검 (결정 2)
                if msg is None:
                    continue
                if msg.error():
                    logger.debug("Kafka 메시지 오류 skip: %s", msg.error())
                    continue
                row = self._deserialize(msg)
                if row is None:
                    continue
                if msg.topic() == self.topic_correction:   # C1 — correction은 raw _valid 우회
                    if self._handle_correction(row):       # ①(b) True=커밋(성공·skip)
                        self._commit_msg(msg)              #        False=보류(재전달 재시도)
                    continue
                if not _valid(row):                        # raw만 raw 스키마 검증 (C1)
                    self.stats["skipped_invalid"] += 1
                    continue
                self._dispatch(msg, row)
        finally:
            self._flush_all()                    # 남은 버퍼 유실 방지 (헌법 6-2)
            self.consumer.close()

    # ── 처리 ────────────────────────────────────────────────────────
    def _deserialize(self, msg) -> dict | None:
        """JSON 역직렬화 — 실패 시 스킵+로그, 파이프라인은 살린다 (헌법 6-2)."""
        try:
            return json.loads(msg.value())
        except Exception:                      # noqa: BLE001 — 어떤 깨짐도 루프를 못 죽인다
            logger.warning("역직렬화 실패 — 메시지 skip (offset=%s)", msg.offset())
            self.stats["skipped_deserialize"] += 1
            return None

    def _dispatch(self, msg, row: dict) -> None:
        """토픽별 핸들러 라우팅. 미등록 토픽은 무시(후속 태스크에서 추가)."""
        if msg.topic() == self.topic_raw:
            self._handle_raw(row, msg)

    def _handle_raw(self, row: dict, msg) -> None:
        """row 1건 버퍼링 + 웨이퍼 경계 감지 (결정 2).

        `fdc.raw`엔 웨이퍼 종료 마커가 없다. 같은 챔버에서 wafer_id가 바뀌는 순간이
        직전 웨이퍼 완성을 알리는 **최소지연 신호**이므로 그때 flush한다.
        """
        ch = row["chamber_id"]
        buf = self.buffers.setdefault(ch, self._new_buffer())
        if buf["wafer_id"] is not None and row["wafer_id"] != buf["wafer_id"]:
            self._flush(ch)
            buf = self.buffers[ch]
        buf["wafer_id"] = row["wafer_id"]
        buf["rows"].append(row)
        buf["last_row_time"] = self.clock()
        buf["last_msg"] = (msg.topic(), msg.partition(), msg.offset())
        self.stats["handled"] += 1

    # ── 버퍼 · 완성 트리거 ──────────────────────────────────────────
    @staticmethod
    def _new_buffer() -> dict:
        return {"wafer_id": None, "rows": [], "last_row_time": None, "last_msg": None}

    def _sweep_idle(self) -> None:
        """tail — 마지막 웨이퍼는 경계 신호가 안 오므로 무입력 시간으로 완성 판정."""
        now = self.clock()
        for ch in list(self.buffers):            # 순회 중 변경 대비 키 복사
            buf = self.buffers[ch]
            if buf["rows"] and now - buf["last_row_time"] > self.idle_flush_sec:
                logger.info("idle tail flush: chamber=%s wafer=%s", ch, buf["wafer_id"])
                self._flush(ch)

    def _flush_all(self) -> None:
        """종료 시 남은 버퍼 전부 flush."""
        for ch in list(self.buffers):
            self._flush(ch)

    def _flush(self, ch: str) -> None:
        """웨이퍼 하나 완성 처리 — 집계·팬아웃 후 커밋. 예외에도 버퍼는 반드시 비운다."""
        buf = self.buffers.get(ch)
        if not buf or not buf["rows"]:
            return
        try:
            self._process_wafer(buf["rows"])
            self._commit(buf)                    # M1 — 처리 성공분까지만 커밋
            self.stats["flushed"] += 1
        except Exception:                        # noqa: BLE001 — 한 웨이퍼 실패가 루프를 못 죽인다
            logger.exception("flush 실패 — chamber=%s wafer=%s", ch, buf["wafer_id"])
        finally:
            self.buffers[ch] = self._new_buffer()   # P3 — 다음 웨이퍼 오염 방지

    def _commit(self, buf: dict) -> None:
        """flush된 웨이퍼의 마지막 offset까지 커밋 (at-least-once).

        `fdc.raw`는 **chamber_id 키 파티셔닝**(B 요청·PM 반영 2026-07-22)이라 한 챔버의 모든
        웨이퍼가 **한 파티션에 시간순으로** 모인다. 컨슈머가 챔버 웨이퍼를 순서대로 처리하므로
        이 커밋(마지막 flush 웨이퍼 offset까지)은 정합적이다 — 과거 `wafer_id` 키에서 걱정하던
        "같은 파티션 저-offset 웨이퍼 건너뜀"은 **chamber 키로 해소**(챔버=파티션=순서 보장).
        재전달 중복 feed 멱등만 B7-1 범위로 남는다.
        """
        if buf["last_msg"] is None:
            return
        topic, partition, offset = buf["last_msg"]
        self.consumer.commit(offsets=self.offset_factory(topic, partition, offset),
                             asynchronous=False)

    # ── 팬아웃 · seam ──────────────────────────────────────────────
    def _process_wafer(self, rows: list) -> None:
        """웨이퍼 rows → 집계 → Point → 두 엔진 팬아웃 → 수집 seam.

        **엔진 비대칭(H1)**: Nelson `feed` 반환은 위반이라 `spc_flags`로 모으고, TTTM
        `feed` 반환은 텔레메트리(state 축적)라 **버린다** — TTTM 판정은 웨이퍼 처리 후
        `chamber_rollup(ch)`로 별도 산출한다. 계약상 두 산출물이 별개다.
        """
        chamber_id = rows[-1]["chamber_id"]
        points = _aggregate_to_points(rows, self.limits)
        spc_flags: list = []
        for p in points:
            try:
                spc_flags += _to_spc_flags(self.nelson.feed(p))
            except Exception:                    # noqa: BLE001 — 엔진 격리
                logger.exception("nelson feed 실패: %s", p.group_key)
            try:
                self.tttm.feed(p)                # 반환=텔레메트리, 수집 안 함 (H1)
            except Exception:                    # noqa: BLE001
                logger.exception("tttm feed 실패: %s", p.group_key)
        try:
            tttm_obj = self.tttm.chamber_rollup(chamber_id)
        except Exception:                        # noqa: BLE001
            logger.exception("tttm chamber_rollup 실패: %s", chamber_id)
            tttm_obj = None
        if not spc_flags and not tttm_obj:
            return
        wafer_id = rows[-1]["wafer_id"]
        logger.info("판정 %s: nelson=%s tttm=%s", wafer_id, spc_flags, tttm_obj)
        if self.collector is not None:           # ① 실시간 alert 먼저 (L4) → B4-1
            self.collector((wafer_id, spc_flags, tttm_obj))
        self._persist_tttm(tttm_obj)             # ② 이력 적재 마지막 (L4 — 내부 가드라 무조건 호출)

    def _persist_tttm(self, tttm_obj: dict | None) -> None:
        """TTTM rollup을 tttm_comparisons에 라이브 적재 (best-effort — B4-2 라이브 배선).

        writer(`write_comparisons`)의 "commit은 호출자" 설계에서 라이브 commit 호출자가
        바로 여기다(`engine.begin()`). persist는 **DB만** 쓰고 엔진 in-memory 상태는 안
        건드리므로(feed와 별개 트랙), 적재 실패·중복 행이 판정을 오염시키지 않는다.

        L1 best-effort — write 실패는 자체 삼킴(로그만), 오프셋·collector·feed 무영향.
        L2 — engine 미주입(순수 테스트)이면 skip(운영 `main`선 항상 주입). L5 append-only,
        dedup은 B7-1 이월.
        """
        if not tttm_obj:                          # 평가불가(None/{}) → 적재할 것 없음
            return
        if self.engine is None:                   # L2 — 운영선 안 일어남(main 주입)
            logger.debug("engine 미주입 — tttm 적재 skip")
            return
        try:                                      # L1 best-effort
            rows = rollups_to_rows([tttm_obj])    # None 드롭(이중 안전) + 7컬럼 row화
            with self.engine.begin() as conn:     # 호출자=commit (writer는 no-commit)
                write_comparisons(conn, rows)     # append-only INSERT
        except Exception:                         # noqa: BLE001 — 삼킴 → 파이프라인·alert 무영향
            logger.exception("tttm 적재 실패 — skip(파이프라인·alert 무영향)")

    # ── B5-1a 라이브: fdc.correction → 승인 적용 → 리로드 ──────────────
    def _handle_correction(self, row: dict) -> bool:
        """승인된 limit correction을 control_limits에 적용 + 엔진 리로드.

        반환 = 오프셋 커밋 여부. 성공·의도적 skip(recipe/correction_id 부재) → True(커밋),
        apply 예외 → False(커밋 보류 → 재전달 재적용; `apply_approved` 멱등이라 안전) — ①(b).
        """
        if row.get("correction_type") != "limit":  # recipe = 시뮬레이터 몫 → skip
            return True
        cid = row.get("correction_id")              # ② gate (PM 페이로드 요청1 — §12-4)
        if cid is None:                             # 과도기: PM 배선 전 = 아직 적용 불가
            logger.warning("correction_id 부재 — skip (PM 페이로드 대기)")
            return True                             # skip: 커밋(재시도 X — 무한루프 방지)
        try:
            with self.engine.begin() as conn:       # 한 트랜잭션 (commit=begin, apply "commit=호출자")
                apply_approved(conn, cid)           # 관리선 갱신 + PROPOSED→APPROVED_APPLIED (멱등)
            limits, _ = control_limits_loader.load(self.engine)   # ③ 커밋 후 전체 리로드
            self.reload_limits(limits)              # whitelist는 startup-only (운영 중 불변)
            return True
        except Exception:                           # noqa: BLE001 — 루프 생존 (헌법 6-2)
            logger.exception("correction 적용 실패 — 커밋 보류(재전달 재시도): %s", cid)
            return False

    def _commit_msg(self, msg) -> None:
        """correction용 직접 오프셋 커밋 (M1).

        버퍼용 `_commit(buf)`과 별개다 — correction은 버퍼링 없이 즉시 처리하고, fdc.raw와
        다른 토픽/파티션이라 `offset_factory`로 토픽별 `TopicPartition`을 만들어 커밋한다.
        """
        self.consumer.commit(
            offsets=self.offset_factory(msg.topic(), msg.partition(), msg.offset()),
            asynchronous=False)

    def reload_limits(self, limits: dict) -> None:
        """관리선 리로드 seam — B4-3 재산정·B5-1a 승인으로 운영 중 바뀐다.

        실제 트리거(`fdc.correction` 구독)는 **B5-1a 이월**. whitelist는 startup-only라
        건드리지 않는다 — 감시 대상 집합은 운영 중 불변(결정 5).
        """
        self.limits = limits
        self.nelson.limits = limits
        self.tttm.limits = limits
        logger.info("관리선 리로드: %d 그룹", len(limits))


def _bootstrap() -> str:
    """Kafka bootstrap 주소를 환경에서 읽는다. 미설정 시 명시적 실패 (헌법 6-1).

    `.env` 로딩은 조립 지점(`main`) 책임이다 — 여기서 하면 환경 검증이 파일에 가려진다.
    """
    value = os.environ.get("KAFKA_BOOTSTRAP_SERVERS")
    if not value:
        raise RuntimeError("환경변수 KAFKA_BOOTSTRAP_SERVERS 미설정 — .env를 확인하세요")
    return value


def make_consumer(bootstrap: str, group: str = CONSUMER_GROUP,
                  auto_offset_reset: str = "latest"):
    """실제 confluent_kafka Consumer 생성 (lazy import — 순수 테스트 무의존).

    수동 커밋(`enable.auto.commit=False`) — flush된 웨이퍼까지만 커밋해 in-flight 웨이퍼
    유실을 막는다(M1, at-least-once).
    """
    from confluent_kafka import Consumer

    return Consumer({
        "bootstrap.servers": bootstrap,
        "group.id": group,
        "auto.offset.reset": auto_offset_reset,
        "enable.auto.commit": False,
    })


def main() -> None:
    """서비스 진입점 — 관리선 로드 1회 → 엔진 2종 → fdc.raw 구독 루프 (§4 startup)."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    from src.agent_b_spc.seed_control_limits import make_engine

    load_dotenv()
    engine = make_engine()                          # M2 — load()·SpcConsumer 양쪽에 공유
    limits, whitelist = control_limits_loader.load(engine)
    SpcConsumer(consumer=make_consumer(_bootstrap()), engine=engine,
                limits=limits, whitelist=whitelist).run()


if __name__ == "__main__":
    main()
