# -*- coding: utf-8 -*-
"""Oxford_100 특정 페이지만 '한국어로만' 엄격 프롬프트로 재추출.

기존 크롤러(vision_llm_crawler.py)의 함수(call_ollama/extract_page_json/to_records)를
재사용하되, EXTRACTION_PROMPT에 강한 한국어-전용 지시를 덧붙여 CJK/키릴 누출을 막는다.
출력: vision_pipeline/vision_out/oxford100_reextract/ (원본은 건드리지 않음)
"""
import io, os, json, sys, importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent            # .../script/vision_pipeline/source_pdfs
SCRIPT_DIR = HERE.parent.parent                   # .../agent_service/script
CRAWLER = SCRIPT_DIR / "vision_llm_crawler.py"
PDF = HERE / "manuals" / "Oxford_100_Manual.pdf"
OUT = HERE.parent / "vision_out" / "oxford100_reextract"
PAGES = [55, 147, 255, 274, 300]
MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5vl:7b")
DPI = 150

# 크롤러 모듈 로드
spec = importlib.util.spec_from_file_location("crawler", str(CRAWLER))
crawler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(crawler)

# 한국어-전용 강화 프롬프트
STRICT = crawler.EXTRACTION_PROMPT + """

⚠️ 언어 규칙 (매우 중요, 반드시 준수):
- 모든 값(title, symptom, cause, action, principle, body_ko, page_summary,
  diagram_caption, table_rows, search_terms 등)은 **반드시 한국어로만** 작성한다.
- 원문이 영어면 한국어로 **번역**해서 쓴다.
- **중국어(한자)·일본어(가나)·러시아어(키릴) 문자는 절대 사용 금지.**
  한자 단어(예: 蚀刻, 装置, 加热)를 쓰지 말고 반드시 한글(식각, 장비, 가열)로 쓴다.
- 단, 고유명사·파라미터명·에러코드·장비명·단위(RF Power, APC, MFC, mTorr,
  G/AIR/VLV/502 등)는 영문/기호 원문 유지 허용.
"""

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if crawler.convert_from_path is None:
        print("pdf2image/poppler 필요", file=sys.stderr); return 3
    eq = crawler.equipment_name(PDF)
    em_path = OUT / "error_manual_vision.jsonl"
    pk_path = OUT / "process_knowledge_vision.jsonl"
    n_em = n_pk = 0
    with em_path.open("w", encoding="utf-8") as em_f, pk_path.open("w", encoding="utf-8") as pk_f:
        for pg in PAGES:
            imgs = crawler.convert_from_path(str(PDF), dpi=DPI, first_page=pg, last_page=pg)
            if not imgs:
                print(f"  p{pg}: 이미지 변환 실패", file=sys.stderr); continue
            buf = io.BytesIO(); imgs[0].save(buf, format="PNG")
            page_json = crawler.extract_page_json(
                crawler.call_ollama, buf.getvalue(), STRICT, MODEL, page_label=f"Oxford_100 p{pg}")
            if page_json is None:
                print(f"  p{pg}: 유실(재시도 실패)", file=sys.stderr); continue
            add_em = add_pk = 0
            for route, rec in crawler.to_records(page_json, source_file=str(PDF),
                                                 equipment=eq, page_no=pg, doc_kind="manual"):
                if route == "error_manual":
                    em_f.write(json.dumps(rec, ensure_ascii=False) + "\n"); n_em += 1; add_em += 1
                else:
                    pk_f.write(json.dumps(rec, ensure_ascii=False) + "\n"); n_pk += 1; add_pk += 1
            print(f"  p{pg}: {page_json.get('page_type')} (+EM {add_em} / +PK {add_pk})")
    print(f"\n[재추출 완료] error_manual {n_em} · process_knowledge {n_pk}")
    print(f"  → {OUT}")

if __name__ == "__main__":
    raise SystemExit(main())
