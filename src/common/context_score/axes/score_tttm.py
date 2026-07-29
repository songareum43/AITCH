# =============================================================================
# axes/score_tttm.py   —  [담당: B]  Step4  · TTTM 축 순수 서브함수 (그룹핑 A2)
# =============================================================================
# 스펙: Docs/spec/B4-1_Step3-4_collector_score_스펙플랜.md §6.
# 역할: TTTM chamber_rollup → TTTM 기여 점수(raw float·부작용 0).
#
# [산식]  A2 = e4 − e5  (같은 산식 앞뒷면 → net)
#   e4 : score(=|gap_σ|) ≥ critical(3.0) → critical_pts(30) / ≥ warning(2.0) → warning_pts(15) / 그 외 0
#   e5 : reference_suspect=true → reference_suspect_penalty(20) 감점
#   반환 A2 = e4 − e5  (음수 허용 — 참조 오염이 총점을 끌어내림. 전역 clip은 combine)
#
# [규칙] 임계(warning 2.0·critical 3.0)는 기존 spc 키 재사용 · 매직넘버 cfg · 순수 · print 금지.
# =============================================================================
from __future__ import annotations

from src.common.context_score.config import ContextScoreConfig


def _parts(tttm: dict | None, cfg: ContextScoreConfig) -> tuple:
    """TTTM rollup → `(e4, e5)` — **산식 단일 소스**(`score_tttm`·`explain_tttm` 공용).

    `e5`는 **양수로** 반환한다(감점 크기). 부호는 소비 측에서 뺀다 — 계측 로그에
    "감점 20이 걸렸다"를 그대로 싣기 위함(Step 6 T5: e5 음수가 타 축을 상쇄하는지 추적).
    """
    if not tttm:
        return 0.0, 0.0
    raw = tttm.get("score")
    # 비수치(str 등)·bool·결측은 0 취급 — `>=` 비교 TypeError 방지(§4-3 total 계약·방어 깊이)
    score = raw if isinstance(raw, (int, float)) and not isinstance(raw, bool) else 0.0
    if score >= cfg.tttm_critical:
        e4 = cfg.tttm_critical_pts
    elif score >= cfg.tttm_warning:
        e4 = cfg.tttm_warning_pts
    else:
        e4 = 0.0
    e5 = cfg.reference_suspect_penalty if tttm.get("reference_suspect") else 0.0
    return e4, e5


def score_tttm(tttm: dict | None, cfg: ContextScoreConfig) -> float:
    """TTTM chamber_rollup → TTTM 축 raw 기여 (순수·부작용 0).

    e4(밴드 가점) − e5(reference_suspect 감점)의 net. 감점이 가점보다 크면 음수가 될 수 있고
    (참조 오염 신호가 총점을 끌어내림), 전역 0~100 clip·floor는 combine(공동)이 책임진다.
    rollup 결측(None·빈 dict, warmup 미충전)은 0.
    """
    e4, e5 = _parts(tttm, cfg)
    return e4 - e5


def explain_tttm(tttm: dict | None, cfg: ContextScoreConfig) -> dict:
    """TTTM 축 element 분해 — 계측 전용(Step 6 P0-1). **점수 무영향·순수**.

    `e5`는 감점 **크기**(양수)다. 로그에서 `e4 - e5`가 축 값과 일치해야 한다(재구성 검증).
    `top_gap_sensor`는 rollup 대표 센서 — T5(감점 양방향)에서 어느 센서가 견인했는지 추적용.
    """
    e4, e5 = _parts(tttm, cfg)
    return {
        "e4": e4, "e5": e5,
        "tttm_score": (tttm or {}).get("score"),
        "tttm_top_sensor": (tttm or {}).get("top_gap_sensor"),
        "reference_suspect": bool((tttm or {}).get("reference_suspect")),
    }
