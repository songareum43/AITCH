# -*- coding: utf-8 -*-
"""멀티챔버 복제 엔진 — P3-1 (E1=6대, E3=오프셋 ±0.5σ).

실데이터(단일 챔버)를 가상 챔버 N대로 복제한다:
  - 챔버별 고정 오프셋: 센서별 std × U(-offset_sigma, +offset_sigma) — 시드 고정(재현성)
  - 행 단위 노이즈: 센서별 std × N(0, noise_sigma)
  - wafer 단위 라운드로빈 분배 (챔버들이 병렬로 wafer를 처리하는 효과)
  - 챔버별 pm_count: C33(RF time) 리셋 감지로 증가

wafer_id 규칙: 원본 wafer_id에 챔버 접미사 부여 (예: C64_516_CH3) — 챔버 간 중복 방지.
"""

import logging

import numpy as np
import pandas as pd

log = logging.getLogger("chamber-replicator")

# 오프셋·노이즈를 적용하지 않는 컬럼 (식별자·플래그·카운터·시간류)
NON_PERTURB_COLUMNS = {
    "C6", "C7", "C10", "C20", "C22", "C23", "C33", "C34", "C39",
    "C41", "C42", "C46", "C50", "C59", "C60", "C64",
}


class ChamberReplicator:
    """단일 챔버 실데이터 → 가상 챔버 N대 스트림."""

    def __init__(self, df: pd.DataFrame, chamber_count: int,
                 offset_sigma: float, noise_sigma: float = 0.05, seed: int = 42,
                 stats_df: "pd.DataFrame | None" = None):
        """df는 원본 순서(시간순) 그대로여야 한다.

        stats_df: std·offset 계산용 모집단(기본=df). replay는 seg1로 좁히되(df) 통계는 전체로
        유지하려면 stats_df=전체 df를 넘긴다 — chamber_offsets(B 시딩) 재현성 보존
        (PM 결정 2026-07-28: replay만 seg1, offset std는 불변 — C17 오탐 수정, offset·재시딩 무영향).
        """
        self.df = df
        self.chamber_count = chamber_count
        self.rng = np.random.default_rng(seed)
        stats = stats_df if stats_df is not None else df

        # 센서별 std (수치 컬럼만) — stats(전체 모집단) 기준: offset 스케일 재현성 소스
        numeric = stats.select_dtypes(include=[np.number]).columns
        self._std = {
            c: float(stats[c].std()) for c in numeric
            if c not in NON_PERTURB_COLUMNS and stats[c].std() > 0
        }

        # 챔버별 고정 오프셋 (E3: ±offset_sigma × std 내 균등)
        self.offsets: dict[str, dict[str, float]] = {}
        for i in range(1, chamber_count + 1):
            ch = f"SIM_CH_{i}"
            self.offsets[ch] = {
                c: float(self.rng.uniform(-offset_sigma, offset_sigma) * s)
                for c, s in self._std.items()
            }
        self.noise_sigma = noise_sigma
        log.info(f"챔버 {chamber_count}대 오프셋 생성 (±{offset_sigma}σ, seed={seed}, "
                 f"stats={'전체' if stats_df is not None else 'replay'})")

        # wafer 경계 인덱스 (df = replay 소스, 원본 순서 보존)
        self._wafer_groups = [g for _, g in df.groupby("C64", sort=False)]
        log.info(f"replay wafer {len(self._wafer_groups):,}장 로드")

    def perturb(self, chamber_id: str, col: str, value: float) -> float:
        """챔버 오프셋 + 행 노이즈 적용."""
        s = self._std.get(col)
        if s is None or pd.isna(value):
            return value
        noise = float(self.rng.normal(0.0, self.noise_sigma * s))
        return value + self.offsets[chamber_id][col] + noise

    # PM 리셋 판정: C33이 직전 대비 이 비율 미만으로 떨어져야 리셋으로 인정
    # (±1 수준의 자연 요동을 리셋으로 오인하지 않기 위함 — 진짜 리셋은 예: 39 → 1)
    PM_RESET_DROP_RATIO = 0.5

    def stream_wafers(self, loop: bool = False):
        """(chamber_id, wafer_rows(DataFrame), chamber_wafer_index, pm_count) 제너레이터.

        라운드로빈: wafer k를 챔버 (k mod N)+1에 배정 — 전 챔버가 유사 속도로 진행.
        pm_count: 챔버별로 C33 급락(리셋) 감지 시 +1 (요동은 무시 — DROP_RATIO).
        """
        pm_count = {f"SIM_CH_{i}": 0 for i in range(1, self.chamber_count + 1)}
        last_c33 = {f"SIM_CH_{i}": None for i in range(1, self.chamber_count + 1)}
        wafer_idx = {f"SIM_CH_{i}": 0 for i in range(1, self.chamber_count + 1)}

        run = 0
        while True:
            run += 1
            for k, wafer in enumerate(self._wafer_groups):
                ch = f"SIM_CH_{(k % self.chamber_count) + 1}"
                c33 = float(wafer["C33"].iloc[0]) if pd.notna(wafer["C33"].iloc[0]) else None
                if (c33 is not None and last_c33[ch] is not None
                        and c33 < last_c33[ch] * self.PM_RESET_DROP_RATIO):
                    pm_count[ch] += 1
                    log.info(f"🔧 {ch} PM 리셋 감지 (C33 {last_c33[ch]} → {c33}) — pm_count={pm_count[ch]}")
                if c33 is not None:
                    last_c33[ch] = c33
                wafer_idx[ch] += 1
                yield ch, wafer, wafer_idx[ch], pm_count[ch]
            if not loop:
                return
            log.info(f"🔄 리플레이 루프 — Run #{run} 종료, 처음부터 재시작")
