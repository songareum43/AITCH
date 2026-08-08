# -*- coding: utf-8 -*-
"""AE 포화 재현용 입력 덤프 — 시뮬이 fdc.raw로 실제 발행한 센서값을 CSV로 복원.

배경: 2026-07-29 리허설에서 AE가 전 wafer를 ae=1.000(천장)으로 판정했다. AE 입력은
파일이 아니라 시뮬이 즉석 생성한 값(원본 replay + 챔버 오프셋/노이즈)이라 넘겨줄 파일이
없었다. 시뮬은 seed 고정이므로 여기서 동일하게 재현해 덤프한다.

**진단 설계 — 대조군 포함**: 같은 wafer를 두 벌 낸다.
  · `ae_input_sim.csv`     = 시뮬 발행값 (replicator.perturb 적용 — AE가 실제로 본 것)
  · `ae_input_control.csv` = 원본 replay값 (perturb 미적용 — AE 학습 분포와 동일 계열)
control은 정상(ae 낮음)인데 sim만 포화면 → **원인 = 챔버 오프셋/노이즈**로 확정된다.
둘 다 포화면 → 오프셋 무관(리플레이 세그먼트·피처 파이프라인 쪽) 이다.

주입(injector)은 적용하지 않는다 — 리허설에서 주입 없는 CH1·CH4도 포화였으므로 무관 변수.

사용:
    python scripts/dump_ae_input.py                 # 챔버당 10 wafer (기본)
    python scripts/dump_ae_input.py --per-chamber 25
출력: Data/ae_repro/ae_input_sim.csv · ae_input_control.csv (+ README.md)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from simulator.chamber_replicator import ChamberReplicator          # noqa: E402
from simulator.message_builder import (DEFAULT_CSV_PATH, DROP_COLUMNS,   # noqa: E402
                                       TOP_LEVEL_COLUMNS, load_params)

OUT_DIR = ROOT / "Data" / "ae_repro"


def main() -> None:
    ap = argparse.ArgumentParser(description="AE 포화 재현 입력 덤프")
    ap.add_argument("--csv", type=Path, default=DEFAULT_CSV_PATH)
    ap.add_argument("--per-chamber", type=int, default=10, help="챔버당 wafer 수")
    ap.add_argument("--out-suffix", default="", help="출력 파일명 접미 (세트 구분용)")
    ap.add_argument("--scenario", action="append", default=[],
                    help="주입 시나리오 yaml (반복 가능). 주면 sim 세트에 **주입까지** 반영한다 "
                         "— 새 주입 σ 자에서 AE 가 얼마나 반응하는지 보려면 필요 (2026-07-31)")
    ap.add_argument("--full-replay", action="store_true",
                    help="seg1 필터 무시 — 68일 전체(M-m-m-M 사이클 완전체) 리플레이. "
                         "CT² train/valid/test 분할용 (A 요청 2026-08-05: '최소 한 사이클'). "
                         "⚠️ seg0(리셋 전 레짐) 포함 — 소급 필터 통과 여부는 A 판단. "
                         "오프셋 자(stats_df=전체)는 원래부터 전체 기준이라 라이브 세계와 동일.")
    a = ap.parse_args()

    params = load_params()
    sim = params["simulator"]
    n_ch = sim["chamber_count"]

    print(f"[1/4] CSV 로드: {a.csv}")
    df_full = pd.read_csv(a.csv)
    try:                                   # 시뮬과 동일한 seg1 필터 (replay_post_reset_only)
        from simulator.message_builder import filter_post_reset
        df = (filter_post_reset(df_full)
              if (sim.get("replay_post_reset_only") and not a.full_replay) else df_full)
        if a.full_replay:
            print("       ⚠️ full-replay: seg1 필터 해제 — 68일 전체 (seg0 레짐 포함)")
    except ImportError:
        df = df_full

    # 시뮬과 동일 파라미터·시드 — 오프셋 재현성 (kafka_producer.run과 같은 인자)
    rep = ChamberReplicator(df, n_ch, sim["chamber_offset_sigma"],
                            noise_sigma=sim["chamber_noise_sigma"], stats_df=df_full)
    print(f"[2/4] replicator: 챔버 {n_ch} · offset_sigma {sim['chamber_offset_sigma']} "
          f"· noise {sim['chamber_noise_sigma']} · seed 42")

    # 주입(옵션) — 기본은 미적용이다. 원 목적(포화 진단)에서는 주입이 무관 변수였고,
    # CH1·CH4(무주입)도 포화였으므로 빼는 게 맞았다. 다만 2026-07-31 주입 σ 자 교정
    # 이후에는 "새 스케일에서 AE 가 얼마나 반응하나"가 별도 질문이 되어 옵션으로 연다.
    # std_lookup 을 넘겨 kafka_producer 와 **같은 자**(replay wafer-mean)를 쓰게 한다.
    injector = None
    if a.scenario:
        from simulator.scenario_injector import ScenarioInjector, load_scenario
        scenarios = [load_scenario(Path(p)) for p in a.scenario]
        injector = ScenarioInjector(scenarios, rep._std, std_lookup=rep.local_std,
                                    events_path=OUT_DIR / "dump_events.jsonl")
        print(f"       💉 주입: {', '.join(s['scenario_id'] for s in scenarios)}")

    # perturb 대상 = build_message의 sensors 산정과 동일 (상위필드·드롭·C33 제외)
    excluded = TOP_LEVEL_COLUMNS | DROP_COLUMNS | {"C33"}
    sensor_cols = [c for c in df.columns
                   if c not in excluded and pd.api.types.is_numeric_dtype(df[c])]

    sim_rows, ctl_rows = [], []
    per: dict[str, int] = {}
    for chamber_id, wafer, ch_idx, pm_count in rep.stream_wafers(loop=False):
        if per.get(chamber_id, 0) >= a.per_chamber:
            if len(per) >= n_ch and all(v >= a.per_chamber for v in per.values()):
                break
            continue
        per[chamber_id] = per.get(chamber_id, 0) + 1
        wid = f"{wafer['C64'].iloc[0]}_{chamber_id.replace('SIM_', '')}"

        ctl = wafer.copy()
        ctl["C64"] = wid
        ctl["C24"] = chamber_id                     # AE chamber_col
        ctl_rows.append(ctl)

        pert = ctl.copy()
        # build_message와 동일 경로 — recipe/step/C42 를 **행별로** 넘긴다 (2026-07-30).
        #   perturb 의 노이즈 스케일이 (recipe, step, C42)별 std 로 바뀌었고, 키를 안 넘기면
        #   노이즈가 **생략**된다(잘못된 스케일로 흔드느니 생략이 안전 — perturb docstring).
        #   구 호출은 오프셋만 반영된 덤프를 만들어 실 발행값과 어긋난다.
        _rec = wafer["C6"].tolist() if "C6" in wafer else [None] * len(wafer)
        _st = wafer["C7"].tolist() if "C7" in wafer else [None] * len(wafer)
        _w = wafer["C42"].tolist() if "C42" in wafer else [None] * len(wafer)
        keys = [(str(r) if pd.notna(r) else None,
                 int(t) if pd.notna(t) else None,
                 int(x) if pd.notna(x) else None) for r, t, x in zip(_rec, _st, _w)]
        for col in sensor_cols:
            pert[col] = [rep.perturb(chamber_id, col, float(v),
                                     recipe=k[0], step=k[1], c42=k[2]) if pd.notna(v) else v
                         for v, k in zip(wafer[col], keys)]
        if injector is not None:                    # build_message 와 같은 순서: perturb → delta
            for col in sensor_cols:
                pert[col] = [
                    (v + injector.delta(chamber_id, col, ch_idx,
                                        transient=(k[2] == 1),
                                        recipe=k[0], step=k[1], c42=k[2]))
                    if pd.notna(v) else v
                    for v, k in zip(pert[col], keys)]
        sim_rows.append(pert)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sim_df = pd.concat(sim_rows, ignore_index=True)
    ctl_df = pd.concat(ctl_rows, ignore_index=True)
    if "C65" in sim_df.columns:                     # 타겟 제외 (헌법 1-3 — 서빙 입력 정합)
        sim_df = sim_df.drop(columns=["C65"]); ctl_df = ctl_df.drop(columns=["C65"])
    sfx = a.out_suffix
    sim_df.to_csv(OUT_DIR / f"ae_input_sim{sfx}.csv", index=False)
    ctl_df.to_csv(OUT_DIR / f"ae_input_control{sfx}.csv", index=False)
    print(f"[3/4] 저장: {OUT_DIR}")
    # 파일명 표시에 접미 반영 (2026-08-05 — 접미를 줘도 무접미로 표시돼 "적용 안 됨"으로 오인)
    print(f"       ae_input_sim{sfx}.csv     {len(sim_df):,}행 / wafer {sim_df['C64'].nunique()}장")
    print(f"       ae_input_control{sfx}.csv {len(ctl_df):,}행 / wafer {ctl_df['C64'].nunique()}장")

    # 오프셋 크기 요약 — 어느 센서가 얼마나 밀렸는지 (진단 힌트)
    diff = []
    for col in sensor_cols:
        d = (sim_df[col] - ctl_df[col]).abs().mean()
        s = df_full[col].std()
        if pd.notna(d) and pd.notna(s) and s > 0:
            diff.append((col, d, d / s))
    diff.sort(key=lambda x: -x[2])
    lines = ["# AE 포화 재현 세트 (2026-07-29)", "",
             "리허설에서 AE가 전 wafer를 ae=1.000으로 판정한 건의 재현용 입력입니다.",
             "시뮬은 seed 고정이라 아래 두 파일이 당시 발행값을 그대로 복원합니다.", "",
             "| 파일 | 내용 |", "|---|---|",
             "| `ae_input_sim.csv` | **AE가 실제로 본 값** — 원본 replay + 챔버 오프셋/노이즈 |",
             "| `ae_input_control.csv` | **대조군** — 같은 wafer의 원본 replay값 (오프셋 미적용) |", "",
             "## 보는 법", "",
             "두 파일에 AE를 각각 돌려보시면 원인이 갈립니다:", "",
             "- control 정상 + sim 포화 → **원인 = 챔버 오프셋/노이즈** (재캘리 또는 오프셋 축소)",
             "- 둘 다 포화 → 오프셋 무관 → 리플레이 세그먼트(seg1) 또는 피처 파이프라인 쪽", "",
             f"`C24` 컬럼에 챔버 id(SIM_CH_1~4)를 넣어뒀습니다 (AE `chamber_col`). "
             f"타겟 `C65`는 제외했습니다.", "",
             "## 오프셋 실측 — |sim − control| 평균 (센서 std 대비 상위 12)", "",
             "| 센서 | 평균 차 | std 대비 |", "|---|---|---|"]
    for col, d, r in diff[:12]:
        lines.append(f"| {col} | {d:.4f} | {r:.3f}σ |")
    lines += ["", f"전 센서 평균 {sum(x[2] for x in diff)/max(len(diff),1):.3f}σ "
                  f"(설정 `chamber_offset_sigma` = {sim['chamber_offset_sigma']})"]
    (OUT_DIR / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[4/4] README.md 생성 — 오프셋 최대 {diff[0][2]:.2f}σ ({diff[0][0]})" if diff else "[4/4] README.md")


if __name__ == "__main__":
    main()
