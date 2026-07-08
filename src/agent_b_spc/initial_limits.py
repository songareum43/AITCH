"""B2-1: 센서별 초기 실력치(Control Limit) 테이블 산출.

train_data.csv에서 PM 리셋(C33) 이후 정착 세그먼트를 표본으로,
Chamber(C24) x Recipe(C6) x Step(C7) x Window(C42) x 센서별
rolling mean ± 3σ 초기 관리선을 계산한다 (기획서 4-0/4-1, config A1·A7·A8).
확정 파라미터(k_sigma·rolling_n·seasoning)는 config/params.yaml에서 로드한다 (헌법 6-1).

산출물 (--out-dir, 기본 src/agent_b_spc/limits/):
  - initial_limits_v1.csv   : 초기 실력치 테이블 (limit_version=v1, trigger_type=initial)
  - initial_limits_v1_meta.json : 표본 구간 메타 (리셋 위치, seasoning 제외 등)
  - qa_report_v1.md         : 그룹별 QA 결과 (표본 수·σ·CV·가성알람율·한계 폭 sanity check)

사용법:
    python -m src.agent_b_spc.initial_limits [--data PATH] [--out-dir DIR]
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

logger = logging.getLogger(__name__)

# 저장소 루트의 공유 파라미터 파일 (헌법 6-1: 하드코딩 금지)
CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "params.yaml"


def load_limit_config(path: Path = CONFIG_PATH) -> dict:
    """config/params.yaml의 `limit_engine` 섹션을 반환한다 (확정 파라미터 단일 소스).

    파일·키 부재 시 매직 넘버로 대체하지 않고 명시적으로 실패한다 (헌법 6-1).
    """
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    section = cfg.get("limit_engine")
    if not section:
        raise RuntimeError(f"config/params.yaml에 limit_engine 섹션이 없습니다: {path}")
    return section


# =============================================================================
# 파라미터
#  · 확정 3종은 config/params.yaml(limit_engine)에서 로드 — 합의안 v1.7 B(송아름) 확정
#  · 나머지는 B2-1 보완 신규 파라미터 — 아직 config 미등재 (PM에 추가 제안 필요)
# =============================================================================
_LIMIT_CFG = load_limit_config()
K_SIGMA = float(_LIMIT_CFG["control_limit_k_sigma"])            # A1 [config·멘토확정]
ROLLING_N = int(_LIMIT_CFG["rolling_window_n"])                 # A4 [config]
SEASONING_WAFERS = int(_LIMIT_CFG["seasoning_exclude_wafers"])  # A7 [config]

# ── 아래는 config 미등재 (B2-1 보완 신규) ─ TODO: config/params.yaml 추가 제안 (PM 협의) ──
TRIM_QUANTILE = 0.01          # 그룹 내 극단치 트림 비율 (양쪽 각 1% — σ 부풀림 방지)
MIN_TRIM_N = 100              # 트림을 적용할 최소 표본 수 (이하면 원본 그대로)
MIN_GROUP_N = 30              # QA: 이보다 표본이 적은 그룹은 low_n 플래그
FALSE_ALARM_WARN_PCT = 2.0    # QA: 표본 자체 재적용 시 한계 이탈율 경고 기준(%)
CV_WARN = 0.5                 # QA: 변동계수(σ/|center|) 경고 기준 — 초과 시 한계가 무의미하게 넓음
INITIAL_LIMIT_VERSION = "v1"  # 네이밍 컨벤션 6-4 (fdc.alert 계약 초기값과 일치)

# SPC 대상 센서 (API_Contract_명세서.md 0절 "SPC 대상 ✅" 기준)
SENSORS_SETTLED = [
    "C11",   # DC Self-Bias (Vdc) ★핵심
    "C31",   # RF 출력 실측
    "C32",   # RF Reflected (디지털)
    "C61",   # RF 음측 피크 전압
    "C62",   # RF 전극 전압 (Vpp)
    "C17",   # 히터/척 온도
    "C9",    # 온도 계열 (C17 동행)
    "C15",   # Gas Flow A 실측
    "C16",   # Gas B 변동 신호 (실측)
    "C57",   # He Backside 제어
    "C58",   # He Backside 압력
    "C63",   # 미상 아날로그 (step별 운전점 + 드리프트)
]
# 매칭 계열 — 점화 과도(C42=1) window에서만 의미 (계약: "과도 Window만")
SENSORS_TRANSIENT_ONLY = ["C18", "C27", "C54", "C56"]

# 파생 지표 (데이터 사전 모델링 노트 3·본 작업 설계)
#  - D_VDC_RES : C11 − C12 (Vdc 실측 − step 기준값 잔차)
#  - D_CH5960  : C59/C60 상호배타 2채널 재구성 active value
DERIVED_SETTLED = ["D_VDC_RES", "D_CH5960"]

ID_COLS = ["C64", "C20", "C6", "C7", "C10", "C24", "C33", "C42"]


def load_data(path: Path) -> pd.DataFrame:
    """train CSV를 읽어 시간순(C10)으로 정렬해 반환한다."""
    logger.info("데이터 로드: %s", path)
    usecols = sorted(set(ID_COLS + SENSORS_SETTLED + SENSORS_TRANSIENT_ONLY + ["C12", "C59", "C60"]))
    df = pd.read_csv(path, usecols=usecols)
    df = df.sort_values("C10").reset_index(drop=True)
    logger.info("rows=%d, wafers=%d", len(df), df["C64"].nunique())
    return df


def determine_sample_wafers(df: pd.DataFrame) -> tuple[list[str], dict]:
    """표본 구간 확정 (A8 + A7).

    마지막 C33 리셋(PM) 이후 세그먼트에서 seasoning(첫 SEASONING_WAFERS장)을
    제외한 wafer ID 목록과 메타 정보를 반환한다.
    """
    w = (
        df.groupby("C64")
        .agg(t0=("C10", "min"), c33=("C33", "max"))
        .sort_values("t0")
        .reset_index()
    )
    reset_idx = w.index[w["c33"] < w["c33"].shift(1)].tolist()
    if not reset_idx:
        raise ValueError("C33 리셋 지점을 찾지 못했습니다 — 표본 구간(A8)을 확정할 수 없습니다.")
    last_reset = reset_idx[-1]
    segment = w.iloc[last_reset:]
    sample = segment.iloc[SEASONING_WAFERS:]

    meta = {
        "reset_wafer": str(w.loc[last_reset, "C64"]),
        "reset_position": int(last_reset),
        "segment_wafers": int(len(segment)),
        "seasoning_excluded": SEASONING_WAFERS,
        "sample_wafers": int(len(sample)),
        "sample_period": [
            str(pd.to_datetime(sample["t0"].min(), unit="s")),
            str(pd.to_datetime(sample["t0"].max(), unit="s")),
        ],
    }
    logger.info(
        "표본 구간: 리셋 wafer=%s(%d번째) → 세그먼트 %d장 − seasoning %d장 = 표본 %d장",
        meta["reset_wafer"], last_reset, len(segment), SEASONING_WAFERS, len(sample),
    )
    return sample["C64"].tolist(), meta


def add_derived_features(df: pd.DataFrame) -> pd.DataFrame:
    """가공 피처를 각 row에 추가한다 (D_VDC_RES, D_CH5960)."""
    df = df.copy()
    df["D_VDC_RES"] = df["C11"] - df["C12"]
    df["D_CH5960"] = np.where(df["C59"] > 1000, df["C59"], df["C60"])
    return df


def build_wafer_summaries(df: pd.DataFrame) -> pd.DataFrame:
    """wafer x step x window 단위 summary indicator(평균)를 만든다.

    관리선의 SPC 포인트는 raw 3초 샘플이 아니라 wafer 단위 summary다
    (기획서 4-0: 현업 FDC summary 구조와 정합). Window(C42)는 관리 축이
    아니라 지표 추출 계층 — step 4만 과도/정착 2종, 나머지 step은 정착만.
    """
    df = df.copy()
    df["sensor_window"] = np.where(df["C42"] == 1, "transient", "settled")

    sensors = SENSORS_SETTLED + DERIVED_SETTLED + SENSORS_TRANSIENT_ONLY
    grouped = (
        df.groupby(["C24", "C6", "C7", "sensor_window", "C64"])
        .agg({**{s: "mean" for s in sensors}, "C10": "min"})
        .rename(columns={"C10": "t0"})
        .reset_index()
    )
    long = grouped.melt(
        id_vars=["C24", "C6", "C7", "sensor_window", "C64", "t0"],
        var_name="sensor_id",
        value_name="value",
    ).dropna(subset=["value"])

    # window 유효성: 과도 전용 센서는 transient만, 나머지는 settled만
    is_transient_only = long["sensor_id"].isin(SENSORS_TRANSIENT_ONLY)
    keep = (is_transient_only & (long["sensor_window"] == "transient")) | (
        ~is_transient_only & (long["sensor_window"] == "settled")
    )
    # step 4 정착 센서의 과도 구간 통계도 향후 참고용으로 남길 수 있으나 v1은 제외
    long = long[keep]
    logger.info("wafer summary 포인트: %d건", len(long))
    return long


def compute_limits(summaries: pd.DataFrame) -> pd.DataFrame:
    """그룹(Chamber x Recipe x Step x Window x 센서)별 μ, σ, UCL/LCL을 계산한다.

    표본은 그룹별 시간순 최근 min(ROLLING_N, n)장 — 멘토 산식("최근 N 표본
    rolling mean ± 3σ", A4)을 t=0에 적용한 결과가 초기값이 되도록 한다.
    표본이 MIN_TRIM_N 이상이면 양쪽 TRIM_QUANTILE씩 트림 후 재계산해
    극단치로 인한 σ 부풀림을 방지한다. 가성알람율(트림 전 표본의 한계
    이탈 비율)을 함께 산출해 QA에 사용한다.
    """
    rows = []
    group_cols = ["C24", "C6", "C7", "sensor_window", "sensor_id"]
    for keys, g in summaries.groupby(group_cols):
        values = g.sort_values("t0")["value"].to_numpy()[-ROLLING_N:]
        n_raw = len(values)
        if n_raw >= MIN_TRIM_N:
            lo, hi = np.quantile(values, [TRIM_QUANTILE, 1 - TRIM_QUANTILE])
            trimmed = values[(values >= lo) & (values <= hi)]
        else:
            trimmed = values
        mu = float(np.mean(trimmed))
        sigma = float(np.std(trimmed, ddof=1)) if len(trimmed) > 1 else 0.0
        ucl = mu + K_SIGMA * sigma
        lcl = mu - K_SIGMA * sigma
        false_alarm_pct = float(((values > ucl) | (values < lcl)).mean() * 100)

        # 분포 형태 진단 — bimodal/비정규 센서는 ±3σ가 깨져 한계가 무의미하게 넓어진다.
        # (예: D_CH5960 재구성값 — false_alarm이 0이라 high_false_alarm으로는 안 잡힘)
        s_min = float(np.min(trimmed))
        s_max = float(np.max(trimmed))
        crosses_zero = s_min < 0 < s_max
        cv = abs(sigma / mu) if mu != 0 else float("inf")

        flags = []
        if n_raw < MIN_GROUP_N:
            flags.append("low_n")
        if sigma == 0.0 or not np.isfinite(sigma):
            flags.append("zero_sigma")
        if false_alarm_pct > FALSE_ALARM_WARN_PCT:
            flags.append("high_false_alarm")
        # 한쪽 부호 센서인데 ±3σ 밴드가 0(물리적 바닥/천장)을 넘어감 = 정규 가정 붕괴
        if (s_min >= 0 and lcl < 0) or (s_max <= 0 and ucl > 0):
            flags.append("wide_limits")
        # 변동계수 과대 — 0을 걸치지 않는 센서에 한해 (잔차형 0중심 센서 오탐 방지)
        if not crosses_zero and np.isfinite(cv) and cv > CV_WARN:
            flags.append("high_cv")

        rows.append(
            dict(
                zip(["chamber_id", "recipe_id", "step", "sensor_window", "sensor_id"], keys))
            | {
                "n_wafers": n_raw,
                "n_used": len(trimmed),
                "center": mu,
                "sigma": sigma,
                "ucl": ucl,
                "lcl": lcl,
                "cv": round(cv, 4) if np.isfinite(cv) else None,
                "sample_min": s_min,
                "sample_max": s_max,
                "n_distinct": int(pd.Series(values).round(6).nunique()),
                "false_alarm_pct": round(false_alarm_pct, 3),
                "qa_flags": ";".join(flags),
                "limit_version": INITIAL_LIMIT_VERSION,
                "trigger_type": "initial",
                "calc_window_n": len(trimmed),
                "k_sigma": K_SIGMA,
            }
        )
    limits = pd.DataFrame(rows)
    limits["step"] = limits["step"].astype(int)
    logger.info("관리선 그룹: %d건", len(limits))
    return limits


def write_qa_report(limits: pd.DataFrame, meta: dict, path: Path) -> None:
    """그룹별 QA 결과를 markdown으로 저장한다."""
    flagged = limits[limits["qa_flags"] != ""]
    lines = [
        "# 초기 실력치 v1 — QA 리포트",
        "",
        f"- 생성: {datetime.now(timezone.utc).isoformat()}",
        f"- 표본: PM 리셋({meta['reset_wafer']}) 이후 {meta['segment_wafers']}장 − "
        f"seasoning {meta['seasoning_excluded']}장 = {meta['sample_wafers']}장 "
        f"({meta['sample_period'][0]} ~ {meta['sample_period'][1]})",
        f"- 관리선 그룹 수: {len(limits)} / QA 플래그 그룹: {len(flagged)}",
        "",
        "## 플래그 요약",
        "",
    ]
    for flag in ["low_n", "zero_sigma", "high_false_alarm", "wide_limits", "high_cv"]:
        cnt = limits["qa_flags"].str.contains(flag).sum()
        lines.append(f"- `{flag}`: {cnt}건")
    lines += ["", "## 플래그 상세", ""]
    if flagged.empty:
        lines.append("(없음)")
    else:
        lines.append(
            flagged[
                ["recipe_id", "step", "sensor_window", "sensor_id",
                 "n_wafers", "center", "sigma", "cv", "false_alarm_pct", "qa_flags"]
            ].to_markdown(index=False)
        )
    path.write_text("\n".join(lines), encoding="utf-8")
    logger.info("QA 리포트 저장: %s", path)


def main() -> None:
    """초기 실력치 테이블 산출 파이프라인 실행."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="Data/문제1(하)/train_data.csv")
    parser.add_argument("--out-dir", default="src/agent_b_spc/limits")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    df = load_data(Path(args.data))
    sample_wafers, meta = determine_sample_wafers(df)
    df = df[df["C64"].isin(set(sample_wafers))]
    df = add_derived_features(df)
    summaries = build_wafer_summaries(df)
    limits = compute_limits(summaries)

    limits["created_at"] = datetime.now(timezone.utc).isoformat()
    csv_path = out_dir / "initial_limits_v1.csv"
    limits.to_csv(csv_path, index=False, encoding="utf-8")
    logger.info("초기 실력치 저장: %s (%d행)", csv_path, len(limits))

    meta_path = out_dir / "initial_limits_v1_meta.json"
    meta |= {
        "k_sigma": K_SIGMA,
        "rolling_n": ROLLING_N,
        "trim_quantile": TRIM_QUANTILE,
        "sensors_settled": SENSORS_SETTLED + DERIVED_SETTLED,
        "sensors_transient_only": SENSORS_TRANSIENT_ONLY,
        "limit_version": INITIAL_LIMIT_VERSION,
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    write_qa_report(limits, meta, out_dir / "qa_report_v1.md")


if __name__ == "__main__":
    main()
