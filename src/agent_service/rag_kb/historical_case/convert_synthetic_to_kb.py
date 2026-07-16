# -*- coding: utf-8 -*-
"""
cases_synthetic_v*.jsonl → historical_case KB(Qdrant) 변환기  (2026-07-10, v2 대응 07-13)
================================================================================
목적 : 신규 합성 케이스(10,000건)를 kb_schema.yaml 의 historical_case 계약에 맞게
       "재구성"한다. 데이터 알맹이(narrative·pattern·cycle_phase·magnitude_sigma·
       sensor_id·nelson_rule·delta_pct·outcome·is_success)는 그대로 보존하고,
       형식만 씌운다. 새 내용 합성 없음.
입력 : src/agent_service/cases_synthetic_v1.jsonl  (--src 로 교체 — 현행 정본은 v2)
출력 : historical_cases_synthetic_v1.jsonl (+ sample + stats)  (--out 로 교체)
       ※ source 필드에는 --src 의 실제 파일명이 박힌다(감사 추적) — 기본값 문자열이 아님.

변환 규칙(합의 2026-07-10):
  ① incident_id 발번 — 케이스 1건 = Incident 1건(1:1). 포맷 INC-<YYYYMMDD>-<CHAMBER>-<SEQ>
     (헌법 6-4). 신규 데이터엔 없음 → Postgres 로그 페어링 키로 발번.
  ② text 조립 — narrative + C코드/속성 토큰 꼬리(sparse 정확매칭 보강). 임베딩 대상 필드.
  ③ action_type 정규화(enum) + wafer_disposition 축 분리(헌법 1-4):
        recipe_tuning→recipe_r2r · limit_reset→limit_correction ·
        wafer_scrap→(maintenance, disposition=scrap) · maintenance→(maintenance, none) ·
        escalation→escalation
  ④ provenance synthetic_param→synthetic_seed(enum) · kb_type/doc_id/chunk_id 부여.
정직성:
  · 신규에 없는 필드(trigger_signal/root_cause/data_basis)는 스키마에서 제거됨 → 만들지 않음.
  · 챔버는 SIM_CH_1~6 그대로(현행 계약 일치 — chamber-count 결정).
  · pm_proximity 는 pattern=='post_pm_gap' 에서만 'post_pm' 로 유도(그 외 None) — 과다추론 회피.
사용 : python convert_synthetic_to_kb.py \
         --src ../../cases_synthetic_v2.jsonl --out historical_cases_synthetic_v2.jsonl
"""
import json
from pathlib import Path
from collections import Counter, defaultdict

KB_TYPE = "historical_case"
HERE = Path(__file__).resolve().parent
SRC = HERE.parent.parent / "cases_synthetic_v1.jsonl"      # src/agent_service/cases_synthetic_v1.jsonl
OUT = HERE / "historical_cases_synthetic_v1.jsonl"

# ③ action_type 정규화 + wafer_disposition 분리 (헌법 1-4 4지선다 + 별개 축)
ACTION_MAP = {
    "recipe_tuning": ("recipe_r2r", "none"),
    "limit_reset":   ("limit_correction", "none"),
    "maintenance":   ("maintenance", "none"),   # 스크랩 아님 → 처분 미지정
    "wafer_scrap":   ("maintenance", "scrap"),  # 진짜 장비이상 → 정비+스크랩
    "escalation":    ("escalation", "none"),
}


def build_text(rec: dict, action_norm: str, disp: str) -> str:
    """② 임베딩 원문 = narrative + C코드/속성 토큰 꼬리(sparse 정확매칭 보강)."""
    tail = (f"[chamber={rec['chamber_id']} sensor={rec['sensor_id']} "
            f"rule={rec.get('nelson_rule')} pattern={rec.get('pattern')} "
            f"phase={rec.get('cycle_phase')} sigma={rec.get('magnitude_sigma')} "
            f"action={action_norm} disposition={disp}]")
    return f"{rec['narrative']} {tail}"


def to_record(rec: dict, incident_id: str, src_name: str) -> dict:
    """신규 케이스 1건 → historical_case 평면 스키마(공통 14 + 전용). 값 보존, 형식만.

    src_name: 실제 소스 파일명 — source 필드(감사 추적)에 그대로 박는다. 리터럴 금지
              (v1 하드코딩 탓에 v2 변환분이 v1 출처로 기록된 사례 있음 — 2026-07-16 수정).
    """
    action_norm, disp = ACTION_MAP[rec["action_type"]]
    case_id = rec["case_id"]
    d8 = rec["generated_at"][:10].replace("-", "")   # 생성일 YYYYMMDD
    pm = "post_pm" if rec.get("pattern") == "post_pm_gap" else None
    return {
        # ── 공통 payload 11 (historical_case: 중복·null 필드 정리) ──
        #   · sensor/rule_id 제거 → 도메인 필드 sensor_id/nelson_rule 로 단일화(db historical_cases 정본)
        #   · equipment 제거 → 전건 null이며 테이블에 컬럼 없음
        #   · chamber → chamber_id 로 개명 → db historical_cases.chamber_id 정본과 일치
        "doc_id": case_id,
        "chunk_id": f"{case_id}-c0",
        "kb_type": KB_TYPE,
        "text": build_text(rec, action_norm, disp),
        "title": f"{rec['sensor_id']} {rec.get('pattern')} → {action_norm} 사례 ({rec['chamber_id']})",
        "source": f"{src_name} (변환 · convert_synthetic_to_kb.py)",
        "section_page": "-",
        "chamber_id": rec["chamber_id"],         # SIM_CH_1~6 (현행 계약)
        "pm_proximity": pm,
        "provenance": "synthetic_seed",          # synthetic_param → enum 값으로 정규화
        "created_at": rec.get("generated_at"),
        # ── historical_case 전용 payload ──
        "incident_id": incident_id,              # ① 발번 (페어링 키)
        "case_id": case_id,
        "sensor_id": rec["sensor_id"],           # Postgres historical_cases 컬럼명 병기
        "nelson_rule": rec.get("nelson_rule"),
        "action_type": action_norm,              # ③ 정규화
        "action_taken": rec.get("action_taken"),
        "wafer_disposition": disp,               # ③ 축 분리
        "delta_pct": rec.get("delta_pct"),
        "outcome_false_alarm_reduction_pct": rec.get("outcome_false_alarm_reduction_pct"),
        "outcome_missed_detection": rec.get("outcome_missed_detection"),
        "is_success": rec.get("is_success"),
        "is_seed": rec.get("is_seed"),
        # ── 신규 신호 축(그대로 보존) ──
        "pattern": rec.get("pattern"),
        "cycle_phase": rec.get("cycle_phase"),
        "magnitude_sigma": rec.get("magnitude_sigma"),
        # ── v2 손잡이 어휘(생성기 직접 발급 — derive_postgres_logs 가 소비) ──
        #   v1 소스엔 없음 → None 통과(정직). v2 recipe 사례만 실존 setpoint C코드 보유.
        "knob_param": rec.get("knob_param"),
        "knob_value_before": rec.get("knob_value_before"),
        "knob_value_after": rec.get("knob_value_after"),
    }


def build(src: Path) -> list:
    """전 케이스를 변환한다. incident_id 는 챔버별 1:1 순번으로 발번."""
    if not src.exists():
        raise SystemExit(f"[중단] 소스 없음: {src}")
    seq = defaultdict(int)      # 챔버별 순번 카운터
    out = []
    with open(src, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            ch = rec["chamber_id"]
            d8 = rec["generated_at"][:10].replace("-", "")
            seq[ch] += 1
            incident_id = f"INC-{d8}-{ch}-{seq[ch]:04d}"
            out.append(to_record(rec, incident_id, src.name))
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(SRC), help="raw cases jsonl (기본 v1)")
    ap.add_argument("--out", default=str(OUT), help="변환 KB jsonl 출력 (기본 v1)")
    args = ap.parse_args()
    out = Path(args.out)
    stem = out.stem            # 예: historical_cases_synthetic_v2
    recs = build(Path(args.src))
    with open(out, "w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(out.with_name(f"{stem}_sample.json"), "w", encoding="utf-8") as f:
        json.dump(recs[:5], f, ensure_ascii=False, indent=2)
    stats = {
        "total": len(recs), "kb_type": KB_TYPE,
        "unique_incident_ids": len({r["incident_id"] for r in recs}),
        "by_action_type": dict(Counter(r["action_type"] for r in recs)),
        "by_wafer_disposition": dict(Counter(r["wafer_disposition"] for r in recs)),
        "by_provenance": dict(Counter(r["provenance"] for r in recs)),
        "with_knob_param": sum(1 for r in recs if r.get("knob_param")),
    }
    with open(out.with_name(f"{stem}_stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
