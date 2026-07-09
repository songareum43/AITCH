# -*- coding: utf-8 -*-
"""
Process Knowledge seed generator  (Etch FDC RAG · 지식형 컬렉션)
================================================================================
목적 : 데이터 사전(train_data.csv C코드 유추본)에서 저작한 센서 카드를
       config/kb_schema.yaml 의 process_knowledge 계약(공통 payload 14 + 전용 payload)에
       맞춰 적재용 JSONL 로 변환한다 (원인추론·옵션① 근거 검색용).
입력 : process_knowledge_cards_raw.json  — 원본 저작 카드(정의형, parsing 브랜치 산출).
        · ingest 는 컬렉션 폴더의 *.jsonl 만 glob 하므로 원본(.json)은 임베딩 대상 아님.
출력 : process_knowledge_seed.jsonl (+ sample + stats)
정직성 원칙:
  · text/title 은 원본 topic·principle 을 그대로 사용(왜곡 없음).
  · 센서 정의 카드는 사건·SPC 무관 지식 → chamber/rule_id/pm_proximity/section_page = null.
  · 진단형 전용 필드(physical_meaning/cause_effect/direction)는 정의형 카드에 없음 → 지어내지 않고 null.
  · provenance = 'data_dictionary' (train_data.csv 데이터 사전 유래 — 실제 출처 그대로).
    C코드↔표준명 정밀 룩업은 rag_kb/_shared/sensor_mapping.json (임베딩 아님, 표 청킹 금지).
사용 : python generate_process_knowledge.py  ->  process_knowledge_seed.jsonl
"""
import json, argparse
from pathlib import Path
from collections import Counter

KB_TYPE = "process_knowledge"
HERE = Path(__file__).resolve().parent
RAW = HERE / "process_knowledge_cards_raw.json"


def _text(card: dict) -> str:
    """임베딩 대상 text 를 원본 내용(topic·principle)으로 구성한다 (왜곡 없이 결합)."""
    cat = card.get("category")
    head = f"[{cat}] {card['topic']}" if cat else card["topic"]
    return f"{head}\n{card['principle']}"


def to_record(card: dict) -> dict:
    """원본 센서 카드 1건 → process_knowledge 평면 스키마(공통 14 + 전용)."""
    kid = card["knowledge_id"]
    return {
        # 공통 payload 14
        "doc_id": kid,
        "chunk_id": f"{kid}#c0001",
        "kb_type": KB_TYPE,
        "text": _text(card),
        "title": card["topic"],
        "source": card.get("source", "데이터 사전 (train_data.csv 컬럼 유추본)"),
        "section_page": None,          # 데이터 사전 유래 — 원문 페이지 없음
        "equipment": card.get("equipment"),
        "chamber": None,               # 센서 정의는 챔버 무관 지식
        "sensor": card.get("sensor"),
        "rule_id": None,               # Nelson 룰과 무관
        "pm_proximity": None,          # PM 근접도 무관
        "provenance": "data_dictionary",
        "created_at": None,            # 정적 지식 — 사건 시각 없음
        # process_knowledge 전용 payload
        "sensor_name": card.get("sensor_name"),
        "physical_meaning": None,      # 정의형 카드엔 없음 (진단형 저작 시 채움)
        "cause_effect": None,
        "direction": None,
        "confidence_grade": card.get("confidence_grade"),
        "related_step": card.get("related_step"),
        "card_type": card.get("card_type"),
        # 부가(원본 보존 — 추가 필드는 스키마가 허용)
        "category": card.get("category"),
        "unit": card.get("unit"),
        "related_sensors": card.get("related_sensors"),
    }


def build() -> list:
    """원본 카드 전부를 스키마 순응 레코드로 변환한다."""
    if not RAW.exists():
        raise SystemExit(f"[중단] 원본 카드 없음: {RAW}")
    cards = json.loads(RAW.read_text(encoding="utf-8"))
    return [to_record(c) for c in cards]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", default="process_knowledge_seed.jsonl")
    args = ap.parse_args()
    recs = build()
    with open(args.o, "w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open("process_knowledge_sample.json", "w", encoding="utf-8") as f:
        json.dump(recs[:5], f, ensure_ascii=False, indent=2)
    stats = {
        "total": len(recs), "kb_type": KB_TYPE,
        "by_card_type": dict(Counter(r["card_type"] for r in recs)),
        "by_confidence_grade": dict(Counter(r["confidence_grade"] for r in recs)),
        "by_provenance": dict(Counter(r["provenance"] for r in recs)),
    }
    with open("process_knowledge_stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
