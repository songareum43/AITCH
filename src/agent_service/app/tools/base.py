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

# --- §5 Evidence Card 규칙 (라이브러리 §5 — 3 tool 공통) --------------------------
# ⚠️ 2026-07-20 실측: 이 블록이 **없어서** LLM 이 카드를 즉흥 형식으로 만들었다.
#    guided_json 스키마에 EvidenceCard 구조는 있었지만 "어떻게 묶느냐"는 지시가 없었고,
#    모델은 **출처마다 카드 1장**({"type":"manual","content":...})으로 쪼갰다 — §5 의도와 반대.
#    그 결과 리포트 3건 중 1건꼴(16%)로 검증 실패 → fallback 사망.
#    카드는 tool 3종이 공유하는 §5 규격이므로 프롬프트도 한 곳에서 관리한다.
EVIDENCE_CARD_RULES = """
[근거 카드(evidence_cards) 규칙 — §5]
1. **카드 1장 = 주장(claim) 1개**다. 출처마다 카드를 쪼개지 마라 —
   하나의 주장을 여러 출처가 함께 떠받치는 구조다.
   (SPC 카드 / 매뉴얼 카드 / 사례 카드로 나누는 것은 틀린 해석이다.)
2. 각 카드는 반드시 다음 5개를 모두 채운다:
   card_id · claim · evidence[] · counter_evidence · uncertainty
3. evidence 는 2~4개, **서로 다른 source_type 최소 2종**(spc/model/kb/case).
   각 항목은 {source_type, ref, snippet} 세 칸을 모두 채운다.
4. ref 는 **실존 ID만** (ALERT-… / CASE-… / MAN-… / doc_id). 창작 금지.
5. counter_evidence 는 **claim 을 흔드는 사실**이다. 눈에 띄는 반증이 없더라도
   "반증 없음"류의 상투구로 채우지 말고, **이 claim 이 틀리려면 무엇이 사실이어야 하는지**를
   구체적으로 쓴다 (반증 조건). 예: "직전 PM 이 이 창에 포함됐다면 추세는 노후가 아니라 회복이다."
   불확실성 서술은 counter_evidence 가 아니라 uncertainty 칸에 쓴다.
6. 근거가 부족해 출처 2종을 못 채우면 **카드를 억지로 만들지 말고 evidence_cards 를 []로 둔다.**
   부실한 카드보다 없는 편이 낫다 — 근거 서술은 rationale 에 이미 실려 있다.

예시(형태 참고):
{"card_id":"EC-LIM-20260713-SIMCH3-001-1",
 "claim":"C11 상승은 기준선 노후이지 장비 이상이 아니다",
 "evidence":[{"source_type":"spc","ref":"ALERT-20260713-SIMCH3-0412","snippet":"N3 추세 위반, 급변 없음"},
             {"source_type":"case","ref":"CASE-0077","snippet":"동일 패턴 재설정 후 재발 없음"}],
 "counter_evidence":"이동 속도 과거 대비 1.4배 — 열화 전조 가능성 [SPC]",
 "uncertainty":"PM 직후 데이터가 재산정 창에 일부 포함"}
"""
