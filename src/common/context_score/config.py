"""Context Score 축 배점 설정 (B 확정 — 설계 §4 가안 → params `spc.context_score_weights`).

설계 문서 `docs/Context_Score_알람_게이트_설계_v1.md` §4는 배점을 "이해용 PM 가안 v0"으로
두고 **확정 산식·배점은 B4-1에서 B가 정하고 params에 등재**하도록 위임했다. 이 모듈은 그
확정값을 담는 주입식 설정(dataclass)이며, 축 함수(score_spc·score_tttm)는 이 cfg만 읽는다
(매직넘버 인라인 금지, 헌법 6-1 / 계획서 §4-②).

배점 근거(가안 v0 → B 확정):
- 룰 기본점: N1 10 / N2·N4 12 / N3 15 / N5~N8 12 (가안 "N5~N8 10~15" 중앙값 확정)
- 지속성: run 룰(N2~N8) 발동 시 +10  · 위반크기: 초과 σ당 +5 (N1 계열)
- TTTM: score≥2 +15 / ≥3 +30 · reference_suspect −20
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "params.yaml"


@dataclass(frozen=True)
class ScoreConfig:
    """축 배점(순수 함수 주입용). 필드 = params `spc.context_score_weights` 키 명시 매핑."""

    rule_base: dict                         # rule_id → 기본점 (그룹핑 A1: 축 내 max 대표점)
    persistence_rules: frozenset            # run 룰 집합(지속성 보너스 대상 — N1 단발 제외)
    persistence_bonus: float                # 연속 윈도우 유지(run 룰) 발동 시 가산
    size_per_sigma: float                   # 위반 크기 — 초과 1σ당 가산 (N1 계열)
    sigma_k: float                          # σ 유도 상수 — sigma 그룹 밴드=±kσ → σ=(ucl−lcl)/2k
    tttm_warning_threshold: float           # TTTM score warning 경계 (2.0)
    tttm_critical_threshold: float          # TTTM score critical 경계 (3.0)
    tttm_warning_points: float              # warning 밴드 가점
    tttm_critical_points: float             # critical 밴드 가점
    tttm_reference_suspect_penalty: float   # reference_suspect=true 감점 (음수)

    @classmethod
    def load(cls, path=CONFIG_PATH) -> "ScoreConfig":
        """params.yaml `spc.context_score_weights` → ScoreConfig. 키 누락은 KeyError(조기 실패)."""
        with open(path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        w = (cfg.get("spc") or {}).get("context_score_weights")
        if not w:
            raise KeyError(f"params.yaml에 spc.context_score_weights 없음: {path}")
        return cls(
            rule_base={str(k): float(v) for k, v in w["rule_base"].items()},
            persistence_rules=frozenset(w["persistence_rules"]),
            persistence_bonus=float(w["persistence_bonus"]),
            size_per_sigma=float(w["size_per_sigma"]),
            sigma_k=float(w["sigma_k"]),
            tttm_warning_threshold=float(w["tttm_warning_threshold"]),
            tttm_critical_threshold=float(w["tttm_critical_threshold"]),
            tttm_warning_points=float(w["tttm_warning_points"]),
            tttm_critical_points=float(w["tttm_critical_points"]),
            tttm_reference_suspect_penalty=float(w["tttm_reference_suspect_penalty"]),
        )
