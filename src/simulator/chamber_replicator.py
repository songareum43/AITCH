# -*- coding: utf-8 -*-
"""멀티챔버 복제 엔진 — P3-1 (E1=6대, E3=오프셋 ±0.5σ).

실데이터(단일 챔버)를 가상 챔버 N대로 복제한다:
  - 챔버별 고정 오프셋: 센서별 std × U(-offset_sigma, +offset_sigma) — 시드 고정(재현성)
  - 행 단위 노이즈: **(recipe, step, C42)별** std × N(0, noise_sigma) — 전역 std 는 스텝 계단·점화 과도에서 수백 배 과대 (2026-07-30)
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

        # (recipe, step, C42)별 std — **노이즈 스케일 전용** (2026-07-30 수정).
        #   구현이 전역 std 하나로 노이즈를 만들었는데, 스텝 계단 센서(C62 등)는 전역 std가
        #   step 간 격차를 재서 step 내 변동의 수백 배가 된다 → 매 행 ~35σ 노이즈 → 관리선
        #   전건 이탈 (리허설 실측 2026-07-30: 3시간 위반 41k, N1 72%, 4챔버 동일).
        #   C42(과도/정착)까지 내리는 이유: step 4 는 플라즈마 점화라 과도 std(2,367)가
        #   정착 std(24.9)의 100배 — B 관리선은 sensor_window 별로 잡히므로 노이즈도 같은
        #   축으로 재야 한다. 실측 정합: 정착 노이즈 0.05×std 가 전 step 에서 B σ의 0.1σ 이내.
        #   (근거 = 데이터 사전 분석 원칙 — "전체 데이터 상관은 스텝별 계단이 만드는 허상")
        # ⚠️ 오프셋은 위(전역 std) **불변** — 챔버 정체성이자 B 시딩 재현성 소스 (7/28
        #   seg1 결정과 동일 패턴). rng 소비도 오프셋 루프가 먼저라 여기 추가 계산(pandas,
        #   rng 무소비)은 오프셋 값을 바꾸지 않는다 — 검증: 신구 오프셋 전 센서 일치 실측.
        self._std_rsw: dict[tuple, float] = {}               # (recipe, step, c42, col)
        self._std_sw: dict[tuple, float] = {}                # (step, c42, col) 폴백 — C6_1 소표본
        if {"C6", "C7", "C42"} <= set(stats.columns):
            g1 = stats.groupby(["C6", "C7", "C42"], sort=False)[list(self._std)].std()
            self._std_rsw = {(str(r), int(st), int(w), c): float(v)   # 키 = msg 표현(str/int)
                             for (r, st, w), row in g1.iterrows()
                             for c, v in row.items() if pd.notna(v) and v > 0}
            g2 = stats.groupby(["C7", "C42"], sort=False)[list(self._std)].std()
            self._std_sw = {(int(st), int(w), c): float(v) for (st, w), row in g2.iterrows()
                            for c, v in row.items() if pd.notna(v) and v > 0}
        # ── 주입 σ 자 (2026-07-31 재교정) ─────────────────────────────────────
        # B 의 관리선 σ = **replay 구간(seg1)의 wafer 평균 std** 임이 실측으로 확인됐다:
        #   C11 seg1 wafer-mean 35.96 vs B 35.619 (1.01배) · C17 2.359 vs 2.054 (1.15배)
        # 노이즈용 _std_rsw(전체·row 단위)를 주입에 쓰면 두 축이 다 어긋난다 —
        #   ⓐ 전체에는 리셋 전 레짐이 섞여 std 가 부풀고 (C17 41.7 vs 4.9)
        #   ⓑ row std 는 wafer 내부 변동이라 wafer 간 변동(관리선 자)과 다르다
        # 실측 사고: 스톰 4σ 지정 → 화면 81.8σ (C17, B σ 대비 20배 자).
        # 주입만 이 자를 쓴다. 노이즈는 row 단위가 맞으므로 _std_rsw 유지.
        self._std_inject: dict[tuple, float] = {}            # (recipe, step, c42, col)
        self._std_inject_sw: dict[tuple, float] = {}         # (step, c42, col) 폴백
        if {"C6", "C7", "C42", "C64"} <= set(df.columns):
            cols = [c for c in self._std if c in df.columns]
            wm = df.groupby(["C6", "C7", "C42", "C64"], sort=False)[cols].mean()
            g1 = wm.groupby(level=[0, 1, 2]).std()
            self._std_inject = {(str(r), int(st), int(w), c): float(v)
                                for (r, st, w), row in g1.iterrows()
                                for c, v in row.items() if pd.notna(v) and v > 0}
            g2 = wm.groupby(level=[1, 2]).std()
            self._std_inject_sw = {(int(st), int(w), c): float(v)
                                   for (st, w), row in g2.iterrows()
                                   for c, v in row.items() if pd.notna(v) and v > 0}

        log.info(f"챔버 {chamber_count}대 오프셋 생성 (±{offset_sigma}σ, seed={seed}, "
                 f"stats={'전체' if stats_df is not None else 'replay'}) · "
                 f"노이즈 std (recipe,step,C42)별 {len(self._std_rsw):,}키 · "
                 f"주입 std (replay wafer-mean) {len(self._std_inject):,}키")

        # wafer 경계 인덱스 (df = replay 소스, 원본 순서 보존)
        self._wafer_groups = [g for _, g in df.groupby("C64", sort=False)]
        log.info(f"replay wafer {len(self._wafer_groups):,}장 로드")

    def perturb(self, chamber_id: str, col: str, value: float,
                recipe=None, step=None, c42=None) -> float:
        """챔버 오프셋(전역 std — 불변) + 행 노이즈(해당 recipe·step·C42 의 std — 2026-07-30).

        노이즈 스케일 우선순위: (recipe, step, C42) → (step, C42) 폴백(C6_1 소표본 등)
        → **0 (노이즈 생략)**. 전역 std 로는 떨어지지 않는다 — 스텝 계단 센서에서 ~35σ
        노이즈가 됐던 원인이 그 폴백이다. 키 미전달(레거시 호출)·상수 센서도 생략 —
        잘못된 스케일로 흔드느니 안 흔드는 쪽이 안전.
        """
        s = self._std.get(col)
        if s is None or pd.isna(value):
            return value
        out = value + self.offsets[chamber_id][col]
        ns = (self._std_rsw.get((recipe, step, c42, col))
              or self._std_sw.get((step, c42, col)))
        if ns:
            out += float(self.rng.normal(0.0, self.noise_sigma * ns))
        return out

    def local_std(self, col: str, recipe=None, step=None, c42=None):
        """주입 σ 해석용 std — **B 관리선과 같은 자** (replay 구간 wafer 평균 std).

        시나리오의 `magnitude_sigma` 가 화면·B 판정에서 문자 그대로 N σ 로 읽히려면
        관리선 산출식과 같은 자를 써야 한다. B 실측 대조로 확정: seg1(replay) 구간의
        wafer 평균 std (C11 35.96 vs B 35.619 · C17 2.359 vs 2.054).
        우선순위 (recipe,step,C42) → (step,C42) → None(주입 생략 — 전역으로 떨어지지 않는다).
        """
        return (self._std_inject.get((recipe, step, c42, col))
                or self._std_inject_sw.get((step, c42, col)))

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
