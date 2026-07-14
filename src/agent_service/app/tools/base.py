"""3조수(tool) 공통 계약 — Protocol + 스텁 표지.

각 tool 은 fdc.alert 하나를 받아 자기 종류의 리포트 1건을 비동기로 반환한다.
파이프라인은 이 계약만 알면 tool 목록을 병렬(asyncio.gather)로 팬아웃할 수 있다 (헌법 1-2).

C4-1 Day2 단계: 실제 LLM/RAG/B-API 미연결. 각 tool 은 mock 리포트를 낸다.
스텁 리포트는 confidence=0.0 + 아래 표지로 "아직 채우지 않았음"을 정직하게 드러낸다
(라이브러리 §0 불확실성 원칙 — 낮은 확신을 숨기지 않는다).
"""

from __future__ import annotations

from typing import Protocol

from ..schemas.alert import AlertModel
from ..schemas.report import OptionReport

# C5-1 에서 실제 근거로 교체되는 스텁 표지 — 이 문자열이 리포트에 남아 있으면 미연결 상태.
STUB_RATIONALE = "[C4-1 Day2 스텁] B 정량 API·RAG 미연결 — 근거 미생성. C5-1에서 채운다."
STUB_UNCERTAINTY = "[스텁] 확신 산출 전 (mock 리포트)."


class AgentTool(Protocol):
    """3조수 tool 계약 — name + 비동기 run(alert) → 리포트 1건."""

    name: str

    async def run(self, alert: AlertModel) -> OptionReport:  # pragma: no cover - 프로토콜 선언
        ...
