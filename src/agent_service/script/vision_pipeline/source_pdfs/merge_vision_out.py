# -*- coding: utf-8 -*-
"""vision_out/*/*.jsonl 을 route별로 하나로 합치되, ID 충돌을 제거한다.

slug() 이 파일명을 12자로 잘라 서로 다른 PDF가 같은 manual_id/knowledge_id 를
갖는 문제(예: oxford_plasmalab80 vs Oxford_Plasmalab_80_Plus_RIE...) 를,
source_file 의 짧은 해시를 ID 끝에 붙여 전역 유일하게 만든다. 결정적(reproducible).
원본은 건드리지 않고 _merged/ 에만 쓴다.
"""
import json, os, glob, hashlib

BASE = os.path.join(os.path.dirname(__file__), "..", "vision_out")
BASE = os.path.abspath(BASE)
OUT = os.path.join(BASE, "_merged")
os.makedirs(OUT, exist_ok=True)

def h4(s: str) -> str:
    return hashlib.md5((s or "").encode("utf-8")).hexdigest()[:4]

for route, idkey in [("error_manual", "manual_id"),
                     ("process_knowledge", "knowledge_id")]:
    seen = set()
    out_path = os.path.join(OUT, f"{route}_vision.jsonl")
    n_in = n_out = n_fixed = 0
    with open(out_path, "w", encoding="utf-8") as w:
        for src in sorted(glob.glob(os.path.join(BASE, "*", f"{route}_vision.jsonl"))):
            if os.path.abspath(src).startswith(OUT):
                continue  # _merged 자기자신 제외
            for line in open(src, encoding="utf-8"):
                line = line.strip()
                if not line:
                    continue
                n_in += 1
                rec = json.loads(line)
                rid = rec.get(idkey) or ""
                new = f"{rid}-{h4(rec.get('source_file'))}"
                if new != rid:
                    n_fixed += 1
                # 그래도 혹시 충돌하면 카운터로 강제 유일화
                base = new; k = 1
                while new in seen:
                    k += 1; new = f"{base}-{k}"
                seen.add(new)
                rec[idkey] = new
                w.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n_out += 1
    print(f"[{route:17s}] in={n_in} out={n_out} id재작성={n_fixed} 유일ID={len(seen)}  -> {out_path}")

print("완료. (원본 vision_out/<소스>/ 는 그대로, 통합본은 _merged/)")
