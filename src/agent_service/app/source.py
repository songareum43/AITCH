"""alert 입력 소스 — replay(fixtures 재생) / kafka(fdc.alert 실구독) 스위치.

헌법 6-2 (Consumer 무중단): 역직렬화·검증 실패 메시지는 **스킵 + 로그**하고 다음으로 넘어간다.
전체 파이프라인이 손상 메시지 1건에 죽지 않아야 한다. (파손 fixture 30_edge_BROKEN 이 이 경로를 탄다.)

replay 모드: fixtures/alerts/*.json 을 파일명 정렬 순으로 재생.
kafka  모드: fdc.alert 토픽을 confluent_kafka 로 구독 (그루퍼와 같은 라이브러리 — 브로커 설정
             일관). 낱개 alert 는 그루퍼(orchestrator)가 Incident 로 묶으므로, 여기서는 파싱된
             AlertModel 만 방출하고 그루핑은 소비 루프(run.py)가 담당한다(헌법 1-4·§4 경계).
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .config import FIXTURES_DIR
from .schemas.alert import AlertModel

logger = logging.getLogger(__name__)

# fdc.alert 단일 경보 채널(헌법 1-2). consumer group 은 그루퍼(consumer-group-*)와 **달라야**
# 한다 — 같은 토픽을 독립 소비(각자 오프셋)하기 위함. 6-4 네이밍(consumer-group-<역할>).
KAFKA_TOPIC_ALERT = os.environ.get("KAFKA_TOPIC_ALERT", "fdc.alert")
KAFKA_CONSUMER_GROUP = os.environ.get("KAFKA_CONSUMER_GROUP", "consumer-group-agent-service")
KAFKA_BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")


def _parse_or_skip(raw_text: str, source_label: str) -> AlertModel | None:
    """원문 1건을 AlertModel 로 파싱. 실패(JSON/스키마)면 스킵+로그 후 None (헌법 6-2)."""
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        logger.warning("skip malformed alert (JSON decode) %s: %s", source_label, exc)
        return None
    try:
        return AlertModel.model_validate(payload)
    except ValidationError as exc:
        # 손상/계약위반 메시지 — 스킵하고 다음으로 (파이프라인 무중단)
        logger.warning(
            "skip invalid alert (schema) %s: %d error(s)",
            source_label,
            exc.error_count(),
        )
        return None


def iter_replay_alerts(fixtures_dir: Path = FIXTURES_DIR) -> Iterator[AlertModel]:
    """fixtures/alerts/*.json 을 파일명 순으로 재생하며 파싱된 AlertModel 만 방출.

    손상 메시지는 걸러진다(6-2) — 30건 중 정상 29건만 yield.
    """
    for path in sorted(fixtures_dir.glob("*.json")):
        alert = _parse_or_skip(path.read_text(encoding="utf-8"), path.name)
        if alert is not None:
            yield alert


def make_kafka_consumer():
    """fdc.alert 구독용 confluent_kafka Consumer. 지연 import — kafka 모드에서만 필요."""
    from confluent_kafka import Consumer  # 지연 import (replay 모드는 미설치여도 됨)

    consumer = Consumer({
        "bootstrap.servers": KAFKA_BOOTSTRAP,
        "group.id": KAFKA_CONSUMER_GROUP,
        "auto.offset.reset": "earliest",
        # at-least-once — 처리 완료 후 수동 커밋(오프셋 전진). fdc.alert 유실 방지(1-2).
        # 재전달돼도 그루퍼가 alert_id UNIQUE 로 idempotent 스킵하므로 안전.
        "enable.auto.commit": False,
    })
    return consumer


def iter_kafka_alerts(consumer, *, poll_timeout: float = 1.0, should_stop=lambda: False
                      ) -> Iterator[tuple[AlertModel, Any]]:
    """fdc.alert 을 구독하며 (파싱된 AlertModel, 원본 msg) 를 방출한다.

    replay 와 달리 **원본 msg 도 함께** 준다 — 호출자(run.py)가 처리 완료 후 그 msg 로
    수동 오프셋 커밋을 해야 하기 때문(at-least-once). 손상 메시지(JSON/스키마 실패)는 스킵+로그
    하되, **그래도 msg 는 방출하지 않고 여기서 커밋 대상만 넘긴다** — poison 이 파티션을 막지
    않도록. 커밋 자체는 성공/스킵 무관하게 호출자가 매 msg 후 수행한다.

    graceful shutdown: should_stop() 이 True 를 반환하면 루프를 끝낸다(6-2).
    """
    consumer.subscribe([KAFKA_TOPIC_ALERT])
    logger.info("구독 시작: %s (group=%s, bootstrap=%s)",
                KAFKA_TOPIC_ALERT, KAFKA_CONSUMER_GROUP, KAFKA_BOOTSTRAP)
    while not should_stop():
        msg = consumer.poll(poll_timeout)
        if msg is None:
            continue
        if msg.error():
            logger.error("Kafka 에러: %s", msg.error())
            continue
        try:
            raw = msg.value().decode("utf-8")
        except (UnicodeDecodeError, AttributeError) as exc:
            logger.warning("skip malformed alert (decode): %s", exc)
            yield None, msg  # 커밋 대상만 넘김 (poison 파티션 방지 — 호출자가 오프셋 전진)
            continue
        alert = _parse_or_skip(raw, f"offset={msg.offset()}")
        yield alert, msg  # alert=None(손상)이어도 msg 는 넘겨 커밋되게 한다
