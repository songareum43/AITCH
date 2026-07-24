"""Context Score 배점 설정 (B 확정 — 설계 §4 가안 v0 → params flat 키).

스펙: Docs/spec/B4-1_Step3-4_collector_score_스펙플랜.md §2 결정2·§8.
설계 §4는 배점을 "이해용 가안"으로 두고 확정을 B4-1에 위임했다. 이 모듈은 그 확정값을
담는 주입식 설정(dataclass)이며, 축 함수(score_spc·score_tttm)는 cfg만 읽는다(매직넘버 금지).

키 등재 규약(스펙 §8 · `params.yaml:66` 합의): 별도 `context_score:` 섹션 금지 →
`spc.context_score_*` **flat 키**. **k_sigma·tttm 임계는 신규 키 없이 기존 키 재사용** —
`limit_engine.control_limit_k_sigma`(σ 유도) · `spc.tttm_warning`/`spc.tttm_critical`(밴드 경계).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from src.agent_b_spc.config_util import _key, _section   # 부재 시 명시 실패(헌법 6-1)

CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "params.yaml"


@dataclass(frozen=True)
class ContextScoreConfig:
    """축 배점(순수 함수 주입용). 필드 = params 명시 매핑(키명 복제 금지 — RecalcConfig 패턴)."""

    rule_base: dict                         # rule_id → 기본점 (축 내 max 대표점, 그룹핑 A1)
    size_per_sigma: float                   # 위반 크기 — 초과 1σ당 가산
    persistence_bonus: float                # e2 — v0 보류(선등재·미사용, 스펙 결정1)
    tttm_warning: float                     # TTTM score warning 경계 (기존 spc.tttm_warning 재사용)
    tttm_critical: float                    # TTTM score critical 경계 (기존 spc.tttm_critical 재사용)
    tttm_warning_pts: float                 # warning 밴드 가점
    tttm_critical_pts: float                # critical 밴드 가점
    reference_suspect_penalty: float        # reference_suspect=true 감점(양수 — e4에서 뺀다)
    transient_discount: float               # m1 — combine(공동)이 소비(과도 ×0.5). 축은 안 씀
    k_sigma: float                          # σ 유도 상수 (기존 limit_engine.control_limit_k_sigma 재사용)

    @classmethod
    def load(cls, path=CONFIG_PATH) -> "ContextScoreConfig":
        """params.yaml → ContextScoreConfig. flat 키 + 재사용 키(k_sigma·tttm 임계) 명시 매핑."""
        with open(path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        spc = _section(cfg, "spc", path)
        le = _section(cfg, "limit_engine", path)
        rb = _key(spc, "context_score_rule_base", "spc", path)
        return cls(
            rule_base={str(k): float(v) for k, v in rb.items()},
            size_per_sigma=float(_key(spc, "context_score_size_per_sigma", "spc", path)),
            persistence_bonus=float(_key(spc, "context_score_persistence_bonus", "spc", path)),
            tttm_warning=float(_key(spc, "tttm_warning", "spc", path)),           # 재사용
            tttm_critical=float(_key(spc, "tttm_critical", "spc", path)),         # 재사용
            tttm_warning_pts=float(_key(spc, "context_score_tttm_warning_pts", "spc", path)),
            tttm_critical_pts=float(_key(spc, "context_score_tttm_critical_pts", "spc", path)),
            reference_suspect_penalty=float(
                _key(spc, "context_score_reference_suspect_penalty", "spc", path)),
            transient_discount=float(_key(spc, "context_score_transient_discount", "spc", path)),
            k_sigma=float(_key(le, "control_limit_k_sigma", "limit_engine", path)),   # 재사용
        )
