"""B4-3: 실력치 재산정 엔진 코어 (순수).

정기 리캘리 시점에 `(group_key, 최근 N장 값, 현행 관리선, 리셋 기준점, 분해능)`을 받아
새 관리선을 재산정하고, 이동량(σ 단위)에 따라 **변화없음/자동적용/승인대기**를 판정한다.
DB·Kafka를 모르는 순수 코어 — 라이브 수급·게이팅은 B5-1 이월(설계 §9).

산식은 `initial_limits.compute_group_limits`를 공유해 initial과 recalc가 동일하게 한다.
자(尺)는 robust σ: 1회 이동은 활성 σ 기준(A2), 누적은 사이클 시작 σ 기준(A3, telescoping).

확정 파라미터는 config/params.yaml에서 로드한다 (헌법 6-1).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from src.agent_b_spc.config_util import _section, _key
from src.agent_b_spc.initial_limits import LimitConfig
# q↔k 정합 가드는 tttm과 동일 함수 재사용 — 재정의 금지(리뷰 L7, σ_ref 역산 정합 #12)
from src.agent_b_spc.tttm_engine import _check_q_k

# 저장소 루트의 공유 파라미터 파일 (헌법 6-1)
CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "params.yaml"


@dataclass(frozen=True)
class RecalcConfig:
    """재산정 엔진 파라미터. 산식 파라미터는 LimitConfig를 합성으로 품는다 (리뷰 M1).

    필드명을 config 키명(control_limit_k_sigma)으로 복제하면 LimitConfig 속성(k_sigma)과
    어긋나 산식 호출에서 AttributeError → 기존 LimitConfig 재사용으로 단일 소스 유지.
    산식 호출은 `compute_group_limits(values, cfg.limit)`.
    """
    limit: LimitConfig
    deadband_k_se: float                    # dead_band = k×SE (A10)
    reset_delta_max_sigma: float            # cap_1 — 1회 재설정 폭 상한 (A2)
    reset_cum_max_sigma_per_cycle: float    # cap_cum — 사이클 누적 상한 (A3)
    min_group_n: int                        # 소표본 가드 (재산정 소표본 — spc절 min_group_n 재활용)

    @classmethod
    def load(cls, path=CONFIG_PATH) -> "RecalcConfig":
        with open(path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        le = _section(cfg, "limit_engine", path)
        spc = _section(cfg, "spc", path)
        limit = LimitConfig.load(path)
        _check_q_k(limit.q_high, limit.k_sigma)      # #12 정합 가드 (q_high Φ⁻¹ ≈ k_sigma)
        return cls(
            limit=limit,
            deadband_k_se=float(_key(le, "recalc_deadband_k_se", "limit_engine", path)),
            reset_delta_max_sigma=float(_key(le, "reset_delta_max_sigma", "limit_engine", path)),
            reset_cum_max_sigma_per_cycle=float(
                _key(le, "reset_cum_max_sigma_per_cycle", "limit_engine", path)),
            min_group_n=int(_key(spc, "min_group_n", "spc", path)),
        )
