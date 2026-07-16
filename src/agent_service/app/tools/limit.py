"""📏 실력치 조수 (tool ②) — 기준선 노후 → 실력치(관리한계) 재설정안 리포트.

정본: docs/Agent_프롬프트_라이브러리_v1.md §2.
입력 재료(C5-1 연결 예정): B4-3 재산정 API · Postgres Limit Log · Historical Case.

C4-1 Day2: mock 리포트만 반환. **무승인 실력치 변경은 절대 금지(헌법 1-1)** — 이 tool 은
재설정'안'(리포트)만 생성하며 적용(fdc.correction 발행)은 승인 게이트 통과 후에만 일어난다.
"""

from __future__ import annotations

import asyncio
import logging

from ..config import Settings
from ..llm.client import LlmBackend
from ..schemas.alert import AlertModel
from ..schemas.report import LIM_PREFIX, LimitOption, make_report_id
from .base import STUB_RATIONALE, STUB_UNCERTAINTY

logger = logging.getLogger(__name__)

name = "limit"


async def run(alert: AlertModel, backend: LlmBackend, settings: Settings) -> LimitOption:
    """실력치 재설정안 리포트 1건 생성 (아직 스텁).

    C5-1 은 레시피(§1)가 범위 — 이 tool 의 실연결(B4-3 재산정 API + LLM 서술)은 recipe.py 가
    확립한 패턴을 복제해 후속 진행한다. 지금은 계약(backend·settings 주입)만 맞춘다.
    """
    await asyncio.sleep(0)  # 후속: B4-3 재산정 API + generate_structured 자리
    report = LimitOption(
        report_id=make_report_id(LIM_PREFIX, alert),
        confidence=0.0,
        rationale=STUB_RATIONALE,
        uncertainty=STUB_UNCERTAINTY,
    )
    logger.debug("limit stub report: %s (alert %s)", report.report_id, alert.alert_id)
    return report
