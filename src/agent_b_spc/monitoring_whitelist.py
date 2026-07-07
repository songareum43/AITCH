"""B2-1 보완①: 센서 × Step × Window 모니터링 화이트리스트 초안 생성.

initial_limits_v1.csv(148그룹)를 읽어, 각 그룹을 Nelson 엔진(B3-1)의 감시 대상으로
쓸지 판정한다. "꺼진/준-꺼짐 센서"를 걸러내지 않으면 가성알람이 폭증하므로, 감시 대상을
명시적으로 확정하는 게 목적이다.

⚠️ 이 파일은 **초안 자동 판정**이다. 최종 감시 여부는 엔지니어(B)가 도메인 지식으로
확정한다 — `decision` 컬럼을 직접 검토·수정한 뒤 확정본으로 사용할 것.

판정 규칙 (활성도 + 크기 이중 조건):
  activity_ratio = 그룹 range / (그 센서·window의 step별 최대 range)
  mag_ratio      = |center| / (그 센서·window의 step별 최대 |center|)
  ※ 두 조건을 함께 봐야 "꺼짐(0 근처)"과 "안정적 활성(높은 값에 고정 — range 작음)"이 갈린다.
    range만 보면 C62/C63처럼 step4에서 안정적으로 활성인 센서가 오판된다.
  - EXCLUDE      : σ=0 (상수 — 물리적으로 꺼짐). 감시 불가. [자동 확정]
  - EXCLUDE?     : activity_ratio < ACTIVITY_MIN 그리고 mag_ratio < MAG_MIN (준-꺼짐). [제외 제안]
  - KEEP*        : 활성이나 false_alarm > 임계 (비정규 분포 — 보완②에서 관리선 방식 재검토). [유지]
  - KEEP         : 활성·정상. [유지]

산출물:
  - monitoring_whitelist_v1.csv : 그룹별 판정 + 진단 수치 (B가 검토·수정할 원본)
  - monitoring_whitelist_v1.md  : 카테고리별 요약

사용법:
    python -m src.agent_b_spc.monitoring_whitelist [--limits PATH] [--out-dir DIR]
"""

from __future__ import annotations

import argparse
import logging
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

# 준-꺼짐 판정 임계 — 활성도(range 비율)와 크기(|center| 비율)가 둘 다 낮을 때만 제외 제안
# TODO: config/params.yaml 이관 (B 권한 — 보완 1 신규 파라미터, 회의 확인 필요)
ACTIVITY_MIN = 0.05           # 센서 최대 range 대비 5% 미만 = 거의 안 움직임
MAG_MIN = 0.10                # 센서 최대 |center| 대비 10% 미만 = 값도 작음(off floor 근처)
FALSE_ALARM_WARN_PCT = 2.0    # initial_limits와 동일 (비정규 판정)


def classify(limits: pd.DataFrame) -> pd.DataFrame:
    """실력치 테이블에 모니터링 판정(decision·reason·activity_ratio)을 붙인다."""
    df = limits.copy()
    df["range"] = df["sample_max"] - df["sample_min"]

    # 센서 × window 별 step 간 최대 range·최대 |center| 대비 활성도·크기
    grp = df.groupby(["sensor_id", "sensor_window"])
    df["sensor_max_range"] = grp["range"].transform("max")
    df["abs_center"] = df["center"].abs()
    df["sensor_max_abs_center"] = grp["abs_center"].transform("max")
    df["activity_ratio"] = (df["range"] / df["sensor_max_range"].where(df["sensor_max_range"] > 0)).fillna(0.0).round(4)
    df["mag_ratio"] = (df["abs_center"] / df["sensor_max_abs_center"].where(df["sensor_max_abs_center"] > 0)).fillna(0.0).round(4)

    def decide(r: pd.Series) -> tuple[str, str]:
        if r["sigma"] == 0 or r["range"] == 0:
            return "EXCLUDE", "dead(상수 — 물리적 OFF)"
        if r["activity_ratio"] < ACTIVITY_MIN and r["mag_ratio"] < MAG_MIN:
            return "EXCLUDE?", (f"quasi_off(활성도 {r['activity_ratio']:.1%}·크기 "
                               f"{r['mag_ratio']:.1%} — 해당 step 비활성)")
        if r["false_alarm_pct"] > FALSE_ALARM_WARN_PCT:
            return "KEEP*", "active_nonnormal(→보완② 관리선 방식 재검토)"
        return "KEEP", "active_normal"

    decided = df.apply(decide, axis=1, result_type="expand")
    df["decision"], df["decision_reason"] = decided[0], decided[1]
    return df


def write_summary(wl: pd.DataFrame, path: Path) -> None:
    """카테고리별 요약을 markdown으로 저장한다."""
    order = ["KEEP", "KEEP*", "EXCLUDE?", "EXCLUDE"]
    counts = wl["decision"].value_counts()
    lines = [
        "# 모니터링 화이트리스트 v1 (초안)",
        "",
        f"- 생성: {datetime.now(timezone.utc).isoformat()}",
        f"- 총 {len(wl)}그룹 → **감시(KEEP/KEEP\\*) {counts.get('KEEP',0)+counts.get('KEEP*',0)}** / "
        f"제외 제안(EXCLUDE?/EXCLUDE) {counts.get('EXCLUDE?',0)+counts.get('EXCLUDE',0)}",
        "",
        "> ⚠️ **자동 초안**. 최종 감시 여부는 엔지니어(B)가 확정 — 특히 `EXCLUDE?`(준-꺼짐)는 검토 필수.",
        "",
        "## 판정별 그룹 수",
        "",
        "| 판정 | 뜻 | 그룹 수 |",
        "|---|---|---|",
        f"| KEEP | 활성·정상 → 감시 | {counts.get('KEEP',0)} |",
        f"| KEEP* | 활성·비정규 → 감시하되 보완② | {counts.get('KEEP*',0)} |",
        f"| EXCLUDE? | 준-꺼짐 → 제외 제안(검토) | {counts.get('EXCLUDE?',0)} |",
        f"| EXCLUDE | 상수 → 제외 확정 | {counts.get('EXCLUDE',0)} |",
        "",
    ]
    for dec in order:
        sub = wl[wl["decision"] == dec]
        if sub.empty:
            continue
        lines += [f"## {dec} ({len(sub)}그룹)", ""]
        lines.append(
            sub.sort_values(["sensor_id", "step"])[
                ["recipe_id", "step", "sensor_window", "sensor_id",
                 "n_distinct", "range", "activity_ratio", "false_alarm_pct", "decision_reason"]
            ].to_markdown(index=False)
        )
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    logger.info("요약 저장: %s", path)


def main() -> None:
    """화이트리스트 초안 생성 파이프라인 실행."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limits", default="src/agent_b_spc/limits/initial_limits_v1.csv")
    parser.add_argument("--out-dir", default="src/agent_b_spc/limits")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    limits = pd.read_csv(args.limits)
    wl = classify(limits)

    cols = ["chamber_id", "recipe_id", "step", "sensor_window", "sensor_id",
            "decision", "decision_reason", "activity_ratio", "mag_ratio", "n_distinct",
            "range", "sigma", "cv", "false_alarm_pct", "qa_flags"]
    out_csv = Path(args.out_dir) / "monitoring_whitelist_v1.csv"
    wl[cols].to_csv(out_csv, index=False, encoding="utf-8")
    logger.info("화이트리스트 저장: %s (%d행)", out_csv, len(wl))

    write_summary(wl, Path(args.out_dir) / "monitoring_whitelist_v1.md")

    counts = wl["decision"].value_counts()
    logger.info("판정 분포: %s", counts.to_dict())


if __name__ == "__main__":
    main()
