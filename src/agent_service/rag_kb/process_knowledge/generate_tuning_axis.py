# -*- coding: utf-8 -*-
"""
Process Knowledge ③축(recipe 파라미터→효과) seed generator  (Etch FDC RAG)
================================================================================
목적 : SHAP 지목 축(측정 센서) → 조정 손잡이(가변 para/recipe setpoint) 매핑 지식을
       config/kb_schema.yaml 의 process_knowledge 계약(공통 payload 14 + 전용)에 맞춰
       적재용 JSONL 로 변환한다. Recipe R2R Agent 의 옵션① 근거(③축) 검색용.
입력 : tuning_axis_cards_raw.json  — 멘토 확인 SHAP축→가변para 매핑표 저작본.
출력 : process_knowledge_tuning_seed.jsonl (+ sample + stats)
       · ingest 는 컬렉션 폴더의 *.jsonl 전부를 glob → 기존 seed 와 함께 적재됨.
정직성 원칙:
  · text/title 은 표 원본(topic·principle)을 그대로 사용.
  · 센서 정의 카드(generate_process_knowledge.py)와 달리, 튜닝 카드는 cause_effect 를
    보유한다(SHAP축→knob→기대효과) — 지어낸 물리가 아니라 멘토 확인 매핑.
  · direction 은 사건별 up/down 이 달라 축 카드에선 null(정직) — 방향=드리프트 반대는 text 로만.
  · 손잡이 C코드가 train_data 확정 컬럼이 아니면 confidence_grade='🔶' (Vdc 손잡이 C12 등).
  · provenance='domain_case' (멘토 확인 도메인 지식 — 합성 아님, 환각 튜닝 물리 금지 원칙 미저촉).
    C코드↔표준명 정밀 룩업은 rag_kb/_shared/sensor_mapping.json (임베딩 아님, 표 청킹 금지).
사용 : python generate_tuning_axis.py  ->  process_knowledge_tuning_seed.jsonl
"""
import json, argparse
from pathlib import Path
from collections import Counter

KB_TYPE = "process_knowledge"
HERE = Path(__file__).resolve().parent
RAW = HERE / "tuning_axis_cards_raw.json"


def to_record(card: dict) -> dict:
    """튜닝 축 카드 1건 → process_knowledge 평면 스키마(공통 14 + 전용 + 부가)."""
    kid = card["knowledge_id"]
    return {
        # 공통 payload 12 (chamber·rule_id 삭제 — 2026-07-10 상위법 정렬)
        "doc_id": kid,
        "chunk_id": f"{kid}#c0001",
        "kb_type": KB_TYPE,
        "text": card["principle"],          # 임베딩 대상 = 매핑 서사(축→손잡이→기대효과)
        "title": card["topic"],
        "source": card.get("source", "멘토 확인 · SHAP축→가변para 매핑표"),
        "section_page": None,               # 표 유래 — 원문 페이지 없음
        "equipment": card.get("equipment"),
        "sensor": card.get("sensor"),       # SHAP 지목 측정 센서(검색 필터용)
        "pm_proximity": None,               # PM 근접도 무관
        "provenance": "domain_case",        # 멘토 확인 도메인 지식
        "created_at": None,                 # 정적 지식 — 사건 시각 없음
        # process_knowledge 전용 payload
        "sensor_name": card.get("sensor_name"),
        "physical_meaning": None,           # 물리 정의는 센서 카드 담당 → 중복 회피
        "cause_effect": card.get("cause_effect"),
        "direction": card.get("direction"),  # 축 카드는 null(사건별 up/down 상이 — 정직)
        "confidence_grade": card.get("confidence_grade"),
        "related_step": card.get("related_step"),
        "card_type": card.get("card_type", "tuning_axis"),
        # 부가(원본 보존 — 스키마가 추가 필드 허용)
        "category": card.get("category"),
        "unit": card.get("unit"),
        "related_sensors": card.get("related_sensors"),
        "shap_axis": card.get("shap_axis"),
        "knob_param": card.get("knob_param"),
        "knob_priority": card.get("knob_priority"),
        "basis_note": card.get("basis_note"),
    }


def build() -> list:
    """표 저작본 전부를 스키마 순응 레코드로 변환한다."""
    if not RAW.exists():
        raise SystemExit(f"[중단] 원본 카드 없음: {RAW}")
    cards = json.loads(RAW.read_text(encoding="utf-8"))
    return [to_record(c) for c in cards]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", default="process_knowledge_tuning_seed.jsonl")
    args = ap.parse_args()
    recs = build()
    with open(args.o, "w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open("process_knowledge_tuning_sample.json", "w", encoding="utf-8") as f:
        json.dump(recs, f, ensure_ascii=False, indent=2)
    stats = {
        "total": len(recs), "kb_type": KB_TYPE, "card_type": "tuning_axis",
        "by_confidence_grade": dict(Counter(r["confidence_grade"] for r in recs)),
        "by_shap_axis": dict(Counter(r["shap_axis"] for r in recs)),
        "knob_params": {r["shap_axis"]: r["knob_param"] for r in recs},
    }
    with open("process_knowledge_tuning_stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
