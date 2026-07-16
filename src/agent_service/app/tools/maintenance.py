"""🔧 정비 조수 (tool ③) — 장비 이상 가능성 → 정비 조치안 리포트.

정본: docs/Agent_프롬프트_라이브러리_v1.md §3.
입력 재료(C5-1 연결 예정): Error Manual RAG · Historical Case · chamber_context.
(정비 조수만 Postgres 로그 없음 — 아키텍처 다이어그램 §2.)

C4-1 Day2: mock 리포트만 반환. wafer SCRAP 은 예측초과+anomaly 이중확인 없이 단정 금지(§3-3).
"""

from __future__ import annotations

import asyncio
import logging

from ..config import Settings
from ..llm.client import LlmBackend
from ..schemas.alert import AlertModel
from ..schemas.report import MNT_PREFIX, ManualOption, make_report_id
from .base import STUB_RATIONALE, STUB_UNCERTAINTY

logger = logging.getLogger(__name__)

name = "maintenance"


async def run(alert: AlertModel, backend: LlmBackend, settings: Settings) -> ManualOption:
    """정비 조치안 리포트 1건 생성 (아직 스텁).

    C5-1 은 레시피(§1)가 범위 — 이 tool 의 실연결(Error Manual RAG + LLM 서술)은 recipe.py 가
    확립한 패턴을 복제해 후속 진행한다. 지금은 계약(backend·settings 주입)만 맞춘다.
    """
    await asyncio.sleep(0)  # 후속: Error Manual RAG + generate_structured 자리
    report = ManualOption(
        report_id=make_report_id(MNT_PREFIX, alert),
        confidence=0.0,
        rationale=STUB_RATIONALE,
        uncertainty=STUB_UNCERTAINTY,
    )
    logger.debug("maintenance stub report: %s (alert %s)", report.report_id, alert.alert_id)
    return report
