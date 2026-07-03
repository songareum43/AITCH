> ⚠️ **[DEPRECATED — 2026-07-03]** 이 문서는 5인 체제 기준 구버전입니다. **최신: `팀_RnR_정의서_v2.md`** (4인 체제 + Supervisor 이관). 이 문서 기준으로 작업하지 마세요.

# 능동형 제조 AI 플랫폼 v4 — 팀 R&R 및 주차별 개발 정의서

**프로젝트**: Etch FDC Trace 기반 능동형 제조 AI 플랫폼 (v4)
**팀 구성**: 총 5인 (PM/PO 1인 + Data Engineer 4인)

## 💡 조직 개편의 핵심: "2 vs 2 스쿼드(Squad) 체제"와 "Agent 분기 처리"

RAG와 Agent 업무를 2명이 함께 경험하고 싶어 하며, 이전 논의(R2R과 수동 조치의 분기 필요성)를 반영하여 팀을 2개의 스쿼드로 재편합니다.

1. **감지 스쿼드 (팀원 A, B)**: 데이터를 받아 예측하고 이상을 판별하여 Agent가 추천 판단을 내릴 수 있는 **"심각도 판단 지표(Context Score)"**를 제공합니다.
2. **조치 및 AI Agent 스쿼드 (팀원 C, D)**: 경보 발생 시 **동시에 병렬로 가동**되어 각각 R2R Agent와 Maintenance Agent로서의 리포트를 만들고, 이를 통합하여 최종 추천을 내리는 Multi-Agent 환경을 구축합니다.

---

## 1. 역할 분담 (R&R) 상세

### 👑 PM/PO & Product Engineer (사용자)
* **포지션**: 프로젝트 총괄 및 풀스택 아키텍트
* **전담 역할**:
  * 전체 JSON API Contract 및 장비 추상화 계층(EAL) 설계
  * 실시간 스트리밍 시뮬레이터(Kafka Producer) 개발 (CSV ➔ Kafka)
  * **ML 모델링 전담**: EDA → LightGBM/XGBoost/CatBoost/1D-CNN 앙상블 → Optuna 튜닝 → 실무형 Realistic Pipeline(RMSE 76.12) 확정 및 `.pkl` 모델 배포
  * 통합 API Gateway 및 대시보드(Streamlit) 프론트엔드 전담
  * **Supervisor Agent 통합 개발**: C와 D가 생성한 두 리포트를 취합하여 최종적으로 하나를 추천(Recommendation)하는 통합 로직(Fan-in) 구현
  * 엔지니어 승인 워크플로우(State Machine) 백엔드 개발
  * 통합 DB(PostgreSQL) 테이블 스키마 설계

---

### 🔍 [Squad 1] 감지 스쿼드 (Detection Squad)

#### 💻 팀원 A: MLOps Engineer (실시간 추론 파이프라인)
* **목표**: PM/PO가 완성한 앙상블 모델(.pkl)을 로드하여, 실시간 스트리밍 환경에서 웨이퍼 단위 추론 파이프라인을 구축·운영합니다.
* **E2E 스택**:
  * **Ingestion**: `fdc.raw` 토픽 Subscribe → Wafer 단위 버퍼링
  * **Processing**: Step별 Feature 추출(`s4_mean_C17`, `s6_mean_C12` 등) → 앙상블 모델 추론(C65 예측) → Autoencoder 기반 Drift Score 산출 → `fdc.prediction` 발행
  * **MLOps**: 모델 성능 저하 감지 시 '재학습 필요' 플래그 생성, 다중 챔버 병렬화(Multiprocessing), Dockerfile 컨테이너화
  * **Storage/Serving**: 예측 결과(C65, Drift Score, SHAP Top3)를 PostgreSQL에 적재하고 FastAPI 엔드포인트 오픈

#### 💻 팀원 B: Smart SPC Engineer (통계 제어 및 Context 스코어링)
* **목표**: 통계적 이상을 감지하고, Agent가 최적의 추천을 할 수 있도록 이상 심각도를 수치화(Scoring)하여 제공합니다.
* **E2E 스택**:
  * **Ingestion**: 원천 데이터와 A의 예측 데이터를 Subscribe
  * **Processing**: Nelson Rules 평가 및 TTTM(장비 간 편차) 연산. 위반의 심각도와 패턴을 분석하여 '추천 가중치(Context Score)'를 생성.
  * **Storage/Serving**: 경보 내역을 DB에 적재하고, 통합 이벤트를 단일 토픽으로 Publish (`fdc.alert`)

---

### 🤖 [Squad 2] 조치 및 AI Agent 스쿼드 (Action & Intelligence Squad)
*팀원 B가 쏜 단일 알람에 대해 팀원 C와 D가 **동시에 병렬로(Parallel)** 각자의 해결책을 도출합니다.*

#### 💻 팀원 C: R2R Copilot Agent Engineer (공정 보정 AI)
* **목표**: 발생한 이상에 대해 R2R 보정으로 해결하는 조치안(리포트) 구축
* **E2E 스택**:
  * **Ingestion**: 팀원 B가 쏜 `fdc.alert` 토픽을 **D와 동시에** Subscribe
  * **Processing**: 
    1. **R2R 엔진**: EWMA 알고리즘을 태워 레시피 보정값(예: 온도 -2도) 산출
    2. **RAG 검색**: FAISS에서 "과거 -2도 보정 시 수율 성공률" 데이터 검색
    3. **LLM Agent**: "레시피 보정을 권고합니다"라는 승인 리포트(Evidence Card) 생성
  * **Storage/Serving**: R2R 리포트를 DB에 적재하고 API 오픈

#### 💻 팀원 D: Maintenance Copilot Agent Engineer (설비 고장 조치 AI)
* **목표**: 발생한 이상에 대해 수동 정비 및 부품 교체 조치안(리포트) 구축
* **E2E 스택**:
  * **Ingestion**: 팀원 B가 쏜 `fdc.alert` 토픽을 **C와 동시에** Subscribe
  * **Processing**: 
    1. **RAG 검색**: 방대한 설비 매뉴얼(PDF/텍스트) 및 과거 O-ring 교체 등 하드웨어 수리 이력을 FAISS에서 딥 서치
    2. **LLM Agent**: 에러 코드 원인 분석 및 "엔지니어 출동 및 부품 교체를 권고합니다"라는 정비 승인 리포트 생성
  * **Storage/Serving**: Maintenance 리포트를 DB에 적재하고 API 오픈

---

## 2. 주차별(Phase) 타스크 매핑

> **현황**: PM/PO가 Phase 1(기획·인프라·ML 모델링)을 **1주차에 조기 완료**하였으며, 2주차(인프라 연동)까지 완료되었습니다. 팀원 A의 역할이 '모델링'에서 '실시간 추론 파이프라인(MLOps)'으로 전환되었습니다.

### 📅 Phase 1 (1~2주차): 기반 인프라 및 파이프라인 뼈대 — ✅ 완료
* **PM/PO**: Docker Compose 인프라 구축, Kafka 시뮬레이터 개발, **ML 모델링 조기 완료**(앙상블 + Optuna → RMSE 76.12), .pkl 모델 팀원 A에 전달, DB 스키마 설계
* **팀원 A**: 실시간 추론 파이프라인 착수 (Kafka Consumer → Wafer 버퍼링 → Feature 추출 → 모델 추론 → `fdc.prediction` 발행)
* **팀원 B**: Nelson Rule N1~N4 수학 연산 로직 구현
* **팀원 C, D**: FAISS Vector DB 셋업 및 데이터 임베딩 적재

### 📅 Phase 2 (3~4주차): 코어 비즈니스 로직 & 병렬 Agent 파이프라인
* **PM/PO**: FastAPI Gateway 뼈대 + Streamlit 대시보드 퍼블리싱 + **Supervisor Agent 뼈대 착수**
* **팀원 A**: DB Insert 완성, FastAPI 엔드포인트, 다중 챔버 병렬화, MLOps 재학습 플래그
* **팀원 B**: Nelson Rule N5~N8 + **(핵심) Context Score 산출 + 단일 `fdc.alert` Publish** + TTTM 고도화
* **팀원 C**: EWMA 보정값 산출 + `fdc.alert` 병렬 수신 + R2R LLM 프롬프트 구축
* **팀원 D**: RAG 검색 튜닝 + `fdc.alert` 병렬 수신 + 수리 가이드 LLM 프롬프트 구축

### 📅 Phase 3 (5~6주차): Supervisor 완성 & 실시간 라이브 전환
* **PM/PO**: **Supervisor Agent 로직 완성** + 상태머신(Pending/Approve/Reject) DB/API + 대시보드 추천 강조 렌더링 + Webhook 알림
* **팀원 A, B**: Dockerfile 컨테이너화 + 더미 JSON → 실시간 라이브 전환 + Latency 프로파일링
* **팀원 C, D**: JSON 포맷 강제 + Pending 플래그 삽입 + LLM 환각 제어 + 비동기(asyncio) 최적화 + E2E 테스트 + Dockerfile 컨테이너화

### 📅 Phase 4 (7~8주차): E2E 빅뱅 통합 & 데모
* **PM/PO**: Fault Injection 시뮬레이터 + UX/UI 폴리싱 + 데모 대본 + PPT 작성
* **팀원 A, B**: 장시간 스트리밍 OOM/타임아웃 디버깅 + Fault Injection 검증
* **팀원 C, D**: 병렬 Agent E2E 부하 테스트 + 엣지 케이스 LLM 예외 처리
* **전원**: Dry Run 리허설 반복, Code Freeze, 문서화
