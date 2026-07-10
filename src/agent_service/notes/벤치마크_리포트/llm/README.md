# LLM 생성 모델 비교 (2026-07-09)

gen_model 후보 3종 비교. 하네스 [`../../../compare_llm_models.py`](../../../compare_llm_models.py),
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

---

## 재대결 & 최종 확정 (2026-07-10) — **gen_model = qwen3:30b-a3b ✅**

판정 골든셋을 **3→12문항**(4지선다 4범주×3, 정답 라벨 자동채점)으로 확장하고, 워밍업으로 **로딩 지연 제외**해 qwen vs exaone 재대결. 리포트: [`llm_rematch_report.md`](llm_rematch_report.md).

| 항목 | qwen3:30b-a3b | exaone3.5:32b |
|---|---|---|
| **판정정확도(root_cause)** | **11/12 (0.92)** ✅ | 9/12 (0.75) |
| action enum 준수 | **1.00** | 0.83 (의역 "match network 정비") |
| 순수 지연(워밍업 후) | **1.8s** ✅ | 4.1s |
| JSON 유효율 | 1.00 | 1.00 |
| 한국어 리포트(자유텍스트) | 🔶 사고과정 누출(설정 이슈) | ✅ 깔끔 |
| RAG 인용 | 🔶 과잉(무관 C11) | ✅ 정확(2건) |

- qwen 오답 1: `judge_esc_multi`(다중챔버→공정조건이탈). exaone 오답 3: gasflow·reopen·multi 전부 "공정조건이탈"로 과판정(체계적 편향).
- **이전 "qwen 6배 느림"은 로딩 착시** — 워밍업 후 qwen(MoE 3B active)이 오히려 exaone보다 빠름(1.8s<4.1s).

### 결정 근거 (단일 1종)
- **판정정확도가 핵심 기능**(Supervisor 4지선다→조치 결정). qwen 2문항 우위 = 견고. 게다가 속도·enum준수도 우위.
- **qwen 리포트 영어누출은 본질적 약점 아님**: JSON 프롬프트(판정·RAG)는 전부 깨끗 → `format=json`이 강제. 자유텍스트에서만 사고과정이 num_predict를 소진. **`/no_think` + num_predict↑ + "사고과정 금지·한국어 리포트만" 프롬프트로 억제** → 리포트 에이전트에서 적용.
- 확정: **`params.yaml` D9 `gen_model: qwen3:30b-a3b`**. exaone은 리포트 품질 대안으로 보류(필요 시 리포트 전용 폴백 후보).

### 후속 (gen_model 확정 후)
1. ✅ 판정 골든셋 3→12 확장 + 재대결 완료 → **qwen3:30b-a3b 확정**, `params.yaml` D9 반영.
2. **리포트 에이전트에 사고과정 억제 적용** — 자유텍스트 리포트 생성 시 `/no_think` + `num_predict` 상향(≥1500) + "사고과정·서론 금지, 한국어 리포트만" 시스템 지시. (판정·RAG는 `format=json`이라 불요)
3. exaone은 **리포트 전용 폴백 후보**로 기록 보류(단일 운영 원칙상 채택 안 함).

## 원자료
- 재대결(2026-07-10): [`llm_rematch_report.md`](llm_rematch_report.md) · [`llm_rematch_results.json`](llm_rematch_results.json)
- 초기 3종(2026-07-09): `llm_qwen.md`/`.json`, `llm_gemma.md`/`.json`, `llm_exaone.md`/`.json`
- S3: `s3://aitch-agent-service/results/llm_*.{md,json}` · `llm_rematch.{md,json}`
