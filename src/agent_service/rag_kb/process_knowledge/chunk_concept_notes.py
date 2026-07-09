# -*- coding: utf-8 -*-
"""
Process Knowledge — DRAM 개념노트 청킹 → 공정지식(process_concept) 카드
================================================================================
목적 : parsing 브랜치 산출 DRAM 개념노트(concept_notes/*.md)를 소단원(###) 단위로 청킹해
       process_knowledge 컬렉션의 ②축(공정지식 서사) 카드로 적재한다.
       ①축(센서 정의)은 generate_process_knowledge.py, 장비 매뉴얼은 error_manual 담당(중복 아님).
스키마: config/kb_schema.yaml — process_knowledge (공통 payload 14 + 전용).
입력 : concept_notes/*.md  (_glossary_dram.md 는 참고용 — 청킹 제외)
출력 : process_knowledge_concept_seed.jsonl (+ stats)
정직성: 개념노트는 표준 DRAM 지식 기반 Claude 생성(provenance='concept_note'). 원문 그대로 청킹.
사용 : python chunk_concept_notes.py
"""
import argparse, json, re
from pathlib import Path
from collections import Counter

KB_TYPE = "process_knowledge"
HERE = Path(__file__).resolve().parent
NOTES_DIR = HERE / "concept_notes"
MIN_BODY = 40   # 본문 이 미만(문자)이면 껍데기 헤딩으로 보고 스킵

H = re.compile(r"^(#{1,3})\s+(.*)$")
MARKER_RE = re.compile(r"\s*★.*$")   # "★이 덱의 핵심" 등 저작 강조마커 — heading 접미로 붙어 노이즈


def _md_to_text(s: str) -> str:
    """마크다운 문법(불릿·볼드·이탤릭·인용·표 파이프)을 걷어내 임베딩용 평문으로 정규화한다."""
    out = []
    for ln in s.splitlines():
        ln = re.sub(r"^\s{0,3}>\s?", "", ln)        # 블록인용 >
        ln = re.sub(r"^\s*[-*+]\s+", "", ln)        # 불릿 - * +
        if re.fullmatch(r"\s*\|?[-:\s|]+\|?\s*", ln):  # 표 구분행 ---|---
            continue
        out.append(ln)
    s = "\n".join(out)
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)         # **볼드**
    s = re.sub(r"(?<!\*)\*(?!\*)([^*\n]+)\*(?!\*)", r"\1", s)  # *이탤릭*
    s = s.replace("**", "").replace("`", "")         # 짝 안 맞는 잔재 · 인라인코드 틱
    s = s.replace("|", " ")                          # 남은 표 파이프
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def _heading(m) -> str:
    """헤딩 텍스트에서 ★ 편집 강조마커(접미)를 제거한다."""
    return MARKER_RE.sub("", m.group(2).strip()).strip()


def _parse_note(md: str):
    """마크다운 → (note_title, [(section_path, heading, body)]) 소단원 리스트."""
    lines = md.splitlines()
    note_title = next((_heading(m) for m in map(H.match, lines) if m and len(m.group(1)) == 1), "")
    chunks, cur_h2 = [], ""
    i, n = 0, len(lines)
    # H2/H3 헤딩 위치 수집
    heads = [(idx, len(m.group(1)), _heading(m))
             for idx, ln in enumerate(lines) if (m := H.match(ln)) and len(m.group(1)) in (2, 3)]
    for k, (idx, lvl, htext) in enumerate(heads):
        end = heads[k + 1][0] if k + 1 < len(heads) else n
        body = _md_to_text("\n".join(lines[idx + 1:end]))
        if lvl == 2:
            cur_h2 = htext
            path = htext
        else:
            path = f"{cur_h2} > {htext}" if cur_h2 else htext
        if len(body) < MIN_BODY:      # 인트로만 있고 하위로 넘어가는 껍데기 헤딩 스킵
            continue
        chunks.append((path, htext, body))
    return note_title, chunks


def _card(doc_id, note_title, seq, path, heading, body):
    """소단원 1개 → process_knowledge(process_concept) 평면 레코드."""
    return {
        # 공통 payload 14
        "doc_id": doc_id,
        "chunk_id": f"{doc_id}#c{seq:04d}",
        "kb_type": KB_TYPE,
        "text": body,   # 본문만 임베딩 — 문서/섹션 맥락은 title·section_page 필드가 보유(중복 제거)
        "title": f"{note_title} — {heading}",
        "source": f"concept_note:{doc_id} (DRAM 개념노트 · parsing 브랜치)",
        "section_page": path,
        "equipment": None,        # DRAM 공정지식 — 장비 비귀속
        "chamber": None, "sensor": None, "rule_id": None, "pm_proximity": None,
        "provenance": "concept_note",
        "created_at": None,
        # process_knowledge 전용
        "sensor_name": None, "physical_meaning": None, "cause_effect": None,
        "direction": None, "confidence_grade": None, "related_step": None,
        "card_type": "process_concept",
    }


def build() -> list:
    """concept_notes/*.md(용어집 제외)를 소단원 카드로 청킹한다."""
    if not NOTES_DIR.exists():
        raise SystemExit(f"[중단] 개념노트 폴더 없음: {NOTES_DIR}")
    cards = []
    for md_path in sorted(NOTES_DIR.glob("*.md")):
        if md_path.name.startswith("_"):    # _glossary_dram.md 등 참고용 제외
            continue
        doc_id = md_path.stem
        title, chunks = _parse_note(md_path.read_text(encoding="utf-8"))
        for seq, (path, heading, body) in enumerate(chunks, 1):
            cards.append(_card(doc_id, title, seq, path, heading, body))
    return cards


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", default="process_knowledge_concept_seed.jsonl")
    args = ap.parse_args()
    cards = build()
    with open(args.o, "w", encoding="utf-8") as f:
        for c in cards:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    stats = {
        "total": len(cards), "kb_type": KB_TYPE, "card_type": "process_concept",
        "by_doc": dict(Counter(c["doc_id"] for c in cards)),
    }
    with open("process_knowledge_concept_stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
