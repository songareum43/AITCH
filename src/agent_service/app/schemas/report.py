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
  ※ 헌법 6-4 PREFIX 고정목록엔 RCP 미등재(MAN·MNT만) — 리포트 정본과 불일치. 팀 확인 대기(미결).
"""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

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


# --- 공통 베이스 --------------------------------------------------------------
class OptionReportBase(BaseModel):
    """리포트 3종 공통 신원·확신 필드 (모든 option 이 반드시 채우는 것)."""

    model_config = ConfigDict(extra="forbid")

    report_id: str = Field(..., description="<PREFIX>-<YYYYMMDD>-<CHAMBER>-<SEQ> (6-4)")
    confidence: float = Field(..., ge=0.0, le=1.0, description="0~1. 낮으면 낮게 정직히 (라이브러리 §0)")
    rationale: str = Field(..., description="근거 서술 — 수치는 입력만 인용, 창작 금지 (§0)")
    uncertainty: str = Field(..., description="불확실성/추정 표지 (§0 불확실성 원칙)")
    # C4-2 에서 §5 Evidence Card 스키마로 채운다. Day2 스텁은 빈 리스트.
    evidence_cards: list[Any] = Field(default_factory=list)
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
    delta_pct: Optional[float] = None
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
