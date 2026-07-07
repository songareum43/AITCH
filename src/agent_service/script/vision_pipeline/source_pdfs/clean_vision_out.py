# -*- coding: utf-8 -*-
"""추출 데이터 자동정제: CJK(중국어/일본어) 한자·가나 치환 + 저품질 레코드 드롭.

대상: vision_out/manuals_small, vision_out/slides  (Oxford_100 재실행중 → 제외)
원본은 그대로 두고, 정제 결과를 vision_out/_clean/ 에 route별로 저장한다.
ID는 source_file 해시를 붙여 전역 유일화(슬러그 12자 절단 충돌 방지).
드롭된 레코드는 _clean/dropped.md 에 사유와 함께 기록(투명성·되돌림).
"""
import json, re, os, glob, hashlib
from collections import Counter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "vision_out"))
DIRS = ["manuals_small", "slides"]
OUT = os.path.join(ROOT, "_clean")
os.makedirs(OUT, exist_ok=True)

# --- CJK 치환사전 (긴 항목 먼저 적용) ---
REPL = [
    ("蚀刻过程条件及其对蚀刻参数的影响", "식각 공정 조건 및 식각 파라미터에 대한 영향"),
    ("蚀刻过程条件与蚀刻参数的关系", "식각 공정 조건과 식각 파라미터의 관계"),
    ("氧化物蚀刻率","산화물 식각률"),("侧壁粗糙度","측벽 거칠기"),("表面粗糙度","표면 거칠기"),
    ("蚀刻均匀性","식각 균일성"),("轮廓均匀性","윤곽 균일성"),("瓶装现象","보틀링 현상"),
    ("硅蚀刻率","실리콘 식각률"),("蚀刻过程条件","식각 공정 조건"),("蚀刻参数","식각 파라미터"),
    ("蚀刻材料","식각 재료"),("蚀刻率","식각률"),("过程条件","공정 조건"),("偏置电压","바이어스 전압"),
    ("步骤时间","스텝 시간"),("曝光步骤","노광 스텝"),("非挥发性","비휘발성"),("挥发性","휘발성"),
    ("実行手順","실행 절차"),("終了後","종료 후"),("顯微鏡","현미경"),("単位胞","단위셀"),("單位胞","단위셀"),
    # 2글자
    ("蚀刻","식각"),("过程","공정"),("参数","파라미터"),("偏置","바이어스"),("电压","전압"),
    ("功率","출력"),("流量","유량"),("压力","압력"),("步骤","스텝"),("时间","시간"),
    ("影响","영향"),("关系","관계"),("轮廓","윤곽"),("粗糙","거칠"),("均匀","균일"),
    ("现象","현상"),("脚印","풋프린트"),("失败","실패"),("氧化","산화"),("立方","입방"),
    ("骯髒","오염"),("装置","장비"),("设备","설비"),("曝光","노광"),("特性","특성"),
    ("抛光","연마"),("生长","성장"),("重要","중요"),("寸法","치수"),("知識","지식"),
    ("図表","도표"),("測定","측정"),("説明","설명"),("設定","설정"),("手順","절차"),
    # 카타카나
    ("プラズマ","플라즈마"),("プロセス","프로세스"),("レシピ","레시피"),("ロード","로드"),
    ("パターン","패턴"),("モバイル","모바일"),
    # 키릴(러시아어) 인라인 조각
    ("литограф","리소그래피"),("порядков","차수"),("ду","듀"),("ом","옴"),
    # 단일 한자 (문맥상)
    ("蚀","식각"),("胞","셀"),("带","밴드"),("帶","밴드"),("场","장"),("場","장"),
    ("無","없음"),("无","없음"),("向","용"),("示","표시"),("図","그림"),("硅","실리콘"),
    ("母","모"),("子","자"),
]
HAN = re.compile(r"[一-鿿々〆]")
KANA = re.compile(r"[぀-ゟ゠-ヿ]")          # 히라가나/가타카나 (치환 후 잔존 → 일본어 오염)
HANGUL = re.compile(r"[가-힣]")

def repl_cjk(s):
    if not isinstance(s, str): return s
    for a,b in REPL:
        if a in s: s = s.replace(a,b)
    return s

def dedup_sentences(s):
    if not isinstance(s,str): return s
    parts = re.split(r"(?<=[.。\n])", s)
    seen=set(); out=[]
    for p in parts:
        key=p.strip()
        if key and key in seen: continue
        seen.add(key); out.append(p)
    return "".join(out)

def deep_repl(obj):
    """레코드 전체(중첩 리스트/딕트 포함)의 모든 문자열에 CJK 치환 적용."""
    if isinstance(obj,str): return repl_cjk(obj)
    if isinstance(obj,list): return [deep_repl(x) for x in obj]
    if isinstance(obj,dict): return {k:deep_repl(v) for k,v in obj.items()}
    return obj

def clean_val(v):
    """주요 텍스트 필드용: CJK 치환 + 문장/항목 중복 제거."""
    if isinstance(v,str): return dedup_sentences(repl_cjk(v)).strip()
    if isinstance(v,list):
        out=[]; seen=set()
        for x in v:
            xc=deep_repl(x)
            k=xc if isinstance(xc,str) else json.dumps(xc,ensure_ascii=False)
            if k in seen: continue
            seen.add(k); out.append(xc)
        return out
    return v

TEXT_KEYS=["symptom","troubleshooting_steps","topic","principle","page_summary",
           "diagram_caption","cause","body_ko","search_terms"]

def core_of(rec,route):
    v=rec.get("troubleshooting_steps") if route=="error_manual" else rec.get("principle")
    return " ".join(map(str,v)) if isinstance(v,list) else str(v or "")

def all_text(rec):
    parts=[]
    for k in TEXT_KEYS:
        v=rec.get(k)
        if isinstance(v,list): parts.append(" ".join(map(str,v)))
        elif v: parts.append(str(v))
    return " ".join(parts)

def h4(s): return hashlib.md5((s or "").encode("utf-8")).hexdigest()[:4]

stats=Counter(); drops=[]
kept={"error_manual":[], "process_knowledge":[]}

for d in DIRS:
    for route,fn in [("error_manual","error_manual_vision.jsonl"),
                     ("process_knowledge","process_knowledge_vision.jsonl")]:
        p=os.path.join(ROOT,d,fn)
        if not os.path.exists(p): continue
        for line in open(p,encoding="utf-8"):
            line=line.strip()
            if not line: continue
            stats["in"]+=1
            rec=json.loads(line)
            # 1) 정제: 먼저 레코드 전체 CJK 치환(구조 필드 포함), 이어 텍스트필드 중복제거
            rec=deep_repl(rec)
            for k in TEXT_KEYS:
                if k in rec: rec[k]=clean_val(rec[k])
            # 2) 드롭 판정 (정제 후 기준)
            core=core_of(rec,route); txt=all_text(rec)
            reason=None
            if len(core.strip())<15: reason="본문과소"
            elif KANA.search(txt): reason="일본어잔존"
            elif len(txt)>40 and len(HANGUL.findall(txt))<max(5,0.10*len(txt)): reason="한글희박(영문/목차덤프)"
            idk="manual_id" if route=="error_manual" else "knowledge_id"
            if reason:
                stats["drop"]+=1; stats[f"drop_{reason}"]+=1
                drops.append((route,rec.get(idk),rec.get("source_file"),rec.get("page"),reason,txt[:150]))
                continue
            # 3) ID 유일화
            rid=rec.get(idk) or ""
            rec[idk]=f"{rid}-{h4(rec.get('source_file'))}"
            if HAN.search(txt): stats["kept_잔여한자"]+=1  # 사전 미등록 한자 잔존(참고)
            kept[route].append(rec)
            stats["kept"]+=1

# 저장
for route,fn in [("error_manual","error_manual_vision.jsonl"),
                 ("process_knowledge","process_knowledge_vision.jsonl")]:
    op=os.path.join(OUT,fn)
    with open(op,"w",encoding="utf-8") as w:
        for rec in kept[route]:
            w.write(json.dumps(rec,ensure_ascii=False)+"\n")

# 드롭 리포트
with open(os.path.join(OUT,"dropped.md"),"w",encoding="utf-8") as w:
    w.write(f"# 드롭된 저품질 레코드 {len(drops)}건\n\n| route | ID | 출처 | 사유 | 내용 |\n|---|---|---|---|---|\n")
    for route,rid,src,pg,reason,t in drops:
        w.write(f"| {route} | {rid} | {src} p{pg} | {reason} | {t.replace(chr(124),'/')} |\n")

print("=== 정제 결과 (manuals_small + slides, Oxford_100 제외) ===")
print(f"입력 {stats['in']}건 → 유지 {stats['kept']}건 / 드롭 {stats['drop']}건")
print("드롭 사유별:")
for k in sorted(stats):
    if k.startswith("drop_"): print(f"   {k[5:]:20s} {stats[k]}")
print(f"유지 레코드 중 사전미등록 한자 잔존: {stats['kept_잔여한자']}건")
print(f"\n출력: {OUT}\\error_manual_vision.jsonl, process_knowledge_vision.jsonl, dropped.md")
