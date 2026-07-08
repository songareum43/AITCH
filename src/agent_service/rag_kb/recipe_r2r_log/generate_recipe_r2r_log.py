# -*- coding: utf-8 -*-
"""
Recipe R2R Log DB seed generator  (Etch FDC RAG · 조치로그형 컬렉션)
================================================================================
목적 : 검증된 recipe setpoint 튜닝 사례 시드를 합성 생성한다 (옵션① 값 결정 근거 검색용).
스키마: rag_kb/kb_schema.yaml — recipe_r2r_log (공통 payload 14 + 전용 payload).
연결 : historical_case 시드의 action_type=="recipe_r2r" 케이스를 읽어, 같은 incident_id 를
       공유하는 '형제' 로그를 만든다 (HC 1건=사건, 로그 1건=조치).
        → 반드시 generate_historical_cases.py 를 먼저 실행해 historical_cases_seed.jsonl 이 있어야 함.
정직성: Recipe R2R 은 무승인 자동 적용 금지(CLAUDE.md 1-1) — 이 로그는 '승인 후 적용·검증된' 사례를
       모사한 합성 시드. 운영 중 실제 recipe_corrections(Postgres, PROPOSED→VERIFIED)로 대체 전제.
주의 : recipe_correction_id 접두사 'RCP' 는 CLAUDE.md 6-4 고정 PREFIX 목록(ALERT/INC/LIM/MNT/SUP/
       QUAL/CT/CASE/MAN)에 없음 — Recipe R2R(v4.5) 신설분. 목록에 'RCP' 추가는 PM 승인 필요(별도 PR).
사용 : python generate_recipe_r2r_log.py  ->  recipe_r2r_log_seed.jsonl (+ sample + stats)
"""
import json, random, argparse
from pathlib import Path

RNG = random.Random(20260708)
KB_TYPE = "recipe_r2r_log"
HC_SEED = Path(__file__).resolve().parent.parent / "historical_case" / "historical_cases_seed.jsonl"
STEP = "4"  # Step 4 (메인 플라즈마) — HC 시드 서사 고정값


def _load_hc(action_filter):
    """historical_cases_seed.jsonl 에서 지정 action_type 케이스만 로드한다."""
    if not HC_SEED.exists():
        raise SystemExit(f"[중단] HC 시드 없음: {HC_SEED}\n  → 먼저 historical_case/generate_historical_cases.py 실행")
    with open(HC_SEED, encoding="utf-8") as f:
        return [r for r in map(json.loads, f) if r["action_type"] == action_filter]


def make_log(hc, idx):
    """recipe_r2r HC 케이스 1건 → recipe_r2r_log 레코드(평면 스키마)."""
    scode = hc["sensor"]
    delta = hc.get("delta_pct") or round(RNG.uniform(-5, 5), 1)
    direction = "up" if delta > 0 else "down"
    params = hc.get("recipe_param") or ["C1"]   # setpoint C코드 (6-4) — 발표용 이름 금지
    parameter_id = params[0]
    recipe_id = hc.get("recipe", "C6_0")
    d8 = hc["created_at"].replace("-", "")
    chamber = hc["chamber"]
    is_success = hc.get("is_success")
    shap_basis = f"SHAP 기여 상위 {scode} — {hc.get('root_cause','공정 조건 이탈')}"
    expected = f"{parameter_id} setpoint {delta:+}% 튜닝 시 {scode} 정상 범위 복귀 예상 (Process KB 근거)."
    # observed_effect: 검증 완료분만 관측치 존재
    if is_success is True:
        observed = (f"적용 후 20 wafer 구간 {scode} 정상화, 가성알람 "
                    f"{hc.get('outcome_false_alarm_reduction_pct')}% 감소 — VERIFIED.")
    elif is_success is False:
        observed = "적용 후 효과 미달 — 튜닝안 롤백 또는 재튜닝 검토."
    else:
        observed = None
    text = (f"Recipe R2R 튜닝 로그. Chamber {chamber}, recipe {recipe_id} Step {STEP}, "
            f"파라미터 {parameter_id} {direction} {delta:+}%. 근거: {shap_basis}. "
            f"기대효과: {expected} 관측: {observed or '검증 전(PROPOSED)'}.")
    return {
        # 공통 payload 14
        "doc_id": None, "chunk_id": None, "kb_type": KB_TYPE, "text": text,
        "title": f"Recipe R2R {parameter_id} {direction}{delta:+}% ({chamber})",
        "source": "recipe_r2r_log_seed (generator)", "section_page": "-",
        "equipment": hc["equipment"], "chamber": chamber, "sensor": scode,
        "rule_id": hc.get("rule_id"), "pm_proximity": hc.get("pm_proximity"),
        "provenance": hc["provenance"], "created_at": hc["created_at"],
        # recipe_r2r_log 전용
        "incident_id": hc["incident_id"],
        "recipe_correction_id": f"RCP-{d8}-{chamber}-{idx:04d}",  # ※ 6-4 PREFIX 목록에 'RCP' 추가 필요
        "recipe_id": recipe_id, "step": STEP, "parameter_id": parameter_id,
        "tuning_direction": direction, "delta_pct": delta,
        "shap_basis": shap_basis, "expected_effect": expected, "observed_effect": observed,
        "is_success": is_success,
    }


def build():
    """recipe_r2r HC 케이스 전부를 recipe_r2r_log 로그로 변환한다."""
    hcs = _load_hc("recipe_r2r")
    logs = [make_log(hc, i) for i, hc in enumerate(hcs, 1)]
    for i, rec in enumerate(logs, 1):
        rec["doc_id"] = f"RCPLOG-SEED-{i:04d}"
        rec["chunk_id"] = f"RCPLOG-SEED-{i:04d}-c0"
    return logs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", default="recipe_r2r_log_seed.jsonl")
    args = ap.parse_args()
    logs = build()
    with open(args.o, "w", encoding="utf-8") as f:
        for r in logs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open("recipe_r2r_log_sample.json", "w", encoding="utf-8") as f:
        json.dump(logs[:5], f, ensure_ascii=False, indent=2)
    from collections import Counter
    stats = {
        "total": len(logs), "kb_type": KB_TYPE,
        "linked_incident_ids": len(set(r["incident_id"] for r in logs)),
        "by_direction": dict(Counter(r["tuning_direction"] for r in logs)),
        "by_parameter": dict(Counter(r["parameter_id"] for r in logs)),
        "is_success": dict(Counter(str(r["is_success"]) for r in logs)),
    }
    with open("recipe_r2r_log_stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
