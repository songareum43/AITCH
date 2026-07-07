"""
Qdrant 벡터 DB 컬렉션 초기화 스크립트 (R2R 이력·매뉴얼 RAG 공용 인프라)

db/init.sql이 PostgreSQL 테이블을 초기화하는 것처럼, 이 스크립트는
RAG 검색에 사용되는 Qdrant 컬렉션을 생성합니다.

실행: python -m src.agent_service.qdrant_init
사전 조건: docker compose up -d 로 qdrant 서비스가 떠 있어야 함
"""

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from src.agent_service.vectordb import (
    EMBEDDING_MODEL_COMPARISON,
    EMBEDDING_VECTOR_SIZE,
    collection_name_for,
    ensure_collection,
    get_qdrant_client,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s │ %(levelname)-7s │ [QdrantInit] %(message)s")
log = logging.getLogger("qdrant-init")

# 컬렉션 목록: (컬렉션명, 담당 팀원, 설명)
# 기획서 v4.2 "5-1. RAG 지식베이스 4종 분리" 기준 (Error Manual DB만 영어, 나머지 3종 한국어)
COLLECTIONS = [
    ("error_manual", "팀원 D", "Error Manual DB — 장비 알람/Trouble Shooting/조치 매뉴얼 (영어)"),
    ("historical_case", "팀원 C", "Historical Case DB — 과거 SPC 위반/Outlier/R2R 조치 결과"),
    ("recipe_change_log", "팀원 C", "Recipe Change Log DB — 과거 Recipe 변경 이력/승인자/결과"),
    ("process_knowledge", "공용", "Process Knowledge DB — Etch 공정 원리/센서 의미/파라미터 영향"),
]


def main():
    """COLLECTIONS 목록에 정의된 모든 Qdrant 컬렉션을 기본 모델(KURE-v1)과 비교 모델(bge-m3) 각각 생성합니다."""
    client = get_qdrant_client()
    for name, owner, desc in COLLECTIONS:
        ensure_collection(client, name, vector_size=EMBEDDING_VECTOR_SIZE)
        log.info(f"  └ {name} ({owner}): {desc}")

        compare_name = collection_name_for(name, EMBEDDING_MODEL_COMPARISON)
        ensure_collection(client, compare_name, vector_size=EMBEDDING_VECTOR_SIZE)
        log.info(f"  └ {compare_name} (비교군: {EMBEDDING_MODEL_COMPARISON})")


if __name__ == "__main__":
    main()
