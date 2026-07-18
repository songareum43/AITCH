"""🎛️ 레시피 조수 (tool ①) — 공정 조건 이탈 → 원인 후보 + 레시피 튜닝안 리포트.

정본: docs/Agent_프롬프트_라이브러리_v1.md §1 (역할 프롬프트·출력 스키마).
C5-1 = "Root Cause Analysis + Recipe Tuning 리포트 조립" (일정표) — 완료 조건: 원인 후보+튜닝안+근거.

경계 (헌법 1-1 / 라이브러리 §1):
- **수치는 B5-4 튜닝 API 가 유일한 소스**다. LLM 은 인용만 하고 delta 를 재계산하지 않는다.
  B5-4(7/31) 전까지는 인터페이스 스텁으로 선행한다 — 일정표 C5-1 명시.
- 이 tool 은 튜닝'안'(리포트)만 만든다. 적용(fdc.correction 발행)은 승인 게이트 통과 후에만.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from ..config import Settings
from ..llm.client import LlmBackend, generate_structured
from ..schemas.alert import AlertModel
from ..schemas.report import RCP_PREFIX, RecipeOption, make_fallback_report, make_report_id

logger = logging.getLogger(__name__)

name = "recipe"

# --- 역할 프롬프트 (라이브러리 §1 — 문서가 단일 소스, 개정 시 문서 먼저) ------------
SYSTEM_PROMPT = """[역할] 공정 조건 이탈에 대한 레시피 튜닝안 리포트를 작성한다.

[입력]
- alert: fdc.alert 원문 (violations, tttm, context_score, prediction_context)
- tuning: B 정량 엔진 산출 (parameter_id, value_current, value_proposed, delta_pct, 감도 통계) ← 수치의 유일한 소스
- knob_map: 손잡이 매핑 테이블 (SHAP 축 → 조정 가능 파라미터, 근거 문헌 포함)
- kb_hits: Process Knowledge 검색 결과 (문서 스니펫 + doc_id)
- cases: 유사 사례 검색 결과 (case_id, similarity, 조치, is_success)

[작성 규칙]
1. 튜닝 수치는 tuning 입력을 그대로 인용한다. delta를 재계산하거나 "조금 더" 같은 조정을 하지 않는다.
2. |delta_pct| > 3.0(D6)이면 튜닝안을 내지 말고 escalate_reason에 사유를 쓴다 — 상한 초과 제안은 금지.
3. 근거(rationale)는 3층으로 쓴다: ① 어떤 위반 패턴이(SPC) ② 어떤 물리 축을 가리키고(SHAP+KB) ③ 과거에 무엇이 통했나(CASE).
4. SHAP 상위 센서가 knob_map에 없으면(예: C12·C17) 그 센서로는 튜닝안을 만들지 않는다 — 레짐 신호로 명시하고 hypothesis를 regime_signal로 준다.
5. 이 레시피 튜닝은 "크기를 한 번에 맞추는 시스템"이 아니라 보수 스텝→검증→재조정 루프다(F16). expected_effect에 "1스텝 기대 효과"로 서술하고 단정하지 않는다.
6. tuning 이 null 이면 튜닝 수치를 창작하지 말고 hypothesis=insufficient_evidence + escalate_reason 에 사유를 쓴다.

[JSON 스키마로만 응답]"""

# 프롬프트에 중복 탑재할 JSON 예시 (헌법 6-3 이중 방어 — guided_json 과 별개).
SCHEMA_EXAMPLE = """{
  "report_id": "RCP-20260713-SIMCH3-001",
  "option_type": "recipe_option",
  "recipe_id": "C6_0",
  "step": 4,
  "parameter_id": "C4",
  "parameter_name": "Gas_Set_A",
  "value_current": 40.0,
  "value_proposed": 39.2,
  "delta_pct": -2.0,
  "shap_basis": [{"sensor": "C15", "contribution": 0.44, "direction": "high"}],
  "expected_effect": "1스텝 기대: predicted_c65 하향 (감도 통계 기준, 검증 루프 전제) [MODEL]",
  "rationale": "① N3 추세 위반이 가스 계열에서 시작 [SPC] ② SHAP 상위 축이 가스 유량 — knob_map상 손잡이는 C4 [KB:PK-013] ③ 유사 사례 2건에서 동일 방향 소폭 튜닝으로 개선 [CASE-0182]",
  "hypothesis": "process_condition_shift",
  "escalate_reason": null,
  "evidence_cards": [],
  "confidence": 0.78,
  "uncertainty": "감도 통계의 표본이 정착 구간 한정 — 과도 구간 거동은 미보증"
}"""


# ⚠️ B5-4(Recipe 정량 엔진, 7/31) 합의 전 **잠정 인터페이스 스텁** -------------------
# 일정표 C5-1("B5-4 전이면 인터페이스 스텁으로 선행") + 완충규칙 8("고정 delta 최소 시연") 근거.
# B5-4 확정 시 이 함수 하나만 실 API 호출로 교체한다 — tool 로직·프롬프트·payload 형은 불변.
# 값의 유일한 소스는 B(수치 창작 금지 §0)이므로, 스텁도 delta 를 지어내지 않고
#   alert 의 실측(current_value)에서 D6 상한(±3%) 내 소폭으로 역산한다(=B 감도 산출 대역).
_STUB_TUNING_DELTA_PCT = -2.0  # B5-4 대역 고정 delta (D6 ±3% 이내). B 확정 시 감도 통계로 대체.


def _stub_tuning_api(alert: AlertModel) -> dict[str, Any] | None:
    """[잠정] B5-4 튜닝 정량 API 대역 — SHAP 상위 중 위반 센서 1건의 소폭 튜닝안을 만든다.

    ⚠️ **계약 상태: C 단독 초안 — B 미대조.** 반환 dict 의 필드/타입은 프롬프트 §1 [입력]
    tuning 명세(parameter_id·value_current·value_proposed·delta_pct·감도통계)를 그대로 따른
    것이나, 이 스키마는 프롬프트 라이브러리 초안 이후 **B5-4 담당(B)과 실제 요청/응답 모양을
    맞춰본 적이 없다**(B 진행 지연). B 확정 시 필드명이 달라질 수 있으므로:
      · tuning dict 필드를 참조하는 코드는 이 스텁이 유일 계약 소스임을 전제하지 말 것.
      · B 확정 시 이 함수 하나만 실 API 로 교체 → 필드 매핑 차이는 여기서 흡수한다.
    위반이 없으면 None → 프롬프트 규칙 6(tuning null → insufficient_evidence)이 발동한다.
    """
    if not alert.violations:
        return None
    v = alert.violations[0]  # 대표 위반 센서 (B 는 SHAP 감도로 선정 — 스텁은 첫 위반)
    current = v.current_value
    proposed = round(current * (1 + _STUB_TUNING_DELTA_PCT / 100.0), 4)
    return {
        "parameter_id": v.sensor,  # 조정 손잡이 후보 — knob_map(1-2) 통과 여부는 LLM 이 규칙4로 판정
        "value_current": current,
        "value_proposed": proposed,
        "delta_pct": _STUB_TUNING_DELTA_PCT,
        "sensitivity": {  # 감도 통계 — B5-4 산출 대역(스텁 표지)
            "basis": "stub",
            "note": "⚠️B5-4 합의 전 잠정값 — 감도 통계 미산출",
            "sample_window": "settled_only",
        },
        "_provisional": True,  # B5-4 실 API 로 교체되면 사라지는 스텁 도장
    }


# --- 1-3: 검색어 빌더 (순수 함수 — alert 만으로 구성, Qdrant 불필요) -----------------
# 실측(2026-07-18)으로 컬렉션별 최적 검색어가 갈렸다:
#   · process_knowledge(지식): 짧고 정확 — 룰·서술을 넣으면 노이즈로 엉뚱한 센서가 뜬다.
#   · historical_case(사례): 룰+패턴 서술 포함 — 같은 Nelson 룰·같은 드리프트 사례를 정확 매칭.
def _violation_terms(alert: AlertModel) -> tuple[str, str, str, str]:
    """대표 위반에서 검색어 재료를 뽑는다 (센서·표시명·룰·서술). 위반 0건이면 빈 문자열."""
    if not alert.violations:
        return "", "", "", ""
    v = alert.violations[0]
    return v.sensor, (v.sensor_name or ""), (v.rule_id or ""), (v.description or "")


def build_kb_query(alert: AlertModel) -> str:
    """Process Knowledge 검색어 — 센서 중심 짧게(실측: 서술 넣으면 품질 하락)."""
    sensor, name, _rule, _desc = _violation_terms(alert)
    return " ".join(t for t in (sensor, name) if t).strip()


def build_case_query(alert: AlertModel) -> str:
    """historical_case 검색어 — 룰+패턴 서술 포함(실측: 같은 룰·드리프트 사례 정확 매칭)."""
    sensor, name, rule, desc = _violation_terms(alert)
    return " ".join(t for t in (sensor, name, rule, desc) if t).strip()


def build_payload(
    alert: AlertModel,
    *,
    tuning: dict[str, Any] | None = None,
    knob_map: dict[str, Any] | None = None,
    kb_hits: list[dict[str, Any]] | None = None,
    cases: list[dict[str, Any]] | None = None,
) -> str:
    """LLM 입력(user 메시지) 직렬화 — 라이브러리 §1 [입력] 항목 순서 그대로.

    재료가 없으면 None/[] 로 명시한다. "없음"을 숨기지 않아야 §0 불확실성 원칙대로
    모델이 "유사 사례 없음"·insufficient_evidence 로 정직하게 반응한다.
    """
    return json.dumps(
        {
            "alert": alert.model_dump(mode="json"),
            "tuning": tuning,
            "knob_map": knob_map,
            "kb_hits": kb_hits or [],
            "cases": cases or [],
        },
        ensure_ascii=False,
    )


# --- 2단계: delta 상한(D6) 가드 — LLM 응답을 코드가 검문 (헌법 1-1) -------------------
# 프롬프트 규칙2가 "3% 초과 튜닝 금지"를 지시하지만, LLM 이 어길 수 있으므로 코드로 강제한다.
# 상한 초과 튜닝안이 승인 큐로 흘러가면 설비가 상한 넘게 바뀔 수 있어 — LLM 선의에 맡기지 않는다.
def enforce_delta_guard(report: RecipeOption, max_pct: float) -> RecipeOption:
    """|delta_pct| > D6 상한이면 튜닝안을 강등한다: 수치 필드 제거 + escalate_reason 기입.

    이미 LLM 이 규칙2를 지켜 escalate 했거나 튜닝안이 없으면(delta_pct=None) 그대로 둔다.
    강등 시 튜닝 수치(value_proposed·parameter_id 등)를 지워 승인 큐로 새지 않게 하고,
    hypothesis 는 손대지 않는다(원인 후보 판단은 LLM 소관 — 가드는 '적용 가능 여부'만 판정).
    """
    d = report.delta_pct
    if d is None or abs(d) <= max_pct:
        return report  # 튜닝안 없음 또는 상한 내 — 통과
    reason = (
        f"1스텝 상한 초과(|delta|={abs(d):.2f}% > D6 {max_pct:.1f}%) — 분할 스텝 또는 "
        f"에스컬레이션 필요. 상한 초과 튜닝안은 자동 적용 금지(헌법 1-1)."
    )
    # 기존 escalate_reason 이 있으면 보존하며 병기(LLM 이 다른 사유를 이미 썼을 수 있음).
    merged = reason if not report.escalate_reason else f"{report.escalate_reason} / {reason}"
    logger.warning(
        "delta 가드 강등: report=%s |delta|=%.2f%% > %.1f%% — 튜닝안 제거·에스컬레이션",
        report.report_id, abs(d), max_pct,
    )
    return report.model_copy(update={
        "value_proposed": None,   # 상한 초과 제안은 지운다 — 승인 큐로 새지 않게
        "delta_pct": None,
        "expected_effect": None,
        "escalate_reason": merged,
    })


async def run(
    alert: AlertModel,
    backend: LlmBackend,
    settings: Settings,
    *,
    knob_map: list[dict[str, Any]] | None = None,
    kb_hits: list[dict[str, Any]] | None = None,
    cases: list[dict[str, Any]] | None = None,
) -> RecipeOption:
    """레시피 튜닝안 리포트 1건 생성 — LLM 실호출 (재시도·fallback 은 generate_structured 소관).

    Args:
        alert: 게이트를 통과한 fdc.alert.
        backend: 주입된 LLM 백엔드 (테스트=MockBackend / 운영=VllmBackend).
        settings: 재시도 예산·생성 파라미터의 config 정본.
        knob_map: SHAP 축→손잡이 매핑표(1-2). pipeline 이 Qdrant 에서 조회해 주입한다.
            None 이면 규칙4 판정 근거 없음 → LLM 은 튜닝 손잡이를 확정하지 못한다(정직).
        kb_hits: Process Knowledge 검색 결과(1-3, 근거 ②). pipeline 이 검색해 주입.
        cases: historical_case 검색 결과(1-3, 근거 ③). None/[] 이면 규칙 "유사 사례 없음".
    """
    # 1-1: B5-4 튜닝 API 대역 스텁으로 tuning 수치를 채운다(⚠️합의 전 잠정).
    # 1-2: knob_map(손잡이 번역표)을 실어 규칙4(손잡이 검증)를 LLM 이 판정하게 한다.
    # 1-3: kb_hits(근거②)·cases(근거③) — pipeline 이 컬렉션별 검색어로 조회해 주입한다.
    tuning = _stub_tuning_api(alert)
    payload = build_payload(
        alert, tuning=tuning, knob_map=knob_map, kb_hits=kb_hits, cases=cases
    )

    report = await generate_structured(
        backend,
        SYSTEM_PROMPT,
        payload,
        RecipeOption,
        fallback=lambda: make_fallback_report(RecipeOption, alert),
        schema_example=SCHEMA_EXAMPLE,
        parse_retries=int(settings.require("agent.json_parse_retry")),
        call_retries=int(settings.require("llm.call_retry")),
    )

    # report_id 는 LLM 이 정할 값이 아니다 — 예시를 그대로 베끼는 것이 실측됨(2026-07-16 스모크).
    # 네이밍 규칙(6-4)·결정성은 우리 소관이므로 무조건 덮어쓴다.
    report = report.model_copy(update={"report_id": make_report_id(RCP_PREFIX, alert)})

    # 2단계: delta 상한(D6) 코드 강제 — LLM 이 규칙2를 어겨도 상한 초과 튜닝안은 승인 큐로 못 간다.
    report = enforce_delta_guard(report, float(settings.require("agent.recipe_delta_max_pct")))

    logger.debug(
        "recipe report: %s (alert %s, hypothesis=%s, conf=%.2f)",
        report.report_id,
        alert.alert_id,
        report.hypothesis,
        report.confidence,
    )
    return report
