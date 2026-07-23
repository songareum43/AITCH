"""Agent Service 엔트리포인트 — C4-1 관통 실행 (alert → 3조수 리포트).

    python -m agent_service.app.run

스위치(app/config.py):
- AGENT_SOURCE_MODE=replay(기본) → fixtures 30건 재생. =kafka → (C4-1 이후) 실제 구독.
- AGENT_API_MODE / AGENT_LLM_MODE 는 tool 스텁 단계에선 미사용(로그만). C5-1에서 연결.

이 단계 완료선: "alert 1건 → 리포트 3건"(게이트 통과 건). 실제 근거·수치는 C5-1.
"""

from __future__ import annotations

import asyncio
import logging

from .config import Settings, SourceMode, load_settings
from .pipeline import handle_alert
from .source import iter_replay_alerts

logger = logging.getLogger(__name__)


async def run_replay(settings: Settings) -> dict[str, int]:
    """fixtures 를 재생하며 각 alert 를 파이프라인에 통과. 집계 요약을 반환."""
    parsed = gate_open = reports_total = 0
    for alert in iter_replay_alerts():
        parsed += 1
        reports = await handle_alert(alert, settings)
        if reports:
            gate_open += 1
            reports_total += len(reports)
    summary = {"parsed": parsed, "gate_open": gate_open, "reports": reports_total}
    logger.info(
        "replay done: parsed=%d, gate_open=%d, reports=%d",
        parsed,
        gate_open,
        reports_total,
    )
    return summary


def main() -> None:
    """엔트리포인트 — 스위치를 읽어 소스를 고르고 파이프라인을 돌린다."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s | %(message)s",
    )
    settings = load_settings()
    logger.info(
        "start: source=%s api=%s llm=%s",
        settings.source_mode.value,
        settings.api_mode.value,
        settings.llm_mode.value,
    )

    if settings.source_mode is SourceMode.KAFKA:
        raise NotImplementedError(
            "kafka 소스는 C4-1 이후 구현 — 현재는 AGENT_SOURCE_MODE=replay 만 지원."
        )

    asyncio.run(run_replay(settings))


if __name__ == "__main__":
    main()
