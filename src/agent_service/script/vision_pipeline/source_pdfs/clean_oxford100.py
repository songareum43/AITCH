# -*- coding: utf-8 -*-
"""Oxford_100 정제·통합.
 입력 = (manual_oxford100 ∪ manual_oxford100_p168, 단 재추출한 5페이지 제외)
        ∪ oxford100_reextract
 처리 = CJK 사전 치환(확장) + 문장중복 제거 + ID 유일화
 드롭 = 정제 후에도 core 외국어 잔존(>5자)/본문과소/한글희박/가나
 출력 = ../vision_out/_clean_oxford100/
"""
import json, re, os, hashlib
from collections import Counter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "vision_out"))
OUT = os.path.join(ROOT, "_clean_oxford100")
os.makedirs(OUT, exist_ok=True)
REEXTRACTED_PAGES = {55, 147, 255, 274, 300}

# 기본 사전(manuals/slides용) + Oxford_100 인라인 용어 확장
REPL = [
    ("蚀刻过程条件及其对蚀刻参数的影响","식각 공정 조건 및 식각 파라미터에 대한 영향"),
    ("蚀刻过程条件与蚀刻参数的关系","식각 공정 조건과 식각 파라미터의 관계"),
    ("氧化物蚀刻率","산화물 식각률"),("侧壁粗糙度","측벽 거칠기"),("表面粗糙度","표면 거칠기"),
    ("蚀刻均匀性","식각 균일성"),("轮廓均匀性","윤곽 균일성"),("瓶装现象","보틀링 현상"),
    ("硅蚀刻率","실리콘 식각률"),("蚀刻过程条件","식각 공정 조건"),("蚀刻参数","식각 파라미터"),
    ("蚀刻材料","식각 재료"),("蚀刻清洗","식각 세정"),("蚀刻速率下降","식각속도 저하"),("蚀刻率","식각률"),
    ("过程条件","공정 조건"),("偏置电压","바이어스 전압"),("步骤时间","스텝 시간"),("曝光步骤","노광 스텝"),
    ("非挥发性","비휘발성"),("挥发性","휘발성"),("実行手順","실행 절차"),("操作手順","조작 절차"),
    ("終了後","종료 후"),("顯微鏡","현미경"),("単位胞","단위셀"),("單位胞","단위셀"),
    ("動作原理","동작 원리"),("空気制御部品図","공기 제어 부품도"),("構成図","구성도"),
    ("過熱対応","과열 대응"),("保護服","보호복"),("分解物","분해물"),("放电室","방전실"),
    # 2글자
    ("蚀刻","식각"),("过程","공정"),("参数","파라미터"),("偏置","바이어스"),("电压","전압"),
    ("功率","출력"),("流量","유량"),("压力","압력"),("步骤","스텝"),("时间","시간"),
    ("影响","영향"),("关系","관계"),("轮廓","윤곽"),("粗糙","거칠"),("均匀","균일"),
    ("现象","현상"),("脚印","풋프린트"),("失败","실패"),("氧化","산화"),("立方","입방"),
    ("骯髒","오염"),("装置","장비"),("设备","설비"),("曝光","노광"),("特性","특성"),
    ("抛光","연마"),("生长","성장"),("重要","중요"),("寸法","치수"),("知識","지식"),
    ("図表","도표"),("測定","측정"),("説明","설명"),("設定","설정"),("手順","절차"),
    ("加热","가열"),("加熱","가열"),("循環","순환"),("制御","제어"),("故障","고장"),
    ("検査","검사"),("检查","검사"),("転送","이송"),("放電","방전"),("放电","방전"),
    ("回路","회로"),("空気","공기"),("調整","조정"),("処理","처리"),("易燃","가연성"),
    ("上下文","문맥"),("上面","윗면"),("藻","조류"),
    ("处理","처리"),("保持","유지"),("某些","일부"),("的手","수동"),("姆","옴"),
    ("各向异性","이방성"),("各异性","이방성"),
    # 카타카나
    ("プラズマ","플라즈마"),("プロセス","프로세스"),("レシピ","레시피"),("ロード","로드"),
    ("パターン","패턴"),("モバイル","모바일"),
    # 키릴(러시아어) 인라인
    ("ручная настройка","수동 설정"),("настройка","설정"),("ручная","수동"),
    ("цилиндры","실린더"),("цилиндр","실린더"),
    ("лект","렉트"),("квар","쿼"),("труб","튜브"),("ом","옴"),("яз","어"),
    ("リングの","링의"),("リング","링"),("レーション","레이션"),("の","의"),
    # 단일
    ("蚀","식각"),("胞","셀"),("带","밴드"),("帶","밴드"),("场","장"),("場","장"),
    ("無","없음"),("无","없음"),("向","용"),("示","표시"),("図","그림"),("硅","실리콘"),
    ("母","모"),("子","자"),("缺","결함"),("静","정"),("動","동작"),
]
HAN=re.compile(r"[一-鿿々〆]"); KANA=re.compile(r"[぀-ゟ゠-ヿ]")
CYR=re.compile(r"[Ѐ-ӿ]"); HANGUL=re.compile(r"[가-힣]")
FOREIGN=re.compile(r"[一-鿿々〆぀-ゟ゠-ヿЀ-ӿ]")

def repl(s):
    if not isinstance(s,str): return s
    for a,b in REPL:
        if a in s: s=s.replace(a,b)
    return s
def deep(o):
    if isinstance(o,str): return repl(o)
    if isinstance(o,list): return [deep(x) for x in o]
    if isinstance(o,dict): return {k:deep(v) for k,v in o.items()}
    return o
def dedup(s):
    if not isinstance(s,str): return s
    parts=re.split(r"(?<=[.。\n])",s); seen=set(); out=[]
    for p in parts:
        k=p.strip()
        if k and k in seen: continue
        seen.add(k); out.append(p)
    return "".join(out)
TEXT=["symptom","troubleshooting_steps","topic","principle","page_summary","diagram_caption","cause","body_ko","search_terms"]
def core_of(rec,route):
    v=rec.get("troubleshooting_steps") if route=="error_manual" else rec.get("principle")
    return " ".join(map(str,v)) if isinstance(v,list) else str(v or "")
def h4(s): return hashlib.md5((s or "").encode("utf-8")).hexdigest()[:4]

def read(folder,fn):
    p=os.path.join(ROOT,folder,fn)
    if not os.path.exists(p): return []
    return [json.loads(l) for l in open(p,encoding="utf-8") if l.strip()]

stats=Counter(); drops=[]; kept={"error_manual":[],"process_knowledge":[]}
for route,fn in [("error_manual","error_manual_vision.jsonl"),("process_knowledge","process_knowledge_vision.jsonl")]:
    recs=[]
    # 원본 2폴더에서 재추출 페이지 제외
    for folder in ["manual_oxford100","manual_oxford100_p168"]:
        for r in read(folder,fn):
            if r.get("page") in REEXTRACTED_PAGES: stats["교체제외"]+=1; continue
            recs.append(r)
    # 재추출본 추가
    for r in read("oxford100_reextract",fn):
        recs.append(r); stats["재추출추가"]+=1
    for rec in recs:
        stats["in"]+=1
        rec=deep(rec)
        for k in TEXT:
            if k in rec and isinstance(rec[k],str): rec[k]=dedup(rec[k])
        core=core_of(rec,route)
        # 레코드 전체(구조 필드 포함)에서 외국어(CJK/가나/키릴) 검사 — 통째-외국어 레코드 색출
        whole=json.dumps(rec,ensure_ascii=False)
        fcount=len(FOREIGN.findall(whole))
        reason=None
        if len(core.strip())<15: reason="본문과소"
        elif fcount>5: reason="외국어잔존(통째 CJK/키릴)"
        # 영어는 정상 콘텐츠로 유지(한글희박 드롭 규칙 제거)
        idk="manual_id" if route=="error_manual" else "knowledge_id"
        if reason:
            stats["drop"]+=1; stats[f"drop_{reason}"]+=1
            drops.append((route,rec.get(idk),rec.get("page"),reason,core[:120])); continue
        rec[idk]=f"{rec.get(idk)}-{h4(rec.get('source_file'))}"
        kept[route].append(rec)
        stats["kept"]+=1

for route,fn in [("error_manual","error_manual_vision.jsonl"),("process_knowledge","process_knowledge_vision.jsonl")]:
    with open(os.path.join(OUT,fn),"w",encoding="utf-8") as w:
        for rec in kept[route]: w.write(json.dumps(rec,ensure_ascii=False)+"\n")
with open(os.path.join(OUT,"dropped.md"),"w",encoding="utf-8") as w:
    w.write(f"# Oxford_100 드롭 {len(drops)}건\n\n| route | ID | page | 사유 | core |\n|---|---|---|---|---|\n")
    for route,rid,pg,reason,t in drops:
        w.write(f"| {route} | {rid} | p{pg} | {reason} | {t.replace(chr(124),'/')} |\n")

print("=== Oxford_100 정제·통합 ===")
print(f"교체 위해 제외한 원본(5페이지): {stats['교체제외']} · 재추출 추가: {stats['재추출추가']}")
print(f"입력 {stats['in']} → 유지 {stats['kept']} / 드롭 {stats['drop']}")
for k in sorted(stats):
    if k.startswith("drop_"): print(f"   {k[5:]:14s} {stats[k]}")
print(f"출력: {OUT}")
