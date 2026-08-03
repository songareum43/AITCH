# -*- coding: utf-8 -*-
"""주입 정답지(dump_events.jsonl) → 재학습용 정상 wafer 목록 + 검출 평가 라벨.

배경: 2026-08-02 재학습 후보 3종은 주입 wafer 653장이 `C6_0`(정상)으로 학습에 섞여
전량 무효 처리됐다 (models/CHANGELOG.md 정정 ②). 주입은 센서값만 흔들고 레시피 라벨을
바꾸지 않으므로, **정답지 기반 제외가 유일한 정확한 필터**다.

산출:
  · <out>/wafers_clean.txt      — 주입 미포함 정상 wafer (retrain `--wafers-file` 입력)
  · <out>/injection_labels.csv  — 전 wafer 라벨 (wafer·chamber·pos·injected·scenario·k·expected_sigma)
                                  → 재학습 후 **검출률 평가**의 정답지

경계 규약 (`scenario_injector._active`): `k = chamber_wafer_index - start_after_wafers`,
k ≥ 0 이면 활성. `injected_at_wafer_index` = start_after_wafers 다. chamber_wafer_index는
0-기반이므로 **1-기반 순번 pos 로는 `pos > start` (= pos ≥ start+1)** 가 주입 구간이다.
이 규약은 `--verify`(기본 on)가 control 쌍 대조로 실측 검증한다 — 어긋나면 즉시 중단한다.

실행 (torch 불필요 · pandas만):
    python scripts/build_clean_wafer_list.py \
        --events "src/agent_a_mlops/Autoencoder/재보정용 데이터/dump_events.jsonl" \
        --sim    "src/agent_a_mlops/Autoencoder/재보정용 데이터/ae_input_sim_v2.csv" \
        --control "src/agent_a_mlops/Autoencoder/재보정용 데이터/ae_input_control_v2.csv"
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd

log = logging.getLogger("ae.cleanlist")

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "src" / "agent_a_mlops" / "Autoencoder" / "재보정용 데이터"
VERIFY_MIN_SIGMA = 0.5    # 주입 후 구간에서 요구하는 최소 증분 (wafer 간 σ) — 답안지 정합 가드
VERIFY_PRE_MAX = 0.5      # 주입 전 구간에서 허용하는 최대 증분 (같은 자)


def load_events(path: Path) -> list[dict]:
    """정답지 JSONL → 이벤트 목록 (event_id 중복 제거 — 덤프 재실행분).

    같은 event_id가 파라미터까지 동일하면 마지막 1건만 남긴다. 파라미터가 다르면
    어느 실행이 현 CSV를 만들었는지 알 수 없으므로 **명시적 에러**로 올린다
    (조용한 추측 금지 — 헌법 7장 "예외가 안 났으니 성공으로 간주" 취지).
    """
    rows = []
    for i, line in enumerate(Path(path).read_text(encoding="utf-8-sig").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        if not isinstance(obj, dict):
            raise ValueError(f"{path}:{i} — dict 아님 (정답지 형식 위반)")
        rows.append(obj)
    if not rows:
        raise ValueError(f"{path}: 이벤트 0건")

    keyed: dict[str, dict] = {}
    sig = lambda e: (e["chamber_id"], tuple(e["sensor_ids"]), e["pattern"],
                     e.get("magnitude_sigma"), e["injected_at_wafer_index"])
    for e in rows:
        eid = e["event_id"]
        if eid in keyed and sig(keyed[eid]) != sig(e):
            raise ValueError(
                f"event_id {eid} 가 서로 다른 파라미터로 중복 기록됨 — 어느 실행이 현 CSV를 "
                f"만들었는지 특정 불가. 정답지를 실행 단위로 분리하세요.")
        keyed[eid] = e
    log.info("정답지 %d행 → 고유 이벤트 %d건", len(rows), len(keyed))
    return list(keyed.values())


def wafer_index(sim: pd.DataFrame) -> pd.DataFrame:
    """wafer 단위 축약 — 챔버별 1-기반 시간순 순번(pos) 부여."""
    for col in ("C64", "C24", "C10"):
        if col not in sim.columns:
            raise ValueError(f"필수 컬럼 {col} 없음")
    w = (sim.groupby(["C24", "C64"])
            .agg(t0=("C10", "min"),
                 c6=("C6", "first") if "C6" in sim.columns else ("C10", "size"))
            .reset_index())
    w["pos"] = w.groupby("C24")["t0"].rank(method="first").astype(int)
    return w.sort_values(["C24", "pos"]).reset_index(drop=True)


def label(w: pd.DataFrame, events: list[dict]) -> pd.DataFrame:
    """정답지 적용 — injected 플래그 + scenario_id·k·expected_sigma 부여.

    여러 이벤트가 한 wafer에 겹치면 **가장 이른 시작**을 대표로 적고 sigma는 합산하지
    않는다(대표 표기). 제외 판정은 겹침과 무관하게 injected=True 다.
    """
    w = w.copy()
    w["injected"] = False
    w["scenario_id"] = ""
    w["k"] = -1
    w["expected_sigma"] = 0.0
    for e in events:
        ch, start = e["chamber_id"], int(e["injected_at_wafer_index"])
        mag = float(e.get("magnitude_sigma") or 0.0)
        m = (w.C24 == ch) & (w.pos > start)          # 0-기반 index ≥ start ⇔ 1-기반 pos > start
        if not m.any():
            log.warning("이벤트 %s: 해당 구간 wafer 0장 (챔버 %s · start %d)",
                        e["event_id"], ch, start)
            continue
        k = w.loc[m, "pos"] - start - 1              # 주입 후 경과 (0-기반)
        first = w.loc[m & (w.scenario_id == "")].index
        w.loc[first, "scenario_id"] = e["scenario_id"]
        w.loc[first, "k"] = k.loc[first]
        w.loc[m, "expected_sigma"] = np.maximum(w.loc[m, "expected_sigma"], mag)
        w.loc[m, "injected"] = True
        log.info("  %s · %s · %s %s %.1fσ · start %d → %d장 주입",
                 e["event_id"], ch, e["pattern"], e["sensor_ids"], mag, start, int(m.sum()))
    return w


def verify(w: pd.DataFrame, events: list[dict], sim: pd.DataFrame,
           ctl: pd.DataFrame, settle_step=4.0) -> None:
    """control 쌍 대조로 정답지 경계를 실측 검증 (불일치 시 raise).

    자 = **wafer 간 σ** (챔버 내 wafer별 settle 평균의 표준편차). 전역 row σ로 재면
    스텝 간 변동에 희석돼 3σ 주입이 0.4σ로 보이고 "주입 실패"로 오판한다.
    """
    if "C7" not in sim.columns:
        log.warning("C7 없음 → settle 구간 한정 불가, 전 행 평균으로 검증")
        s, c = sim, ctl
    else:
        s, c = sim[sim.C7 == settle_step], ctl[ctl.C7 == settle_step]
    sensors = sorted({x for e in events for x in e["sensor_ids"]})
    S = s.groupby(["C24", "C64"])[sensors].mean()
    C = c.groupby(["C24", "C64"])[sensors].mean()
    diff = (S - C).reset_index().merge(w[["C24", "C64", "pos"]], on=["C24", "C64"])
    sd = C.groupby(level=0).apply(lambda g: g.std(ddof=0)).mean()   # wafer 간 σ

    bad = []
    for e in events:
        ch, start = e["chamber_id"], int(e["injected_at_wafer_index"])
        g = diff[diff.C24 == ch]
        pre, post = g[g.pos <= start], g[g.pos > start]
        if pre.empty or post.empty:
            bad.append(f"{e['event_id']}: 전/후 구간 부족 (pre {len(pre)} · post {len(post)})")
            continue
        for sen in e["sensor_ids"]:
            if sen not in sd or not np.isfinite(sd[sen]) or sd[sen] <= 0:
                bad.append(f"{e['event_id']}/{sen}: σ 산출 불가 (분모 0)")
                continue
            d = float((post[sen].mean() - pre[sen].mean()) / sd[sen])
            ok = d >= VERIFY_MIN_SIGMA
            log.info("  검증 %s/%s: 증분 %+.2fσ (요구 ≥%.1f) %s",
                     e["event_id"], sen, d, VERIFY_MIN_SIGMA, "OK" if ok else "★불일치")
            if not ok:
                bad.append(f"{e['event_id']}/{sen}: 증분 {d:+.2f}σ < {VERIFY_MIN_SIGMA}")
    # 비대상 챔버에 주입 흔적이 있으면 정답지가 이 CSV와 다른 실행의 것이다
    targets = {e["chamber_id"] for e in events}
    for ch in sorted(set(diff.C24) - targets):
        g = diff[diff.C24 == ch]
        for sen in sensors:
            if sen not in sd or sd[sen] <= 0:
                continue
            half = len(g) // 2
            d = float((g.sort_values("pos")[sen].iloc[half:].mean()
                       - g.sort_values("pos")[sen].iloc[:half].mean()) / sd[sen])
            if abs(d) > VERIFY_PRE_MAX:
                bad.append(f"비대상 {ch}/{sen}: 전후 증분 {d:+.2f}σ — 정답지 불일치 의심")
    if bad:
        raise ValueError("정답지 검증 실패 (CSV와 다른 실행의 정답지일 수 있음):\n  - "
                         + "\n  - ".join(bad))
    log.info("정답지 검증 통과 — 대상 챔버 주입 확인 · 비대상 챔버 무흔적")


def main(argv=None) -> int:
    """정답지 → 정상 목록 + 라벨 산출."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s | %(levelname)-7s | [ae.cleanlist] %(message)s")
    ap = argparse.ArgumentParser(description="주입 제외 정상 wafer 목록 생성")
    ap.add_argument("--events", type=Path, default=DATA_DIR / "dump_events.jsonl")
    ap.add_argument("--sim", type=Path, default=DATA_DIR / "ae_input_sim_v2.csv")
    ap.add_argument("--control", type=Path, default=DATA_DIR / "ae_input_control_v2.csv")
    ap.add_argument("--out", type=Path, default=DATA_DIR)
    ap.add_argument("--normal-col", default="C6")
    ap.add_argument("--normal-value", default="C6_0")
    ap.add_argument("--no-verify", action="store_true", help="control 쌍 대조 검증 생략(비권장)")
    a = ap.parse_args(argv)

    events = load_events(a.events)
    sim = pd.read_csv(a.sim)
    w = wafer_index(sim)
    w = label(w, events)

    if not a.no_verify:
        verify(w, events, sim, pd.read_csv(a.control))

    if a.normal_col in w.columns or "c6" in w.columns:
        col = "c6" if "c6" in w.columns else a.normal_col
        recipe_ok = w[col].astype(str) == str(a.normal_value)
    else:
        log.warning("정상 라벨 컬럼 없음 → 레시피 필터 생략")
        recipe_ok = pd.Series(True, index=w.index)

    clean = w[recipe_ok & ~w.injected]
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "wafers_clean.txt").write_text(
        "\n".join(clean.sort_values(["C24", "pos"]).C64.astype(str)) + "\n", encoding="utf-8")
    w.assign(recipe_normal=recipe_ok).to_csv(a.out / "injection_labels.csv", index=False)

    tot, inj = len(w), int(w.injected.sum())
    log.info("전체 %d장 | 레시피 정상 %d | 주입 %d (%.1f%%) | **학습용 정상 %d장**",
             tot, int(recipe_ok.sum()), inj, 100 * inj / tot, len(clean))
    log.info("챔버별 정상: %s", clean.groupby("C24").size().to_dict())
    log.info("산출: %s · %s", a.out / "wafers_clean.txt", a.out / "injection_labels.csv")
    log.info("다음: cd src/agent_a_mlops/Autoencoder && python -m ae_pipeline.retrain "
             "--data <sim_v2> --out <새 번들> --wafers-file <wafers_clean.txt> "
             "--model-version z16_rev4_clean --calib-version calib_v3_clean")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
