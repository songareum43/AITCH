"""C4-1 관통 파이프라인 — alert 1건 → 게이트 → 3조수 병렬 팬아웃 → 리포트 3건.

흐름 (아키텍처 다이어그램 §1):
    AlertModel(파싱 완료) → context_score 게이트(B7) → asyncio 병렬 팬아웃 → OptionReport 3건

경계:
- **파싱(AlertModel)·소스(replay/kafka)는 이 모듈 밖** (schemas/·source.py). 여기는 "게이트+팬아웃"만.
- 게이트 임계값은 config/params.yaml `spc.context_score_agent_min`(B7) 이 단일 소스(헌법 6-1).
  AlertModel.agent_gate_open 은 계약 명문(31) 기본값일 뿐 — 운영 판정은 여기서 config 로 한다.
- 승인 게이트(interrupt)는 이 단계에 없다. Supervisor 통합 뒤 한 곳(헌법 1-4) — C5.
"""

from __future__ import annotations

import asyncio
import logging

from .config import Settings
from .llm.client import LlmBackend
from .llm.factory import make_backend
from .schemas.alert import AlertModel
from .schemas.report import OptionReport
from .tools import TOOLS, AgentTool

logger = logging.getLogger(__name__)


def gate_open(alert: AlertModel, settings: Settings) -> bool:
    """context_score 게이트 — B7 미만은 Agent 미가동(기록만). 임계값은 config 정본."""
    threshold = int(settings.require("spc.context_score_agent_min"))
    return alert.context_score >= threshold


def _load_knob_map() -> list[dict] | None:
    """Qdrant 에서 손잡이 매핑표(tuning_axis 5장)를 1회 조회 (1-2).

    Qdrant 미기동·조회 실패 시 None 반환 + 경고 — 파이프라인은 죽지 않는다(헌법 6-3).
    knob_map 이 None 이면 LLM 은 손잡이를 확정하지 못하고 정직하게 그 부재를 반영한다.
    """
    try:
        from src.agent_service.vectordb import fetch_knob_map, get_qdrant_client

        return fetch_knob_map(get_qdrant_client())
    except Exception as exc:  # Qdrant 연결/조회 실패 — 무중단
        logger.warning("knob_map 조회 실패 — knob_map 없이 진행 (%s)", exc)
        return None


def _tool_kwargs(tool: AgentTool, knob_map: list[dict] | None) -> dict:
    """tool 별 추가 재료 선택 — recipe 만 knob_map(1-2)을 받는다. 나머지는 빈 kwargs.

    재료가 특정 tool 에만 필요할 때 계약(run 시그니처)을 모든 tool 에 퍼뜨리지 않으려는 것.
    recipe.run 은 knob_map 을 keyword-only 로 받으므로 안 넘기는 tool 은 영향 없다.
    """
    if tool.name == "recipe":
        return {"knob_map": knob_map}
    return {}


async def fan_out(
    alert: AlertModel,
    backend: LlmBackend,
    settings: Settings,
    tools: tuple[AgentTool, ...] = TOOLS,
    *,
    knob_map: list[dict] | None = None,
) -> list[OptionReport]:
    """3조수를 asyncio 로 병렬 실행해 리포트 리스트를 모은다 (헌법 1-2 병렬).

    backend·settings 를 각 tool 에 주입한다(의존성 주입) — tool 은 어느 엔진인지 모른다.
    knob_map(1-2)은 recipe 만 소비 — _tool_kwargs 로 대상 tool 에만 전달한다.
    """
    reports = await asyncio.gather(
        *(tool.run(alert, backend, settings, **_tool_kwargs(tool, knob_map)) for tool in tools)
    )
    return list(reports)


async def handle_alert(
    alert: AlertModel,
    settings: Settings,
    tools: tuple[AgentTool, ...] = TOOLS,
    backend: LlmBackend | None = None,
    knob_map: list[dict] | None = None,
) -> list[OptionReport]:
    """알람 1건 처리 — 게이트 통과 시에만 팬아웃. 미통과면 빈 리스트(기록만).

    Args:
        backend: 주입할 LLM 백엔드. None 이면 게이트 통과 후 settings 로 생성한다
            (게이트 미통과 시엔 만들지 않는다 — 미가동인데 엔드포인트를 요구하면 안 되므로).
        knob_map: 손잡이 매핑표(1-2). None 이면 게이트 통과 후 Qdrant 에서 1회 조회한다
            (게이트 미통과 시엔 조회하지 않는다 — backend 와 같은 지연 준비 원칙). 테스트는 주입.

    Returns: 리포트 리스트. 게이트 미통과 → [] (LLM 미가동, B7).
    """
    if not gate_open(alert, settings):
        logger.info(
            "gate closed: alert=%s score=%d < B7 — 기록만(Agent 미가동)",
            alert.alert_id,
            alert.context_score,
        )
        return []

    if backend is None:
        backend = make_backend(settings)
    if knob_map is None:
        knob_map = _load_knob_map()
    reports = await fan_out(alert, backend, settings, tools, knob_map=knob_map)
    logger.info(
        "fan-out done: alert=%s score=%d → %d reports (%s)",
        alert.alert_id,
        alert.context_score,
        len(reports),
        ", ".join(r.option_type for r in reports),
    )
    return reports
