#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vision_extract.py — AITCH KB용 Vision-LLM 문서 추출기
====================================================

멘토 팁("가진 자료를 Vision LLM으로 넣어라") 구현.
Tesseract OCR(eng 고정 · 표/그림 뭉갬)의 한계를 넘어, 페이지를 이미지로
'보고' 구조화 지식을 추출한다. 한 번의 추출로 두 KB를 동시에 채운다:

  - error_manual      : 장비 정비 절차 (procedure)
  - process_knowledge : 센서→원인→조치 진단 카드 (fault_card, 표에서 추출)

추론 백엔드: 로컬 Ollama 전용 (외부 API·키 없음).
  → confidential 자료가 외부로 나갈 경로 자체를 두지 않는다(완전 오프라인).
  → 모델 변경: --model 또는 env OLLAMA_MODEL / 호스트: env OLLAMA_HOST

산출물(JSONL, 기존 rag_kb 스키마와 호환 — 핵심 필드 동일 + Vision 확장필드):
  out/error_manual_vision.jsonl       (manual_id / symptom / troubleshooting_steps + 확장)
  out/process_knowledge_vision.jsonl  (knowledge_id / topic / principle + 확장)
적재: error_manual_vision.jsonl → rag_kb/error_manual/, process_knowledge_vision.jsonl → rag_kb/process_knowledge/
      로 각각 옮긴 뒤 `python -m src.agent_service.qdrant_ingest`
      (INGEST_JOBS에 *_vision.jsonl 잡이 등록돼 기존 컬렉션에 추가 적재됨).

라벨링: 모든 레코드에 source=vision_extracted. source_type/data_basis 는
        --doc-kind 로 결정되니 실제 소스 성격(공개/confidential)과 맞는지 확인할 것.

사용 예:
  # 0) 사전준비 (한 번만): Ollama 설치 + 비전 모델 pull
  ollama pull qwen2.5vl:7b        # RTX 3070 8GB 기준 7B q4 권장

  # 1) Ollama 없이 대상 페이지만 확인 (추론 안 함)
  python vision_extract.py --input ../../참고자료/장비메뉴얼 --dry-run

  # 2) 실제 추출 (RIE 2종 먼저, dpi 150 권장 — VRAM/속도 여유)
  python vision_extract.py \
      --input ../../참고자료/장비메뉴얼/plasmatherm_790.pdf \
      --input ../../참고자료/장비메뉴얼/oxford_plasmalab80.pdf \
      --equipment-tier RIE --dpi 150 --out ./out

  # 3) 모델/호스트 바꾸기
  python vision_extract.py --model minicpm-v --input ../../참고자료/some_slides.pdf --doc-kind slides
"""
from __future__ import annotations

import argparse
import base64
import dataclasses
import hashlib
import io
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Iterable, Optional

# ---------------------------------------------------------------------------
# 0. 의존성 (pdf2image/poppler 만 필요 · 추론은 로컬 Ollama HTTP 호출로 SDK 불필요)
# ---------------------------------------------------------------------------
try:
    from pdf2image import convert_from_path  # poppler 필요
except ImportError:  # dry-run 가이드용
    convert_from_path = None


# ---------------------------------------------------------------------------
# 1. 추출 스키마 & 프롬프트
# ---------------------------------------------------------------------------
# Vision 모델이 페이지 이미지를 보고 반환할 JSON 계약.
# page_type 으로 페이지 성격을 먼저 분류하고, items[] 에 지식 단위를 담는다.
# 각 item 은 route(어느 KB로 갈지)를 스스로 판단해 태깅한다.
EXTRACTION_PROMPT = r"""
당신은 반도체 Etch/플라즈마 장비 매뉴얼을 읽는 공정 지식 추출 엔지니어입니다.
아래 페이지 이미지를 보고, RAG 지식베이스에 넣을 지식을 JSON으로만 반환하세요.
설명 문장 없이 JSON 객체 하나만 출력합니다.

추출 규칙:
1) 표(트러블슈팅/스펙/알람 코드)는 행 단위로 정확히 읽어 구조화하세요. 표를 산문으로 뭉개지 마세요.
2) 다이어그램/배선도/그래프는 무엇을 나타내는지 한국어로 서술(caption)하세요.
3) 각 지식 단위(item)의 route 를 스스로 판단:
   - "error_manual"      : 정비/수리 '절차', 설정, 알람 대응 순서 등 "어떻게 하나"
   - "process_knowledge" : 증상→원인→조치의 '진단 지식' (표에서 자주 나옴) "왜/무엇"
4) 센서/파라미터는 원문 용어 유지(RF Power, Reflected Power, DC Bias, Chamber Pressure,
   Gas Flow, Matching, Endpoint, ESC/Chuck Temp, Throttle Valve 등).
5) 목차·표지·색인·빈 페이지면 page_type="skip", items=[] 로 반환.
6) 값을 지어내지 마세요. 페이지에 없는 건 null/빈 배열.

반환 JSON 스키마:
{
  "page_type": "troubleshooting_table | procedure | spec | diagram | toc | skip | other",
  "page_summary": "페이지 요지 1~2문장(한국어)",
  "items": [
    {
      "route": "error_manual | process_knowledge",
      "title": "짧은 제목",
      "symptom": "증상/알람(없으면 null)",
      "cause": "원인 후보(없으면 null)",
      "action": "조치/절차(단계가 있으면 순서대로)",
      "sensor": ["관련 센서/파라미터"],
      "component": ["관련 부품 (Match Network, Focus Ring, Showerhead 등)"],
      "fault_type": "matching | rf | pressure | gas | thermal | endpoint | vacuum | general | null",
      "table_rows": [["열1","열2","..."]],
      "diagram_caption": "그림 설명(없으면 null)",
      "body_ko": "사람이 읽는 한국어 본문",
      "search_terms": "검색용 키워드/동의어(한+영 혼합, 공백 구분)"
    }
  ]
}
""".strip()


# ---------------------------------------------------------------------------
# 2. 추론 백엔드 — 로컬 Ollama 전용 (외부 API·키 없음 · confidential 자료 오프라인 처리)
# ---------------------------------------------------------------------------
def _b64(image_bytes: bytes) -> str:
    return base64.b64encode(image_bytes).decode("ascii")


def call_ollama(image_bytes: bytes, prompt: str, model: str) -> str:
    """로컬 Ollama 비전 모델 호출 (무료·오프라인, SDK 불필요 — 표준 urllib만 사용).

    네이티브 /api/chat 엔드포인트 사용. 이미지는 data: 접두사 없는 base64 문자열로
    messages[].images 에 넣는다. format="json" 으로 유효 JSON 출력을 강제한다.
    호스트는 env OLLAMA_HOST (기본 http://localhost:11434) 로 바꿀 수 있다.
    confidential 자료도 로컬에서만 처리되어 외부로 나가지 않는다.
    """
    import urllib.request  # 표준 라이브러리 (외부 의존성 없음)
    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
    payload = {
        "model": model,
        "messages": [{
            "role": "user",
            "content": prompt + "\n\n반드시 JSON 객체 하나만 반환.",
            "images": [_b64(image_bytes)],  # 접두사 없는 순수 base64
        }],
        "stream": False,
        "format": "json",  # 유효 JSON 강제 → 파싱 실패 감소
        "options": {"temperature": 0, "num_ctx": 8192},
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{host}/api/chat", data=data,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=600) as resp:  # 로컬 추론은 느릴 수 있음
        body = json.loads(resp.read().decode("utf-8"))
    return (body.get("message") or {}).get("content", "")


# 로컬·무료: RTX 3070 8GB 기준 7B q4 권장. 대안: minicpm-v, llama3.2-vision(11B은 빠듯)
DEFAULT_MODEL = "qwen2.5vl:7b"


# ---------------------------------------------------------------------------
# 3. 유틸
# ---------------------------------------------------------------------------
def parse_json_lenient(text: str) -> Optional[dict]:
    """모델이 코드펜스/잡소리를 붙여도 첫 JSON 객체를 뽑아낸다."""
    if not text:
        return None
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                return None
    return None


# 최초 1회 + 재시도 2회 (CLAUDE.md 6-3: LLM JSON 파싱 실패 시 최대 2회 재시도)
MAX_ATTEMPTS = 3


def extract_page_json(call_fn, img_bytes: bytes, prompt: str, model: str,
                      page_label: str) -> Optional[dict]:
    """페이지 이미지 1장 → 파싱된 page_json (실패 시 None).

    호출 예외와 JSON 파싱 실패를 모두 재시도한다(총 MAX_ATTEMPTS회). 전부
    실패하면 None 을 반환하며, 호출부가 유실로 집계·로깅한다(조용한 유실 방지).
    """
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            raw = call_fn(img_bytes, prompt, model)
        except Exception as e:  # Ollama 미기동/타임아웃 등
            print(f"    {page_label}: 호출 오류(시도 {attempt}/{MAX_ATTEMPTS}) {e}",
                  file=sys.stderr)
            time.sleep(2)
            continue
        page_json = parse_json_lenient(raw)
        if page_json is not None:
            return page_json
        print(f"    {page_label}: JSON 파싱 실패(시도 {attempt}/{MAX_ATTEMPTS})",
              file=sys.stderr)
        time.sleep(1)
    return None


def slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "", s)[:12].upper() or "DOC"


def to_records(page_json: dict, *, source_file: str, equipment: str,
               page_no: int, doc_kind: str) -> list[tuple[str, dict]]:
    """모델 출력(page_json) → (route, KB레코드) 리스트.

    핵심 필드명을 기존 rag_kb 스키마와 '동일'하게 맞춰, 기존 컬렉션·search_cli·
    eval_golden_set·qdrant_ingest와 그대로 호환되게 한다:
      - error_manual      : manual_id / symptom / troubleshooting_steps
      - process_knowledge : knowledge_id / topic / principle / related_sensors
    Vision이 추가로 뽑은 표/그림/부품 등 구조 정보는 payload 확장 필드로 함께 싣는다
    (소비자는 자기가 아는 필드만 읽으므로 무해).
    """
    records: list[tuple[str, dict]] = []
    stem = slug(Path(source_file).stem)
    page_summary = page_json.get("page_summary")
    src_name = Path(source_file).name
    source_type = "equipment_manual_proxy" if doc_kind == "manual" else "reference_slide"
    for i, item in enumerate(page_json.get("items") or [], start=1):
        route = item.get("route")
        if route not in ("error_manual", "process_knowledge"):
            # route 누락 시 진단 성격이면 process_knowledge, 아니면 error_manual
            route = "process_knowledge" if item.get("symptom") or item.get("cause") else "error_manual"

        # 두 스키마 공통으로 얹는 Vision 확장 필드(기존 소비자는 무시, 향후 활용 여지 보존).
        vision_extra = {
            "table_rows": item.get("table_rows") or [],
            "diagram_caption": item.get("diagram_caption"),
            "component": item.get("component") or [],
            "fault_type": item.get("fault_type"),
            "cause": item.get("cause"),
            "search_terms": item.get("search_terms"),
            "page": page_no,
            "page_summary": page_summary,
            "source_file": src_name,
            "source_type": source_type,
            "equipment": equipment,
            "process": "Etch",
            "data_basis": "public_manual",
            "source": "vision_extracted",
        }

        if route == "error_manual":
            symptom = item.get("symptom") or item.get("title") or f"{equipment} p.{page_no}"
            steps = item.get("action") or item.get("body_ko") or page_summary or ""
            rec = {
                "manual_id": f"VEM-{stem}-p{page_no:03d}-{i:02d}",
                "error_code": None,  # Vision은 정형 에러코드를 산출하지 않음 → fault_type 은 확장필드에 보존
                "symptom": symptom,
                "equipment_type": equipment,
                "troubleshooting_steps": steps,
                "pm_or_bm": None,
                "related_sensors": item.get("sensor") or [],
                **vision_extra,
            }
        else:  # process_knowledge
            topic = item.get("title") or item.get("symptom") or f"{equipment} p.{page_no}"
            principle = (item.get("body_ko") or item.get("cause")
                         or item.get("action") or page_summary or "")
            rec = {
                "knowledge_id": f"VPK-{stem}-p{page_no:03d}-{i:02d}",
                "topic": topic,
                "principle": principle,
                "related_sensors": item.get("sensor") or [],
                **vision_extra,
            }
        records.append((route, rec))
    return records


def iter_pdfs(inputs: list[str]) -> Iterable[Path]:
    for inp in inputs:
        p = Path(inp)
        if p.is_dir():
            yield from sorted(p.glob("*.pdf"))
        elif p.suffix.lower() == ".pdf" and p.exists():
            yield p
        else:
            print(f"  ! 건너뜀(PDF 아님/없음): {p}", file=sys.stderr)


# RIE(식각기) vs 클리너 — 아까 합의: RIE 우선, 클리너 down-weight
RIE_HINTS = ("plasmatherm", "oxford", "plasmalab", "rie")


def equipment_name(pdf: Path) -> str:
    return pdf.stem.replace("_", " ").title()


def is_rie(pdf: Path) -> bool:
    n = pdf.stem.lower()
    return any(h in n for h in RIE_HINTS)


# ---------------------------------------------------------------------------
# 4. 메인 파이프라인
# ---------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description="Vision-LLM KB 추출기 (AITCH)")
    ap.add_argument("--input", action="append", required=True,
                    help="PDF 파일 또는 폴더 (여러 번 지정 가능)")
    ap.add_argument("--out", default="./out", help="출력 폴더")
    ap.add_argument("--model", default=os.environ.get("OLLAMA_MODEL", DEFAULT_MODEL),
                    help=f"Ollama 비전 모델 (기본 {DEFAULT_MODEL})")
    ap.add_argument("--doc-kind", default="manual", choices=["manual", "slides"])
    ap.add_argument("--equipment-tier", default="all", choices=["all", "RIE"],
                    help="RIE=식각기 매뉴얼만(클리너 제외)")
    ap.add_argument("--pages", default=None, help="예: 1-20 (해당 범위만)")
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--dry-run", action="store_true",
                    help="추론 없이 대상 PDF/페이지 수만 출력(Ollama 불필요)")
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    call_fn = call_ollama
    model = args.model

    pdfs = list(iter_pdfs(args.input))
    if args.equipment_tier == "RIE" and args.doc_kind == "manual":
        pdfs = [p for p in pdfs if is_rie(p)]

    if not pdfs:
        print("대상 PDF 없음. --input 확인.", file=sys.stderr)
        return 2

    lo, hi = (None, None)
    if args.pages:
        lo, hi = (int(x) for x in args.pages.split("-"))

    print(f"[설정] backend=ollama(로컬) model={model} doc_kind={args.doc_kind} "
          f"tier={args.equipment_tier} dpi={args.dpi} dry_run={args.dry_run}")
    print(f"[대상] {len(pdfs)}개 PDF: " + ", ".join(p.name for p in pdfs))

    if convert_from_path is None and not args.dry_run:
        print("pdf2image/poppler 미설치. `pip install pdf2image` + poppler 설치 필요.",
              file=sys.stderr)
        return 3

    # Ollama 사전 점검: 서버가 떠 있고 모델이 pull 돼 있는지 미리 확인(페이지마다 실패 방지)
    if not args.dry_run:
        import urllib.request
        host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
        try:
            with urllib.request.urlopen(f"{host}/api/tags", timeout=5) as r:
                tags = json.loads(r.read().decode("utf-8"))
            have = {m.get("name", "") for m in tags.get("models", [])}
            # "qwen2.5vl:7b" 뿐 아니라 태그 생략형("qwen2.5vl")도 매칭
            if not any(n == model or n.split(":")[0] == model.split(":")[0] for n in have):
                print(f"Ollama에 '{model}' 모델 없음. 먼저 `ollama pull {model}` 실행.\n"
                      f"  설치된 모델: {', '.join(sorted(have)) or '(없음)'}", file=sys.stderr)
                return 4
        except Exception as e:
            print(f"Ollama 서버에 연결 실패({host}): {e}\n"
                  f"  `ollama serve`가 떠 있는지, OLLAMA_HOST가 맞는지 확인하세요.",
                  file=sys.stderr)
            return 4

    em_path = out_dir / "error_manual_vision.jsonl"
    pk_path = out_dir / "process_knowledge_vision.jsonl"
    n_em = n_pk = n_pages = n_lost = 0

    with em_path.open("w", encoding="utf-8") as em_f, \
         pk_path.open("w", encoding="utf-8") as pk_f:
        for pdf in pdfs:
            eq = equipment_name(pdf)
            if args.dry_run:
                info = None
                try:
                    from pdf2image.pdf2image import pdfinfo_from_path
                    info = pdfinfo_from_path(str(pdf)).get("Pages")
                except Exception:
                    pass
                print(f"  - {pdf.name}  (equipment='{eq}', pages={info or '?'}, RIE={is_rie(pdf)})")
                continue

            print(f"\n[처리] {pdf.name}  (equipment='{eq}')")
            images = convert_from_path(str(pdf), dpi=args.dpi,
                                       first_page=lo, last_page=hi)
            for idx, img in enumerate(images, start=(lo or 1)):
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                img_bytes = buf.getvalue()
                page_json = extract_page_json(
                    call_fn, img_bytes, EXTRACTION_PROMPT, model,
                    page_label=f"{pdf.name} p{idx}")
                if page_json is None:  # 재시도 소진 → 유실(집계·로깅됨, 조용히 넘기지 않음)
                    n_lost += 1
                    print(f"    p{idx}: 유실(재시도 {MAX_ATTEMPTS}회 실패)", file=sys.stderr)
                    continue
                n_pages += 1
                if page_json.get("page_type") == "skip":
                    continue
                add_em = add_pk = 0
                for route, rec in to_records(page_json, source_file=str(pdf), equipment=eq,
                                             page_no=idx, doc_kind=args.doc_kind):
                    if route == "error_manual":
                        em_f.write(json.dumps(rec, ensure_ascii=False) + "\n"); n_em += 1; add_em += 1
                    else:
                        pk_f.write(json.dumps(rec, ensure_ascii=False) + "\n"); n_pk += 1; add_pk += 1
                print(f"    p{idx}: {page_json.get('page_type')} (+EM {add_em} / +PK {add_pk})")

    if args.dry_run:
        print("\n[dry-run 종료] API 호출 없음.")
        return 0

    print(f"\n[완료] 페이지 {n_pages} · error_manual {n_em}건 · process_knowledge {n_pk}건 "
          f"· 유실 {n_lost}건(재시도 {MAX_ATTEMPTS}회 실패)")
    print(f"  → {em_path}\n  → {pk_path}")
    print("다음 단계: 두 JSONL을 rag_kb/error_manual/·rag_kb/process_knowledge/ 로 옮긴 뒤 "
          "`python -m src.agent_service.qdrant_ingest` 실행 "
          "(INGEST_JOBS에 *_vision.jsonl 잡 등록 완료 — 기존 error_manual/process_knowledge 컬렉션에 추가 적재).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())