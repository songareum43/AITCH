# =============================================================================
# axes/score_spc.py   —  [담당: B]  Step4  · SPC 축 순수 서브함수
# =============================================================================
# 역할: Nelson 위반 리스트(violations)를 받아 SPC 기여 점수(float)를 산출한다.
#
# [입력]  joined["violations"] — Nelson 위반 dict 전체 리스트 (nelson_engine
#          _make_violation 정합: rule_id·current_value·control_limit_upper/lower)
#
# [점수 구성]  (설계 §4 가안 → B 확정, 배점은 cfg=params 주입)
#   base        = max(rule_base[rule_id])   # 그룹핑 A1: 축 내 룰 점수 "합산 금지" → 대표 룰 1개
#   persistence = +bonus (run 룰 N2~N8 발동 시 1회 — 연속 윈도우 유지)
#   size        = size_per_sigma × max(초과 σ)   # 위반 크기 (N1 계열), σ=(ucl−lcl)/2k 유도
#   score_spc   = base + persistence + size
#
# [규칙]
#   - SHAP 독립 채널 원칙(3-3): 룰 로직이 SHAP 순위를 수정 안 함(별도 spc_flags 채널).
#   - 센서 C코드 그대로(6-4). 매직넘버 금지 → cfg(params.yaml).
#   - 예외 그룹(KEEP*/분위수)은 엔진 책임 — 이 함수는 넘어온 관리선을 신뢰해 이탈폭만 계산.
#   - 순수(부작용 0)·docstring·print 금지.
# =============================================================================
from __future__ import annotations

import logging

from src.common.context_score.config import ScoreConfig

logger = logging.getLogger(__name__)


def _exceedance_sigma(v: dict, cfg: ScoreConfig) -> float:
    """위반의 관리선 초과폭을 σ 단위로 (상·하한 대칭, 밴드 내면 0).

    sigma 그룹 밴드는 center±kσ라 σ=(ucl−lcl)/2k로 유도한다(위반 dict에 σ 미포함).
    분위수 그룹은 밴드가 σ 기반이 아니나, 밴드폭 대비 초과 비율이라 단조성은 유지된다.
    퇴화 밴드(ucl≤lcl)는 0으로 방어(0 나눗셈 회피).
    """
    ucl, lcl, cur = v["control_limit_upper"], v["control_limit_lower"], v["current_value"]
    band = ucl - lcl
    if band <= 0:
        return 0.0
    sigma = band / (2.0 * cfg.sigma_k)
    exceed = max(cur - ucl, lcl - cur, 0.0)     # 상한 초과 or 하한 미달 or 밴드 내(0)
    return exceed / sigma


def _stream_key(v: dict) -> tuple:
    """스트림 식별 = (챔버×센서×step×sensor_window) — control_limits 유니크 키(넬슨 §1)."""
    return (v.get("chamber_id"), v.get("sensor_id"), v.get("step"), v.get("sensor_window"))


def _stream_score(vs: list, cfg: ScoreConfig) -> float:
    """단일 스트림 위반들 → 대표 룰점(max) + 지속성(run 룰 1회) + 크기(max 초과σ) — A1 집계."""
    for v in vs:                                     # 미등록 rule_id는 기본점 0 — 조용히 삼키지 말고 경고
        if v["rule_id"] not in cfg.rule_base:
            logger.warning("score_spc: 미등록 rule_id=%s → 기본점 0 (params rule_base 확인)", v["rule_id"])
    base = max(cfg.rule_base.get(v["rule_id"], 0.0) for v in vs)
    persistence = cfg.persistence_bonus if any(
        v["rule_id"] in cfg.persistence_rules for v in vs) else 0.0
    size = cfg.size_per_sigma * max(_exceedance_sigma(v, cfg) for v in vs)
    return base + persistence + size


def score_spc(violations: list, cfg: ScoreConfig) -> float:
    """Nelson 위반 리스트 → SPC 축 기여 점수 (순수·부작용 0).

    **스트림별 집계 → 스트림 간 max** (그룹핑 A1). violations는 한 wafer의 **멀티 센서**
    위반 전체라, 스트림(챔버×센서×step×window)마다 A1 집계(대표 룰점 max + 지속성 + 크기)를
    낸 뒤 스트림들 중 **최댓값**을 축 점수로 쓴다. flat 집계하면 한 센서의 modifier가 다른
    센서 대표점에 붙어 가짜 super-event가 되어(이중·삼중 계상 §0) 오탐이 뜬다.

    스트림 간 결합 방식(max / 포화합 / soft-OR)은 설계 §5에서 **실데이터 후 확정**으로 열려
    있어 여기선 보수적(오탐 회피) max를 naive 기본값으로 둔다 — 정교화는 Step 6. 위반 없으면 0.
    (축 **간** 결합은 combine 담당 — 여기는 SPC 단일 축.)
    """
    if not violations:
        return 0.0
    streams: dict[tuple, list] = {}
    for v in violations:
        streams.setdefault(_stream_key(v), []).append(v)
    return max(_stream_score(vs, cfg) for vs in streams.values())
