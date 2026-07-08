# -*- coding: utf-8 -*-
"""
Limit Change Log DB seed generator  (Etch FDC RAG · 조치로그형 컬렉션)
================================================================================
목적 : 실력치(관리한계) 재설정 근거·이력 시드를 합성 생성한다 (옵션② precedent 검색용).
스키마: rag_kb/kb_schema.yaml — limit_change_log (공통 payload 14 + 전용 payload).
연결 : historical_case 시드의 action_type=="limit_correction" 케이스를 읽어, 같은 incident_id를
       공유하는 '형제' 로그를 만든다 (HC 1건=사건, 로그 1건=조치 — kb_schema.yaml 관계 원칙).
        → 반드시 generate_historical_cases.py 를 먼저 실행해 historical_cases_seed.jsonl 이 있어야 함.
정직성: 조치→결과(섀도 평가)는 합성. 운영 중 실제 limit_corrections(Postgres)로 점진 대체 전제.
사용 : python generate_limit_change_log.py  ->  limit_change_log_seed.jsonl (+ sample + stats)
"""
import json, random, argparse, datetime as dt
from pathlib import Path

RNG = random.Random(20260708)
KB_TYPE = "limit_change_log"
HC_SEED = Path(__file__).resolve().parent.parent / "historical_case" / "historical_cases_seed.jsonl"

# 센서 정상 운전점 base (rag_kb/kb_schema.yaml 앵커와 동일 — center 계산용 최소 미러)
SENSOR_BASE = {
    "C11": -258.0, "C31": 187.0, "C32": 1.0, "C62": 1814.0, "C18": 0.0, "C17": 251.0,
    "C9": 63.9, "C48": 1588.0, "C15": 23.0, "C57": 11.0, "C58": 12.0, "C25": -0.057, "C50": 0.0,
}


def _load_hc(action_filter):
    """historical_cases_seed.jsonl 에서 지정 action_type 케이스만 로드한다."""
    if not HC_SEED.exists():
        raise SystemExit(f"[중단] HC 시드 없음: {HC_SEED}\n  → 먼저 historical_case/generate_historical_cases.py 실행")
    with open(HC_SEED, encoding="utf-8") as f:
        return [r for r in map(json.loads, f) if r["action_type"] == action_filter]


def _center_after(scode, before, delta_pct):
    """delta_pct 만큼 이동한 center. base가 0인 센서는 σ 기반 가산으로 폴백."""
    if abs(before) < 1e-6:
        return round(delta_pct * 0.1, 3)  # 0 기준선은 소폭 가산
    return round(before * (1 + delta_pct / 100.0), 2)


def make_log(hc, idx):
    """limit_correction HC 케이스 1건 → limit_change_log 레코드(평면 스키마)."""
    scode = hc["sensor"]
    delta = hc.get("delta_pct") or round(RNG.uniform(-5, 5), 1)
    center_before = SENSOR_BASE.get(scode, round(hc.get("current_value", 0.0), 2))
    center_after = _center_after(scode, center_before, delta)
    ver = RNG.randint(1, 4)
    calc_n = RNG.choice([30, 50, 100])
    # 무이상 정기 리캘리(pm 근접) = periodic / 이상 대응 = incident (CLAUDE.md 1-1)
    trigger_type = "periodic" if hc.get("pm_proximity") is not None else "incident"
    d8 = hc["created_at"].replace("-", "")
    chamber = hc["chamber"]
    rationale = (f"{scode} 최근 {calc_n} 표본 rolling mean±3σ 재산정. "
                 f"center {center_before}→{center_after} ({delta:+}%). "
                 f"근거: {hc.get('root_cause','기준선 노후')} · trigger={trigger_type}.")
    text = (f"실력치(관리한계) 재설정 로그. Chamber {chamber} 센서 {scode}, "
            f"limit v{ver}→v{ver+1}, center {center_before}→{center_after}({delta:+}%). "
            f"{rationale} 섀도 평가: 가성알람 {hc.get('outcome_false_alarm_reduction_pct')}% 감소.")
    return {
        # 공통 payload 14
        "doc_id": None, "chunk_id": None, "kb_type": KB_TYPE, "text": text,
        "title": f"실력치 재설정 {scode} v{ver}→v{ver+1} ({chamber})",
        "source": "limit_change_log_seed (generator)", "section_page": "-",
        "equipment": hc["equipment"], "chamber": chamber, "sensor": scode,
        "rule_id": hc.get("rule_id"), "pm_proximity": hc.get("pm_proximity"),
        "provenance": hc["provenance"], "created_at": hc["created_at"],
        # limit_change_log 전용
        "incident_id": hc["incident_id"],
        "correction_id": f"LIM-{d8}-{chamber}-{idx:04d}",
        "sensor_window": f"{scode} rolling N={calc_n}",
        "limit_version_before": f"v{ver}", "limit_version_after": f"v{ver+1}",
        "center_before": center_before, "center_after": center_after,
        "delta_pct": delta, "trigger_type": trigger_type, "calc_window_n": calc_n,
        "rationale": rationale,
        "shadow_false_alarm_reduction_pct": hc.get("outcome_false_alarm_reduction_pct"),
        "shadow_missed_detection": hc.get("outcome_missed_detection"),
    }


def build():
    """limit_correction HC 케이스 전부를 limit_change_log 로그로 변환한다."""
    hcs = _load_hc("limit_correction")
    logs = [make_log(hc, i) for i, hc in enumerate(hcs, 1)]
    for i, rec in enumerate(logs, 1):
        rec["doc_id"] = f"LIMLOG-SEED-{i:04d}"
        rec["chunk_id"] = f"LIMLOG-SEED-{i:04d}-c0"
    return logs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", default="limit_change_log_seed.jsonl")
    args = ap.parse_args()
    logs = build()
    with open(args.o, "w", encoding="utf-8") as f:
        for r in logs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open("limit_change_log_sample.json", "w", encoding="utf-8") as f:
        json.dump(logs[:5], f, ensure_ascii=False, indent=2)
    from collections import Counter
    stats = {
        "total": len(logs), "kb_type": KB_TYPE,
        "linked_incident_ids": len(set(r["incident_id"] for r in logs)),
        "by_trigger_type": dict(Counter(r["trigger_type"] for r in logs)),
        "by_sensor": dict(Counter(r["sensor"] for r in logs)),
    }
    with open("limit_change_log_stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
