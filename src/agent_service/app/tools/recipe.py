"""🎛️ 레시피 조수 (tool ①) — 공정 조건 이탈 → 레시피 튜닝안 리포트.

정본: docs/Agent_프롬프트_라이브러리_v1.md §1.
입력 재료(C5-1 연결 예정): B 튜닝 API · knob_map · Process Knowledge RAG · Historical Case.

C4-1 Day2: mock 리포트만 반환 (LLM/RAG 미연결).
"""

from __future__ import annotations

import asyncio
import logging

from ..schemas.alert import AlertModel
from ..schemas.report import RCP_PREFIX, RecipeOption, make_report_id
from .base import STUB_RATIONALE, STUB_UNCERTAINTY

logger = logging.getLogger(__name__)

name = "recipe"


async def run(alert: AlertModel) -> RecipeOption:
    """레시피 튜닝안 리포트 1건 생성 (Day2 스텁)."""
    await asyncio.sleep(0)  # C5-1: 실제 LLM 호출 자리 (자리표시 — 병렬 팬아웃 계약 확정용)
    report = RecipeOption(
        report_id=make_report_id(RCP_PREFIX, alert),
        confidence=0.0,
        rationale=STUB_RATIONALE,
        uncertainty=STUB_UNCERTAINTY,
    )
    logger.debug("recipe stub report: %s (alert %s)", report.report_id, alert.alert_id)
    return report
