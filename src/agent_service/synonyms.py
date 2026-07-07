"""
도메인 동의어 사전 기반 쿼리 확장 (팀원 C, D 공용)

FDC 도메인 약어/센서 코드(TTTM, C65, Vdc 등)와 구어체 표현 사이의 어휘 간극을
메우기 위해, 검색 쿼리에 매칭된 동의어 그룹의 다른 표현들을 덧붙여 임베딩합니다.
문서 쪽 임베딩에는 적용하지 않습니다(재적재 불필요, 쿼리 시점에만 적용).
"""

import json
from pathlib import Path

SYNONYMS_PATH = Path(__file__).resolve().parent / "rag_kb" / "_shared" / "synonyms.json"

_synonym_groups: list[dict] | None = None


def _load_synonym_groups() -> list[dict]:
    global _synonym_groups
    if _synonym_groups is None:
        _synonym_groups = json.loads(SYNONYMS_PATH.read_text(encoding="utf-8"))
    return _synonym_groups


def expand_query(text: str) -> str:
    """쿼리에 동의어 그룹의 표현이 포함되어 있으면, 같은 그룹의 나머지 표현들을 덧붙입니다.

    예: "임피던스 차이" -> 원문 그대로 유지, 매칭 그룹 없으면 변화 없음.
    "TTTM 편차 확인해야 하나요" -> 뒤에 "챔버 매칭 챔버간 임피던스 비교 챔버 편차 판정" 등이 덧붙음.
    """
    groups = _load_synonym_groups()
    lowered = text.lower()
    extra_terms: list[str] = []
    for group in groups:
        terms = [group["canonical"], *group["aliases"]]
        matched = any(term.lower() in lowered for term in terms)
        if not matched:
            continue
        for term in terms:
            if term.lower() not in lowered and term not in extra_terms:
                extra_terms.append(term)

    if not extra_terms:
        return text
    return f"{text} {' '.join(extra_terms)}"
