# LLM 생성 모델 비교 (2026-07-09)

gen_model 후보 3종 비교. 하네스 [`../../compare_llm_models.py`](../../compare_llm_models.py),
로컬 Ollama 서빙(g5.xlarge, A10G 24GB). 프롬프트 6개(4지선다 판정 3·한국어 리포트 2·RAG 근거요약 1).
think=false(추론모드 끔), num_predict=800, temp=0.15.

## 종합

| 항목 | qwen3-30b-a3b | gemma2-27b | exaone3.5-32b |
|---|---|---|---|
| 4지선다 정확도(root_cause·action) | **6/6 완벽** | 5/6 (enum 위반 1) | 5/6 (판정오류 1) |
| enum 준수 | ✅ | ❌ action을 root_cause에 | ✅ |
| 리포트 품질 | ❌ 영어 사고과정 누출 | ✅ 깔끔 | ✅✅ 최고 구조화(한국어 특화) |
| RAG 인용 정확도 | 과잉(무관 C11 포함) | ❌ 과소(0065 누락) | ✅✅ 정확(관련 2건) |
| 순수 지연(로드 제외) | ~28s (느림) | ~5s | ~5s |
| JSON 유효율 | 1.00 | 1.00 | 1.00 |

> 평균지연(qwen 34.8·gemma 16.4·exaone 51.4s)은 각 모델 첫 프롬프트의 모델 로딩(18~19GB→VRAM, 최대 279s)이 껴 부풀려짐 — 순수 지연은 위 표 참조.

## 4지선다 판정 상세

| 판정(정답) | qwen | gemma | exaone |
|---|---|---|---|
| RF매칭 고장(진짜 장비이상/정비+스크랩) | ✅✅ | root_cause enum위반 | ✅✅ |
| C48 드리프트(기준선 노후/실력치 재설정) | ✅✅ | ✅✅ | root_cause 오답(공정조건이탈) |
| C11 이탈(공정조건이탈/Recipe R2R) | ✅✅ | ✅✅ | ✅✅ |

## 결론 (미확정 — 아키텍처 결정 대기)

- **리포트·RAG 품질: exaone3.5 최고** (한국어 특화 — 엔지니어 산출물에 유리)
- **4지선다 판정: qwen3 완벽(6/6)**, but 리포트에 영어 사고과정 누출 + 6배 느림
- **gemma2**: enum 위반(HITL 상태머신 리스크)로 열세

### 열린 선택지
- **(A) dual-model**: 판정=qwen / 리포트=exaone. Supervisor·Agent가 별개 컴포넌트라 구조상 가능. 단 두 30B 동시(37GB)면 **g6e(48GB) 필요**.
- **(B) exaone 단일**: 단순·g5 가능. 판정 프롬프트 보강으로 4지선다 gap 축소, 오판은 HITL 게이트가 방어.

### 다음 단계
1. **판정 골든셋 3→10~15문항 확장** 후 qwen vs exaone 판정만 재대결 (표본 3개론 qwen 우위 견고성 불충분)
2. 우위 견고하면 (A) dual(g6e), 붙으면 (B) exaone 단일
3. 결정 후 `params.yaml` gen_model 확정

## 원자료
- `llm_qwen.md`/`.json`, `llm_gemma.md`/`.json`, `llm_exaone.md`/`.json` (프롬프트별 출력 덤프)
- S3: `s3://aitch-agent-service/results/llm_*.{md,json}`
