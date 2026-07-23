# -*- coding: utf-8 -*-
"""
error_manual 전용 payload 적용 — manual_id 생성 + 구조화 6필드 병합
================================================================================
목적 : chunking.py 가 남겨둔 error_manual 전용 payload 를 채운다.
  1) manual_id (MAN-<DOC>-<SEQ>) 를 전 레코드에 부여 (헌법 6-4 접두사 MAN · 다른 컬렉션과 정합)
  2) error_manual_extracted_fields.json (Claude 오프라인 grounded extraction)의
     error_code/symptom/cause/corrective_action/part/severity 를 chunk_id 로 병합.
     추출 대상 아닌(비-fault·비정비) 레코드는 6필드 모두 null.
정직성 : error_code 는 프로젝트 시뮬레이션 fault 분류 코드(ERR-<유형>) — 실장비 코드가 아니라
         우리 KB 내 taxonomy (개념노트가 Claude 생성인 것과 동일한 offline 자산 성격).
         symptom/cause/corrective_action/part 는 매뉴얼 본문 근거만(환각 없음).
주의 : chunk_id 는 위치 기반이라 chunking.py 재실행 시 재번호된다 →
        chunking.py 후 이 스크립트를 재적용(추출 매핑은 chunk_id 키)하거나 재추출 필요.
사용 : python apply_extracted_fields.py   (모델·DB 불필요, stdlib만)
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
JSONL = HERE / "error_manual.jsonl"
FIELDS_MAP = HERE / "error_manual_extracted_fields.json"

SPEC_FIELDS = ["error_code", "symptom", "cause", "corrective_action", "part", "severity"]
NULLS = {f: None for f in SPEC_FIELDS}

# doc_id → 짧은 문서 코드 (manual_id 접미부). 신규 문서는 여기 추가.
DOC_CODE = {
    "oxford_100_manual": "OX100",
    "operation_spec_oxford_system_100_rev_c": "OXSPEC",
    "oxford_deep_reactive_ion_etch_plasmalab_system_100": "OXDRIE",
    "oxford_plasmalab80": "OXPL80",
    "oxford_sop": "OXSOP",
    "plasmatherm_790": "PT790",
    "drie_sop_august_2023": "DRIESOP",
}


def _doc_code(doc_id: str) -> str:
    """doc_id → manual_id 접미 코드 (미등록이면 대문자 압축 폴백)."""
    return DOC_CODE.get(doc_id) or "".join(c for c in doc_id.upper() if c.isalnum())[:8]


def main():
    """전 레코드에 manual_id 부여 + 추출 6필드 병합 후 in-place 저장한다."""
    recs = [json.loads(l) for l in JSONL.open(encoding="utf-8") if l.strip()]
    fields = json.loads(FIELDS_MAP.read_text(encoding="utf-8"))

    seq = {}
    n_fields = 0
    for r in recs:
        # manual_id (MAN-<DOC>-<SEQ>) — 문서별 순번
        code = _doc_code(r["doc_id"])
        seq[code] = seq.get(code, 0) + 1
        r["manual_id"] = f"MAN-{code}-{seq[code]:04d}"
        # 전용 6필드 (추출본 있으면 병합, 없으면 null)
        ex = fields.get(r["chunk_id"])
        r.update(ex if ex else NULLS)
        if ex and any(ex.get(f) for f in SPEC_FIELDS):
            n_fields += 1

    with JSONL.open("w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    from collections import Counter
    codes = Counter(r["error_code"] for r in recs if r.get("error_code"))
    print(f"적용 완료: {len(recs)}건 · manual_id 전건 부여 · 전용필드 채워진 레코드 {n_fields}건")
    print(f"error_code(fault) {sum(codes.values())}건, 유형 {len(codes)}종")


if __name__ == "__main__":
    main()
