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
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

logger = logging.getLogger(__name__)

# 저장소 루트의 공유 파라미터 파일 (헌법 6-1: 하드코딩 금지)
CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "params.yaml"


def _section(cfg: dict, name: str, path) -> dict:
    """params.yaml의 최상위 섹션을 반환. 부재 시 명시적 실패 (헌법 6-1)."""
    sec = cfg.get(name)
    if not sec:
        raise RuntimeError(f"config에 [{name}] 섹션이 없습니다: {path}")
    return sec


def _key(sec: dict, key: str, section: str, path):
    """섹션에서 키를 꺼낸다. 부재 시 누락 키 이름을 담아 실패 (헌법 6-1)."""
    if key not in sec:
        raise KeyError(f"config [{section}]에 '{key}' 키가 없습니다: {path}")
    return sec[key]


@dataclass(frozen=True)
class LimitConfig:
    """initial_limits 확정 파라미터 (params.yaml 단일 소스). Stage B에서 q_low/q_high 추가."""
    k_sigma: float
    rolling_n: int
    seasoning_wafers: int
    trim_quantile: float
    false_alarm_warn_pct: float
    cv_warn: float
    q_low: float
    q_high: float
    min_trim_n: int

    @classmethod
    def load(cls, path=CONFIG_PATH) -> "LimitConfig":
        with open(path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        le = _section(cfg, "limit_engine", path)
        spc = _section(cfg, "spc", path)
        return cls(
            k_sigma=float(_key(le, "control_limit_k_sigma", "limit_engine", path)),
            rolling_n=int(_key(le, "rolling_window_n", "limit_engine", path)),
            seasoning_wafers=int(_key(le, "seasoning_exclude_wafers", "limit_engine", path)),
            trim_quantile=float(_key(spc, "trim_quantile", "spc", path)),
            false_alarm_warn_pct=float(_key(spc, "false_alarm_warn_pct", "spc", path)),
            cv_warn=float(_key(spc, "cv_warn", "spc", path)),
            q_low=float(_key(spc, "q_low", "spc", path)),
            q_high=float(_key(spc, "q_high", "spc", path)),
            min_trim_n=int(_key(spc, "min_trim_n", "spc", path)),
        )


INITIAL_LIMIT_VERSION = "v1"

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
    "C54",   # Match 축 위치(정착 준고정)
    "C56",   # Match 축 위치(정착 준고정)
]
# 매칭 계열 — 점화 과도(C42=1) window에서만 의미 (계약: "과도 Window만")
SENSORS_TRANSIENT_ONLY = ["C18", "C27"]

# 파생 지표 (데이터 사전 모델링 노트 3·본 작업 설계)
#  - D_VDC_RES : C11 − C12 (Vdc 실측 − step 기준값 잔차)
DERIVED_SETTLED = ["D_VDC_RES"]

ID_COLS = ["C64", "C20", "C6", "C7", "C10", "C24", "C33", "C42"]


def load_data(path: Path) -> pd.DataFrame:
    """train CSV를 읽어 시간순(C10)으로 정렬해 반환한다."""
    logger.info("데이터 로드: %s", path)
    usecols = sorted(set(ID_COLS + SENSORS_SETTLED + SENSORS_TRANSIENT_ONLY + ["C12"]))
    df = pd.read_csv(path, usecols=usecols)
    df = df.sort_values("C10").reset_index(drop=True)
    logger.info("rows=%d, wafers=%d", len(df), df["C64"].nunique())
    return df


def determine_sample_wafers(df: pd.DataFrame, cfg: LimitConfig) -> tuple[list[str], dict]:
    """표본 구간 확정 (A8+A7 + R1 복귀 블록).

    마지막 PM 리셋(C33 증가) 세그먼트에서, C6_1 실험 블록 **이후**의 연속 C6_0(복귀 블록)만
    표본으로 쓴다. 실험 前 C6_0는 '현재 레짐 창 밖'으로 제외(갭 가로지름 방지 — 설계 R1).
    seasoning(A7)은 복귀 블록엔 post-PM wafer가 없어 의미상 N/A이나 코드 일관성 위해 유지(무영향).
    """
    w = (df.groupby("C64")
         .agg(t0=("C10", "min"), c33=("C33", "max"), recipe=("C6", "first"))
         .sort_values("t0").reset_index())
    reset_idx = w.index[w["c33"] < w["c33"].shift(1)].tolist()
    if not reset_idx:
        raise ValueError("C33 리셋 지점을 찾지 못했습니다 — 표본 구간(A8)을 확정할 수 없습니다.")
    last_reset = reset_idx[-1]
    segment = w.iloc[last_reset:]

    exp = segment[segment["recipe"] == "C6_1"]
    if not exp.empty:
        last_exp_t0 = exp["t0"].max()
        return_block = segment[(segment["recipe"] == "C6_0") & (segment["t0"] > last_exp_t0)]
        pre_exp = segment[(segment["recipe"] == "C6_0") & (segment["t0"] < exp["t0"].min())]
    else:
        return_block = segment[segment["recipe"] == "C6_0"]
        pre_exp = segment.iloc[0:0]

    # 정산 무결성 (silent 데이터 손실 방지): C6_1이 비연속(다중 에피소드)이면 에피소드 사이 C6_0가
    #   pre/exp/return 어디에도 안 들어가 조용히 사라진다 → 하드 실패로 잡는다(현 데이터는 단일 블록이라 무발동).
    accounted = len(pre_exp) + len(exp) + len(return_block)
    if accounted != len(segment):
        raise RuntimeError(
            f"세그먼트 정산 불일치: pre {len(pre_exp)} + C6_1 {len(exp)} + 복귀 {len(return_block)} "
            f"= {accounted} ≠ segment {len(segment)} — C6_1 비연속(다중 에피소드) 또는 예상 밖 recipe. 재검토 필요.")

    sample = return_block.iloc[cfg.seasoning_wafers:]

    def _period(s):
        if s.empty:
            return [None, None]
        return [str(pd.to_datetime(s["t0"].min(), unit="s")),
                str(pd.to_datetime(s["t0"].max(), unit="s"))]

    meta = {
        "reset_wafer": str(w.loc[last_reset, "C64"]),
        "reset_position": int(last_reset),
        "segment_wafers": int(len(segment)),
        "return_block_wafers": int(len(return_block)),
        "seasoning_excluded": cfg.seasoning_wafers,
        "sample_wafers": int(len(sample)),
        "sample_period": _period(sample),
        "excluded_experimental": {
            "C6_1": {"n": int(len(exp)), "period": _period(exp)},
            "C6_0_pre_experiment": {"n": int(len(pre_exp)), "period": _period(pre_exp),
                                    "reason": "현재 레짐 창 밖(실험 前 생산)"},
        },
    }
    logger.info("표본(복귀 블록): C6_0 %d장 − seasoning %d = %d장 / 제외 C6_1 %d·실험前 C6_0 %d",
                len(return_block), cfg.seasoning_wafers, len(sample), len(exp), len(pre_exp))
    return sample["C64"].tolist(), meta


def add_derived_features(df: pd.DataFrame) -> pd.DataFrame:
    """가공 피처를 각 row에 추가한다 (D_VDC_RES)."""
    df = df.copy()
    df["D_VDC_RES"] = df["C11"] - df["C12"]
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


def compute_limits(summaries: pd.DataFrame, cfg: LimitConfig) -> pd.DataFrame:
    """그룹(Chamber x Recipe x Step x Window x 센서)별 μ, σ, UCL/LCL을 계산한다.

    표본은 그룹별 시간순 최근 min(cfg.rolling_n, n)장 — 멘토 산식("최근 N 표본
    rolling mean ± 3σ", A4)을 t=0에 적용한 결과가 초기값이 되도록 한다.
    양쪽 cfg.trim_quantile씩 항상 트림 후 재계산해 극단치로 인한 σ 부풀림을
    방지한다(선검증 게이트로 소표본은 사전 차단하므로 트림은 항상 적용).
    가성알람율(트림 전 표본의 한계 이탈 비율)을 함께 산출해 QA에 사용한다.
    """
    group_cols = ["C24", "C6", "C7", "sensor_window", "sensor_id"]

    # 선검증 게이트 ① (설계 §5): 실제 트림 표본 n≥cfg.min_trim_n — 미달 시 하드 실패 중단.
    #   소표본을 조용히 트림해 왜곡하지 않는다. 현 데이터는 전 그룹 ≥500이라 무발동(미래 안전망).
    #   실제 표본 = min(그룹크기, rolling_n)로 검사 → rolling_n<min_trim_n여도 정확(config 결합 방지).
    #   임계는 config min_trim_n 재사용(헌법 6-1). 게이트 ② t0 연속성은 R1 필터로 구조 보장 → 미구현(§5 ② redundant).
    sizes = summaries.groupby(group_cols).size().clip(upper=cfg.rolling_n)
    small = sizes[sizes < cfg.min_trim_n]
    if len(small):
        raise RuntimeError(
            f"n<{cfg.min_trim_n} 그룹 {len(small)}건 — 트림 항상-적용 가정 위반, 재검토 필요: {small.to_dict()}")

    rows = []
    for keys, g in summaries.groupby(group_cols):
        values = g.sort_values("t0")["value"].to_numpy()[-cfg.rolling_n:]
        n_raw = len(values)
        lo, hi = np.quantile(values, [cfg.trim_quantile, 1 - cfg.trim_quantile])
        trimmed = values[(values >= lo) & (values <= hi)]      # 트림은 σ-track 전용
        # 분위수 관리선 (조합②) — 반드시 트림 전 values에서 (트림된 표본이면 경계 붕괴)
        q_lcl = float(np.quantile(values, cfg.q_low))
        q_ucl = float(np.quantile(values, cfg.q_high))
        mu = float(np.mean(trimmed))
        sigma = float(np.std(trimmed, ddof=1)) if len(trimmed) > 1 else 0.0
        ucl = mu + cfg.k_sigma * sigma
        lcl = mu - cfg.k_sigma * sigma
        false_alarm_pct = float(((values > ucl) | (values < lcl)).mean() * 100)

        # 분포 형태 진단 — bimodal/비정규 센서는 ±3σ가 깨져 한계가 무의미하게 넓어진다.
        # (예: 상호배타 다채널 재구성값 — false_alarm이 0이라 high_false_alarm으로는 안 잡힘)
        s_min = float(np.min(trimmed))
        s_max = float(np.max(trimmed))
        crosses_zero = s_min < 0 < s_max
        cv = abs(sigma / mu) if mu != 0 else float("inf")

        flags = []
        # low_n 제거 (MIN_GROUP_N 죽은 코드) — 소표본 가드는 B4-3
        if sigma == 0.0 or not np.isfinite(sigma):
            flags.append("zero_sigma")
        if false_alarm_pct > cfg.false_alarm_warn_pct:
            flags.append("high_false_alarm")
        # 한쪽 부호 센서인데 ±3σ 밴드가 0(물리적 바닥/천장)을 넘어감 = 정규 가정 붕괴
        if (s_min >= 0 and lcl < 0) or (s_max <= 0 and ucl > 0):
            flags.append("wide_limits")
        # 변동계수 과대 — 0을 걸치지 않는 센서에 한해 (잔차형 0중심 센서 오탐 방지)
        if not crosses_zero and np.isfinite(cv) and cv > cfg.cv_warn:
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
                "k_sigma": cfg.k_sigma,
                "q_low": cfg.q_low,
                "q_high": cfg.q_high,
                "q_lcl": q_lcl,
                "q_ucl": q_ucl,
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
        f"- 표본: PM 리셋({meta['reset_wafer']}) 이후 복귀 블록 {meta['return_block_wafers']}장 − "
        f"seasoning {meta['seasoning_excluded']}장 = {meta['sample_wafers']}장 "
        f"({meta['sample_period'][0]} ~ {meta['sample_period'][1]})",
        f"- 제외(실험구간): C6_1 {meta['excluded_experimental']['C6_1']['n']}장 · "
        f"실험前 C6_0 {meta['excluded_experimental']['C6_0_pre_experiment']['n']}장",
        f"- 관리선 그룹 수: {len(limits)} / QA 플래그 그룹: {len(flagged)}",
        "",
        "## 플래그 요약",
        "",
    ]
    for flag in ["zero_sigma", "high_false_alarm", "wide_limits", "high_cv"]:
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

    cfg = LimitConfig.load()
    df = load_data(Path(args.data))
    sample_wafers, meta = determine_sample_wafers(df, cfg)
    df = df[df["C64"].isin(set(sample_wafers))]
    df = add_derived_features(df)
    summaries = build_wafer_summaries(df)
    limits = compute_limits(summaries, cfg)

    limits["created_at"] = datetime.now(timezone.utc).isoformat()
    csv_path = out_dir / "initial_limits_v1.csv"
    limits.to_csv(csv_path, index=False, encoding="utf-8")
    logger.info("초기 실력치 저장: %s (%d행)", csv_path, len(limits))

    meta_path = out_dir / "initial_limits_v1_meta.json"
    meta |= {
        "k_sigma": cfg.k_sigma,
        "rolling_n": cfg.rolling_n,
        "trim_quantile": cfg.trim_quantile,
        "sensors_settled": SENSORS_SETTLED + DERIVED_SETTLED,
        "sensors_transient_only": SENSORS_TRANSIENT_ONLY,
        "limit_version": INITIAL_LIMIT_VERSION,
        "decisions_applied": ["C6_1_baseline_excluded", "C54_C56_settled", "D_CH5960_excluded",
                              "combo2_quantile_2track", "config_migration"],
        "notes": ["C54/C56 정착 step4=KEEP(광폭 ±3σ, self-FA 0% — 사실상 무력, W7 백로그), "
                  "step1/5/6/7=상수0(zero_sigma→EXCLUDE). step5 부분보고 n≈2,397(값 0). "
                  "물리 확인 백로그: step4 광폭이 신호인지 두 위치 분산인지(W7 감시 유효성 재검토)."],
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    write_qa_report(limits, meta, out_dir / "qa_report_v1.md")


if __name__ == "__main__":
    main()
