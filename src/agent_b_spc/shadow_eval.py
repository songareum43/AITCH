"""실력치 재설정 섀도 평가 (B5-1b) — 승인 필요 재설정을 **적용 전** replay로 채점.

승인이 필요한 관리선 재설정(이상 대응·Qual 후 재산정·상한 초과)을 실제 적용하기 전에,
과거 wafer를 구/신 관리선으로 각각 replay해서 **① 오탐(가성알람) 감소** 와 **② 미탐** 을
채점하는 순수 함수다. 상한 내 정기 자동 재설정은 섀도 없이 즉시 적용이라 대상 밖(트리거는
호출자 — 합의안 A5).

경계: **순수 점수 계산만.** 트리거 게이팅·DB 영속·발행·실제 적용·사후 검증(지연 라벨)은
이월(호출자·승인 워크플로). side-effect 0 — 과거 데이터만 읽는다(헌법 1-3).

미탐 채점은 **안전 지표**라 멘토 확정 대기 → `missed_fn` seam으로 격리. `missed_fn=None`이면
verdict=UNKNOWN(거짓 PASS 방지). 오탐·verdict 경로는 완전 동작.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import yaml

from src.agent_b_spc.config_util import _key, _section
from src.agent_b_spc.nelson_engine import NelsonEngine, Point

logger = logging.getLogger(__name__)

CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "params.yaml"


@dataclass(frozen=True)
class ShadowConfig:
    """섀도 평가 임계 (A5/A6). 신규 config 0 — 기존 키를 속성명으로 명시 매핑한다.

    키는 **2개 섹션**에 흩어져 있다(네임스페이스 주의): shadow 3키는 `limit_engine:`,
    `time_gap_threshold_hours`는 `spc:`. config 키명을 속성명으로 복제하지 않고(예:
    shadow_pass_* → missed_max) 명시 매핑해 AttributeError를 막는다(RecalcConfig 패턴).
    """

    reduction_min_pct: float                # A6 — 오탐 감소 최소 (통과 기준)
    missed_max: int                         # A6 — 미탐 허용 최대 (0)
    n_wafers: int                           # A5 — replay 표본 수 (호출자가 집계에 사용)
    time_gap_hours: float                   # Nelson 버퍼 리셋 시간공백 임계 (replay hermetic)

    @classmethod
    def load(cls, path=CONFIG_PATH) -> "ShadowConfig":
        with open(path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        le = _section(cfg, "limit_engine", path)
        spc = _section(cfg, "spc", path)
        return cls(
            reduction_min_pct=float(
                _key(le, "shadow_pass_false_alarm_reduction_min_pct", "limit_engine", path)),
            missed_max=int(_key(le, "shadow_pass_missed_detection_max", "limit_engine", path)),
            n_wafers=int(_key(le, "shadow_eval_wafers", "limit_engine", path)),
            time_gap_hours=float(_key(spc, "time_gap_threshold_hours", "spc", path)),
        )


def _replay_flagged(limits: dict, points: list[Point], group_key: tuple,
                    cfg: ShadowConfig) -> int:
    """관리선 `limits`로 순차 replay → 위반 낸 distinct wafer 수.

    Nelson은 stateful(순차 룰: N2 9연속 등)이라 한 엔진에 시간순 feed한다. 구/신은 각각
    **새 NelsonEngine**을 써 상태를 격리한다. 단일 그룹(whitelist={group_key})이라 wafer당
    1 point → set(위반 wafer_id) 크기 = 위반 wafer 수. `feed`는 항상 list 반환([]=위반없음).
    """
    eng = NelsonEngine(limits, whitelist={group_key}, time_gap_hours=cfg.time_gap_hours)
    return len({p.wafer_id for p in points if eng.feed(p)})


def _verdict(reduction: float, missed: int | None, cfg: ShadowConfig,
             measurable: bool) -> str:
    """지표 → 파생 verdict (A6 자체 완결 게이트: 미탐 0 & 오탐 감소 ≥ 임계 → PASS)."""
    if not measurable:                      # 구=0 → 감소율 정의 불가 → 판정 유보
        return "UNKNOWN"
    if missed is None:                      # 미탐 seam 미정 → 거짓 PASS 방지
        return "UNKNOWN"
    return "PASS" if (missed <= cfg.missed_max and reduction >= cfg.reduction_min_pct) else "FAIL"


def evaluate_shadow(old_limits: dict, new_limits: dict, points: list[Point],
                    cfg: ShadowConfig, *, group_key: tuple, missed_fn=None) -> dict:
    """구/신 관리선으로 replay → 오탐 감소율·미탐(seam)·verdict (단일 그룹, 순수).

    `new_limits`는 호출자가 current row에 proposal delta를 오버레이한 것(limit_version·
    method는 current 승계 — Nelson `_make_violation`이 limit_version을 무조건 읽으므로 누락
    시 KeyError). `points`는 시간순 replay 표본(방어적으로 재정렬). `missed_fn(new_limits,
    points, group_key) -> int | None`은 미탐 seam(None=미정 → verdict UNKNOWN); 방식별 추가
    입력은 호출자가 partial로 바인딩해 3-인자 계약을 유지한다.
    """
    points = sorted(points, key=lambda p: p.timestamp)   # 방어 정렬 (ISO str=시간순, stable)
    old_flagged = _replay_flagged(old_limits, points, group_key, cfg)
    new_flagged = _replay_flagged(new_limits, points, group_key, cfg)
    measurable = old_flagged > 0
    reduction = 0.0 if not measurable else (old_flagged - new_flagged) / old_flagged * 100
    missed = None if missed_fn is None else missed_fn(new_limits, points, group_key)
    verdict = _verdict(reduction, missed, cfg, measurable)
    logger.info("섀도 평가 %s: 구 %d→신 %d 위반 wafer (감소 %.1f%%), 미탐=%s → %s",
                group_key, old_flagged, new_flagged, reduction, missed, verdict)
    return {
        "group_key": group_key,
        "n_wafers": len(points),
        "false_alarm_reduction_pct": round(reduction, 1),
        "old_violating_wafers": old_flagged,
        "new_violating_wafers": new_flagged,
        "missed_detection": missed,          # None = 미정(seam)
        "verdict": verdict,                  # PASS / FAIL / UNKNOWN
    }
