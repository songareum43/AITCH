# =============================================================================
# axes/score_tttm.py   —  [담당: B]  Step4  · TTTM 축 순수 서브함수
# =============================================================================
# 역할: TTTM chamber_rollup 을 받아 TTTM 기여 점수(float)를 산출한다.
#
# [입력]  joined["tttm"] — chamber_rollup dict {score, reference_suspect, ...}
#          (tttm_engine.chamber_rollup 정합) · warmup 미충전 챔버는 None
#
# [점수 구성]  (설계 §4 가안 → B 확정, 배점은 cfg 주입)
#   score 밴드 : ≥ critical(3.0) → +critical / ≥ warning(2.0) → +warning
#   reference_suspect=true : +penalty(음수 −20) — 기준(fleet) 오염 감점(그룹핑 A2)
#
# [규칙]
#   - 이탈 판정 상세는 Docs/TTTM_이탈판정_정리_v1.md 준수.
#   - 센서 C코드 원칙(6-4). 매직넘버 금지 → cfg(params.yaml). 순수·docstring·print 금지.
# =============================================================================
from __future__ import annotations

from src.common.context_score.config import ScoreConfig


def score_tttm(tttm: dict | None, cfg: ScoreConfig) -> float:
    """TTTM chamber_rollup → TTTM 축 기여 점수 (순수·부작용 0).

    score 밴드 가점(warning/critical)에 reference_suspect 감점을 더한다. 감점은 독립항이라
    저 score라도 suspect면 음수 기여가 나올 수 있다(기준 오염 신호). rollup 결측(None,
    warmup 미충전)은 0.

    ⚠️ **combine 계약(A2 net·미탐 0)**: 이 축의 음수는 **TTTM 자기 양점만 상쇄**해야 하며
    (A2 "net 산출"), 다른 축(SPC·AE)의 실제 증거를 깎아 미탐을 내면 안 된다. 따라서 combine은
    **축 간 합산 전 이 축을 0으로 floor**해야 한다(음수 TTTM이 SPC 결함을 지워 알람이 억제되는
    회귀 방지 — 검토 MEDIUM). 단 4챔버 공통원인 상쇄(그룹핑 B3)는 Step 6 cross-channel에서 별도.
    """
    if not tttm:
        return 0.0
    score = tttm.get("score") or 0.0
    s = 0.0
    if score >= cfg.tttm_critical_threshold:
        s += cfg.tttm_critical_points
    elif score >= cfg.tttm_warning_threshold:
        s += cfg.tttm_warning_points
    if tttm.get("reference_suspect"):
        s += cfg.tttm_reference_suspect_penalty
    return s
