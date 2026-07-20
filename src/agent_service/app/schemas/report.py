"""리포트 3종 출력 스키마 — recipe/limit/manual option (Pydantic v2).

단일 소스: docs/Agent_프롬프트_라이브러리_v1.md §1~§3 (리포트 3종) · API Contract §5.
- 3조수(Recipe·실력치·정비 tool)가 각자 LLM 호출로 조립해 반환하는 리포트의 형(shape).
- Supervisor(C5)가 이 3종을 매트릭스로 받아 4지선다 판정한다.

C4-1 Day2 단계 정책 (스텁):
- 수치·근거 필드(value_proposed·shadow_eval·shap_basis 등)는 **B 정량 엔진 API·RAG 미연결**이라
  전부 Optional(default None)로 둔다. tool 스텁은 신원 필드(report_id·option_type·confidence·
  rationale·uncertainty)만 채운 mock 리포트를 낸다. C5-1에서 실수치로 채운다.
- extra="forbid": 우리가 발행하는 리포트이므로 오타·계약 밖 필드를 조기 차단한다.
  (수신 계약 AlertModel 이 extra="ignore" 인 것과 방향이 반대 — inbound 관용 / outbound 엄격.)

report_id PREFIX (프롬프트 라이브러리·아키텍처 다이어그램 정본): RCP / LIM / MNT.
  ※ RCP 는 헌법 6-4 PREFIX 고정목록·API_Contract §5 모두 등재 완료(2026-07-11) — 정합.
"""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .alert import AlertModel, Window

# --- report_id 헬퍼 -----------------------------------------------------------
# 포맷: <PREFIX>-<YYYYMMDD>-<CHAMBER>-<SEQ> (헌법 6-4 업무 ID 포맷)
RCP_PREFIX = "RCP"  # recipe_option
LIM_PREFIX = "LIM"  # limit_option
MNT_PREFIX = "MNT"  # manual_option


def chamber_token(chamber_id: str) -> str:
    """chamber_id 를 ID 세그먼트로 변환 (SIM_CH_5 → SIMCH5) — 계약 alert_id 표기와 정합."""
    return chamber_id.replace("_", "")


def make_report_id(prefix: str, alert: AlertModel) -> str:
    """리포트 ID 생성 — alert 의 날짜·챔버·SEQ 를 재사용해 결정적(deterministic)으로 부여.

    C4-1 Day2 스텁 정책: 자체 SEQ 카운터 대신 트리거 alert 의 SEQ 를 물려받는다(재현성).
    C5 통합 시 Incident 단위 SEQ 로 승격 검토.
    """
    date = alert.timestamp.strftime("%Y%m%d")
    seq = alert.alert_id.rsplit("-", 1)[-1]
    return f"{prefix}-{date}-{chamber_token(alert.chamber_id)}-{seq}"


# --- Evidence Card (라이브러리 §5 · C4-2) ------------------------------------
# 옵션별 근거 카드. claim 1개 + evidence 2~4개(출처 2종↑) + counter_evidence 필수.
# source_type = §0 수치 출처 태그([SPC]/[MODEL]/[KB]/[CASE])와 정합.
EvidenceSourceType = Literal["spc", "model", "kb", "case"]


class EvidenceItem(BaseModel):
    """근거 카드 안의 개별 근거 한 줄 — 출처+참조+스니펫 (§0 수치 출처 표기 원칙)."""

    model_config = ConfigDict(extra="forbid")

    source_type: EvidenceSourceType = Field(..., description="[SPC]/[MODEL]/[KB]/[CASE] (§0)")
    ref: str = Field(..., description="실존 ID만 — ALERT-…/CASE-…/doc_id 등 (창작 금지 §0)")
    snippet: str = Field(..., description="근거 한 줄 인용 (수치는 입력값만)")


class EvidenceCard(BaseModel):
    """옵션별 근거 카드 (§5). evidence 2~4개·서로 다른 출처 2종↑·counter_evidence 필수."""

    model_config = ConfigDict(extra="forbid")

    card_id: str = Field(..., description="EC-<report_id>-<n>")
    claim: str = Field(..., description="이 카드가 뒷받침하는 한 문장 주장")
    evidence: list[EvidenceItem] = Field(
        ..., min_length=2, max_length=4, description="2~4개 (§5)"
    )
    counter_evidence: str = Field(
        ..., description="필수 — 반증 없으면 '반증 탐색 실패 — 확신 주의' (§5)"
    )
    uncertainty: str = Field(..., description="이 근거의 불확실성/추정 표지 (§0)")
    display_note: Optional[str] = Field(
        default=None, description="분위수 관리선 센서 등 표시 계층 주석 (§5, 6-4)"
    )

    @field_validator("evidence")
    @classmethod
    def _at_least_two_source_types(cls, v: list[EvidenceItem]) -> list[EvidenceItem]:
        """서로 다른 source_type 최소 2종 — 한 계열만으로 결론짓지 않도록 (§5)."""
        if len({item.source_type for item in v}) < 2:
            raise ValueError(
                "evidence는 서로 다른 source_type 2종 이상이어야 한다 (§5 — 한 계열 결론 금지)"
            )
        return v


# --- 공통 베이스 --------------------------------------------------------------
class OptionReportBase(BaseModel):
    """리포트 3종 공통 신원·확신 필드 (모든 option 이 반드시 채우는 것)."""

    model_config = ConfigDict(extra="forbid")

    report_id: str = Field(..., description="<PREFIX>-<YYYYMMDD>-<CHAMBER>-<SEQ> (6-4)")
    confidence: float = Field(..., ge=0.0, le=1.0, description="0~1. 낮으면 낮게 정직히 (라이브러리 §0)")
    rationale: str = Field(..., description="근거 서술 — 수치는 입력만 인용, 창작 금지 (§0)")
    uncertainty: str = Field(..., description="불확실성/추정 표지 (§0 불확실성 원칙)")
    # §5 Evidence Card (C4-2). 스텁/에스컬 단계는 빈 리스트, LLM 연결(C5-1) 시 채워짐.
    evidence_cards: list[EvidenceCard] = Field(default_factory=list)
    # 상한 초과·레짐 신호·가한계 등으로 옵션을 못 낼 때의 사유 (§6). 정상 리포트는 None.
    escalate_reason: Optional[str] = None


# --- ① Recipe Tuning 리포트 (라이브러리 §1) ------------------------------------
RecipeHypothesis = Literal[
    "process_condition_shift", "regime_signal", "insufficient_evidence"
]


class RecipeOption(OptionReportBase):
    """레시피 튜닝안 리포트 — 수치는 B5-4 튜닝 API, 서술·근거는 LLM (라이브러리 §1)."""

    option_type: Literal["recipe_option"] = "recipe_option"

    recipe_id: Optional[str] = None
    step: Optional[int] = None
    parameter_id: Optional[str] = Field(default=None, description="조정 손잡이 C코드 (knob_map 내)")
    parameter_name: Optional[str] = None
    value_current: Optional[float] = None
    value_proposed: Optional[float] = None
    delta_pct: Optional[float] = Field(default=None, description="|delta|>3%(D6) 이면 튜닝 금지·escalate")
    shap_basis: list[dict[str, Any]] = Field(default_factory=list)
    expected_effect: Optional[str] = None
    hypothesis: Optional[RecipeHypothesis] = None


# --- ② Limit Correction 리포트 (라이브러리 §2) ---------------------------------
LimitMethod = Literal["sigma", "quantile"]


class LimitOption(OptionReportBase):
    """실력치(기준선) 재설정안 리포트 — 수치는 B4-3 재산정 API (라이브러리 §2)."""

    option_type: Literal["limit_option"] = "limit_option"

    sensor_id: Optional[str] = Field(default=None, description="C코드 센서 ID (6-4)")
    sensor_window: Optional[Window] = None
    method: Optional[LimitMethod] = Field(default=None, description="sigma | quantile(비정규 분포)")
    center_before: Optional[float] = None
    center_after: Optional[float] = None
    ucl_after: Optional[float] = None
    lcl_after: Optional[float] = None
    # 이동량은 σ 가 정본이다 (B4-4, 2026-07-11 %→σ 전환 — A2 상한 0.5σ·A3 누적 1.0σ).
    # delta_pct 는 v4.3 기획서(실력치를 %로 관리하던 시절)의 잔재로 계약에 남아 있으나,
    # B 재산정 엔진(RecalcProposal)은 % 를 산출하지 않는다 → 기본 null.
    # ⚠️ % 는 center 를 분모로 쓰므로 center≈0 인 센서에서 왜곡된다
    #    (실측 C32: center 1.5·σ 1.0 → 0.3σ 이동이 20% 로 표시). 삭제는 금지(헌법 2-2)이므로 유지만.
    delta_pct: Optional[float] = Field(
        default=None, description="[비권장] 이동량 %. B 미산출·center≈0 왜곡 — σ 를 볼 것"
    )
    delta_sigma: Optional[float] = Field(
        default=None,
        description="이동량 σ 단위 — 상한 판정 정본(A2 0.5σ). B RecalcProposal.delta_sigma 인용",
    )
    shadow_eval: Optional[dict[str, Any]] = Field(
        default=None, description="{false_alarm_reduction_pct, missed_detection}"
    )
    feasibility: Optional[str] = None


# --- ③ Maintenance 리포트 (라이브러리 §3) --------------------------------------
class ManualOption(OptionReportBase):
    """정비 조치안 리포트 — Error Manual RAG + 사례 (라이브러리 §3)."""

    option_type: Literal["manual_option"] = "manual_option"

    action: Optional[str] = Field(default=None, description="매뉴얼·사례에 있는 조치만 (창작 금지)")
    target_component: Optional[str] = None
    symptom_match: Optional[str] = None
    estimated_downtime_h: Optional[float] = None
    similar_cases: list[dict[str, Any]] = Field(default_factory=list)
    disposition_note: Optional[str] = Field(
        default=None, description="wafer 처분 의견 — SCRAP 단정 금지(예측+anomaly 이중확인)"
    )
    feasibility: Optional[str] = None


# 3조수 리포트의 유니온 — Supervisor 입력·팬아웃 결과 타입.
OptionReport = RecipeOption | LimitOption | ManualOption


# --- §6 fallback 리포트 -------------------------------------------------------
# 리포트 클래스 → report_id PREFIX 매핑 (make_fallback_report 에서 사용).
_PREFIX_BY_CLASS: dict[type, str] = {
    RecipeOption: RCP_PREFIX,
    LimitOption: LIM_PREFIX,
    ManualOption: MNT_PREFIX,
}

_FALLBACK_MSG = "LLM 분석 실패 — 원문 alert 첨부, 수동 검토 요청"


def make_fallback_report(model_cls: type[OptionReport], alert: AlertModel) -> OptionReport:
    """LLM 응답 2회 파싱 실패 시 반환하는 고정 fallback 리포트 (라이브러리 §6·헌법 6-3).

    action 등 분석 필드는 전부 None(창작 금지), confidence=0.0, escalate_reason 에 사유.
    파이프라인 무중단을 위해 어떤 상황에서도 유효한 리포트를 낸다.
    """
    prefix = _PREFIX_BY_CLASS[model_cls]
    return model_cls(
        report_id=make_report_id(prefix, alert),
        confidence=0.0,
        rationale=f"{_FALLBACK_MSG} (§6 fallback).",
        uncertainty="LLM 응답 2회 파싱 실패로 fallback 리포트 반환 (헌법 6-3 무중단).",
        escalate_reason=_FALLBACK_MSG,
    )
