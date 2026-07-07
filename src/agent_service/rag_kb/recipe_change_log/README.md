# Recipe Change Log DB (컬렉션: `recipe_change_log`)

과거 Recipe 변경 이력 / 승인자 / 결과를 담는 4번째 RAG 컬렉션입니다.

**현재 상태: 데이터 없음(빈 컬렉션).** R2R 보정 로직 개정이 확정되기 전까지 소스 JSONL을
넣지 않습니다. 그래서 `qdrant_ingest.py`의 `INGEST_JOBS`와 골든셋 평가에서도 제외되어 있습니다.

## 추가 방법 (확정 후)
1. `recipe_change_log.jsonl`을 이 폴더에 배치 (레코드 ID 필드 예: `change_id`).
2. `qdrant_init.py`에는 이미 `recipe_change_log` 컬렉션이 정의돼 있음 — 그대로 생성됨.
3. `qdrant_ingest.py`의 `INGEST_JOBS`에 잡 1건 추가:
   `("recipe_change_log", "recipe_change_log/recipe_change_log.jsonl", "change_id", lambda r: ...)`
4. 골든셋(`_shared/golden_set.jsonl`)에 이 컬렉션 대상 질문을 비례 배분해 추가.
