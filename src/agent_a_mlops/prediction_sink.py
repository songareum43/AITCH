"""
[Team A - MLOps] 예측 결과 DB sink (실배선 A안 — 2026-07-23)

역할: `fdc.prediction`·`fdc.actual` 을 구독해 `wafer_predictions` 테이블에 영속화.
  - 모델 consumer(consumer.py)와 **분리된 독립 프로세스** (DB 장애가 예측을 안 흔들게).
  - Kafka = 정본, 이 sink 는 그 복제본을 DB 에 적재 (별도 consumer group).

⚠ 핵심 설계 — AE 산출물 병합 (2026-07-23):
  `fdc.prediction` 은 C65 예측(predicted_c65·shap_top3)과 **AE 산출물(drift_score·anomaly_score)** 을
  함께/따로 실을 수 있다. 그래서 **wafer_id 기준 UPSERT(부분 필드 병합)** 로 처리한다:
    · predicted_c65 있는 메시지 = 행 생성/갱신 (predicted_c65 는 NOT NULL 이라 행 생성은 이 메시지만 가능)
    · AE-only 메시지 = 기존 행의 drift/anomaly 만 UPDATE (행 없으면 skip — C65 선행 가정)
  COALESCE 로 갱신 → 늦게 온 부분 메시지가 기존 값을 NULL 로 덮지 않는다.

라벨 지연: `fdc.actual` 도착 시 `actual_c65`·`measured_at` UPDATE (계약 §1-B).

⚠ 유실 방지 설계 (2026-07-28 코드리뷰 §1-1·1-2·1-3 대응):
  ① **비-dict 페이로드 방어** — `json.loads` 는 `"문자열"`·`[1,2]`·`null` 도 성공시킨다.
     파싱 직후 `isinstance(dict)` 가드로 스킵 (헌법 6-2: 한 건이 프로세스를 죽이지 않는다).
  ② **수동 offset 커밋** — `enable.auto.commit=False`. 적재가 성공한 뒤에만 커밋한다.
     DB 오류 경로는 커밋하지 않고 해당 offset 으로 `seek` 해 되돌린다 → 재연결 후 같은
     메시지부터 재소비. (자동 커밋이면 DB 실패분이 조용히 유실 — sink 는 영속화가 존재 이유다.)
  ③ **actual 선행 도착 보관(A안)** — `fdc.prediction` 과 `fdc.actual` 은 다른 토픽이라
     상호 순서 보장이 없다(리플레이·파티션 속도차·재시작 타이밍). 대상 행이 아직 없으면
     라벨을 버리지 않고 메모리 `PENDING_ACTUALS` 에 보관했다가, 해당 wafer 의 prediction 이
     적재되는 순간 즉시 반영한다. 보관은 상한(건수·TTL)이 있는 **best-effort 버퍼**다.

  ↳ **대안 B안 (미채택 — 스키마 변경 필요)**: actual 선행 시 placeholder 행을 먼저 만들고
     이후 prediction 이 채우는 방식. A안과 달리 **프로세스 재시작에도 라벨이 살아남는다**는
     것이 장점이나, `wafer_predictions.predicted_c65` 가 `NOT NULL` 이라 제약 완화
     (또는 sentinel 값 도입)가 선행돼야 한다. `db/init.sql` 변경 = **PM 승인 대상**
     (헌법 3-2)이라 코드만으로 끝나지 않아 이번 범위에서 제외했다. A안의 한계(재시작 시
     pending 소실·상한 초과분 유실)가 운영에서 실제로 관측되면 B안으로 승격을 제안한다.
     승격 시 필요한 것: ⓐ `predicted_c65 DROP NOT NULL` 또는 `is_placeholder` 컬럼 추가
     ⓑ placeholder 행을 예측 대상에서 제외하는 뷰/필터 ⓒ 헌법 4-3에 따른 문서 동기화.

실행: python src/agent_a_mlops/prediction_sink.py
환경(.env): DATABASE_URL, KAFKA_BOOTSTRAP_SERVERS,
            SINK_PENDING_ACTUAL_MAX, SINK_PENDING_ACTUAL_TTL_SEC (선택)

계약 §2-2 (2026-07-23 결정): model_version 은 이벤트에 포함 → sink 가 적재(예측 출처 추적).
  lot_id·recipe_id 는 wafer_id 종속 정보라 이벤트에 싣지 않고 **wafer 마스터(dim) 조인**으로
  해석(현업 정규화). wafer_predictions 의 lot_id·recipe_id 컬럼은 조인/뷰로 채운다(PM/DB 영역, 후속).
"""

import json
import logging
import os
import signal
import time
from collections import OrderedDict

import psycopg2
from psycopg2.extras import Json
from confluent_kafka import Consumer, TopicPartition

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s │ %(levelname)-7s │ [Team A sink] %(message)s")
log = logging.getLogger("prediction-sink")

KAFKA_BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://fdc_admin:fdc_pass_2026@localhost:5432/fdc_platform")
CONSUMER_GROUP = "consumer-group-db-sink"
TOPIC_PRED = "fdc.prediction"
TOPIC_ACTUAL = "fdc.actual"

DB_RETRY_SEC = 3                      # DB 재연결 간격(초) — 실패 반복 시 선형 증가
DB_RETRY_MAX_SEC = 60                 # 재시도 백오프 상한(초). DB 오류는 스킵하지 않고 계속 재시도
PRED_LOG_EVERY = 20                   # prediction 적재 로그 간격(건)
# actual 선행 도착 보관 버퍼 상한 (헌법 6-1: 매직 넘버 금지 — .env 로 조정 가능)
PENDING_ACTUAL_MAX = int(os.environ.get("SINK_PENDING_ACTUAL_MAX", "10000"))
PENDING_ACTUAL_TTL_SEC = float(os.environ.get("SINK_PENDING_ACTUAL_TTL_SEC", str(24 * 3600)))

running = True

# wafer_id → (actual_c65, measured_at, stored_at) — prediction 선행 도착 대기 라벨 (A안).
# OrderedDict = 삽입 순서 유지 → 상한 초과 시 가장 오래된 것부터 evict.
PENDING_ACTUALS: "OrderedDict[str, tuple]" = OrderedDict()


def _shutdown(signum, frame):
    """SIGINT/SIGTERM graceful shutdown (헌법 6-2)."""
    global running
    log.info("종료 신호 수신(%s) — 정리 후 종료", signum)
    running = False


def _commit(consumer, msg) -> None:
    """offset 커밋 (실패해도 루프를 죽이지 않는다 — 헌법 6-2).

    커밋 실패는 재소비(중복 적재)로 이어지지만, sink 의 UPSERT 는 멱등이라 안전하다.
    """
    try:
        consumer.commit(msg, asynchronous=False)
    except Exception as e:
        log.warning("offset 커밋 실패(재소비 가능 — UPSERT 멱등): %s", e)


def _reconnect(conn):
    """기존 커넥션을 닫고 재연결 (닫지 않으면 커넥션 누수)."""
    try:
        if conn:
            conn.close()
    except Exception:
        pass
    return connect_db()


def connect_db():
    """DB 연결 (실패 시 재시도 — sink 는 예측과 무관하게 살아있어야 함)."""
    while running:
        try:
            conn = psycopg2.connect(DATABASE_URL)
            conn.autocommit = True
            log.info("DB 연결: %s", DATABASE_URL.rsplit("@", 1)[-1])
            return conn
        except Exception as e:
            log.error("DB 연결 실패 → %d초 후 재시도: %s", DB_RETRY_SEC, e)
            time.sleep(DB_RETRY_SEC)
    return None


# ── 페이로드 가드 ──────────────────────────────────────────────────────────
def wafer_id_of(m) -> str | None:
    """페이로드 → wafer_id (계약 위반이면 None).

    `json.loads` 성공 = dict 보장이 아니다(`"123"`·`[1,2]`·`null` 전부 유효 JSON).
    로그 경로에서도 쓰이므로 **어떤 입력에도 예외를 던지지 않는다** (헌법 6-2).
    """
    if not isinstance(m, dict):
        return None
    wid = m.get("wafer_id")
    return str(wid) if wid is not None else None


# ── pending actual 버퍼 (A안) ──────────────────────────────────────────────
def _evict_pending(now: float | None = None) -> int:
    """TTL 만료·상한 초과 pending 라벨 정리. 반환: 버려진 건수."""
    now = time.time() if now is None else now
    dropped = 0
    for wid in [w for w, (_, _, ts) in PENDING_ACTUALS.items()
                if now - ts > PENDING_ACTUAL_TTL_SEC]:
        PENDING_ACTUALS.pop(wid, None)
        dropped += 1
    while len(PENDING_ACTUALS) > PENDING_ACTUAL_MAX:
        PENDING_ACTUALS.popitem(last=False)          # 가장 오래된 것부터
        dropped += 1
    if dropped:
        log.warning("pending actual %d건 폐기 (TTL %.0fs · 상한 %d) — 라벨 유실",
                    dropped, PENDING_ACTUAL_TTL_SEC, PENDING_ACTUAL_MAX)
    return dropped


def stash_pending_actual(wid: str, m: dict) -> None:
    """대상 행이 아직 없는 actual 라벨을 보관 (prediction 도착 시 반영)."""
    PENDING_ACTUALS[wid] = (m.get("actual_c65"), m.get("measured_at"), time.time())
    PENDING_ACTUALS.move_to_end(wid)
    _evict_pending()


def flush_pending_actual(cur, wid: str) -> bool:
    """보관 중인 라벨이 있으면 방금 적재된 행에 반영. 반환: 반영 여부.

    ⚠ **UPDATE 성공 뒤에 pop** 한다. `autocommit=True` 라 INSERT 는 이미 커밋된 상태인데
    이 UPDATE 만 실패하면, offset 을 되감아 재소비해도 재소비 경로는 merge 로 흘러
    보관분이 사라진 뒤라 **라벨이 영구 유실**된다. 먼저 지우지 않는다.
    """
    item = PENDING_ACTUALS.get(wid)
    if item is None:
        return False
    actual_c65, measured_at, _ = item
    cur.execute(
        """UPDATE wafer_predictions
             SET actual_c65=%s, measured_at=%s
           WHERE id=(SELECT id FROM wafer_predictions WHERE wafer_id=%s ORDER BY id DESC LIMIT 1)""",
        (actual_c65, measured_at, wid))
    if not cur.rowcount:
        return False
    PENDING_ACTUALS.pop(wid, None)          # 반영이 확정된 뒤에만 제거
    return True


# ── 적재 ──────────────────────────────────────────────────────────────────
def upsert_prediction(cur, m: dict) -> str:
    """fdc.prediction 1건 → wafer_predictions UPSERT (wafer_id 병합). 반환: 동작 유형.

    행이 새로 생기거나 갱신된 뒤에는 보관 중인 선행 actual 라벨을 즉시 반영한다(A안).
    """
    wid = wafer_id_of(m)
    if wid is None:                           # 계약 위반 페이로드 → 스킵 (헌법 6-2)
        return "skip_bad_payload"
    pc65 = m.get("predicted_c65")
    shap = m.get("shap_top3")
    spc = m.get("spc_flags")
    cur.execute("SELECT id FROM wafer_predictions WHERE wafer_id=%s ORDER BY id DESC LIMIT 1", (wid,))
    row = cur.fetchone()

    if row is None:
        if pc65 is None:                      # AE-only 인데 행 없음 → C65 선행 가정, skip
            return "skip_no_c65"
        cur.execute(
            """INSERT INTO wafer_predictions
               (wafer_id, chamber_id, predicted_c65, drift_score, anomaly_score,
                shap_top3, spc_flags, is_qual, model_version)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (wid, m.get("chamber_id"), pc65, m.get("drift_score"), m.get("anomaly_score"),
             Json(shap) if shap is not None else None,
             Json(spc) if spc is not None else None,
             bool(m.get("is_qual", False)), m.get("model_version")))
        return "insert+pending_actual" if flush_pending_actual(cur, wid) else "insert"

    # 기존 행 → 부분 필드 병합 (COALESCE: 새 값이 None 이면 기존 유지)
    cur.execute(
        """UPDATE wafer_predictions SET
             predicted_c65 = COALESCE(%s, predicted_c65),
             drift_score   = COALESCE(%s, drift_score),
             anomaly_score = COALESCE(%s, anomaly_score),
             shap_top3     = COALESCE(%s, shap_top3),
             spc_flags     = COALESCE(%s, spc_flags),
             is_qual       = COALESCE(%s, is_qual),
             model_version = COALESCE(%s, model_version)
           WHERE id=%s""",
        (pc65, m.get("drift_score"), m.get("anomaly_score"),
         Json(shap) if shap is not None else None,
         Json(spc) if spc is not None else None,
         m.get("is_qual"), m.get("model_version"), row[0]))
    return "merge+pending_actual" if flush_pending_actual(cur, wid) else "merge"


def update_actual(cur, m: dict) -> str:
    """fdc.actual 1건 → actual_c65·measured_at UPDATE (계약 §1-B).

    대상 행이 없으면(= actual 선행 도착) 라벨을 버리지 않고 보관한다(A안 — 모듈 docstring).
    """
    wid = wafer_id_of(m)
    if wid is None:                           # 계약 위반 페이로드 → 스킵 (헌법 6-2)
        return "skip_bad_payload"
    cur.execute(
        """UPDATE wafer_predictions
             SET actual_c65=%s, measured_at=%s
           WHERE id=(SELECT id FROM wafer_predictions WHERE wafer_id=%s ORDER BY id DESC LIMIT 1)""",
        (m.get("actual_c65"), m.get("measured_at"), wid))
    if cur.rowcount:
        return "actual"
    stash_pending_actual(wid, m)              # prediction 선행 도착 대기
    return "actual_pending"


def main():
    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    conn = connect_db()
    if conn is None:
        return
    # enable.auto.commit=False: 적재 성공 후에만 커밋 → DB 실패분 유실 방지 (리뷰 §1-2)
    consumer = Consumer({"bootstrap.servers": KAFKA_BOOTSTRAP, "group.id": CONSUMER_GROUP,
                         "auto.offset.reset": "earliest", "enable.auto.commit": False})
    consumer.subscribe([TOPIC_PRED, TOPIC_ACTUAL])
    log.info("🎧 구독 시작: %s + %s (그룹 %s · 수동 커밋)", TOPIC_PRED, TOPIC_ACTUAL, CONSUMER_GROUP)

    n_pred = n_actual = n_skip = 0
    db_fail = (None, 0)          # (topic, partition, offset) → 연속 DB 실패 횟수
    try:
        while running:
            msg = consumer.poll(1.0)
            if msg is None:
                _evict_pending()                         # 유휴 구간에 만료 라벨 정리
                continue
            if msg.error():
                log.error("Kafka 에러: %s", msg.error())
                continue
            try:
                data = json.loads(msg.value().decode("utf-8"))
            except Exception as e:                       # 역직렬화 실패 = 스킵+로그 (헌법 6-2)
                log.warning("메시지 스킵 (역직렬화 실패): %s", e)
                n_skip += 1
                _commit(consumer, msg)                   # 포이즌 메시지가 offset 을 막지 않도록
                continue
            if not isinstance(data, dict):               # 🆕 계약 위반 페이로드 방어 (리뷰 §1-1)
                log.warning("메시지 스킵 (dict 아님: %s)", type(data).__name__)
                n_skip += 1
                _commit(consumer, msg)
                continue
            try:
                with conn.cursor() as cur:
                    if msg.topic() == TOPIC_PRED:
                        act = upsert_prediction(cur, data)
                        n_pred += 1
                        if n_pred % PRED_LOG_EVERY == 0 or act.startswith("skip") \
                                or "pending_actual" in act:
                            log.info("💾 prediction %s (%s) | 누적 %d",
                                     data.get("wafer_id"), act, n_pred)
                    elif msg.topic() == TOPIC_ACTUAL:
                        act = update_actual(cur, data)
                        n_actual += 1
                        if act == "actual_pending":       # 라벨 유실 위험 → WARNING (리뷰 §1-3)
                            log.warning("🧾 actual %s 선행 도착 — prediction 대기열 보관 "
                                        "(대기 %d건 · 누적 %d)",
                                        data.get("wafer_id"), len(PENDING_ACTUALS), n_actual)
                        else:
                            log.info("🧾 actual %s (%s) | 누적 %d",
                                     data.get("wafer_id"), act, n_actual)
                _commit(consumer, msg)                   # 적재 성공 후에만 커밋 (리뷰 §1-2)
                db_fail = (None, 0)
            except psycopg2.OperationalError as e:       # DB 끊김 → 커밋하지 않고 되감기
                # ⚠️ **절대 스킵하지 않는다.** OperationalError 는 거의 항상 커넥션 레벨
                # (메시지와 무관)이라 "이 메시지가 나쁘다"는 근거가 없다. 여기서 포기·커밋하면
                # DB 장기 다운 시 전 메시지가 조용히 유실돼 이 sink 의 존재 이유가 사라진다
                # (리뷰 §1-2). 선두 막힘은 스킵이 아니라 **백오프**로 다룬다.
                pos = (msg.topic(), msg.partition(), msg.offset())
                n_fail = db_fail[1] + 1 if db_fail[0] == pos else 1
                db_fail = (pos, n_fail)
                backoff = min(DB_RETRY_SEC * n_fail, DB_RETRY_MAX_SEC)   # 선형 증가·상한
                log.error("DB 오류(%d회째) → offset 되감기 후 %.0fs 뒤 재연결: %s",
                          n_fail, backoff, e)
                try:
                    consumer.seek(TopicPartition(msg.topic(), msg.partition(), msg.offset()))
                except Exception as se:                  # 파티션 미할당 등 — 재조인 시 재소비
                    log.warning("seek 실패(재조인 시 재소비): %s", se)
                # graceful shutdown 반응성 유지 — 통잠 대신 1초 단위로 running 확인 (헌법 6-2)
                slept = 0.0
                while running and slept < backoff:
                    time.sleep(min(1.0, backoff - slept))
                    slept += 1.0
                conn = _reconnect(conn)                  # 기존 커넥션 닫고 재연결
            except Exception as e:                       # 포이즌 메시지 = 스킵 + 커밋 (헌법 6-2)
                log.warning("적재 스킵 (wafer=%s): %s", wafer_id_of(data), e)
                n_skip += 1
                _commit(consumer, msg)
    finally:
        consumer.close()
        if conn:
            conn.close()
        log.info("종료 완료 — prediction %d · actual %d · 스킵 %d 적재 "
                 "(미반영 pending actual %d건)", n_pred, n_actual, n_skip, len(PENDING_ACTUALS))
        if PENDING_ACTUALS:
            log.warning("prediction 미도착으로 반영되지 않은 라벨 %d건 — 재시작 시 소실됩니다 "
                        "(A안 한계 · B안 승격은 모듈 docstring 참조)", len(PENDING_ACTUALS))


if __name__ == "__main__":
    main()
