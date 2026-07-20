"""📏 실력치 조수 (tool ②) — 기준선 노후 → 실력치(관리한계) 재설정안 리포트.

정본: docs/Agent_프롬프트_라이브러리_v1.md §2 (역할 프롬프트·출력 스키마).

경계 (헌법 1-1 / 라이브러리 §2):
- **수치는 B4-3 재산정 API 가 유일한 소스**다. LLM 은 인용만 하고 관리선을 재계산하지 않는다.
- 이 tool 은 재설정'안'(리포트)만 만든다. 적용(fdc.correction, correction_type='limit' 발행)은
  승인 게이트 통과 후에만. **무승인 실력치 변경은 절대 금지** — 위반 시 PR 즉시 차단.
- 정기 리캘리브레이션 자동 적용 예외(1-1 ⓐ)도 "변동폭 상한 이내"가 조건이므로,
  상한 초과 재설정안은 코드가 강등한다(enforce_reset_cap_guard).

recipe.py 와 같은 뼈대(재료→payload→generate_structured→가드)를 쓰되 **가드 구성이 다르다**:
  · 숫자 가드 = 동일 취지(B 값 창작·변조 금지)
  · 손잡이 가드 = 없음 (실력치엔 '조정 손잡이' 개념이 없다)
  · delta 가드 → **변동폭 상한 가드**(A2, σ 단위) + **가한계 가드**(§2 규칙4)
"""

from __future__ import annotations

import json
import logging
from typing import Any

from ..config import ApiMode, Settings
from ..llm.client import LlmBackend, generate_structured
from ..schemas.alert import AlertModel
from ..schemas.report import LIM_PREFIX, LimitOption, make_fallback_report, make_report_id

logger = logging.getLogger(__name__)

name = "limit"

# --- 역할 프롬프트 (라이브러리 §2 — 문서가 단일 소스, 개정 시 문서 먼저) ------------
SYSTEM_PROMPT = """[역할] 기준선(실력치) 노후에 대한 재설정안 리포트를 작성한다.

[입력]
- alert: fdc.alert 원문
- recalc: B 실력치 엔진 산출 (method: sigma|quantile, center/ucl/lcl before·after, delta_sigma, 섀도 평가 결과) ← 수치의 유일한 소스
- chamber_context: pm_count, 마지막 개방 후 wafer 수, provisional(가한계) 여부
- cases: 유사 사례 (서사 — 무슨 일이 있었나)
- limit_logs: 그 사례들의 실제 재설정 조치 기록 (정밀 수치 — 얼마나 바꿨고 섀도가 어땠나).
  cases와 incident_id로 짝지어져 있다.

[작성 규칙]
1. 재설정 수치·섀도 평가 결과는 recalc를 그대로 인용한다. 재계산하거나 반올림해 바꾸지 않는다.
   이동량은 delta_sigma(σ)가 정본이다 — recalc의 delta_sigma를 그대로 싣고, rationale에도
   "1회 이동 N.NNσ (상한 0.5σ)" 형태로 명시한다. delta_pct(%)는 B가 산출하지 않으므로 null로 둔다
   (%는 center를 분모로 써서 center≈0인 센서에서 왜곡됨 — σ가 센서 간 비교 가능한 유일한 단위).
2. method="quantile"이면 서술에 반드시 다음 취지를 포함한다:
   "이 센서 그룹은 분포가 비정규(치우침)라 ±3σ 대신 분위수 기반 관리선을 사용한다(헌법 1-1 예외 2).
    승인 후에도 Scorecard 미탐 0건 가드가 유지되며, 미탐 발생 시 ±3σ로 자동 회귀한다."
3. "기준선 노후" 판단의 전형 신호를 근거에 명시: PM 이후 경과, 추세 룰(N3/N5) 위주 위반, TTTM 갭 낮음(분포 자체는 정상).
4. provisional(가한계) 구간이면 — 정기 재설정안을 내지 말고 escalate_reason에 "가한계 Phase 진행 중 — Phase 2 정식 재산정 대기"를 쓴다.
5. 섀도 평가에서 missed_detection > 0이면 confidence를 0.5 이하로 낮추고 사유를 쓴다 (미탐>오탐 원칙).
   현재 재산정의 섀도 평가가 아직 없으면(recalc.shadow_eval 미산출), limit_logs의 **과거 섀도 실적**을
   근거로 쓴다 — "같은 센서 재설정 시 과거 오탐 N% 감소·미탐 M건" 형태로 인용하고, 그것이 현재
   재산정의 검증이 아님을 uncertainty에 명시한다.
6. recalc 가 null 이면 재설정 수치를 창작하지 말고 escalate_reason 에 사유를 쓴다.

[JSON 스키마로만 응답]"""

# 프롬프트에 중복 탑재할 JSON 예시 (헌법 6-3 이중 방어 — guided_json 과 별개).
SCHEMA_EXAMPLE = """{
  "report_id": "LIM-20260713-SIMCH3-001",
  "option_type": "limit_option",
  "sensor_id": "C11",
  "sensor_window": "settled",
  "method": "sigma",
  "center_before": -310.0,
  "center_after": -302.4,
  "ucl_after": -280.1,
  "lcl_after": -324.7,
  "delta_pct": null,
  "delta_sigma": 0.31,
  "shadow_eval": {"false_alarm_reduction_pct": 41.0, "missed_detection": 0},
  "rationale": "① 위반이 전부 추세 룰(N3)이고 급변·anomaly 부재 [SPC] ② PM 후 1,240장 경과 — 정상 상태 이동의 전형 시점 [SPC] ③ 1회 이동 0.31σ (상한 0.5σ 이내) [SPC] ④ 섀도 평가: 오탐 41% 감소·미탐 0건 [SPC] ⑤ 유사 사례 3건 모두 재설정 후 재발 없음 [CASE-0077]",
  "feasibility": "HIGH — 다운타임 없음, 승인 즉시 반영",
  "escalate_reason": null,
  "evidence_cards": [],
  "confidence": 0.88,
  "uncertainty": "재산정 창(N=500)이 최근 캠페인 1종에 치우침 — 캠페인 전환 시 재확인 권장"
}"""


# ⚠️ B4-3 재산정 API **인터페이스 스텁** ---------------------------------------------
# B4-3 자체는 완료(일정 v5.1 — "선행 완료, 5일 앞섬")지만, **C 가 실제 요청/응답 모양을
# 대조한 적이 없다**(recipe 의 B5-4 스텁과 같은 상태). 그래서 지금은 스텁으로 선행하고,
# 모양 확인 후 이 함수 하나만 실 호출로 교체한다 — tool 로직·프롬프트·payload 형은 불변.
#
# ⚠️ 단위 불일치 (B 확인 필요):
#   · config A2 `limit_engine.reset_delta_max_sigma` = **σ 단위** (B4-4 에서 %→σ 전환, 2026-07-11)
#   · 리포트 스키마 `LimitOption.delta_pct` = **% 단위** (라이브러리 §2, 2026-07-15 락)
#   → 상한 판정은 σ 로 해야 하므로 스텁은 delta_sigma 를 함께 낸다. 실 API 가 delta_sigma 를
#     안 주면 상한 가드가 판정 불가로 통과된다(오탐 방지) — B 대조 시 최우선 확인 항목.
_STUB_DELTA_SIGMA = 0.3  # A2 상한(0.5σ) 이내 대역. B4-3 확정 시 실 재산정값으로 대체.


def _stub_recalc_api(alert: AlertModel) -> dict[str, Any] | None:
    """[잠정] B4-3 재산정 API 대역 — 대표 위반 센서의 rolling mean ± 3σ 재산정안을 만든다.

    ⚠️ **계약 상태: C 단독 초안 — B 미대조.** 반환 dict 의 필드는 프롬프트 §2 [입력] recalc
    명세(method·center/ucl/lcl before·after·delta_pct·shadow_eval)를 따른 것이나, B4-3 의
    실제 응답과 맞춰본 적이 없다. B 확정 시 필드 매핑 차이는 이 함수에서 흡수한다.

    위반이 없으면 None → 프롬프트 규칙6(recalc null → 창작 금지)이 발동한다.
    수치는 창작하지 않는다 — alert 의 실측 관리선에서 상한 내 소폭으로 역산한다(=B 산출 대역).
    """
    if not alert.violations:
        return None
    v = alert.violations[0]  # 대표 위반 센서 (B 는 재산정 대상 그룹으로 선정 — 스텁은 첫 위반)
    ucl, lcl = v.control_limit_upper, v.control_limit_lower
    center_before = (ucl + lcl) / 2.0
    sigma = (ucl - lcl) / 6.0  # ±3σ 밴드에서 역산 (KEEP* 분위수 그룹의 robust σ 와 같은 방식)
    center_after = round(center_before + _STUB_DELTA_SIGMA * sigma, 4)
    return {
        "method": "sigma",  # KEEP* 그룹이면 quantile — B4-3 이 판정(1-1 예외2). 스텁은 sigma 고정.
        "sensor_id": v.sensor,
        "sensor_window": v.window,
        "center_before": center_before,
        "center_after": center_after,
        "ucl_after": round(center_after + 3 * sigma, 4),
        "lcl_after": round(center_after - 3 * sigma, 4),
        # B RecalcProposal 은 % 를 산출하지 않는다 → null 유지(창작 금지). σ 가 이동량 정본.
        "delta_pct": None,
        "delta_sigma": _STUB_DELTA_SIGMA,  # 상한 가드의 정답지 (config A2 와 같은 σ 단위)
        "shadow_eval": {  # 섀도 평가 — B4-3 산출 대역(스텁 표지)
            "basis": "stub",
            "note": "⚠️B4-3 대조 전 잠정값 — 섀도 평가 미실행",
            "false_alarm_reduction_pct": None,
            "missed_detection": None,
        },
        "_provisional": True,  # B4-3 실 API 로 교체되면 사라지는 스텁 도장
    }


def fetch_recalc(alert: AlertModel, settings: Settings) -> dict[str, Any] | None:
    """재산정 수치 조회 — API_MODE 스위치로 스텁/실호출을 가른다 (config.py 스위치 2).

    real 모드는 B4-3 응답 모양 대조 후 연결한다. 지금 real 로 켜면 명시적으로 실패하는 대신
    스텁으로 폴백하고 경고를 남긴다 — 파이프라인 무중단(헌법 6-2)이 우선이고, 스텁 도장
    (`_provisional`)이 리포트 재료에 남아 "실물 아님"이 드러나기 때문.
    """
    if settings.api_mode is ApiMode.REAL:
        logger.warning(
            "API_MODE=real 이지만 B4-3 재산정 API 미연결(응답 모양 미대조) — 스텁으로 진행"
        )
    return _stub_recalc_api(alert)


def build_chamber_context(alert: AlertModel) -> dict[str, Any]:
    """chamber_context (§2 [입력]) — pm_count·개방 후 wafer 수·가한계 여부.

    ⚠️ 정본은 Postgres(chamber 상태 테이블)이나 조회 경로가 아직 없다. 지금은 alert 에서
    확인 가능한 것만 싣고 나머지는 None 으로 **명시**한다 — "없음"을 숨기지 않아야
    LLM 이 §0 불확실성 원칙대로 정직하게 반응한다(규칙3 근거를 못 쓰면 안 쓴다).
    """
    return {
        "chamber_id": alert.chamber_id,
        "pm_count": None,  # TODO(Postgres 연결): PM 사이클 카운트
        "wafers_since_open": None,  # TODO(Postgres 연결): 마지막 개방 후 wafer 수
        "provisional": None,  # TODO(B5-1/B6-3 연동): 가한계 Phase 진행 여부 — 규칙4 판정 근거
        "_source": "stub — Postgres chamber 상태 미연결",
    }


def build_case_query(alert: AlertModel) -> str:
    """historical_case 검색어 — 룰+서술 포함(recipe 1-3 실측과 동일 성질의 컬렉션).

    ※ recipe.build_case_query 와 형태가 같지만 **복제가 아니라 같은 컬렉션 특성 때문**이다.
      limit 은 process_knowledge 를 안 쓰므로 지식 검색어 빌더는 없다.
    """
    v = alert.violations[0] if alert.violations else None
    if v is None:
        return ""
    parts = (v.sensor, v.sensor_name or "", v.rule_id or "", v.description or "")
    return " ".join(t for t in parts if t).strip()


def build_payload(
    alert: AlertModel,
    *,
    recalc: dict[str, Any] | None = None,
    chamber_context: dict[str, Any] | None = None,
    cases: list[dict[str, Any]] | None = None,
    limit_logs: list[dict[str, Any]] | None = None,
) -> str:
    """LLM 입력(user 메시지) 직렬화 — 라이브러리 §2 [입력] 항목 순서 그대로."""
    return json.dumps(
        {
            "alert": alert.model_dump(mode="json"),
            "recalc": recalc,
            "chamber_context": chamber_context,
            "cases": cases or [],
            "limit_logs": limit_logs or [],
        },
        ensure_ascii=False,
    )


# --- 가드 ①: 숫자 가드 — LLM 이 recalc 수치를 창작·변조하지 않았는지 검문 (규칙1·6, 헌법 1-1) ---
# 수치의 유일한 소스는 B(recalc)다. recipe 의 숫자 가드와 같은 취지이나 검사 대상 필드가 다르다:
#   ③ 창작: recalc=None 인데 관리선 수치를 지어냄 → 통째로 무효화·에스컬레이션.
#   ④ 변조: recalc 와 다른 값 → B 값으로 교정(근거 서술은 살리고 숫자만 정답으로).
# 잘못된 관리선이 승인 큐로 흘러가면 미탐(놓친 이상)으로 이어진다 — LLM 선의에 맡기지 않는다.
# delta_sigma 도 포함 — 리포트 필드가 되면서 LLM 이 변조할 수 있게 됐고, 이 값이 곧 상한 판정의
# 근거로 사람에게 보이기 때문(가드는 recalc 를 보지만, 화면에 뜨는 건 리포트 값이다).
_NUMERIC_FIELDS = ("center_after", "ucl_after", "lcl_after", "delta_pct", "delta_sigma")


def _has_numbers(report: LimitOption) -> bool:
    """리포트에 재설정 수치가 하나라도 실려 있는지."""
    return any(getattr(report, f) is not None for f in _NUMERIC_FIELDS)


def _clear_numbers(report: LimitOption, reason: str) -> LimitOption:
    """재설정 수치를 전부 지우고 escalate_reason 을 병기한다 (승인 큐 유출 차단)."""
    merged = reason if not report.escalate_reason else f"{report.escalate_reason} / {reason}"
    return report.model_copy(
        update={**{f: None for f in _NUMERIC_FIELDS}, "escalate_reason": merged}
    )


def enforce_number_guard(report: LimitOption, recalc: dict[str, Any] | None) -> LimitOption:
    """LLM 이 recalc 수치를 창작(③)·변조(④)하지 않았는지 검문한다."""
    if not _has_numbers(report):
        return report  # 수치 없음 — 검사할 게 없다

    # ③ 창작: 정답지가 없는데 리포트엔 수치가 있다 → 지어냄
    if not recalc:
        logger.warning(
            "숫자 가드(창작) 강등: report=%s center_after=%s (recalc 없음)",
            report.report_id,
            report.center_after,
        )
        return _clear_numbers(
            report,
            "recalc 미제공(B 수치 없음)인데 재설정 수치를 냄 — 수치 창작 금지(§2 규칙6). "
            "값 무효화·에스컬레이션.",
        )

    # ④ 변조: 정답지와 다른 값 → B 값으로 교정(근거 서술은 유지, 숫자만 정정)
    corrections = {f: recalc.get(f) for f in _NUMERIC_FIELDS if getattr(report, f) != recalc.get(f)}
    if corrections:
        logger.warning(
            "숫자 가드(변조) 교정: report=%s %s → recalc 값으로 정정",
            report.report_id,
            {f: getattr(report, f) for f in corrections},
        )
        return report.model_copy(update=corrections)

    return report  # 충실히 인용함 — 통과


# --- 가드 ②: 변동폭 상한 가드 — 1회 재설정 폭이 A2 상한(σ) 이내인지 (헌법 1-1 ⓐ) -----------
# 헌법 1-1 예외ⓐ: 정기 리캘리브레이션 자동 적용은 "변동폭 상한(config) 이내"가 조건이다.
# 상한 초과 재설정안은 승인 없이 적용될 수 없으므로 튜닝안을 지우고 에스컬레이션으로 돌린다.
# recipe 의 delta 가드와 모양은 같지만 **단위(σ)와 config 키가 다르다** — 복제 금물.
def enforce_reset_cap_guard(
    report: LimitOption, recalc: dict[str, Any] | None, max_sigma: float
) -> LimitOption:
    """|delta_sigma| > A2 상한이면 재설정안을 강등한다: 수치 제거 + escalate_reason 기입.

    delta_sigma 는 B 산출값(recalc)에서만 읽는다 — 리포트 스키마엔 σ 필드가 없고(delta_pct 만),
    LLM 이 계산할 값도 아니기 때문. recalc 에 delta_sigma 가 없으면 **판정 근거가 없으므로
    강등하지 않는다**(오탐 방지 — 손잡이 가드와 같은 무중단 정신). B 대조 시 최우선 확인 항목.
    """
    if not _has_numbers(report):
        return report  # 이미 앞선 가드가 수치를 지웠다
    ds = (recalc or {}).get("delta_sigma")
    if ds is None or abs(ds) <= max_sigma:
        return report  # 판정 불가 또는 상한 내 — 통과
    logger.warning(
        "변동폭 상한 가드 강등: report=%s |delta|=%.3fσ > A2 %.2fσ — 재설정안 제거·에스컬레이션",
        report.report_id,
        abs(ds),
        max_sigma,
    )
    return _clear_numbers(
        report,
        f"1회 재설정 폭 상한 초과(|delta|={abs(ds):.3f}σ > A2 {max_sigma:.2f}σ) — "
        f"분할 재설정 또는 에스컬레이션 필요. 상한 초과분은 자동 적용 금지(헌법 1-1 ⓐ).",
    )


# --- 가드 ③: 가한계(provisional) 가드 — Phase 진행 중엔 정기 재설정 금지 (§2 규칙4·R2) -------
# 가한계 구간에서 정기 재설정을 끼워 넣으면 Phase 2 정식 재산정 절차가 훼손된다.
# 프롬프트 규칙4 가 지시하지만 LLM 이 어길 수 있으므로 코드로 강제한다.
def enforce_provisional_guard(
    report: LimitOption, chamber_context: dict[str, Any] | None
) -> LimitOption:
    """provisional=True 면 재설정안을 강등한다 — Phase 2 정식 재산정 대기.

    provisional 이 None(미연결/미확인)이면 판정 근거가 없어 강등하지 않는다(오탐 방지).
    """
    if not _has_numbers(report):
        return report
    if (chamber_context or {}).get("provisional") is not True:
        return report  # False 또는 판정 불가 — 통과
    logger.warning("가한계 가드 강등: report=%s — Phase 2 정식 재산정 대기", report.report_id)
    return _clear_numbers(
        report,
        "가한계 Phase 진행 중 — Phase 2 정식 재산정 대기(§2 규칙4). 정기 재설정안 보류.",
    )


async def run(
    alert: AlertModel,
    backend: LlmBackend,
    settings: Settings,
    *,
    cases: list[dict[str, Any]] | None = None,
    limit_logs: list[dict[str, Any]] | None = None,
) -> LimitOption:
    """실력치 재설정안 리포트 1건 생성 — LLM 실호출 (재시도·fallback 은 generate_structured 소관).

    Args:
        alert: 게이트를 통과한 fdc.alert.
        backend: 주입된 LLM 백엔드 (테스트=MockBackend / 운영=VllmBackend).
        settings: 재시도 예산·상한값의 config 정본.
        cases: historical_case 검색 결과(근거). pipeline 이 검색해 주입.
            None/[] 이면 D5 정책대로 "사례 없음"을 명시한다.
        limit_logs: cases 의 incident_id 로 페어링한 Postgres 조치로그(정밀 수치).
            벡터 KB 는 서사만 준다 — "얼마나 바꿨고 섀도가 어땠나"는 여기서 온다(app/db.py).
    """
    recalc = fetch_recalc(alert, settings)
    chamber_context = build_chamber_context(alert)
    payload = build_payload(
        alert,
        recalc=recalc,
        chamber_context=chamber_context,
        cases=cases,
        limit_logs=limit_logs,
    )

    report = await generate_structured(
        backend,
        SYSTEM_PROMPT,
        payload,
        LimitOption,
        fallback=lambda: make_fallback_report(LimitOption, alert),
        schema_example=SCHEMA_EXAMPLE,
        parse_retries=int(settings.require("agent.json_parse_retry")),
        call_retries=int(settings.require("llm.call_retry")),
    )

    # report_id 는 LLM 이 정할 값이 아니다 — 예시를 그대로 베끼는 것이 실측됨(recipe.py 참조).
    report = report.model_copy(update={"report_id": make_report_id(LIM_PREFIX, alert)})

    # 코드 강제 가드 3종 (LLM 이 규칙을 어겨도 위험한 재설정안은 승인 큐로 못 간다, 헌법 1-1).
    # 순서 = 숫자 → 상한 → 가한계:
    #   ① 숫자 가드: 창작·변조를 먼저 정정 — 이후 가드가 정답 정렬된 값을 본다.
    #   ② 상한 가드: 값이 정답이어도 변동폭이 A2 초과면 자동 적용 불가.
    #   ③ 가한계 가드: 상한 내여도 Phase 진행 중이면 시점이 틀렸다.
    report = enforce_number_guard(report, recalc)
    report = enforce_reset_cap_guard(
        report, recalc, float(settings.require("limit_engine.reset_delta_max_sigma"))
    )
    report = enforce_provisional_guard(report, chamber_context)

    logger.debug(
        "limit report: %s (alert %s, method=%s, conf=%.2f)",
        report.report_id,
        alert.alert_id,
        report.method,
        report.confidence,
    )
    return report
