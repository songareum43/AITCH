# -*- coding: utf-8 -*-
"""
historical_cases_synthetic_v1.jsonl → Postgres 로그 2종 파생  (2026-07-10)
================================================================================
목적 : 변환된 historical_case 에서 incident_id 를 공유하는 조치로그(Postgres 전용)를 파생한다.
        · limit_correction 케이스 → limit_corrections 행 (db/init.sql)
        · recipe_r2r      케이스 → recipe_corrections 행
       로그는 Qdrant 아님(2026-07-10 개정) → 임베딩 없음. db 컬럼 형태로 출력(직접 INSERT용).
입력 : historical_cases_synthetic_v1.jsonl (convert_synthetic_to_kb.py 산출)
출력 : ../limit_change_log/limit_corrections_from_synthetic.jsonl
        ../recipe_r2r_log/recipe_corrections_from_synthetic.jsonl

상황 기반 값(합의 2026-07-10):
  · step        = sensor_mapping.related_step (있으면) else 4 (메인 플라즈마 — FDC 주 감시 스텝).
  · parameter_id(recipe) = ③축 손잡이 표(process_knowledge tuning_axis)로 sensor→knob 유도.
  · recipe_id   = C6_1 (현행 생산 레시피). ※ 소스에 per-case recipe 신호 없음 → 현행 레시피 고정(정직).
정직성:
  · center_before/after·value_before/after 등 실측 앵커가 소스에 없는 필드는 null (합성 안 함).
  · status='VERIFIED' — 과거 종결 사례(결과 보유)임을 반영. shadow/verify 결과는 케이스 outcome 재사용.
사용 : python derive_postgres_logs.py
"""
import json
from pathlib import Path
from collections import Counter, defaultdict

HERE = Path(__file__).resolve().parent
SRC = HERE / "historical_cases_synthetic_v1.jsonl"
SENSOR_MAP = HERE.parent / "_shared" / "sensor_mapping.json"
OUT_LIMIT = HERE.parent / "limit_change_log" / "limit_corrections_from_synthetic.jsonl"
OUT_RECIPE = HERE.parent / "recipe_r2r_log" / "recipe_corrections_from_synthetic.jsonl"

RECIPE_ID = "C6_1"        # 현행 생산 레시피 (per-case recipe 신호 없음)
DEFAULT_STEP = 4          # 메인 플라즈마 — FDC 주 감시 스텝

# ③축 손잡이 표(process_knowledge tuning_axis) 미러 — sensor(측정) → recipe 손잡이 C코드
KNOB_BY_SENSOR = {
    "C15": "C48", "C16": "C48", "C48": "C48",   # 가스 → gas setpoint(C48)
    "C57": "C57", "C58": "C57",                 # 압력 → pressure setpoint(C57)
    "C11": "C12", "C62": "C12", "C61": "C12", "C63": "C12",  # 플라즈마 Vdc계열 → C12
    "C31": "C31", "C32": "C31",                 # 플라즈마 RF계열 → C31
    "C17": "C17", "C9": "C17",                  # 온도 → temp setpoint(C코드 미확정 🔶 → C17 proxy)
}


def _step_for(sensor: str, smap: dict) -> int:
    """센서의 related_step(있으면) else 메인 플라즈마 4."""
    rs = smap.get(sensor, {}).get("related_step")
    try:
        return int(rs)
    except (TypeError, ValueError):
        return DEFAULT_STEP


def _bool_to_smallint(v):
    """SMALLINT(shadow_missed_detection) — bool→1/0, None→None."""
    return None if v is None else int(bool(v))


def limit_row(hc: dict, step: int, seq: int) -> dict:
    """limit_correction 케이스 → limit_corrections 행 (db/init.sql 컬럼 형태)."""
    ch, d8 = hc["chamber_id"], hc["created_at"][:10].replace("-", "")
    return {
        "correction_id": f"LIM-{d8}-{ch}-{seq:04d}",
        "incident_id": hc["incident_id"],
        "chamber_id": ch,
        "recipe_id": RECIPE_ID,
        "step": step,
        "sensor_window": "settled",
        "sensor_id": hc["sensor_id"],
        "limit_version_before": "v1",
        "limit_version_after": "v2",
        "center_before": None,          # 소스에 실측 앵커 없음
        "center_after": None,
        "ucl_after": None,
        "lcl_after": None,
        "delta_pct": hc.get("delta_pct"),
        "trigger_type": "incident",     # 알람(SPC 위반) 발 → incident
        "calc_window_n": None,
        "status": "VERIFIED",           # 과거 종결(결과 보유)
        "shadow_false_alarm_reduction_pct": hc.get("outcome_false_alarm_reduction_pct"),
        "shadow_missed_detection": _bool_to_smallint(hc.get("outcome_missed_detection")),
    }


def recipe_row(hc: dict, step: int, seq: int) -> dict:
    """recipe_r2r 케이스 → recipe_corrections 행 (db/init.sql 컬럼 형태)."""
    ch, d8 = hc["chamber_id"], hc["created_at"][:10].replace("-", "")
    sensor = hc["sensor_id"]
    # ③축 손잡이: v2 는 생성기가 발급한 knob_param(실존 setpoint C코드)을 그대로 사용.
    #   v1(knob_param 없음)은 옛 sensor→손잡이 표로 폴백(하위호환). C12·C17 금지는 v2 원천에서 보장.
    knob = hc.get("knob_param") or KNOB_BY_SENSOR.get(sensor, sensor)
    return {
        "recipe_correction_id": f"RCP-{d8}-{ch}-{seq:04d}",
        "incident_id": hc["incident_id"],
        "chamber_id": ch,
        "recipe_id": RECIPE_ID,
        "step": step,
        "parameter_id": knob,
        "value_before": hc.get("knob_value_before"),   # v2: 생성기 발급 setpoint 값(있으면)
        "value_after": hc.get("knob_value_after"),
        "delta_pct": hc.get("delta_pct"),
        "shap_basis": {"top_sensor": sensor, "tuned_param": knob},
        "rag_evidence": None,
        "status": "VERIFIED",
        "verify_result": {
            "is_success": hc.get("is_success"),
            "false_alarm_reduction_pct": hc.get("outcome_false_alarm_reduction_pct"),
        },
        "applied_at": None,
    }


def build(src: Path = SRC):
    """변환 케이스를 읽어 limit/recipe 로그를 파생한다. seq는 챔버별."""
    if not src.exists():
        raise SystemExit(f"[중단] 소스 없음 (먼저 convert_synthetic_to_kb.py 실행): {src}")
    smap = json.load(open(SENSOR_MAP, encoding="utf-8"))["sensors"]
    lim_seq, rcp_seq = defaultdict(int), defaultdict(int)
    limits, recipes = [], []
    with open(src, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            hc = json.loads(line)
            step = _step_for(hc["sensor_id"], smap)
            if hc["action_type"] == "limit_correction":
                lim_seq[hc["chamber_id"]] += 1
                limits.append(limit_row(hc, step, lim_seq[hc["chamber_id"]]))
            elif hc["action_type"] == "recipe_r2r":
                rcp_seq[hc["chamber_id"]] += 1
                recipes.append(recipe_row(hc, step, rcp_seq[hc["chamber_id"]]))
    return limits, recipes


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(SRC), help="변환 KB jsonl (기본 v1)")
    ap.add_argument("--out-limit", default=str(OUT_LIMIT), help="limit 로그 출력")
    ap.add_argument("--out-recipe", default=str(OUT_RECIPE), help="recipe 로그 출력")
    args = ap.parse_args()
    limits, recipes = build(Path(args.src))
    for path, rows in ((Path(args.out_limit), limits), (Path(args.out_recipe), recipes)):
        with open(path, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    stats = {
        "limit_corrections": len(limits),
        "recipe_corrections": len(recipes),
        "limit_linked_incident_ids": len({r["incident_id"] for r in limits}),
        "recipe_linked_incident_ids": len({r["incident_id"] for r in recipes}),
        "recipe_parameter_id_dist": dict(Counter(r["parameter_id"] for r in recipes)),
        "step_dist_limit": dict(Counter(r["step"] for r in limits)),
        "recipe_id": RECIPE_ID,
    }
    print(json.dumps(stats, ensure_ascii=False, indent=2))
