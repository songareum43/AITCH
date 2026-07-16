"""3조수(tool) 공통 계약 — Protocol + 스텁 표지.

각 tool 은 fdc.alert 하나 + LLM 백엔드 + settings 를 받아 자기 리포트 1건을 비동기로 반환한다.
파이프라인은 이 계약만 알면 tool 목록을 병렬(asyncio.gather)로 팬아웃할 수 있다 (헌법 1-2).

**의존성 주입 (C5-1)**: backend·settings 는 tool 이 스스로 만들지 않고 파이프라인이 넣어준다.
같은 tool 코드가 테스트에선 MockBackend 로, 운영에선 VllmBackend 로 돈다 (llm/factory.make_backend).
tool 은 "어느 엔진인지" 모른다 — 그게 경계다.

스텁 리포트는 confidence=0.0 + 아래 표지로 "아직 채우지 않았음"을 정직하게 드러낸다
(라이브러리 §0 불확실성 원칙 — 낮은 확신을 숨기지 않는다).
"""

from __future__ import annotations

from typing import Protocol

from ..config import Settings
from ..llm.client import LlmBackend
from ..schemas.alert import AlertModel
from ..schemas.report import OptionReport

# 아직 실연결 안 된 tool 의 표지 — 이 문자열이 리포트에 남아 있으면 미연결 상태.
STUB_RATIONALE = "[C4-1 Day2 스텁] B 정량 API·RAG 미연결 — 근거 미생성. C5-1에서 채운다."
STUB_UNCERTAINTY = "[스텁] 확신 산출 전 (mock 리포트)."


class AgentTool(Protocol):
    """3조수 tool 계약 — name + 비동기 run(alert, backend, settings) → 리포트 1건."""

    name: str

    async def run(  # pragma: no cover - 프로토콜 선언
        self, alert: AlertModel, backend: LlmBackend, settings: Settings
    ) -> OptionReport: ...
