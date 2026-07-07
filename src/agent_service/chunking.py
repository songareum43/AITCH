"""
[공용] 계층적 청킹(Hierarchical Chunking) 유틸리티

OCR로 추출한 원문 텍스트를 제목(Heading) 단위로 먼저 나누고, 섹션이 너무 길면
그 안에서만 슬라이딩 윈도우로 재분할합니다. 고정 길이로 무작정 자르는 방식과
달리 "Initial Step 설명" 같은 절차 단위 문맥이 중간에 끊기지 않습니다.
"""

import re

_HEADING_RE = re.compile(r"^\d+(\.\d+)*[\.\)]?\s+\S")


def _is_heading(line: str) -> bool:
    """짧고, 마침표로 끝나지 않으며, 전부 대문자이거나 번호로 시작하는 줄을 제목으로 판정합니다."""
    stripped = line.strip()
    if not stripped or len(stripped) > 80 or stripped.endswith((".", ",")):
        return False
    letters = [c for c in stripped if c.isalpha()]
    if letters and all(c.isupper() for c in letters) and len(letters) >= 3:
        return True
    if _HEADING_RE.match(stripped):
        return True
    return False


def _split_by_heading(text: str) -> list[tuple[str, str]]:
    """텍스트를 (제목, 본문) 튜플 리스트로 분할합니다. 첫 제목 이전 내용은 제목 '(문서 서두)'로 묶습니다."""
    lines = text.splitlines()
    sections: list[tuple[str, list[str]]] = [("(문서 서두)", [])]
    for line in lines:
        if _is_heading(line):
            sections.append((line.strip(), []))
        else:
            sections[-1][1].append(line)
    return [(title, "\n".join(body).strip()) for title, body in sections if "\n".join(body).strip()]


def _sliding_window(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    """max_chars를 넘는 텍스트를 overlap_chars만큼 겹치게 슬라이딩 윈도우로 재분할합니다."""
    if len(text) <= max_chars:
        return [text]
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        chunks.append(text[start:end])
        if end == len(text):
            break
        start = end - overlap_chars
    return chunks


def hierarchical_chunk(text: str, max_chars: int = 1500, overlap_chars: int = 200) -> list[dict]:
    """텍스트를 제목 기준으로 나누고, 섹션이 max_chars를 넘으면 overlap_chars만큼 겹치게 재분할합니다.

    반환값: [{"heading": str, "chunk_index": int, "text": str}, ...]
    """
    chunks = []
    for title, body in _split_by_heading(text):
        pieces = _sliding_window(body, max_chars, overlap_chars)
        for i, piece in enumerate(pieces):
            chunks.append({"heading": title, "chunk_index": i, "text": piece})
    return chunks
