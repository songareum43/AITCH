"""
Cross-encoder 기반 Reranker (팀원 C, D 공용)

1차 검색(bi-encoder, vectordb.py)으로 얻은 후보들을 쿼리-문서 쌍으로 다시 채점해
순위를 재조정합니다. Bi-encoder는 쿼리/문서를 독립적으로 임베딩해 빠르지만
'주제가 인접한 문서끼리 헷갈리는' 문제에 약하고, cross-encoder는 느린 대신
쿼리와 문서를 함께 보고 채점해 이런 미세한 우선순위 판단에 강합니다.
"""

import logging
from typing import Callable

from sentence_transformers import CrossEncoder

log = logging.getLogger("reranker")

RERANKER_MODEL_NAME = "BAAI/bge-reranker-v2-m3"

_reranker: CrossEncoder | None = None


def get_reranker() -> CrossEncoder:
    """Reranker 모델을 로드합니다 (최초 호출 시 1회만 로드 후 재사용)."""
    global _reranker
    if _reranker is None:
        log.info(f"Reranker 모델 로드 중: {RERANKER_MODEL_NAME}")
        _reranker = CrossEncoder(RERANKER_MODEL_NAME)
    return _reranker


def rerank(query: str, items: list, text_fn: Callable, top_k: int = None) -> list:
    """후보 목록을 쿼리와의 관련도로 재정렬합니다.

    items: 1차 검색으로 얻은 후보 리스트 (임의 타입, text_fn으로 텍스트를 뽑아냄).
    text_fn: 후보 하나에서 채점용 텍스트를 만드는 함수.
    top_k: 지정 시 재정렬 후 상위 top_k개만 반환.
    """
    if not items:
        return items
    pairs = [[query, text_fn(item)] for item in items]
    scores = get_reranker().predict(pairs)
    ranked = [item for item, _ in sorted(zip(items, scores), key=lambda pair: pair[1], reverse=True)]
    return ranked[:top_k] if top_k else ranked
