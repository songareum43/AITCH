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

실행: python src/agent_a_mlops/prediction_sink.py
환경(.env): DATABASE_URL, KAFKA_BOOTSTRAP_SERVERS

계약 §2-2 (2026-07-23 결정): model_version 은 이벤트에 포함 → sink 가 적재(예측 출처 추적).
  lot_id·recipe_id 는 wafer_id 종속 정보라 이벤트에 싣지 않고 **wafer 마스터(dim) 조인**으로
  해석(현업 정규화). wafer_predictions 의 lot_id·recipe_id 컬럼은 조인/뷰로 채운다(PM/DB 영역, 후속).
"""

import json
import logging
import os
import signal
import time

import psycopg2
from psycopg2.extras import Json
from confluent_kafka import Consumer

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s │ %(levelname)-7s │ [Team A sink] %(message)s")
log = logging.getLogger("prediction-sink")

KAFKA_BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://fdc_admin:fdc_pass_2026@localhost:5432/fdc_platform")
CONSUMER_GROUP = "consumer-group-db-sink"
TOPIC_PRED = "fdc.prediction"
TOPIC_ACTUAL = "fdc.actual"

running = True


def _shutdown(signum, frame):
    """SIGINT/SIGTERM graceful shutdown (헌법 6-2)."""
    global running
    log.info("종료 신호 수신(%s) — 정리 후 종료", signum)
    running = False


def connect_db():
    """DB 연결 (실패 시 재시도 — sink 는 예측과 무관하게 살아있어야 함)."""
    while running:
        try:
            conn = psycopg2.connect(DATABASE_URL)
            conn.autocommit = True
            log.info("DB 연결: %s", DATABASE_URL.rsplit("@", 1)[-1])
            return conn
        except Exception as e:
            log.error("DB 연결 실패 → 3초 후 재시도: %s", e)
            time.sleep(3)
    return None


def upsert_prediction(cur, m: dict) -> str:
    """fdc.prediction 1건 → wafer_predictions UPSERT (wafer_id 병합). 반환: 동작 유형."""
    wid = m["wafer_id"]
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
        return "insert"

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
    return "merge"


def update_actual(cur, m: dict) -> str:
    """fdc.actual 1건 → actual_c65·measured_at UPDATE (계약 §1-B)."""
    wid = m["wafer_id"]
    cur.execute(
        """UPDATE wafer_predictions
             SET actual_c65=%s, measured_at=%s
           WHERE id=(SELECT id FROM wafer_predictions WHERE wafer_id=%s ORDER BY id DESC LIMIT 1)""",
        (m.get("actual_c65"), m.get("measured_at"), wid))
    return "actual" if cur.rowcount else "actual_no_row"


def main():
    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    conn = connect_db()
    if conn is None:
        return
    consumer = Consumer({"bootstrap.servers": KAFKA_BOOTSTRAP, "group.id": CONSUMER_GROUP,
                         "auto.offset.reset": "earliest"})
    consumer.subscribe([TOPIC_PRED, TOPIC_ACTUAL])
    log.info("🎧 구독 시작: %s + %s (그룹 %s)", TOPIC_PRED, TOPIC_ACTUAL, CONSUMER_GROUP)

    n_pred = n_actual = 0
    try:
        while running:
            msg = consumer.poll(1.0)
            if msg is None:
                continue
            if msg.error():
                log.error("Kafka 에러: %s", msg.error())
                continue
            try:
                data = json.loads(msg.value().decode("utf-8"))
            except Exception as e:                       # 역직렬화 실패 = 스킵+로그 (헌법 6-2)
                log.warning("메시지 스킵 (역직렬화 실패): %s", e)
                continue
            try:
                with conn.cursor() as cur:
                    if msg.topic() == TOPIC_PRED:
                        act = upsert_prediction(cur, data)
                        n_pred += 1
                        if n_pred % 20 == 0 or act == "skip_no_c65":
                            log.info("💾 prediction %s (%s) | 누적 %d", data.get("wafer_id"), act, n_pred)
                    elif msg.topic() == TOPIC_ACTUAL:
                        act = update_actual(cur, data)
                        n_actual += 1
                        log.info("🧾 actual %s (%s) | 누적 %d", data.get("wafer_id"), act, n_actual)
            except psycopg2.OperationalError as e:       # DB 끊김 → 재연결 (메시지는 재소비됨)
                log.error("DB 오류 → 재연결: %s", e)
                conn = connect_db()
            except Exception as e:
                log.warning("적재 스킵 (wafer=%s): %s", data.get("wafer_id"), e)
    finally:
        consumer.close()
        if conn:
            conn.close()
        log.info("종료 완료 — prediction %d · actual %d 적재", n_pred, n_actual)


if __name__ == "__main__":
    main()
