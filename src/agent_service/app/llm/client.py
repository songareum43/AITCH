"""LLM 구조화 호출 엔진 — JSON 강제 + 재시도 2회 + fallback (헌법 6-3).

핵심: 스키마를 두 번 적지 않는다. guided_json 은 Pydantic 모델에서 자동 생성
(model_json_schema())해 vLLM 에 넘기고, 같은 모델로 응답을 검증한다(report.py 단일 소스).

C4-2 단계: 실제 백엔드(vLLM) 미연결. LlmBackend Protocol + MockBackend(대본 주입)로
골격·재시도·fallback 경로만 완성한다. C5-1 에서 VllmBackend 를 구현해 갈아끼운다.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Callable, Optional, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from .prompts import build_messages

logger = logging.getLogger(__name__)

M = TypeVar("M", bound=BaseModel)


# --- 백엔드 계약 --------------------------------------------------------------
class LlmBackend(Protocol):
    """LLM 백엔드 계약 — messages 를 받아 문자열 응답 1건을 비동기 반환.

    guided_json: vLLM guided decoding 에 넘길 JSON 스키마(dict). None 이면 강제 없음.
    구현체는 C5-1 의 VllmBackend / 벤치용 OllamaBackend / 테스트용 MockBackend.
    """

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        guided_json: Optional[dict[str, Any]] = None,
        timeout: Optional[float] = None,
    ) -> str: ...


class MockBackend:
    """대본(responses)을 순서대로 돌려주는 테스트/골격용 백엔드.

    responses 원소가 str 이면 그 문자열을, Exception 이면 raise 한다 —
    "첫 응답은 깨진 JSON, 두 번째는 정상" 같은 재시도 시나리오를 재현하기 위함.
    """

    def __init__(self, responses: list[str | Exception]) -> None:
        self._responses = list(responses)
        self.calls: list[list[dict[str, str]]] = []  # 호출별 messages 기록(검증용)
        self.guided: list[Optional[dict[str, Any]]] = []  # 호출별 guided_json 기록

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        guided_json: Optional[dict[str, Any]] = None,
        timeout: Optional[float] = None,
    ) -> str:
        self.calls.append(messages)
        self.guided.append(guided_json)
        if not self._responses:
            raise RuntimeError("MockBackend 대본 소진 — 예상보다 많이 호출됨")
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


# --- JSON 추출 ----------------------------------------------------------------
def _extract_json(raw: str) -> Any:
    """응답 문자열에서 JSON 파싱. 방어적으로 마크다운 코드펜스(```json)를 제거한다.

    guided_json 이 켜지면 펜스는 안 나오지만, ollama/폴백 경로 대비 이중 방어.
    """
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):  # ``` 또는 ```json
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return json.loads(text)


# --- 구조화 호출(재시도 + fallback) -------------------------------------------
async def generate_structured(
    backend: LlmBackend,
    system_prompt: str,
    user_payload: str,
    model_cls: type[M],
    *,
    fallback: Callable[[], M],
    schema_example: str = "",
    retries: int = 2,
    timeout: Optional[float] = None,
) -> M:
    """LLM 을 호출해 model_cls 인스턴스를 반환. 실패 시 재시도, 소진 시 fallback.

    흐름 (헌법 6-3): 최초 1회 + retries 회 = 최대 (retries+1)회 시도.
      각 시도: build_messages → backend.complete(guided_json=스키마) → JSON 파싱 → 모델 검증.
      호출 실패/파싱 실패/검증 실패는 모두 재시도 사유. 재시도는 RETRY_SUFFIX 를 덧붙인다.
      전부 실패하면 fallback() 리포트를 반환한다 — 파이프라인은 죽지 않는다.

    Args:
        backend: LlmBackend 구현.
        system_prompt: 툴별 역할 프롬프트 (§0 공통블록은 build_messages 가 앞에 붙임).
        user_payload: 입력 직렬화 문자열.
        model_cls: 응답을 검증할 Pydantic 리포트 클래스. guided_json 스키마도 여기서 생성.
        fallback: 2회 실패 시 반환할 리포트를 만드는 무인자 콜러블 (§6 — report.make_fallback_report).
        schema_example: 프롬프트에 중복 탑재할 JSON 예시(이중 방어).
        retries: 파싱 재시도 횟수 (params.yaml agent.json_parse_retry, 기본 2).
        timeout: 백엔드 호출 타임아웃(초). None 이면 백엔드 기본.
    """
    guided = model_cls.model_json_schema()
    attempts = retries + 1
    last_error: Optional[Exception] = None

    for i in range(attempts):
        messages = build_messages(
            system_prompt, user_payload, schema_example=schema_example, retry=(i > 0)
        )
        try:
            raw = await backend.complete(messages, guided_json=guided, timeout=timeout)
        except Exception as exc:  # 호출 자체 실패(타임아웃·연결 등) — 재시도 대상
            last_error = exc
            logger.warning(
                "LLM 호출 실패 (%d/%d, %s): %s", i + 1, attempts, model_cls.__name__, exc
            )
            continue
        try:
            data = _extract_json(raw)
            return model_cls.model_validate(data)
        except (json.JSONDecodeError, ValidationError) as exc:
            last_error = exc
            logger.warning(
                "JSON 파싱/검증 실패 (%d/%d, %s): %s",
                i + 1, attempts, model_cls.__name__, exc,
            )
            continue

    logger.error(
        "LLM 구조화 응답 %d회 모두 실패 → fallback (%s). last_error=%s",
        attempts, model_cls.__name__, last_error,
    )
    return fallback()
