# =============================================================================
# axes/score_spc.py   —  [담당: B]  Step4  · SPC 축 순수 서브함수 (그룹핑 A1)
# =============================================================================
# 스펙: Docs/spec/B4-1_Step3-4_collector_score_스펙플랜.md §5.
# 역할: Nelson 위반 리스트(joined["violations"]) → SPC 기여 점수(raw float·부작용 0).
#
# [산식]  스트림(챔버×recipe×step×window×센서)별 A1 집계 → 스트림 간 max
#   e1 = max(rule_base[rule_id])          # 룰 점수 합산 금지 — 대표 룰 1개(이중계상 방지)
#   e3 = size_per_sigma × max(초과σ)      # 위반 크기. σ=(UCL−LCL)/2k. σ≤0이면 e3=0(e1 유지)
#   e2 = 0                                # 지속성 v0 보류(무상태론 연속유지 판정 불가·N3가 보상)
#   stream_score = e1 + e3  (캡 없음 — 전역 clip은 combine)
#   score_spc = max(stream_score)         # 위반 0 → 0.0
#
# [규칙] raw 기여(clip·과도할인·타축은 combine) · 매직넘버 cfg · 센서 C코드(6-4) · 순수 · print 금지.
# =============================================================================
from __future__ import annotations

import logging

from src.common.context_score.config import ContextScoreConfig

logger = logging.getLogger(__name__)

# 부록B 3-2 — 미등록 rule_id 최초 1회만 warning(이후 debug). 로그 전용 캐시라 반환값은 순수 불변.
_WARNED_UNKNOWN_RULES: set = set()


def _stream_key(v: dict) -> tuple:
    """스트림 식별 = (챔버×recipe×step×sensor_window×센서) — control_limits 유니크 키(넬슨 §1)."""
    return (v.get("chamber_id"), v.get("recipe_id"), v.get("step"),
            v.get("sensor_window"), v.get("sensor_id"))


def _exceedance_sigma(v: dict, cfg: ContextScoreConfig) -> float:
    """관리선 초과폭을 σ 단위로 (상·하한 대칭·밴드 내 0). σ=(UCL−LCL)/2k 유도.

    위반 dict엔 σ가 없어 sigma 그룹 밴드(center±kσ)에서 유도한다. **σ 가드(스펙 §5①)**:
    UCL−LCL ≤ 0(퇴화·flat)이면 0 반환(ZeroDivision 회피) — 호출부에서 e3만 0이 되고 e1은 유지.
    분위수 그룹은 밴드가 σ 기반이 아니나 밴드폭 대비라 단조성은 유지(엔진 sigma_ref 동일 한계).
    """
    ucl, lcl, cur = (v.get("control_limit_upper"), v.get("control_limit_lower"),
                     v.get("current_value"))
    if ucl is None or lcl is None or cur is None:   # 계약 위반 dict(키 결측) → 해당 위반만 e3=0(부록B 1-2②)
        logger.warning("score_spc: 위반 dict 관리선/현재값 키 결측 → e3=0 (rule_id=%r)", v.get("rule_id"))
        return 0.0
    band = ucl - lcl
    if band <= 0:
        return 0.0
    sigma = band / (2.0 * cfg.k_sigma)
    exceed = max(cur - ucl, lcl - cur, 0.0)
    return exceed / sigma


def _stream_parts(vs: list, cfg: ContextScoreConfig) -> tuple:
    """단일 스트림 위반들 → `(e1, e3)` — **산식 단일 소스**.

    `_stream_score`(점수)와 `explain_spc`(계측)가 공유한다. element 를 따로 계산하면
    두 곳이 어긋나므로 여기 한 곳에서만 만든다(Step 6 P0-1).
    """
    for v in vs:                                    # 미등록/결측 rule_id는 0점 — 조용히 삼키지 말고 경고
        rid = v.get("rule_id")                      # 부록B 1-2② — 직접 인덱싱 대신 .get(결측 무크래시)
        if rid not in cfg.rule_base:
            if rid not in _WARNED_UNKNOWN_RULES:    # 부록B 3-2 — 최초 1회만 warning(이후 debug, 로그 스팸 방지)
                _WARNED_UNKNOWN_RULES.add(rid)
                logger.warning("score_spc: 미등록 rule_id=%r → 기본점 0 (params rule_base 확인)", rid)
            else:
                logger.debug("score_spc: 미등록 rule_id=%r → 기본점 0", rid)
    e1 = max(cfg.rule_base.get(v.get("rule_id"), 0.0) for v in vs)
    e3 = cfg.size_per_sigma * max(_exceedance_sigma(v, cfg) for v in vs)
    return e1, e3                                   # e2(지속성) = 0 (스펙 결정1)


def _stream_score(vs: list, cfg: ContextScoreConfig) -> float:
    """단일 스트림 점수 = e1(대표 룰점) + e3(최대 초과σ×배점)."""
    e1, e3 = _stream_parts(vs, cfg)
    return e1 + e3


def _group_streams(violations: list) -> dict:
    """위반 리스트 → 스트림키별 그룹. `score_spc`·`explain_spc` 공용(그룹핑 단일 소스).

    비-dict 원소는 skip(§4-4 방어 깊이·total 계약).
    """
    streams: dict[tuple, list] = {}
    for v in violations:
        if not isinstance(v, dict):
            logger.warning("score_spc: 비-dict 위반 원소 skip: %r", v)
            continue
        streams.setdefault(_stream_key(v), []).append(v)
    return streams


def score_spc(violations: list, cfg: ContextScoreConfig) -> float:
    """Nelson 위반 리스트 → SPC 축 raw 기여 (순수·부작용 0).

    스트림(챔버×recipe×step×window×센서)별로 A1 집계(대표 룰점 + 크기)한 뒤 **스트림 간 결합**.
    violations는 한 wafer의 멀티 센서 위반 전체라, flat 집계하면 한 센서 modifier가 다른 센서
    대표점에 붙어 가짜 super-event(이중계상 §0)가 된다 → 반드시 스트림별. 위반 없으면 0.
    (축 **간** 결합·clip·과도 할인은 combine 담당 — 여기는 SPC 단일 축 raw.)

    **스트림 간 결합 = `s₁ + Σ(나머지) × cfg.stream_damping`** (s₁ = 최대 스트림 점수).
    `stream_damping = 0.0`(params 기본)이면 **현행 max 와 수학적으로 동일**하다 — 즉 이 키를
    도입해도 **거동은 안 바뀐다**. 값을 올리면 "여러 스트림이 동시에 걸렸다"는 **수렴 증거**가
    점수에 실린다.

    **왜 손잡이로 뒀나 (T14 · 2026-08-09)**: max 는 수렴 증거를 버린다 — 다센서 사건(C11·C17·C62
    +4σ)에서 발화 스트림이 평균 **7.96개**(정상 1.02개)인데 **1개만** 점수에 반영돼 첫 게이트
    통과가 **62장 지연**됐다. `d=0.2` 면 **1장**이고 정상 오탐은 0.44%→0.73% 에 그친다.
    그럼에도 **기본값을 0.0 으로 두는 이유**는, 집계 변경이 **점수 스케일**을 바꿔 게이트
    (`context_score_agent_min`)의 의미를 함께 바꾸기 때문이다 — **배점·임계는 세트로 확정**한다(G8).
    AE 배선 후 재측정 → G8 에서 기본값 결정. 그 전까지 이 키는 **A/B 측정 수단**이다.
    상세 = `analysis/step6/results/T14_stream_aggregate.md`.

    ⚠️ **스트림 *내부* e1 max(합산 금지)는 이 키와 무관하게 불변**이다 — 이중계상 방지라 별개 결정.
    """
    if not violations:
        return 0.0
    streams = _group_streams(violations)
    if not streams:                              # 전부 오염 → 기여 0 (max(빈) ValueError 회피)
        return 0.0
    scores = sorted((_stream_score(vs, cfg) for vs in streams.values()), reverse=True)
    if not cfg.stream_damping:                   # 0.0 — 현행 max 경로(부동소수 연산도 생략)
        return scores[0]
    return scores[0] + sum(scores[1:]) * cfg.stream_damping


def explain_spc(violations: list, cfg: ContextScoreConfig) -> dict:
    """SPC 축 element 분해 — 계측 전용(Step 6 P0-1). **점수에 영향 없음·순수**.

    `score_spc`가 고른 **대표 스트림**(스트림 간 max)의 `e1`·`e3`와 그 스트림 메타를 낸다.
    산식은 `_group_streams`·`_stream_parts`를 그대로 재사용하므로 로직 복제가 없다 —
    축 함수 시그니처(`-> float`)는 불변이고 이 함수는 **병렬 추가**다(계약 §4-② 보존).

    `rule_ids`는 대표 스트림이 아니라 **전체 위반**의 룰 목록이다(T11 공발화 매트릭스 입력) —
    "이 wafer에서 어떤 룰들이 같이 터졌나"가 관심사이므로 스트림 경계를 넘어 모은다.

    Returns:
        `{e1, e3, top_rule_id, top_sensor_id, top_step, top_sensor_window, rule_ids}`.
        위반이 없거나 전부 오염이면 element 0·메타 None·빈 목록.
    """
    empty = {"e1": 0.0, "e3": 0.0, "top_rule_id": None, "top_sensor_id": None,
             "top_step": None, "top_sensor_window": None, "rule_ids": []}
    if not violations:
        return empty
    streams = _group_streams(violations)
    if not streams:
        return empty

    key, vs = max(streams.items(), key=lambda kv: _stream_score(kv[1], cfg))
    e1, e3 = _stream_parts(vs, cfg)
    # 대표 룰 = 그 스트림에서 e1(최대 기본점)을 달성한 룰. 동점이면 먼저 나온 것.
    top_rule = next((v.get("rule_id") for v in vs
                     if cfg.rule_base.get(v.get("rule_id"), 0.0) == e1), None)
    _chamber, _recipe, step, window, sensor = key
    return {
        "e1": e1, "e3": e3,
        "top_rule_id": top_rule, "top_sensor_id": sensor,
        "top_step": step, "top_sensor_window": window,
        "rule_ids": sorted({v.get("rule_id") for vs_ in streams.values() for v in vs_
                            if v.get("rule_id") is not None}),
    }
