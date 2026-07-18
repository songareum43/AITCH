"""관통 테스트 — alert 1건 → 3조수 병렬 팬아웃 → 리포트 3건.

완료선(DoD)을 잠그는 회귀 테스트:
  · 게이트 통과(score≥31) alert → 리포트 정확히 3건 (recipe/limit/manual)
  · 게이트 미통과(score<31) alert → 리포트 0건 (기록만, B7) — LLM 미가동
  · report_id 포맷 = <PREFIX>-<YYYYMMDD>-<CHAMBER>-<SEQ> (LLM 응답값이 아니라 우리가 스탬프)
  · replay 소스: 30건 중 파손 1건 스킵 → 29건 파싱 (헌법 6-2 무중단)

C5-1: recipe 는 LLM 실호출 경로 — 테스트는 **MockBackend 를 주입**해 엔진 없이 검증한다
(의존성 주입의 요점). limit/maintenance 는 아직 스텁이라 LLM 을 부르지 않는다.

pytest-asyncio 미의존 — asyncio.run 으로 코루틴을 직접 구동한다.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "src"))

from agent_service.app.config import load_settings  # noqa: E402
from agent_service.app.llm.client import MockBackend  # noqa: E402
from agent_service.app.pipeline import handle_alert  # noqa: E402
from agent_service.app.schemas.alert import AlertModel  # noqa: E402
from agent_service.app.source import iter_replay_alerts  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "alerts"
SETTINGS = load_settings()

EXPECTED_OPTION_TYPES = {"recipe_option", "limit_option", "manual_option"}

# LLM 이 낼 법한 정상 응답 1건 (B5-4 미연결 → 규칙 6대로 수치 창작 없이 insufficient_evidence).
# report_id 는 일부러 틀린 값 — tool 이 덮어쓰는지 검증하기 위함.
MOCK_RECIPE_JSON = json.dumps(
    {
        "report_id": "RCP-LLM이-지어낸-값",
        "option_type": "recipe_option",
        "parameter_id": None,
        "value_proposed": None,
        "delta_pct": None,
        "shap_basis": [],
        "expected_effect": None,
        "rationale": "① N3 추세 위반 [SPC] ② 손잡이 매핑 미연결 ③ 유사 사례 없음 [CASE]",
        "hypothesis": "insufficient_evidence",
        "escalate_reason": "tuning 미연결 — 수치 창작 금지(§1 규칙 6)",
        "evidence_cards": [],
        "confidence": 0.4,
        "uncertainty": "B5-4 튜닝 API 미연결 — 정량 근거 없음",
    },
    ensure_ascii=False,
)


def _alert(name: str) -> AlertModel:
    return AlertModel.model_validate(json.loads((FIXTURES / name).read_text(encoding="utf-8")))


# 테스트용 knob_map — 실제 Qdrant 를 타지 않도록 명시 주입한다(외부 의존 없이 결정적).
# 형은 vectordb.fetch_knob_map 반환과 동일(axis·knob_param·confidence·doc_id·note).
STUB_KNOB_MAP = [
    {"axis": "가스", "knob_param": ["C4", "C5"], "confidence": "✅",
     "doc_id": "PK-TUNE-GAS", "note": "가스 setpoint 손잡이"},
    {"axis": "플라즈마/이온에너지", "knob_param": ["C1"], "confidence": "🔶",
     "doc_id": "PK-TUNE-PLASMA", "note": "C12=레짐 도장 손잡이 금지, 조정은 C1"},
]


# 테스트용 recipe 근거 재료 묶음 — 실제 Qdrant 를 타지 않도록 명시 주입(결정적).
STUB_RECIPE_INPUTS = {"knob_map": STUB_KNOB_MAP, "kb_hits": [], "cases": []}


def _run(
    alert: AlertModel,
    responses: list[str | Exception] | None = None,
    recipe_inputs: dict | None = None,
):
    """MockBackend 를 주입해 handle_alert 구동. 기본 대본 = 정상 응답 1건(recipe 만 LLM 호출).

    recipe_inputs(knob_map·kb_hits·cases)는 STUB 를 주입해 Qdrant 를 타지 않는다(테스트 결정성).
    Qdrant 조회·검색 경로는 별도 테스트(_load_knob_map/_search_recipe_evidence)에서만 검증한다.
    """
    backend = MockBackend(responses if responses is not None else [MOCK_RECIPE_JSON])
    inputs = recipe_inputs if recipe_inputs is not None else STUB_RECIPE_INPUTS
    return asyncio.run(handle_alert(alert, SETTINGS, backend=backend, recipe_inputs=inputs))


# --- 완료선: 1 alert → 3 리포트 -----------------------------------------------
def test_gate_open_yields_exactly_three_reports() -> None:
    """게이트 통과 alert(17: score 84)는 정확히 3종 리포트를 낸다."""
    reports = _run(_alert("17_equipment_fault_high.json"))
    assert len(reports) == 3
    assert {r.option_type for r in reports} == EXPECTED_OPTION_TYPES


def test_gate_edge_31_is_open() -> None:
    """경계값 31(포함)도 게이트 통과 → 3건."""
    reports = _run(_alert("02_baseline_aging_gate_edge.json"))
    assert len(reports) == 3


def test_gate_closed_yields_zero_reports() -> None:
    """게이트 미통과 alert(01: score 22)는 리포트 0건 (기록만)."""
    reports = _run(_alert("01_baseline_aging_below_gate.json"))
    assert reports == []


def test_gate_closed_does_not_call_llm() -> None:
    """B7 미통과면 LLM 을 아예 부르지 않는다 — 게이트의 존재 이유(비용·부하)."""
    backend = MockBackend([])  # 대본 0건: 호출되면 RuntimeError
    reports = asyncio.run(handle_alert(_alert("01_baseline_aging_below_gate.json"), SETTINGS, backend=backend))
    assert reports == []
    assert backend.calls == []


# --- report_id 포맷 -----------------------------------------------------------
def test_report_id_format_and_prefixes() -> None:
    """report_id = <PREFIX>-<YYYYMMDD>-<CHAMBER>-<SEQ>. alert 의 날짜·챔버·SEQ 재사용."""
    reports = _run(_alert("17_equipment_fault_high.json"))  # ALERT-20260713-SIMCH5-0017
    by_type = {r.option_type: r.report_id for r in reports}
    assert by_type["recipe_option"] == "RCP-20260713-SIMCH5-0017"
    assert by_type["limit_option"] == "LIM-20260713-SIMCH5-0017"
    assert by_type["manual_option"] == "MNT-20260713-SIMCH5-0017"


def test_llm_report_id_is_overridden() -> None:
    """LLM 이 지어낸 report_id 는 버리고 우리가 스탬프한다 (네이밍 6-4·결정성은 우리 소관)."""
    reports = _run(_alert("17_equipment_fault_high.json"))
    recipe = next(r for r in reports if r.option_type == "recipe_option")
    assert "지어낸" not in recipe.report_id
    assert recipe.report_id == "RCP-20260713-SIMCH5-0017"


# --- C5-1: recipe = LLM 경로 / limit·maintenance = 아직 스텁 --------------------
def test_recipe_uses_llm_response() -> None:
    """recipe 는 LLM 응답을 반영한다 — 대본의 confidence·hypothesis 가 리포트에 실린다."""
    reports = _run(_alert("17_equipment_fault_high.json"))
    recipe = next(r for r in reports if r.option_type == "recipe_option")
    assert recipe.confidence == 0.4
    assert recipe.hypothesis == "insufficient_evidence"
    assert "스텁" not in recipe.rationale


def test_recipe_prompt_carries_alert_tuning_and_knob_map() -> None:
    """LLM 입력에 alert 원문 + 스텁 tuning(1-1) + knob_map(1-2)이 실리고, 아직 미연결인
    재료(kb_hits/cases)는 '없음'으로 정직히 전달된다(§0)."""
    backend = MockBackend([MOCK_RECIPE_JSON])
    asyncio.run(
        handle_alert(_alert("17_equipment_fault_high.json"),
                     SETTINGS, backend=backend, recipe_inputs=STUB_RECIPE_INPUTS)
    )
    assert len(backend.calls) == 1  # recipe 만 LLM 호출 (limit/maintenance 는 스텁)
    user_msg = backend.calls[0][-1]["content"]
    assert "ALERT-20260713-SIMCH5-0017" in user_msg
    # 1-1: tuning 은 채워진다 — 위반 센서의 소폭 튜닝안(스텁 도장 _provisional 포함)
    assert '"tuning": null' not in user_msg
    assert '"_provisional": true' in user_msg  # ⚠️B5-4 합의 전 잠정 표지
    # 1-2: knob_map 이 실린다 — C12 손잡이 금지 근거가 프롬프트에 도달
    assert '"knob_map": null' not in user_msg
    assert "PK-TUNE-PLASMA" in user_msg  # knob_map 카드가 payload 에 실림
    # 아직 미연결인 재료(1-3)는 숨기지 않는다
    assert '"cases": []' in user_msg


def test_stub_tuning_api_within_d6_and_none_when_no_violation() -> None:
    """[1-1] B5-4 대역 스텁 tuning — 위반 센서에서 delta 를 뽑되 D6(±3%) 이내,
    위반이 없으면 None(→ 프롬프트 규칙6 insufficient_evidence)."""
    from src.agent_service.app.tools import recipe as R

    alert = _alert("17_equipment_fault_high.json")
    t = R._stub_tuning_api(alert)
    assert t is not None
    assert t["parameter_id"] == alert.violations[0].sensor  # 위반 센서를 손잡이 후보로
    assert t["value_current"] == alert.violations[0].current_value  # 실측 인용(창작 금지)
    assert abs(t["delta_pct"]) <= 3.0  # D6 상한 이내
    assert t["_provisional"] is True   # 스텁 도장

    # 위반 0건이면 tuning 없음 → 수치 창작 금지 경로
    no_viol = alert.model_copy(update={"violations": []})
    assert R._stub_tuning_api(no_viol) is None


def test_load_knob_map_returns_none_on_qdrant_failure(monkeypatch) -> None:
    """[1-2] Qdrant 조회 실패 시 _load_knob_map 은 None 반환(예외 전파 X) — 무중단(6-3)."""
    from src.agent_service.app import pipeline as P
    import src.agent_service.vectordb as V

    def _boom():
        raise ConnectionError("qdrant down")

    monkeypatch.setattr(V, "get_qdrant_client", _boom)
    assert P._load_knob_map() is None  # 예외 삼키고 None — 파이프라인 죽지 않음


def test_recipe_build_payload_carries_knob_map() -> None:
    """[1-2] recipe.build_payload 는 주입된 knob_map 을 그대로 payload 에 싣는다.
    (knob_map 은 recipe 만 소비 — limit/maintenance 는 LLM 을 안 부르므로 payload 자체가 없다.)"""
    from src.agent_service.app.tools import recipe as R

    alert = _alert("17_equipment_fault_high.json")
    payload = json.loads(R.build_payload(alert, tuning=None, knob_map=STUB_KNOB_MAP))
    assert payload["knob_map"] == STUB_KNOB_MAP


def test_build_queries_are_collection_specific() -> None:
    """[1-3] 검색어는 컬렉션별로 다르다 — 지식은 센서 중심 짧게, 사례는 룰+서술 포함(실측 근거)."""
    from src.agent_service.app.tools import recipe as R

    alert = _alert("24_escalate_critical.json")  # C17 Chamber_Temp N3
    kb_q = R.build_kb_query(alert)
    case_q = R.build_case_query(alert)
    assert "C17" in kb_q and "Chamber_Temp" in kb_q
    assert alert.violations[0].rule_id not in kb_q  # 지식 검색엔 룰 미포함(짧게)
    assert alert.violations[0].rule_id in case_q     # 사례 검색엔 룰 포함(정확 매칭)
    assert len(case_q) > len(kb_q)                    # 사례가 더 김(서술 포함)

    # 위반 0건이면 빈 검색어 (검색 안 함 → 근거 없음으로 정직)
    no_viol = alert.model_copy(update={"violations": []})
    assert R.build_kb_query(no_viol) == "" and R.build_case_query(no_viol) == ""


def test_search_recipe_evidence_empty_on_qdrant_failure(monkeypatch) -> None:
    """[1-3] Qdrant 검색 실패 시 kb_hits/cases 는 빈 리스트(예외 전파 X) — 무중단(6-3)."""
    from src.agent_service.app import pipeline as P
    import src.agent_service.vectordb as V

    monkeypatch.setattr(V, "get_qdrant_client", lambda: (_ for _ in ()).throw(ConnectionError("down")))
    out = P._search_recipe_evidence(_alert("24_escalate_critical.json"))
    assert out == {"kb_hits": [], "cases": []}


def test_recipe_payload_carries_kb_hits_and_cases() -> None:
    """[1-3] recipe.build_payload 는 주입된 kb_hits·cases 를 그대로 payload 에 싣는다."""
    from src.agent_service.app.tools import recipe as R

    alert = _alert("24_escalate_critical.json")
    kb = [{"doc_id": "PK-TUNE-TEMP", "text": "온도 축"}]
    cases = [{"doc_id": "CASE-SYN-02147", "text": "C17 드리프트 N3"}]
    payload = json.loads(R.build_payload(alert, kb_hits=kb, cases=cases))
    assert payload["kb_hits"] == kb
    assert payload["cases"] == cases


def test_allowed_knobs_extracts_c_codes() -> None:
    """[2단계] knob_map 의 knob_param(리스트/문자열 섞임)에서 C코드만 추출 —
    'temp_setpoint'·'미확정'(C코드 없음)은 자연 제외(화이트리스트)."""
    from src.agent_service.app.tools import recipe as R

    km = [
        {"knob_param": ["C4(가스유량_A)", "C5(가스유량_B)", "C48(Main)"]},
        {"knob_param": "step_time(C41)"},
        {"knob_param": "temp_setpoint"},  # C코드 없음 → 제외
        {"knob_param": "미확정"},          # 제외
    ]
    assert R.allowed_knobs(km) == {"C4", "C5", "C48", "C41"}
    assert R.allowed_knobs(None) == set()  # 재료 없음 → 빈 집합


def test_knob_guard_demotes_non_knob_sensor() -> None:
    """[2단계] parameter_id 가 허용 손잡이(화이트리스트)에 없으면 강등 → regime_signal."""
    from src.agent_service.app.tools import recipe as R

    km = [{"knob_param": ["C4(가스_A)", "C5(가스_B)"]}]  # 허용 = {C4, C5}

    # 진짜 손잡이(C4)는 통과
    ok = R.RecipeOption(report_id="RCP-A", confidence=0.7, rationale="r", uncertainty="u",
                        parameter_id="C4", value_proposed=39.2, delta_pct=-2.0,
                        hypothesis="process_condition_shift")
    assert R.enforce_knob_guard(ok, km).parameter_id == "C4"  # 그대로

    # 손잡이 아님(C17 온도 측정)은 강등
    bad = R.RecipeOption(report_id="RCP-B", confidence=0.7, rationale="r", uncertainty="u",
                         parameter_id="C17", value_proposed=1.0, delta_pct=-2.0,
                         hypothesis="process_condition_shift")
    out = R.enforce_knob_guard(bad, km)
    assert out.parameter_id is None and out.value_proposed is None  # 튜닝 수치 무효화
    assert out.hypothesis == "regime_signal"                        # 규칙4
    assert out.escalate_reason and "손잡이가 아님" in out.escalate_reason


def test_knob_guard_no_op_when_knob_map_empty() -> None:
    """[2단계] knob_map 이 비면(조회 실패) 판정 근거 없음 → 강등하지 않는다(오탐 방지)."""
    from src.agent_service.app.tools import recipe as R

    r = R.RecipeOption(report_id="RCP-C", confidence=0.7, rationale="r", uncertainty="u",
                       parameter_id="C17", value_proposed=1.0, delta_pct=-2.0)
    assert R.enforce_knob_guard(r, None).parameter_id == "C17"  # knob_map 없으면 통과
    assert R.enforce_knob_guard(r, []).parameter_id == "C17"


def test_number_guard_corrects_tampered_value() -> None:
    """[2단계] LLM 이 tuning 값과 다른 수치를 내면(변조 ④) B 값으로 교정 — 근거는 유지."""
    from src.agent_service.app.tools import recipe as R

    tuning = {"value_proposed": 39.2, "delta_pct": -2.0}
    r = R.RecipeOption(report_id="RCP-A", confidence=0.7, rationale="근거 서술", uncertainty="u",
                       parameter_id="C4", value_proposed=39.0, delta_pct=-2.5)  # LLM이 바꿈
    out = R.enforce_number_guard(r, tuning)
    assert out.value_proposed == 39.2 and out.delta_pct == -2.0  # B 값으로 교정
    assert out.rationale == "근거 서술"  # 근거는 유지


def test_number_guard_demotes_fabrication() -> None:
    """[2단계] tuning 이 없는데 LLM 이 수치를 내면(창작 ③) 무효화 + 에스컬레이션."""
    from src.agent_service.app.tools import recipe as R

    r = R.RecipeOption(report_id="RCP-B", confidence=0.7, rationale="r", uncertainty="u",
                       parameter_id="C4", value_proposed=39.2, delta_pct=-2.0)
    out = R.enforce_number_guard(r, None)  # tuning 없음
    assert out.value_proposed is None and out.delta_pct is None
    assert out.escalate_reason and "창작 금지" in out.escalate_reason


def test_number_guard_passes_faithful_citation() -> None:
    """[2단계] LLM 이 tuning 값을 충실히 인용하면 그대로 통과."""
    from src.agent_service.app.tools import recipe as R

    tuning = {"value_proposed": 39.2, "delta_pct": -2.0}
    r = R.RecipeOption(report_id="RCP-C", confidence=0.7, rationale="r", uncertainty="u",
                       parameter_id="C4", value_proposed=39.2, delta_pct=-2.0)
    out = R.enforce_number_guard(r, tuning)
    assert out.value_proposed == 39.2 and out.escalate_reason is None  # 통과


def test_delta_guard_demotes_over_limit(monkeypatch) -> None:
    """[2단계] LLM 이 D6(±3%) 초과 튜닝안을 내면 코드가 강등한다 — 승인 큐로 못 감(헌법 1-1)."""
    from src.agent_service.app.tools import recipe as R

    # 상한 내(-2%)는 통과
    within = R.RecipeOption(report_id="RCP-X", confidence=0.7, rationale="r", uncertainty="u",
                            parameter_id="C4", value_proposed=39.2, delta_pct=-2.0)
    out = R.enforce_delta_guard(within, max_pct=3.0)
    assert out.delta_pct == -2.0 and out.value_proposed == 39.2  # 그대로
    assert out.escalate_reason is None

    # 상한 초과(-4%)는 강등: 수치 제거 + escalate
    over = R.RecipeOption(report_id="RCP-Y", confidence=0.7, rationale="r", uncertainty="u",
                          parameter_id="C4", value_proposed=38.4, delta_pct=-4.0)
    out = R.enforce_delta_guard(over, max_pct=3.0)
    assert out.delta_pct is None and out.value_proposed is None  # 승인 큐로 새지 않게 제거
    assert out.escalate_reason and "상한 초과" in out.escalate_reason


def test_delta_guard_preserves_existing_escalate() -> None:
    """[2단계] LLM 이 이미 쓴 escalate_reason 은 가드가 강등해도 보존·병기한다."""
    from src.agent_service.app.tools import recipe as R

    r = R.RecipeOption(report_id="RCP-Z", confidence=0.5, rationale="r", uncertainty="u",
                       parameter_id="C4", value_proposed=38.4, delta_pct=-4.0,
                       escalate_reason="LLM이 이미 쓴 사유")
    out = R.enforce_delta_guard(r, max_pct=3.0)
    assert "LLM이 이미 쓴 사유" in out.escalate_reason  # 보존
    assert "상한 초과" in out.escalate_reason           # 병기


def test_stub_tools_remain_low_confidence() -> None:
    """아직 스텁인 limit/maintenance 는 confidence 0.0 + 스텁 표지 (미연결 정직 표지)."""
    reports = _run(_alert("17_equipment_fault_high.json"))
    for r in reports:
        if r.option_type == "recipe_option":
            continue
        assert r.confidence == 0.0
        assert "스텁" in r.rationale


def test_recipe_falls_back_when_llm_unparseable() -> None:
    """LLM 이 계속 깨진 JSON 을 뱉어도 파이프라인은 죽지 않는다 (§6 fallback·헌법 6-3).

    파싱 재시도(D3=2) 소진 → fallback 리포트. 그래도 리포트 3건은 유지되고 report_id 는 정상.
    """
    reports = _run(_alert("17_equipment_fault_high.json"), responses=["깨진 JSON"] * 3)
    assert len(reports) == 3
    recipe = next(r for r in reports if r.option_type == "recipe_option")
    assert recipe.confidence == 0.0
    assert recipe.report_id == "RCP-20260713-SIMCH5-0017"
    assert recipe.escalate_reason is not None


# --- replay 소스 무중단 (헌법 6-2) --------------------------------------------
def test_replay_skips_broken_and_parses_29() -> None:
    """fixtures 30건 중 파손 1건은 스킵되고 29건만 방출된다 (파이프라인 무중단)."""
    alerts = list(iter_replay_alerts(FIXTURES))
    assert len(alerts) == 29


def test_replay_end_to_end_report_count() -> None:
    """관통: 29건 재생 시 게이트 통과 건마다 3건 — 총 리포트 = 통과건수 × 3."""
    alerts = list(iter_replay_alerts(FIXTURES))
    gate_open = [a for a in alerts if a.context_score >= 31]
    total = 0
    for a in alerts:
        total += len(_run(a))
    assert total == len(gate_open) * 3
