"""alert 입력 소스 — replay(fixtures 재생) 우선, kafka 는 스위치로 나중.

헌법 6-2 (Consumer 무중단): 역직렬화·검증 실패 메시지는 **스킵 + 로그**하고 다음으로 넘어간다.
전체 파이프라인이 손상 메시지 1건에 죽지 않아야 한다. (파손 fixture 30_edge_BROKEN 이 이 경로를 탄다.)

replay 모드: fixtures/alerts/*.json 을 파일명 정렬 순으로 재생.
kafka 모드: C4-1 이후 실제 aiokafka consumer 로 교체 (스위치 AGENT_SOURCE_MODE=kafka).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from pathlib import Path

from pydantic import ValidationError

from .config import FIXTURES_DIR
from .schemas.alert import AlertModel

logger = logging.getLogger(__name__)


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
