# =============================================================================
# label_eval.py  —  ③ 라벨↔발화 비교 하니스   [Step 6 · B]
# =============================================================================
# [무엇을 하나]  주입 시나리오(ground truth)가 붙은 리플레이에서 **발화율 → 오탐률/미탐률**로
#   승격한다. 라벨 없는 데이터(T11)에선 발화율이 오탐의 *대리 지표*였으나, 주입 구간이 라벨을
#   주므로 여기선 실측이 된다:
#     · 정상 구간 발화        = 오탐 (false alarm)
#     · 주입 구간 주입센서 미발화 = 미탐 (missed detection · K1)
#
# [입력]  ① 발화 덤프(joined 레코드 — wafer_id·chamber_id·violations[{sensor_id,rule_id}])
#         ② 주입 매니페스트(A 리플레이) — `[{chamber_id, sensor_id, wafer_ids[], ground_truth}]`
# [산출]  오탐률(B-i 웨이퍼 단위)·탐지율/미탐률(A-ii 주입센서 + A-i 챔버)·지연(C)·룰별 분해.
# [경계]  라벨 위 채점만. 주입 구간·라벨 export 는 A 소유. 웨이퍼 신원 = (chamber_id, wafer_id).
# =============================================================================
from __future__ import annotations

from collections import Counter


def _wafer_key(rec: dict) -> tuple:
    """(chamber_id, wafer_id) — 시뮬은 같은 wafer 를 여러 챔버에 복제하므로 챔버 스코프."""
    return (rec.get("chamber_id"), rec.get("wafer_id"))


def evaluate_labels(records, injections: list) -> dict:
    """발화 덤프 + 주입 매니페스트 → 오탐률·탐지/미탐·지연·룰별 분해.

    Args:
        records: joined 레코드(순서 = 피드 시간순 — 지연 산출 기준). 각 `wafer_id`·`chamber_id`·
            `violations`([{sensor_id, rule_id}]).
        injections: `[{chamber_id, sensor_id, wafer_ids[], ground_truth}]`. wafer_ids = 그 주입
            구간에 속한 웨이퍼. 어떤 주입에도 안 든 (chamber, wafer) = 정상.

    Returns:
        dict — n_normal_wafers·n_injections · false_alarm_rate(정상 웨이퍼 중 발화 비율) ·
        detection_rate_sensor/chamber · missed_rate_sensor · mean_latency_wafers(탐지분 평균) ·
        per_rule{rule: {fa_wafers, fa_rate, detects_sensor}} · injections[](구간별 상세).
    """
    inj_of: dict = {}                             # (chamber, wafer) → 주입 index
    for i, inj in enumerate(injections):
        ch = inj["chamber_id"]
        for w in inj.get("wafer_ids", ()):
            inj_of[(ch, w)] = i

    # 주입 구간별 수집: (ordinal, 주입센서발화?, 주입센서룰들, 아무발화?)
    win: list = [[] for _ in injections]
    n_normal = 0
    fa_wafers = 0
    fa_rule: Counter = Counter()                  # 정상 구간에서 룰별 발화한 웨이퍼 수

    for ordinal, rec in enumerate(records):
        vs = rec.get("violations") or []
        rules_all = {v.get("rule_id") for v in vs if v.get("rule_id")}
        i = inj_of.get(_wafer_key(rec))
        if i is not None:
            tgt = injections[i]["sensor_id"]
            rules_sensor = {v.get("rule_id") for v in vs
                            if v.get("rule_id") and v.get("sensor_id") == tgt}
            win[i].append((ordinal, bool(rules_sensor), rules_sensor, bool(rules_all)))
        else:
            n_normal += 1
            if rules_all:
                fa_wafers += 1
            for r in rules_all:
                fa_rule[r] += 1

    # 주입 구간 후처리 — 탐지·지연·룰별 탐지
    detect_sensor_rule: Counter = Counter()
    inj_out: list = []
    n_det_sensor = n_det_chamber = 0
    latencies: list = []
    for i, inj in enumerate(injections):
        entries = sorted(win[i], key=lambda e: e[0])          # 창 내 시간순
        det_sensor = any(e[1] for e in entries)
        det_chamber = any(e[3] for e in entries)
        latency = None
        if det_sensor:
            latency = next(idx for idx, e in enumerate(entries) if e[1])  # 첫 주입센서 발화 순번
            latencies.append(latency)
        rules_here = set().union(*(e[2] for e in entries)) if entries else set()  # 창 탐지 룰(주입센서)
        for r in rules_here:
            detect_sensor_rule[r] += 1
        n_det_sensor += det_sensor
        n_det_chamber += det_chamber
        inj_out.append({"chamber_id": inj["chamber_id"], "sensor_id": inj["sensor_id"],
                        "ground_truth": inj.get("ground_truth"), "n_wafers": len(entries),
                        "detected_sensor": det_sensor, "detected_chamber": det_chamber,
                        "latency": latency})

    n_inj = len(injections)
    per_rule: dict = {}
    for r in set(fa_rule) | set(detect_sensor_rule):
        per_rule[r] = {
            "fa_wafers": fa_rule.get(r, 0),
            "fa_rate": fa_rule.get(r, 0) / n_normal if n_normal else 0.0,
            "detects_sensor": detect_sensor_rule.get(r, 0),
        }

    return {
        "n_normal_wafers": n_normal,
        "n_injections": n_inj,
        "false_alarm_rate": fa_wafers / n_normal if n_normal else 0.0,
        "detection_rate_sensor": n_det_sensor / n_inj if n_inj else 0.0,
        "detection_rate_chamber": n_det_chamber / n_inj if n_inj else 0.0,
        "missed_rate_sensor": 1 - n_det_sensor / n_inj if n_inj else 0.0,
        "mean_latency_wafers": sum(latencies) / len(latencies) if latencies else None,
        "per_rule": per_rule,
        "injections": inj_out,
    }
