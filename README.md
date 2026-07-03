# AITCH (AI + ETCH) 🚀

> **"FDC가 감지하고, SPC/TTTM이 분석하며, R2R이 제안하고, AI Agent가 근거를 모아 엔지니어의 결정을 돕는다."**

**AITCH(에이치)**는 반도체 핵심 공정인 **Etch(식각) 공정**에 최첨단 **AI(Artificial Intelligence)**를 결합한 능동형 제조 AI 플랫폼입니다. 발음하기도 편한 '에이치(H)'는 **Human-in-the-Loop**의 철학을 담아, AI가 단독으로 위험한 제어를 내리는 것이 아니라 엔지니어에게 완벽한 데이터적 근거를 제공하는 자율형 운영 협업(Copilot) 시스템을 지향합니다.

---

## 🌟 프로젝트 개요

반도체 Etch 공정은 한 번의 플라즈마 이상이나 장비 파라미터 미세 드라이프트(Drift)만으로도 수천만 원에서 수억 원에 달하는 웨이퍼 전량 스크랩 리스크를 안고 있습니다. 기존에는 불량 발생 후 수 주가 지나서야 원인을 파악하거나, 챔버 예방정비(PM) 후 모델이 망가져 수동으로 재학습해야 하는 한계가 있었습니다.

**AITCH**는 이를 5대 통합 파이프라인으로 해결합니다:
1. **FDC 실시간 예측 (Pipeline A)**: Etch 챔버 1초 단위 센서 데이터를 집계하여 웨이퍼 불량 수치(C65) 실시간 예측 및 **SHAP Top-3 기여 인자** 산출
2. **이상 감지 및 Drift 모니터링 (Pipeline B)**: Autoencoder 기반 챔버 건전성 점수(Drift Score) 산출 및 PM 전후 분포 변화 모니터링
3. **Smart SPC 엔진 (Pipeline C)**: 통계적 관리 도구인 **Nelson Rules N1~N8 전수 검사** 및 동일 설비 내 챔버 간 편차(**TTTM**) 비교 분석
4. **R2R 능동 보정 제어 (Pipeline D)**: EWMA 필터 기반으로 레시피 보정 파라미터(예: RF Bias Power) 권고안 및 시뮬레이션 산출
5. **RAG 기반 AI Copilot Agent (Pipeline E)**: 이상 알람 발생 시 4종 지식베이스(수리 매뉴얼, 과거 사례, 레시피 이력, 공정 지식)를 RAG로 즉시 검색하여 **Evidence Card(근거 카드)**가 첨부된 엔지니어 승인용 리포트 자동 생성

---

## 🏗️ 5-Layer 시스템 아키텍처

```
[Etch FDC Trace Data (CSV)]
           │
           ▼ (실시간 스트리밍 모사)
┌────────────────────────────────────────────────────────┐
│ Layer 1: Data Ingestion (Kafka 6개 토픽 / PostgreSQL)   │
└───────────────────────────┬────────────────────────────┘
                            │
            ┌───────────────┴───────────────┐
            ▼                               ▼
┌───────────────────────┐       ┌───────────────────────┐
│ Layer 2: Prediction   │       │ Layer 3: Smart SPC    │
│ (팀원 A: MLOps 추론)    │       │ (팀원 B: Nelson/TTTM) │
│ • LightGBM + SHAP     │       │ • Nelson Rules N1~N8  │
│ • Autoencoder Drift   │       │ • Context Score 산출  │
└───────────┬───────────┘       └───────────┬───────────┘
            │                               │
            └───────────────┬───────────────┘
                            ▼ fdc.alert (단일 토픽 병렬 발송)
            ┌───────────────┴───────────────┐
            ▼                               ▼
┌───────────────────────┐       ┌───────────────────────┐
│ Layer 4: R2R Agent    │       │ Layer 5: Manual Agent │
│ (팀원 C: R2R Copilot)  │       │ (팀원 D: 수리 Copilot) │
│ • EWMA 레시피 보정    │       │ • 에러 매뉴얼 RAG     │
│ • RAG 과거 사례 매칭  │       │ • 정비 가이드 LLM     │
└───────────┬───────────┘       └───────────┬───────────┘
            │                               │
            └───────────────┬───────────────┘
                            ▼
┌────────────────────────────────────────────────────────┐
│ Supervisor Agent (PM/PO) — Fan-in 통합                 │
│ • C조(보정)와 D조(정비) 리포트 병합 및 최종 추천 산출  │
└───────────────────────────┬────────────────────────────┘
                            ▼
┌────────────────────────────────────────────────────────┐
│ Streamlit Dashboard (Human-in-the-Loop Approval Gate)  │
│ • 엔지니어 최종 [승인] / [반려] 상태머신 및 DB 이력 축적 │
└────────────────────────────────────────────────────────┘
```

---

## 🚀 5분 퀵스타트 (온보딩 가이드)

### 1. 레포지토리 클론 및 환경 설정
```bash
git clone https://github.com/<organization>/AITCH.git
cd AITCH

# Python 가상환경 생성 (Python 3.10+ 권장)
python -m venv .venv

# Windows
.venv\Scripts\activate
# Mac/Linux
source .venv/bin/activate

# 의존성 패키지 설치
pip install -r requirements.txt

# 환경변수 파일 생성
cp docs/.env.example .env
# .env 파일을 열어 LLM API Key 및 DB 설정 입력
```

### 2. 로컬 공용 인프라 기동 (Docker Compose)
```bash
docker compose up -d
```
| 서비스 | 접속 URL | ID / 비밀번호 | 용도 |
|---|---|---|---|
| **Kafka Broker** | `localhost:9092` | - | 메시지 스트리밍 |
| **Kafka UI** | http://localhost:8080 | - | 토픽 모니터링 |
| **PostgreSQL** | `localhost:5432` | `fdc_admin` / `fdc_pass_2026` | 통합 데이터베이스 (`fdc_platform`) |

> 💡 **참고**: 컨테이너 기동 시 `db/init.sql`이 자동 실행되어 6개 핵심 테이블을 생성합니다.

### 3. FDC 실시간 시뮬레이터 구동
정적 CSV(`train_data.csv`) 데이터를 읽어 실시간 공정처럼 Kafka(`fdc.raw`)로 쏩니다.
```bash
# 기본 모드 (0.1초 간격 전송)
python -m src.simulator.kafka_producer

# 테스트용 (빠르게 100건만 전송)
python -m src.simulator.kafka_producer --delay 0 --limit 100
```

### 4. 스쿼드별 파이프라인 구동
```bash
# 팀원 A: 실시간 MLOps 추론 파이프라인 (예측 + Drift Score 산출)
python -m src.agent_a_mlops.consumer

# 팀원 B: Smart SPC & Context Scoring (본인 파트 개발 후 구동)
# 팀원 C: R2R Copilot Agent (본인 파트 개발 후 구동)
# 팀원 D: Maintenance Copilot Agent (본인 파트 개발 후 구동)
```

---

## 📂 저장소 디렉토리 구조

```
AITCH/
├── 📂 docs/               ★ [팀원 필수 참조] 마스터 기획서 및 명세서 모음
│   ├── 능동형_제조_AI_플랫폼_기획서_v4.2.md
│   ├── API_Contract_명세서.md
│   ├── 팀_RnR_정의서.md
│   ├── 8주차_스케줄.md
│   ├── 8주차_스케줄_스쿼드별.md
│   └── 일일_스케줄.md
│
├── 📂 src/                ★ [소스 코드 작업 공간]
│   ├── simulator/         # Kafka 실시간 FDC 데이터 발사기
│   ├── agent_a_mlops/     # [팀원 A] 실시간 ML 추론 Consumer
│   ├── agent_b_spc/       # [팀원 B] Smart SPC Nelson Engine
│   ├── agent_c_r2r/       # [팀원 C] R2R EWMA & RAG Agent
│   └── agent_d_manual/    # [팀원 D] 수리 매뉴얼 RAG Agent
│
├── 📂 models/             ★ [가중치] 실무형 앙상블 파이프라인 (24개 .joblib/.pth)
├── 📂 Data/               ★ [데이터셋] Etch FDC Trace CSV
├── 📂 db/                 ★ [스키마] PostgreSQL 초기화 SQL
│
├── 📂 experiments/        # ML 탐색/Ablation/Optuna 실험 스크립트 아카이브
├── 📂 references/         # SK하이닉스 공정 참고 문헌 및 발표 슬라이드 보관함
│
├── .coderabbit.yaml       # CodeRabbit 자동 코드 리뷰 지침
├── CLAUDE.md              # ★ [프로젝트 헌법] 불변 원칙 및 AI 리뷰 판단 기준
├── docker-compose.yml     # Kafka + DB 인프라 구성
├── requirements.txt       # Python 패키지 목록
└── README.md              # 프로젝트 가이드
```

---

## 🤖 AI 자동 코드 리뷰 및 SDD 협업 체계

AITCH는 5인의 병렬 개발 시 발생할 수 있는 스키마 파편화와 아키텍처 드리프트를 방지하기 위해 **2중 AI 코드 리뷰 시스템**을 작동합니다.

1. **`CLAUDE.md` (프로젝트 헌법)**:
   - Human-in-the-Loop 필수 (직접 제어 금지)
   - `fdc.alert` 단일 토픽 병렬 구독 원칙
   - 데이터 누수(Leakage) 완전 차단
   - Kafka/DB JSON Contract 엄수
2. **자동 PR 코드 리뷰 봇**:
   - **CodeRabbit (Free Tier)**: 모든 PR 생성 시 문법 버그, 예외 처리 누락, 일반 코드 위생 검사
   - **Claude GitHub Actions (`.github/workflows/claude-review.yml`)**: 핵심 코드(`src/`, `db/`) 변경 시 `CLAUDE.md` 헌법 위반 여부 및 스키마 일치성 집중 검토
3. **모델 버전 관리 (`models/CHANGELOG.md`)**:
   - PM/PO가 제작한 실무형 앙상블 가중치(`v1`, RMSE 76.12) 이력 관리 및 추후 팀원별 파생 산출물(FAISS 인덱스 등) 추적

> 📌 **팀원 개발 컨벤션**: `main` 브랜치 직접 Push는 금지되며, 반드시 `feat/*` 브랜치에서 PR(`Pull Request`) 생성 후 AI 리뷰 봇과 조장의 검토를 통과해야 머지할 수 있습니다.

---

## 👑 팀 스쿼드 및 R&R 분담

AITCH는 총 5인의 팀원이 **스쿼드(Squad)** 체제로 병렬 협업합니다. 상세 내용은 `docs/팀_RnR_정의서.md`를 참고하세요.

- **👑 PM/PO (1인)**: 아키텍처 설계, 실시간 시뮬레이터 개발, **ML 앙상블 모델링 조기 완료(.pkl 배포)**, Supervisor Agent(C+D 통합), 대시보드 및 승인 상태머신 백엔드 전담
- **🛡️ 감지 스쿼드 (조 1)**:
  - **💻 팀원 A (MLOps Engineer)**: 사전 학습된 `.pkl` 모델을 로드하여 Kafka 스트리밍 기반 실시간 추론 파이프라인 구축 및 DB 적재
  - **💻 팀원 B (Smart SPC Engineer)**: Nelson Rules N1~N8 구현, TTTM 비교 및 이상 심각도(**Context Score**) 수치화 후 `fdc.alert` 단일 발행
- **🤖 조치 Agent 스쿼드 (조 2)**:
  - **💻 팀원 C (R2R Agent Engineer)**: EWMA 보정값 산출 + FAISS RAG(과거 이력) 매칭 기반 LLM 레시피 보정 권고 리포트 생성
  - **💻 팀원 D (Maintenance Agent Engineer)**: OCR 매뉴얼 청킹 + FAISS RAG 매칭 기반 LLM 장비 수리 가이드 권고 리포트 생성

---

## 🏆 기여 및 라이선스

본 프로젝트는 SK HYNIX · T ACADEMY ASAC 과정을 통해 개발되었습니다.
