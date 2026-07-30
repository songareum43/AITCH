# =============================================================================
# replay.py  —  P0-2 오프라인 엔진 리런 (모드 B)   [Step 6 · B3]
# =============================================================================
# 지시서: Docs/B4-1_Step6_B3_구현지시_v1.md · 실행계획 B_v1 §3 W2/§4 B3.
#
# [무엇을 하나]  raw CSV → 엔진 리런 → `joined` JSONL 파이프라인.
#   모드 A(rescore.py)는 joined 를 받아 **점수만** 재산정한다. 룰을 끄면 위반 dict 자체가
#   안 생겨 joined 가 달라지므로(T18/T14/T3) 엔진부터 다시 도는 경로가 필요하다.
#
#     raw CSV → ① C33 레짐분할 + 레짐별 관리선 → ② 웨이퍼요약→Point
#             → ③ NelsonEngine.feed → ④ build_joined → ⑤ JSONL 덤프(+메타)
#                    ↓ rescore.py(모드 A) 가 그대로 소비
#
# [결정 — 지시서 §2]
#   D1 anchor = **오프라인**: initial_limits_v1.csv(값·C24_0 무오프셋) ⋈
#       monitoring_whitelist_v1.csv(method). DB(SIM_CH_*)는 offset 얹혀 C24_0 과 직접
#       비교 불가 → 사용자 결정(옵션 A, 2026-07-30): DB 대신 시딩 원본 CSV 를 anchor·R1 대조 기준.
#   D2 레짐별 관리선 재산출(2층) · D3 limit_version 레짐별 v1~v13 · D4 chamber_id=C24_0 원본.
#   ⓒ 표본선택 하이브리드(2026-07-30): 단일블록 C6_1=strict(anchor 정합) / 다중에피소드=lenient
#       폴백(C6_1 전부 제외·C6_0 전체, 경고). synthetic R1/R5/R9(흩어진 C6_1)을 커버.
#
# [제약 — 지시서 §5 (헌법)]
#   라이브 코드 수정 0(읽기전용 재사용) · 산식 재구현 0(배치함수 호출) · 매직넘버 0
#   (LimitConfig.load / 인자) · 센서 C코드 · logging · isinstance 가드 · assert 금지.
# =============================================================================
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from src.agent_b_spc.initial_limits import (
    SENSORS_SETTLED, SENSORS_TRANSIENT_ONLY,
    add_derived_features, build_wafer_summaries, compute_limits,
)
from src.agent_b_spc.nelson_engine import RULES, NelsonEngine, Point
from src.agent_b_spc.qual_snapshot_loader import normalize_group_key
from src.common.context_score.collector import NullCache, build_joined

logger = logging.getLogger(__name__)

# 그룹키 5필드 + 감시 판정 (seed_control_limits 와 동일 계약 — 여기 오프라인 재사용).
_GROUP_KEYS = ["chamber_id", "recipe_id", "step", "sensor_window", "sensor_id"]
_MONITORED_DECISIONS = {"KEEP", "KEEP*"}


def _active_band(row: dict, method: str) -> tuple[float, float]:
    """method 별 활성 (ucl, lcl) — 엔진 `_zones` 정합. quantile=분위수 밴드 / sigma=σ 밴드.

    DB `seed_control_limits._shift_row` 와 동일 규칙(quantile 그룹은 q_ucl/q_lcl 을 활성 밴드로).
    """
    if method == "quantile":
        return float(row["q_ucl"]), float(row["q_lcl"])
    return float(row["ucl"]), float(row["lcl"])


# ── ① 레짐 분할 ───────────────────────────────────────────────────────────────
def split_regimes(df: pd.DataFrame) -> list[dict]:
    """C33 리셋으로 레짐을 나눈다 (지시서 §3-2 · determine_sample_wafers 와 동일 감지).

    wafer 단위로 `c33 = max(C33)`, `t0 = min(C10)` 을 잡고 t0 시간순 정렬한 뒤, `c33` 이
    직전 wafer보다 **떨어지는**(`c33[i] < c33[i-1]`) 지점을 리셋(=레짐 경계)으로 본다.
    `pm_ledger` 가 아니라 C33 을 쓰는 이유는 R1 경계(3692)가 pm_ledger 에 없기 때문(§3-2).

    Returns:
        레짐 목록(시간순). 각 원소 = `{"index": int, "wafer_ids": [...], "reset_wafer": str|None}`.
        `reset_wafer` = 레짐 첫 wafer(리셋 직후). R0 은 None(앞에 리셋 없음).
    """
    w = (df.groupby("C64")
         .agg(t0=("C10", "min"), c33=("C33", "max"))
         .sort_values("t0")
         .reset_index())
    # 리셋 위치(0-based 순번) — c33 하락 지점. determine_sample_wafers 와 동일 판정식.
    reset_positions = w.index[w["c33"] < w["c33"].shift(1)].tolist()
    boundaries = [0] + reset_positions + [len(w)]      # 레짐 경계(양끝 포함)

    regimes: list[dict] = []
    for idx in range(len(boundaries) - 1):
        lo, hi = boundaries[idx], boundaries[idx + 1]
        block = w.iloc[lo:hi]
        regimes.append({
            "index": idx,
            "wafer_ids": block["C64"].tolist(),
            "reset_wafer": None if idx == 0 else str(w.iloc[lo]["C64"]),
        })
    logger.info("레짐 분할: %d개 (리셋 %d회)", len(regimes), len(reset_positions))
    return regimes


# ── 표본 선택 (§4-1 · ⓒ 하이브리드) ───────────────────────────────────────────
def select_regime_sample(regime_df: pd.DataFrame, cfg) -> tuple[list, dict]:
    """레짐 raw df → (표본 wafer_ids, meta). `determine_sample_wafers` 규칙 재현 + ⓒ 폴백.

    `determine_sample_wafers` 는 **마지막 C33 리셋 세그먼트만** 보므로 레짐별로 잘라 넘기면
    리셋을 못 찾아 실패한다(§4-1). 그래서 그 함수의 **세그먼트 처리 규칙**만 재현한다(산식 =
    `compute_limits` 는 직접 호출·재구현 안 함). 규칙 정합은 R1 대조가 보증한다(§4-2).

    **strict** (단일블록 C6_1 — anchor 정합): C6_1(실험)과 그 **前** C6_0(현재 레짐 창 밖)을
    제외하고, 실험 **後** C6_0 복귀블록에서 앞 `cfg.seasoning_wafers` 장을 버린 나머지가 표본.

    **lenient 폴백** (다중 에피소드 C6_1 — 결정 ⓒ, 2026-07-30): synthetic R1/R5/R9 처럼 C6_1 이
    흩어져 있으면 "복귀블록 뒤" 정산이 깨진다(에피소드 사이 C6_0 가 pre/return 어디에도 안 듦).
    이때 하드 실패 대신 **C6_1 전부 제외 + C6_0 전체(− seasoning)** 로 폴백하고 **경고 로그**를
    남긴다. 조용한 손실이 아니라(모든 C6_0 명시 사용) 투명하게 드러낸다(§4-1 정신 유지).
    `meta["mode"]` 로 어느 경로였는지 기록한다.
    """
    w = (regime_df.groupby("C64")
         .agg(t0=("C10", "min"), recipe=("C6", "first"))
         .sort_values("t0")
         .reset_index())
    exp = w[w["recipe"] == "C6_1"]
    if not exp.empty:
        return_block = w[(w["recipe"] == "C6_0") & (w["t0"] > exp["t0"].max())]
        pre_exp = w[(w["recipe"] == "C6_0") & (w["t0"] < exp["t0"].min())]
    else:
        return_block = w[w["recipe"] == "C6_0"]
        pre_exp = w.iloc[0:0]

    accounted = len(pre_exp) + len(exp) + len(return_block)
    if accounted == len(w):
        mode = "strict"
    else:
        # 다중에피소드(에피소드 사이 C6_0 가 pre/return 밖) → lenient 폴백 (ⓒ)
        logger.warning("레짐 C6_1 다중에피소드(정산 %d≠%d) — lenient 폴백: C6_1 전부 제외·"
                       "C6_0 전체 사용", accounted, len(w))
        return_block = w[w["recipe"] == "C6_0"]          # 실험前·에피소드 사이 C6_0 모두 포함
        pre_exp = w.iloc[0:0]
        mode = "lenient"

    sample = return_block.iloc[cfg.seasoning_wafers:]
    meta = {
        "mode": mode,
        "return_block_wafers": int(len(return_block)),
        "seasoning_excluded": cfg.seasoning_wafers,
        "sample_wafers": int(len(sample)),
        "excluded_experimental": {
            "C6_1": int(len(exp)),
            "C6_0_pre_experiment": int(len(pre_exp)),     # lenient=0(전부 포함)
        },
    }
    return sample["C64"].tolist(), meta


# ── 오프라인 anchor (D1 — initial_limits ⋈ monitoring_whitelist) ───────────────
def load_anchor(limits_csv: Path, whitelist_csv: Path) -> dict:
    """`initial_limits_v1.csv`(값·C24_0) ⋈ `monitoring_whitelist_v1.csv`(method) → 감시 anchor.

    D1(옵션 A): DB(SIM_CH_*·offset)가 아니라 **시딩 원본 CSV**를 anchor 로 쓴다. CSV 에는
    method 가 없어(KEEP* 6그룹이 ±3σ로 떨어짐) whitelist CSV 의 `method` 를 조인해 보충한다.
    KEEP/KEEP* 만 남기고, method 별 활성 밴드(quantile→q밴드)를 담아 R1 대조·엔진 주입에 쓴다.

    Returns:
        `{gk: {center, sigma, ucl, lcl, method}}` — gk = normalize_group_key 5-tuple.
    """
    limits_df = pd.read_csv(limits_csv)
    wl_df = pd.read_csv(whitelist_csv)
    merged = limits_df.merge(
        wl_df[_GROUP_KEYS + ["decision", "method"]], on=_GROUP_KEYS, how="inner")
    anchor: dict = {}
    for d in merged.to_dict("records"):
        if d["decision"] not in _MONITORED_DECISIONS:
            continue
        gk = normalize_group_key(d["chamber_id"], d["recipe_id"], d["step"],
                                 d["sensor_window"], d["sensor_id"])
        ucl, lcl = _active_band(d, d["method"])
        anchor[gk] = {"center": float(d["center"]), "sigma": float(d["sigma"]),
                      "ucl": ucl, "lcl": lcl, "method": d["method"]}
    logger.info("anchor 로드: 감시 그룹 %d개", len(anchor))
    return anchor


def method_map_from_anchor(anchor: dict) -> dict:
    """anchor(gk 키) → method_map(chamber 제외 4-tuple 키). C24_0↔레짐 chamber 무관 조회용."""
    return {gk[1:]: lim["method"] for gk, lim in anchor.items()}


# ── 레짐별 관리선 산출 (§4-1 · D2) ────────────────────────────────────────────
def compute_regime_limits(regime_df: pd.DataFrame, cfg, method_map: dict,
                          limit_version: str) -> tuple[dict, set, dict]:
    """레짐 raw df → (엔진 limits dict, whitelist, sample_meta). 표본선택→배치산식→overlay+버전.

    산식(`compute_limits`)은 **직접 호출**(재구현 0). 표본선택은 `select_regime_sample`(§4-1·ⓒ),
    method 는 anchor 유래 `method_map`(chamber 제외 4-tuple 키)에서 얹는다. 감시 대상 아닌
    그룹은 skip(M3, `_aggregate_to_points` 와 동일). limit_version 은 레짐별 값(D3).
    `sample_meta` 는 표본선택 결과(mode strict/lenient·표본수) — 호출자 메타 기록용.
    """
    sample, sample_meta = select_regime_sample(regime_df, cfg)
    sub = regime_df[regime_df["C64"].isin(set(sample))].copy()
    # 결측 센서 컬럼 방어 — build_wafer_summaries 의 .agg 가 컬럼 전체를 하드 요구
    #   (_aggregate_to_points 와 동일 가드). NaN 은 melt 뒤 dropna 로 자연 탈락.
    for col in SENSORS_SETTLED + SENSORS_TRANSIENT_ONLY + ["C12"]:
        if col not in sub.columns:
            sub[col] = float("nan")
    sub = add_derived_features(sub)
    summaries = build_wafer_summaries(sub)
    limits_df = compute_limits(summaries, cfg)

    limits: dict = {}
    whitelist: set = set()
    for d in limits_df.to_dict("records"):
        key4 = (str(d["recipe_id"]), int(d["step"]), str(d["sensor_window"]), str(d["sensor_id"]))
        method = method_map.get(key4)
        if method is None:                          # 감시 대상 아님 — skip (M3)
            continue
        gk = normalize_group_key(d["chamber_id"], d["recipe_id"], d["step"],
                                 d["sensor_window"], d["sensor_id"])
        ucl, lcl = _active_band(d, method)
        limits[gk] = {"center": float(d["center"]), "sigma": float(d["sigma"]),
                      "ucl": ucl, "lcl": lcl, "method": method, "limit_version": limit_version}
        whitelist.add(gk)
    return limits, whitelist, sample_meta


# ── ★ R1 대조 (§4-2 자기검증) ─────────────────────────────────────────────────
def compare_to_anchor(computed: dict, anchor: dict) -> dict:
    """산출 관리선 vs anchor(시딩 원본 CSV) — 공통 그룹 필드별 최대 오차 + 편차 그룹.

    R1 대조(§4-2): R1 이 anchor 의 출처 레짐이므로 같은 LimitConfig 산출은 같은 값이어야 한다.
    center/sigma/ucl/lcl 각각의 **공통 그룹 최대 절대오차**와, 한쪽에만 있는 그룹(only_*)을
    보고한다. 어긋나면 산출 파이프에 버그(R2~R12 조용히 틀림) — 호출자가 허용오차로 판정한다.
    """
    common = sorted(set(computed) & set(anchor))
    out: dict = {"n_common": len(common), "n_computed": len(computed), "n_anchor": len(anchor)}
    for field in ("center", "sigma", "ucl", "lcl"):
        out[f"max_{field}_abs"] = max(
            (abs(computed[gk][field] - anchor[gk][field]) for gk in common), default=0.0)
    out["only_computed"] = sorted(str(gk) for gk in set(computed) - set(anchor))
    out["only_anchor"] = sorted(str(gk) for gk in set(anchor) - set(computed))
    return out


# ── ②③④⑤ 오케스트레이터 (Point→feed→build_joined→JSONL+메타) ───────────────
def _epoch_to_iso(t0) -> str:
    """t0(C10 = epoch 초) → ISO-8601 UTC 문자열. 엔진 Point.timestamp 는 fromisoformat 파싱.

    synthetic_1y·train_data 의 C10 은 epoch 초(initial_limits `_period` 가 unit='s' 로 해석).
    라이브 `_normalize_ts` 는 ISO 문자열 전용이라 여기선 epoch→ISO 변환을 별도로 한다.
    """
    return datetime.fromtimestamp(float(t0), tz=timezone.utc).isoformat()


def _regime_summaries(regime_df: pd.DataFrame) -> pd.DataFrame:
    """레짐 **전체** wafer 의 요약(step×window×sensor 평균). 관리선은 표본, feed 는 전체."""
    sub = regime_df.copy()
    for col in SENSORS_SETTLED + SENSORS_TRANSIENT_ONLY + ["C12"]:
        if col not in sub.columns:
            sub[col] = float("nan")
    return build_wafer_summaries(add_derived_features(sub))


def _feed_regime(engine: NelsonEngine, summaries: pd.DataFrame, limits: dict,
                 pm_count: int, null_cache, out_f) -> tuple[int, int]:
    """레짐 요약 → wafer 시간순 feed → 위반 수집 → build_joined → JSONL 1줄씩. (wafer수, 위반수)."""
    groups = {wid: g for wid, g in summaries.groupby("C64", sort=False)}
    order = summaries.groupby("C64")["t0"].min().sort_values().index      # wafer t0 시간순
    n_wafers = n_viol = 0
    for wafer_id in order:
        wrows = groups[wafer_id]
        ts = _epoch_to_iso(wrows["t0"].min())
        violations: list = []
        for rec in wrows.to_dict("records"):
            gk = normalize_group_key(rec["C24"], rec["C6"], rec["C7"],
                                     rec["sensor_window"], rec["sensor_id"])
            lim = limits.get(gk)
            if lim is None:                          # 감시 대상 아님 — skip (M3)
                continue
            point = Point(group_key=gk, wafer_id=str(rec["C64"]),
                          timestamp=_epoch_to_iso(rec["t0"]), value=float(rec["value"]),
                          pm_count=pm_count, limit_version=lim["limit_version"])
            violations += engine.feed(point)
        joined = build_joined(str(wafer_id), "C24_0", ts, violations, None, null_cache,
                              recipe_id=str(wrows["C6"].iloc[0]))
        out_f.write(json.dumps(joined, ensure_ascii=False, default=str) + "\n")
        n_wafers += 1
        n_viol += len(violations)
    return n_wafers, n_viol


def run_replay(df: pd.DataFrame, cfg, anchor: dict, out_path: Path, *,
               active_rules=None, time_gap_hours: float | None = None) -> dict:
    """raw df → 레짐별 산출·swap·feed → `joined` JSONL 덤프 + 실행 메타 (모드 B 본체).

    레짐(C33 리셋)마다 관리선을 재산출(D2)해 엔진에 갈아끼우고(limits swap + pm_count·
    limit_version 증가로 window flush, 완료기준 4), 레짐 전체 wafer 를 시간순 feed 해 위반을
    조립한 `joined` 를 JSONL 로 덤프한다. TTTM·예측 축은 비어있다(§4-4, 단일챔버·raw). 표본선택
    이 다중에피소드 C6_1 로 실패하면(§4-1 정산 가드) 그 레짐은 **skip + 경고**(자동회피 안 함).

    Args:
        anchor: `load_anchor` 결과 — method overlay + 감시 대상(whitelist) 소스.
        active_rules: 평가 룰 목록(T18 프루닝). None=전체 `RULES`.
        time_gap_hours: 엔진 time-gap 임계(테스트 주입). None=config.

    Returns:
        실행 메타 dict. 같은 위치에 `<out>.meta.json` 로도 저장(§4-5 재현성).
    """
    active_rules = active_rules if active_rules is not None else RULES
    method_map = method_map_from_anchor(anchor)
    null_cache = NullCache()
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    regimes = split_regimes(df)
    engine: NelsonEngine | None = None
    regime_meta: list = []
    n_joined = 0

    with open(out_path, "w", encoding="utf-8") as out_f:
        for regime in regimes:
            idx = regime["index"]
            version = f"v{idx + 1}"                  # D3 — 레짐별 v1~v13 순차
            regime_df = df[df["C64"].isin(set(regime["wafer_ids"]))]
            try:
                limits, whitelist, sm = compute_regime_limits(regime_df, cfg, method_map, version)
            except RuntimeError as exc:              # 소표본(min_trim_n) 등 — 자동회피 안 함(§4-1)
                logger.warning("레짐 R%d 관리선 산출 실패 — skip(사람 판단 필요): %s", idx, exc)
                regime_meta.append({"index": idx, "limit_version": version, "skipped": str(exc)})
                continue
            if engine is None:
                engine = NelsonEngine(limits, whitelist, active_rules=active_rules,
                                      time_gap_hours=time_gap_hours)
            else:
                engine.limits = limits               # 레짐 관리선 갈아끼움(pm_count flush 로 경계 정합)
                engine.update_whitelist(whitelist)
            summaries = _regime_summaries(regime_df)
            n_w, n_v = _feed_regime(engine, summaries, limits, idx, null_cache, out_f)
            n_joined += n_w
            regime_meta.append({"index": idx, "limit_version": version, "mode": sm["mode"],
                                "n_groups": len(limits), "sample_wafers": sm["sample_wafers"],
                                "n_wafers": n_w, "n_violations": n_v})

    meta = {
        "source": "offline_mode_b",
        "chamber_id": "C24_0",                       # D4 — 원본(오프셋 없음)
        "out_path": str(out_path),
        "n_joined": n_joined,
        "regimes": regime_meta,
        "limit_config": {"k_sigma": cfg.k_sigma, "rolling_n": cfg.rolling_n,
                         "seasoning_wafers": cfg.seasoning_wafers},
        "active_rules": [s.id for s in active_rules],
        "tttm": "disabled(single_chamber)",          # §4-4
        "prediction": "absent",
    }
    meta_path = out_path.with_name(out_path.name + ".meta.json")
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("모드 B 덤프 완료: %s (joined %d건, 레짐 %d개)", out_path, n_joined, len(regime_meta))
    return meta
