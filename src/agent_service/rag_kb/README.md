# rag_kb — 팀 C(R2R) RAG 지식베이스

기획서 v4.2 "5-1. RAG 지식베이스 4종 분리" 기준으로, 컬렉션별 폴더 + 공용 폴더로 구성됩니다.
경로 소유권은 팀 C(`src/agent_service/`) 하위입니다.

```
rag_kb/
├── error_manual/          # 컬렉션: error_manual (장비 알람/Trouble Shooting/조치 매뉴얼, 영어)
│   ├── error_manual.jsonl            # 큐레이션 골든 청크
│   ├── error_manual_ocr.jsonl        # 스캔 매뉴얼 raw OCR (현재 적재 제외 — 노이즈)
│   ├── error_manual_vision.jsonl     # Vision-LLM 추출본 (표/그림 포함)
│   ├── raw_manuals/                  # 원본 PDF (gitignore — 재생성)
│   └── ocr_cache/                    # OCR 페이지 이미지 + manifest.json (gitignore)
├── historical_case/       # 컬렉션: historical_case (과거 SPC 위반/Outlier/R2R 조치 결과)
│   ├── historical_case.jsonl         # 적재 대상 케이스
│   ├── historical_cases_seed.jsonl   # 합성 시드
│   ├── historical_cases_sample.json / _stats.json
│   └── generate_historical_cases.py  # 시드 생성기 (이 폴더에서 실행)
├── recipe_change_log/     # 컬렉션: recipe_change_log (과거 Recipe 변경 이력 — 현재 데이터 없음)
│   └── README.md
├── process_knowledge/     # 컬렉션: process_knowledge (Etch 공정 원리/센서 의미/파라미터 영향)
│   ├── process_knowledge.jsonl
│   └── process_knowledge_vision.jsonl
└── _shared/               # 컬렉션에 속하지 않는 공용·메타 자료
    ├── golden_set.jsonl / golden_set_eval_results.json   # 검색 품질 평가
    ├── synonyms.json                                     # 쿼리 확장 동의어 사전
    ├── ADR-001-embedding-model.md / DATA_FINDINGS.md     # 의사결정/분석 기록
    └── embed_manifests/                                  # 임베딩 증분 매니페스트 (gitignore)
```

## 파이프라인
- 적재: `python -m src.agent_service.qdrant_ingest` (`INGEST_JOBS`가 컬렉션별 JSONL을 참조)
- OCR: `python -m src.agent_service.ocr_extract` (`error_manual/raw_manuals` → `error_manual/error_manual_ocr.jsonl`)
- 원클릭: `python -m src.agent_service.pipeline`
- 평가: `python -m src.agent_service.eval_golden_set` (`_shared/golden_set.jsonl` 기준)
