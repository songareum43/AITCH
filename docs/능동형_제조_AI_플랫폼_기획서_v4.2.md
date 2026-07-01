# 능동형 제조 AI 플랫폼 기획서 v4.2

## Etch FDC Trace 기반 불량 예측 · Smart SPC 이상 감지 · R2R 능동 제어 · RAG 기반 AI Agent 의사결정 지원 통합 플랫폼

**ASAC · SK HYNIX · T ACADEMY**

**SK하이닉스 / 이주학 TL**

**2026. 07 · Ver 4.0**

---

> **"FDC가 감지하고, SPC/TTTM이 분석하며, R2R이 제안하고, AI Agent가 근거를 모아 엔지니어의 결정을 돕는다."**

---

## 목차

1. [I. 프로젝트 개요](#i-프로젝트-개요)
   - 프로젝트 주제명
   - 프로젝트 수행 배경 (3대 Problem)
   - 프로젝트 목표 및 수행 내용 (5대 Pipeline)
   - 데이터 환경 및 요구 사항
   - 활용 데이터 형태
2. [II. 상세 구현](#ii-상세-구현)
   - 전체 아키텍처 (5-Layer Stack)
   - Equipment Abstraction Layer — 다중 장비 어댑터
   - Smart SPC 엔진 상세
   - APC/R2R Closed Loop 상세
   - RAG 기반 Manufacturing Knowledge Layer
   - AI Agent Decision Support Layer
   - JSON Event Contract v4
3. [III. MVP Scope · 로드맵 · 정리](#iii-mvp-scope--로드맵--정리)
   - 구현 범위 (Must / Should → 즉시 구현 / Could → 확장)
   - 8주 실행 계획
   - 기대 효과 및 비즈니스 임팩트
   - Success Metrics
   - Risk & Assumptions
   - Competitive Differentiation

---

# I. 프로젝트 개요

## 1. 프로젝트 주제명

**Etch 공정 이상 대응을 위한 RAG 기반 제조 AI Agent 플랫폼**

> **Agentic Manufacturing Copilot for Etch FDC-SPC-R2R Operations**

반도체 Etch 공정의 FDC Trace 데이터를 기반으로 C65 불량을 예측하고, SPC/TTTM으로 이상 원인을 분석하며, EWMA R2R Controller가 Recipe 보정안을 산출한다. 이후 RAG 기반 AI Agent가 과거 유사 사례·공정 매뉴얼·Recipe 변경 이력을 검색하여 엔지니어 승인용 근거 리포트를 생성하는 **Human-in-the-Loop 제조 AI 플랫폼**을 구축한다.

v3가 "감지하고, 분석하고, 제어하는" ML 파이프라인 중심이었다면, v4는 **"이상 이벤트를 해석하고, 근거를 수집하고, 조치안을 작성하고, 엔지니어 승인까지 연결하는 지능형 운영 계층"**을 추가한 완전한 제조 AI 플랫폼을 목표로 한다.

---

## 2. 프로젝트 수행 배경 — 3대 구조적 Problem

### PROBLEM 01 · ATTACK 지속 — Inline 공정 중 불량 Attack 누적

Wafer Inline 공정은 약 **4개월**이 소요된다. Etch 공정에서 CD(Critical Dimension) 불량이나 Profile 이상이 발생하더라도 Fab-Out까지 추가로 약 **2개월**이 경과되며, 이 기간 동안 원인 Chamber가 방치되어 동일 불량이 연쇄 확산된다. 업계 분석에 따르면, 40k WSPM급 Fab에서 단일 미감지 Excursion이 발생할 경우 **$1M 이상의 WIP 손실**이 단일 이벤트로 발생하며, Excursion 해소 시간을 60일에서 30일로 단축하면 연간 약 **$37M(약 500억 원)**의 매출 손실을 방지할 수 있다 (Industry Analysis, 2023–2025). 특히 3nm 이하 선단 공정에서는 Wafer 단가가 **$15,000~$22,000** 수준까지 상승하여, 불량 Excursion의 재무적 리스크가 기하급수적으로 커지고 있다.

> "The bottleneck is not just the defect itself, but decision latency — the time taken by engineers to identify the root cause." — Industry Analysis, 2024

Etch 공정은 특히 위험하다. Plasma로 패턴을 한 번 잘못 깎으면, 그 Wafer는 되돌릴 수 없다. 그리고 그 사실을 아는 건 수 주에서 수 개월 뒤다. 특히 Chamber가 다수(6대 이상)로 늘어나면, 동일 Recipe로 운영하더라도 Chamber 간 편차가 불량의 또 다른 축이 된다.

### PROBLEM 02 · DATA DRIFT — PM 이후 예측 모델 성능 열화

Fab-Out 이전 장비에서 초 단위로 측정되는 FDC Trace로 불량을 예측할 수 있게 되었으나, Chamber 예방정비(PM, Chamber Cleaning + Part 교체) 이후 센서 분포가 틀어지며 모델 성능이 급격히 열화되는 치명적 문제가 발생한다. Etch의 경우 Chamber Wall 상태, Focus Ring 마모, Showerhead 막힘 등이 PM 전후로 RF Impedance, DC Bias, Gas Flow 패턴을 크게 변화시킨다. PM 주기는 통상 3~4개월로, 20대 Chamber 기준 연간 60~80회의 수동 재학습이 필요하다. AI PoC의 70% 이상이 파일럿 단계에서 정체되는 이유이기도 하다 (Intel Rao Desineni, 2025).

### PROBLEM 03 · EQUIPMENT SILOS — Chamber 간 단절과 공정 수평 확장의 부재

현재 FDC 시스템은 Chamber별로 독립 운영된다. 단일 Etch Chamber의 센서 데이터는 그 Chamber 안에서만 의미를 가질 뿐, 같은 Equipment(설비) 내 다른 Chamber와의 편차를 추적할 수 없다. 또한 이상 발생 시 과거 유사 사례 검색이나 공정 매뉴얼 참조가 수동으로 이루어지며, 엔지니어의 경험과 기억에 의존한다. Chamber 간 편차를 분석하고, Fleet 수준에서 공정 안정성을 통계적으로 모니터링하며, **과거 지식을 자동으로 검색·활용하는 지능형 운영 플랫폼**이 필요하다.

| Problem | 핵심 질문 | v3 대응 | v4 대응 |
|---------|-----------|---------|---------|
| **P01** Attack | "Etch 불량을 얼마나 빨리 알 수 있는가?" | Pipeline A + SPC 조기 경보 | Pipeline A + **SPC 조기 경보** + **Agent 기반 즉시 대응 Brief** |
| **P02** Drift | "Chamber PM 이후 모델이 무너지면 어떻게 하는가?" | Pipeline B + SPC 패턴 감지 + APC 자동 보정 | Pipeline B + **SPC 패턴 감지** + **APC 보정** + **RAG 과거 PM 사례 검색** |
| **P03** Silos | "Chamber A의 이상이 Chamber B에 어떤 영향을 주는가?" | Pipeline C (Smart SPC) + Pipeline D (APC/R2R) | Pipeline C + D + **Pipeline E (AI Agent + RAG 통합 의사결정 지원)** |

---

## 3. 프로젝트 목표 및 수행 내용 — 5대 Pipeline

실제 반도체 Etch 공정의 Sensor Data를 분석하여, **감지(FDC) → 분석(SPC/TTTM) → 제어(APC/R2R) → 추론(RAG+Agent) → 학습(CT)** 의 완전한 Human-in-the-Loop Closed Loop를 구현한다.

### Pipeline A · Wafer 단위 — 불량 칩 개수(C65) 정밀 예측

- WF(C64) 단위로 Etch 챔버에서 나온 FDC Trace data를 집약한 Feature 기반 회귀
- 공정 Step(C7)별 통계·추세 파생 변수 설계 — 특히 RF Power/Reflect, DC Bias, Chamber Pressure 등 Output Parameter의 Step 내 안정성 변화 추적
- **LightGBM + SHAP** 기반 메인 VM 모델 (설명 가능성 우선)
- SHAP 기반 Top-3 불량 기여 인자 산출 — 특정 Nelson Rule 위반 시 해당 센서를 SHAP Top-3에 자동 포함

### Pipeline B · Chamber 단위 — Chamber 건전성·이상 감지

- Chamber(C14) 단위 시계열 기반 건전성 추적 — RF Impedance 추세, Gas Flow Consistency, DC Bias Drift
- PM(Chamber Cleaning + Part 교체) 전·후 분포 변화로 Drift 조기 탐지
- Autoencoder 또는 통계 기반 Outlier/Anomaly Score 산출 및 경고
- **TTTM(Tool-to-Tool Matching)**: 동일 설비 내 기준 Chamber 대비 센서 Scale 차이 계산

### Pipeline C · Smart SPC Engine

- **Nelson Rules 자동 감지**: N1~N8 전체를 모든 Chamber 센서와 예측값에 대해 실시간 평가
- **TTTM 비교 분석**: 동일 설비(Equipment) 내 Chamber 간 편차 분석
- **Hybrid Architecture**: Tier 1 — Classical SPC (Nelson Rules, Audit Trail) / Tier 2 — AI/ML (Autoencoder sub-sigma drift)

### Pipeline D · R2R Compensation Controller

- **Feedback Control**: Pipeline B의 Drift 감지 → Pipeline C의 SPC 분석 → EWMA Filter 기반 Recipe 보정값 산출
- **Virtual Metrology**: FDC Trace로 Post-Etch CD를 예측, 물리적 Metrology 없이 Wafer-to-Wafer 제어
- **Human-in-the-Loop Gate**: Recipe 변경은 AI Agent가 권고 → 엔지니어 승인 → 실행
- R2R 보정 시뮬레이션 — 보정안 적용 시 예상 결과 추정

### Pipeline E · RAG 기반 AI Agent Decision Support *(v4 신규)*

- **이벤트 기반 자동 분석**: SPC/R2R/Drift 이벤트 발생 시 AI Agent가 자동으로 컨텍스트 수집 및 분석
- **RAG 기반 근거 검색**: 4종 지식베이스(Error Manual / Historical Case / Recipe Change Log / Process Knowledge)에서 유사 사례 자동 검색
- **Evidence Card 기반 근거 제시**: 검색 결과를 구조화된 형태로 엔지니어에게 제공
- **승인용 Brief 자동 생성**: 원인 후보, 과거 사례, 위험도, 추천 조치를 요약한 Approval Report 생성
- **CT 재학습 필요성 판단 보조**: Drift, 검증 성능, 불량 데이터 기반 재학습 Trigger 제안

### 전체 Human-in-the-Loop Closed Loop 흐름

```
Etch FDC 센서 데이터 → Pipeline A (C65 예측 + SHAP)
         ↓
   Pipeline B (Drift/Outlier 감지 + TTTM)
         ↓
   Pipeline C (Nelson Rules + TTTM 비교)
         ↓
   Pipeline D (EWMA R2R 보정값 산출)
         ↓
   Pipeline E (AI Agent)
     ├─ RAG: 과거 유사 Case 검색
     ├─ RAG: Error Manual 검색
     ├─ RAG: Recipe Change Log 검색
     ├─ Evidence Card 생성
     └─ 승인용 Brief 생성
         ↓
   엔지니어 승인 → Recipe 조정 → Chamber 반영
         ↓
   CT 재학습 → MLflow 모델 버전 갱신 → Pipeline A/B에 새 모델 반영
```

---

## 4. 데이터 분석을 위한 환경 및 요구 사항

### Data Engineering

- **Kafka** 스트리밍 모사 — 정적 CSV를 multi-topic으로 발행
- **Airflow** 스케줄링 — 전처리, 학습, SPC 배치, APC 피드백 루프 오케스트레이션
- **PostgreSQL / TimescaleDB** — 시계열 SPC 데이터 마트, Wafer/Chamber/SPC/APC/Agent Mart

### ML & MLOps

- **LightGBM** — Pipeline A 예측 모델 (SHAP 설명성 우수)
- **Autoencoder (PyTorch)** — Pipeline B 이상 탐지, Pipeline C sub-sigma drift
- **Optuna** — 하이퍼파라미터 최적화
- **MLflow** — 실험 추적, 모델 버전 관리

### Smart SPC

- **Nelson Rules Engine** — Python Custom 구현 (N1~N8 전체)
- **TTTM 비교 분석** — 기준 Chamber 대비 센서 Scale 차이 계산

### R2R Controller

- **EWMA Controller** — Recipe 보정 필터
- **R2R Simulation** — 보정안 적용 시 예상 결과 추정

### RAG & AI Agent *(v4 신규)*

- **FAISS** — Vector DB (유사 Case/Manual 임베딩 검색)
- **LangGraph** 또는 **LlamaIndex** — Tool-Using Agent 프레임워크
- **FastAPI** — Agent Tool API 서빙

### Product Engineering

- **FastAPI** — 추론 + SPC + APC + Agent 통합 API 서빙
- **Docker Compose** — E2E Demo 환경
- **Streamlit** — 통합 대시보드 (FDC Predict + SPC Chart + Nelson Rules Viewer + APC Control Panel + Agent Report)

---

## 5. 활용되는 데이터 형태

### Input · 원천 데이터

- SK하이닉스 현장 CSV — train_data.csv (11,939 WF / 123,614 Row), valid_X / test_X (각 1,990 WF)
- Etch 공정 FDC Trace: 1차원 시계열 센서 데이터 (C6: Chamber ID, C7: Step, C14: Equipment ID, C33: PM Flag 등)

### Output · Data Mart 구성

| Mart | Pipeline | 내용 |
|------|----------|------|
| **Wafer Mart** | A | C64 기준 예측 모델 학습용 정제 데이터, SHAP 원인 분석 결과 포함 |
| **Chamber Mart** | B | C14 기준 시계열 Chamber 열화·PM 추적, Drift Score, TTTM 비교 결과 |
| **SPC Mart** | C | Nelson Rule 평가 결과, TTTM 비교 결과, SPC Alert 이력 |
| **APC Log** | D | Recipe 변경 이력, 보정 파라미터, 승인자, VM 예측 vs 실제 비교 |
| **Agent Mart** *(v4 신규)* | E | Agent 분석 리포트, RAG Evidence Cards, 승인/반려 이력, CT 권고 이력 |

---

# II. 상세 구현

## 1. 전체 아키텍처 — 5-Layer Stack

```
┌─────────────────────────────────────────────────────────────────┐
│               LAYER 5: DECISION SUPPORT (AI Agent + RAG)         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐   │
│  │ Event        │  │ Root Cause   │  │ RAG Retrieval        │   │
│  │ Interpreter  │  │ Analysis     │  │ Agent                │   │
│  │ Agent        │  │ Agent        │  │ (4종 Knowledge DB)   │   │
│  └──────┬───────┘  └──────┬───────┘  └──────────┬───────────┘   │
│         └─────────────────┼─────────────────────┘               │
│                           ▼                                      │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐   │
│  │ R2R Review   │  │ Report       │  │ CT Decision          │   │
│  │ Agent        │  │ Agent        │  │ Agent                │   │
│  └──────┬───────┘  └──────┬───────┘  └──────────┬───────────┘   │
│         └─────────────────┼─────────────────────┘               │
│                           ▼                                      │
│          ┌──────────────────────────────────┐                    │
│          │  Approval Gate (Human-in-the-Loop)│                   │
│          └──────────────────────────────────┘                    │
├─────────────────────────────────────────────────────────────────┤
│                   LAYER 4: CONTROL (R2R)                         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐   │
│  │ Feedback Ctrl│  │ R2R          │  │ Virtual Metrology    │   │
│  │ (EWMA: RF,   │  │ Simulation   │  │ (Post-Etch CD 예측)  │   │
│  │  Pressure)   │  │              │  │                      │   │
│  └──────┬───────┘  └──────┬───────┘  └──────────┬───────────┘   │
│         └─────────────────┼─────────────────────┘               │
├─────────────────────────────────────────────────────────────────┤
│                   LAYER 3: ANALYZE (Smart SPC)                   │
│  ┌──────────────┐  ┌──────────────────────────────────────┐     │
│  │ Nelson Rules │  │ TTTM Comparison                      │     │
│  │ Engine (N1~8)│  │ (Chamber Matching within Equipment)  │     │
│  └──────┬───────┘  └──────────────────┬───────────────────┘     │
│         └─────────────────┼─────────────────────┘               │
│                           ▼                                      │
│          SPC Alert Context Scoring → Parallel Layer 4 + 5        │
├─────────────────────────────────────────────────────────────────┤
│                   LAYER 2: PREDICT (FDC)                         │
│  ┌──────────────────────┐    ┌──────────────────────────┐       │
│  │ Pipeline A: Wafer    │    │ Pipeline B: Chamber      │       │
│  │ C65 Regression       │    │ Anomaly + Drift Detection│       │
│  │ LightGBM + SHAP      │    │ Autoencoder + Drift Score│       │
│  └──────────┬───────────┘    └───────────┬──────────────┘       │
│             └────────────┬──────────────┘                       │
│                          ▼                                       │
│                   SHAP XAI + Drift Score → Layer 3               │
├─────────────────────────────────────────────────────────────────┤
│                   LAYER 1: DATA                                  │
│  ┌──────────┐  ┌──────────┐  ┌──────────────┐  ┌────────────┐  │
│  │ Kafka    │  │ Airflow  │  │ Equipment    │  │ Vector DB  │  │
│  │ Streaming│  │ Scheduler│  │ Abstraction  │  │ (FAISS)    │  │
│  │ (6 Topic)│  │          │  │ Layer (EAL)  │  │            │  │
│  └────┬─────┘  └────┬─────┘  └──────────────┘  └────────────┘  │
│       └──────────────┼──────────────────────────────┘            │
│                      ▼                                           │
│  ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ ┌──────────────┐  │
│  │Wafer   │ │Chamber │ │SPC     │ │APC     │ │Agent         │  │
│  │Mart    │ │Mart    │ │Mart    │ │Log     │ │Mart          │  │
│  └────────┘ └────────┘ └────────┘ └────────┘ └──────────────┘  │
│                     (PostgreSQL / TimescaleDB)                   │
└─────────────────────────────────────────────────────────────────┘
```

### Layer 간 데이터 흐름

| From → To | 데이터 | 트리거 |
|-----------|--------|--------|
| Layer 1 → Layer 2 | 정제된 WF/Chamber Feature | Kafka Consumer (실시간) / Airflow Batch |
| Layer 2 → Layer 3 | C65 예측값 + SHAP + Drift Score + Anomaly Score | 매 Wafer 처리 완료 시 |
| Layer 3 → Layer 4 | Nelson Rule 위반 Alert + TTTM Gap | Rule 위반 즉시 / TTTM Score > 2.0 |
| Layer 3 → Layer 5 | SPC/Drift/Outlier 이벤트 전체 Context | 이벤트 발생 즉시 |
| Layer 4 → Layer 5 | R2R 보정안 (CompensationRecommended) | 보정값 산출 시 |
| Layer 5 → 엔지니어 | Approval Brief (Evidence Cards + 추천 조치) | Agent Report 생성 완료 시 |
| 엔지니어 → Chamber | Recipe 보정 적용 | 승인 완료 시 |
| Layer 5 → Layer 2 | CT 재학습 Trigger | Drift threshold 초과 시 |

---

## 2. Equipment Abstraction Layer (EAL) — 다중 Chamber·공정 어댑터

### 설계 원칙

Applied Materials의 AppliedTwin™ Golden Chamber Model과 Siemens의 Digital Thread 접근법에서 영감을 받은 패턴. 각 Chamber/공정 유형의 특수성을 추상화 계층으로 격리하여, 새로운 Chamber가 추가되어도 Pipeline A~E의 핵심 로직을 수정하지 않고 Schema 등록만으로 통합 가능하게 한다.

### Equipment Schema Registry

```
equipment_schema/
├── etch/
│   ├── equipment_01/           # 설비 1 (Chamber 그룹)
│   │   ├── sensors.yaml        # RF Power(Vpp/Vdc), Pressure, Gas Flow, DC Bias
│   │   ├── pm_config.yaml      # PM 주기 4개월, Seasoning 24h
│   │   └── apc_params.yaml     # EWMA λ=0.3 (보수적)
│   └── equipment_02/           # 설비 2
│       ├── sensors.yaml        # 동일 센서, RF Impedance Baseline 높음
│       ├── pm_config.yaml      # PM 주기 3개월, Seasoning 48h
│       └── apc_params.yaml     # EWMA λ=0.6 (적응적)
├── nelson_config.yaml          # 공통 Nelson Rule 민감도
└── spc_config.yaml             # 설비별 Control Limit 정의
```

### Equipment Adapter Interface

```python
class EtchChamberAdapter(ABC):
    """모든 Etch Chamber가 구현하는 표준 인터페이스"""

    chamber_id: str               # "E14_1", "E14_2", ...
    equipment_type: str = "ETCH"

    # --- Pipeline A/B 용 ---
    @abstractmethod
    def extract_features(self, trace: TraceData) -> WaferFeatures:
        """Raw Etch Trace → 집약 Feature"""
        ...

    @abstractmethod
    def get_sensor_metadata(self) -> List[SensorMeta]:
        """RF Power(Vpp, Vdc), Chamber Pressure, Gas Flow, DC Bias 등"""
        ...

    # --- Pipeline C 용 ---
    @abstractmethod
    def get_spc_config(self) -> SPCConfig:
        """Etch 핵심 SPC: CD Uniformity Cpk, TTTM 기준 등"""
        ...

    # --- Pipeline D 용 ---
    @abstractmethod
    def get_controllable_params(self) -> List[ControlParam]:
        """제어 가능한 Etch Recipe 파라미터"""
        ...

    @abstractmethod
    def compute_recipe_offset(
        self, spc_alert: SPCAlert, vm_prediction: VMPrediction
    ) -> RecipeOffset:
        """SPC 위반 + VM 예측 → Etch Recipe 보정값 (EWMA Filter 적용)"""
        ...
```

---

## 3. Smart SPC Engine 상세

### 3-1. Nelson Rules Engine — Etch 특화

8개 Nelson Rule(N1~N8)을 Etch Chamber의 모든 센서(Output Parameter) 및 C65 예측값에 대해 실시간 평가.

| Rule | 조건 | Etch 적용 예 | 심각도 |
|------|------|-------------|--------|
| **N1** | 1점 ±3σ 초과 | RF Power 급락 (Arc 발생 가능성), Chamber Pressure 급등 (Leak 의심) | Critical |
| **N2** | 9점 연속 동일 방향 | Chamber Wall 증착 누적으로 인한 지속적 Impedance 변화 | Warning |
| **N3** | 6점 연속 증감 | Focus Ring 마모에 따른 DC Bias 점진적 상승 | Warning |
| **N4** | 14점 연속 증감 반복 | RF Matching Network Oscillation, 온도 제어기 Hunting | Warning |
| **N5** | 2/3점 ±2σ 초과 | PM 직후 Chamber Seasoning 불충분, Gas MFC Calibration Shift | Warning |
| **N6** | 4/5점 ±1σ 초과 | Chamber Aging 초기 — Showerhead 막힘, ESC 표면 열화 시작 | Info |
| **N7** | 15점 ±1σ 이내 | Chamber Mismatch — 여러 Chamber가 동일 Recipe인데 정상 범위가 서로 다름 | Info |
| **N8** | 8점 ±1σ 밖 | Chamber 간 불균일 — 두 Population(양호/불량 Chamber) 혼재 | Warning |

**구현**: Sliding Window에 대해 Stateless Rule Evaluator. 위반 시 `{chamber_id, sensor_id, rule_id, severity, timestamp, current_value, control_limits}` 형식으로 SPC Mart에 저장하고, 동시에 Pipeline E(AI Agent)에 이벤트 전파.

### 3-2. TTTM (Tool-to-Tool Matching) 비교 분석

동일 설비 내 기준 Chamber 대비 다른 Chamber들의 센서 평균/분산 Scale 차이를 계산. 불량 wafer 그룹에서 차이가 더 크게 나타나는 패턴을 식별.

```
TTTM Score = Σ |sensor_mean(Chamber_X) - sensor_mean(Reference)| / σ_reference

Threshold: TTTM Score > 2.0 → Warning, > 3.0 → Critical
```

> **참고**: Cp/Cpk(공정능력지수) 산출은 USL/LSL 사양 한계가 데이터에 포함되어 있지 않아 현 데이터셋으로는 한계가 있으므로 MVP 범위에서 제외한다. 향후 실제 Fab 연동 시 Spec Limit이 확보되면 추가 구현 가능하다.

### 3-3. Hybrid Architecture: Classical + AI SPC

```
Tier 1 (Classical SPC)              Tier 2 (AI/ML SPC)
─────────────────────               ─────────────────────
• Nelson Rules N1~N8                • Autoencoder Reconstruction Error
• TTTM Chamber Matching             • Sub-Sigma Drift Detection
• Shewhart Control Charts           • SHAP으로 Rule 위반 원인 설명
• Audit Trail                       • Pre-Rule Alert (AI 선제 감지)
```

---

## 4. R2R Compensation Controller 상세

### 4-1. Feedback Control (R2R)

Pipeline B의 Drift Score + Pipeline C의 Nelson Rule 위반 → Etch Recipe 파라미터 보정.

```
Recipe_new = Recipe_current + EWMA_Filter(Offset)

주요 제어 대상 (MVP: RF Bias Power 1개 파라미터):
- RF Bias Power → CD, Profile에 직접 영향

Offset = f( nelson_rule_severity, tttm_score, drift_score, vm_predicted_cd )
```

**EWMA Filter**로 과도한 보정으로 인한 Oscillation 방지.

### 4-2. R2R Simulation

보정안 적용 시 예상 결과를 사전 추정하여, 엔지니어가 승인 판단 시 참고할 수 있도록 함.

```python
def simulate_r2r_adjustment(
    current_recipe: RecipeParams,
    proposed_offset: RecipeOffset,
    historical_outcomes: List[CaseOutcome]
) -> SimulationResult:
    """보정안 적용 시 예상 C65, Cpk 변화를 추정"""
    ...
```

### 4-3. Human-in-the-Loop Gate

```
R2R 보정값 산출 → Pipeline E (AI Agent)에 전달
    → Agent가 RAG 검색 + Evidence Card 생성
    → 승인용 Brief 생성
    → 엔지니어 검토 → 승인/거절/수정
    → 승인 시 5-Wafer Mini-Lot 검증 후 정식 적용
    → 결과 기록 (approval_records) → RAG 학습 데이터로 축적
```

---

## 5. RAG 기반 Manufacturing Knowledge Layer *(v4 신규)*

### 5-1. RAG 지식베이스 4종 분리

단순 Error Manual RAG를 넘어, **제조 운영 지식베이스**를 4종으로 분리하여 검색 정확도와 설명력을 높인다.

| RAG DB | 내용 | 활용 목적 |
|--------|------|-----------|
| **Error Manual DB** | 장비 알람, Trouble Shooting Guide, 조치 매뉴얼 | ErrorOccurred 대응 |
| **Historical Case DB** | 과거 SPC 위반, Outlier, R2R 조치 결과 | 유사 Case 검색 |
| **Recipe Change Log DB** | 과거 Recipe 변경 이력, 승인자, 결과 | 보정안 신뢰도 판단 |
| **Process Knowledge DB** | Etch 공정 원리, 센서 의미, 파라미터 영향 | 설명 생성 및 원인 추론 |

### 5-2. 이벤트 기반 자동 RAG 검색

RAG는 사용자 질문 시뿐 아니라, **이상 이벤트 발생 시 자동으로 검색**한다.

```
SPCViolationDetected / OutlierDetected / CompensationRecommended
    ↓
Agent receives event
    ↓
이벤트 Payload 기반 RAG Query 자동 생성
    ↓
Historical Case DB 검색 → Error Manual DB 검색 → Recipe Change Log 검색
    ↓
Evidence Card 생성 → 승인용 Brief 생성
```

RAG Query는 이벤트 Payload 기반으로 자동 생성한다:

```json
{
  "event_type": "SPCViolationDetected",
  "chamber_id": "E14_3",
  "equipment_id": "EQ_01",
  "rule_id": "N3",
  "sensor": "RF_Vdc",
  "trend": "6 points increasing",
  "tttm_reference": "E14_1",
  "scale_difference_pct": 4.1,
  "predicted_c65_increase": 12.7
}
```

→ Agent가 생성하는 검색 질의 예시:

```
Bay_A E14_3 RF_Vdc Nelson N3 상승 패턴 유사 사례
RF_Vdc scale difference 4% Etch CD 불량 관련 조치
RF bias power 감소 R2R compensation 성공 사례
```

### 5-3. Evidence Card — 구조화된 근거 제시

RAG 결과를 **Evidence Card** 형태로 구조화하여, "왜 이 조치를 믿어야 하는가"에 답한다.

```json
{
  "evidence_card_id": "CASE-2025-09-ETCH-014",
  "similarity_score": 0.91,
  "matched_conditions": {
    "sensor": "RF_Vdc",
    "nelson_rule": "N3",
    "scale_difference_pct": 3.8,
    "equipment_id": "EQ_01"
  },
  "historical_action": {
    "param": "rf_bias_power",
    "delta_pct": -3.0
  },
  "outcome": {
    "c65_reduction_pct": 18.5,
    "success": true,
    "no_secondary_alarm": true
  },
  "source": "Recipe Change Log / 2025-09"
}
```

---

## 6. AI Agent Decision Support Layer *(v4 신규)*

### 6-1. Agent 역할 구성

AI Agent는 **Tool-Using Agent**로 설계한다. 단순 LLM 답변이 아니라, 제조 데이터 파이프라인 위에서 행동하는 AI이다.

| Agent (논리적 역할) | 역할 | 입력 | 출력 |
|---------------------|------|------|------|
| **Event Interpreter** | Kafka 이벤트 해석 및 Context 점수 부여 | 단일 `fdc.alert` 이벤트 | 이벤트 요약, 심각도(Severity) 점수 |
| **R2R Agent (팀원 C)** | 이상 발생 시 보정 조치안 병렬 탐색 | `fdc.alert` | R2R 보정 권고안 및 Evidence Card |
| **Maintenance Agent (팀원 D)** | 이상 발생 시 수동 정비안 병렬 탐색 | `fdc.alert` | 정비 매뉴얼 권고안 및 Evidence Card |
| **Supervisor Agent (PM)** | C와 D의 리포트를 병합하여 최종 추천 | R2R 및 정비 권고안 | 최종 추천(Recommendation)이 포함된 Approval Report |
| **CT Decision Advisor** | 재학습 필요성 판단 | Drift, Valid 성능 | CT Trigger 제안 |

> **MVP 구현 참고**: 실제 구현은 하나의 Agent Service 안에 `tools`로 구현하고, 발표에서는 논리적 Agent 역할로 설명한다.

### 6-2. Agent가 사용할 Tool 목록

| Tool | 기능 | 예시 호출 |
|------|------|-----------|
| `get_recent_trace()` | 최근 FDC Trace 조회 | 특정 Chamber의 최근 30 wafer |
| `get_spc_status()` | Nelson Rule 위반 내역 조회 | N1~N8 평가 결과 |
| `get_tttm_comparison()` | 기준 Chamber와 센서 Scale 비교 | E14_3 vs E14_1 |
| `get_shap_top_features()` | 예측 모델의 주요 기여 인자 조회 | C65 예측 Top-3 |
| `search_similar_cases()` | 과거 유사 사례 검색 (RAG) | RF_Vdc N3 pattern |
| `search_manual()` | Trouble Shooting 문서 검색 (RAG) | RF bias 관련 매뉴얼 |
| `simulate_r2r_adjustment()` | 보정안 적용 시 예상 결과 추정 | RF Power -3.5% |
| `create_approval_ticket()` | 승인 요청 티켓 생성 | engineer review 필요 |

### 6-3. Agent Report 출력 예시

```json
  "agent_report": {
    "severity_score": 85,
    "suspected_root_causes": ["RF bias power drift", "post-PM chamber condition shift"],
    "parallel_options": {
      "r2r_option": {
        "action": "RF Bias Power -3.5%",
        "evidence_cards": [{"case_id": "CASE-2025-09", "result": "C65 reduced by 18.5%"}],
        "feasibility": "HIGH"
      },
      "manual_option": {
        "action": "Inspect and replace ESC O-ring",
        "evidence_cards": [{"manual_id": "MAN-ETCH-004", "result": "Resolves severe impedance drift"}],
        "feasibility": "LOW (requires downtime)"
      }
    },
    "supervisor_recommendation": {
      "selected_option": "r2r_option",
      "reason": "Severity score is 85, but TTTM gap (4.1%) matches successful past R2R compensation cases.",
      "confidence": 0.88
    }
  }
}
```

### 6-4. AI Agent 능동 개입 시나리오 — 핵심 시나리오

#### 시나리오: RF_Vdc 이상 상승에 대한 Agentic R2R 승인 지원

1. **SensorDataReceived** — E14_3 Chamber에서 FDC Trace 유입

2. **WaferPredicted** — LightGBM 모델이 C65 증가 가능성 예측, SHAP Top-3: RF_Vdc, Pressure, ESC_Temp

3. **SPCViolationDetected** — RF_Vdc에서 Nelson Rule N3 감지, 6개 wafer 연속 상승

4. **TTTM Analysis** — Reference Chamber E14_1 대비 RF_Vdc 평균 Scale +4.1%

5. **CompensationRecommended** — EWMA Controller가 RF Bias Power -3.5% 제안

6. **AgentAnalysisRequested** — AI Agent가 이벤트 Context 수집

7. **EvidenceRetrieved** — 과거 유사 Case 3건 검색, 가장 유사한 Case에서 RF Bias Power -3.0% 조정 후 C65 18.5% 감소

8. **AgentReportGenerated** — 원인 후보, 근거, 위험도, 추천 조치 요약

9. **ApprovalRequested** — 엔지니어에게 승인 요청

10. **RecipeApplied 또는 Rejected** — 승인 시 5-Wafer Mini-Lot 검증 후 반영, 반려 시 사유 저장 후 RAG 학습 데이터로 축적

> **Agent의 대시보드 메시지 예시**:
>
> "엔지니어님, E14_3 Chamber의 RF Bias Power(Vdc)에서 Nelson Rule N3(6점 연속 상승 추세)이 감지되었습니다. Reference Chamber E14_1 대비 RF_Vdc가 **4.1% 높으며**, TTTM Score가 경고 수준(2.3)에 도달했습니다.
>
> **제안**: RF Bias Power를 -3.5% 보정할 것을 권고합니다. 유사 패턴이 2025-09월 E14_1 Chamber에서 발생했을 때 동일 보정으로 TTTM Score가 정상 범위(1.2)로 회복되었습니다(성공률 92%, 26건 중 24건).
>
> **SHAP 분석**: C65 불량의 주요 기여 인자는 RF Vdc(58%), Chamber Pressure(27%), ESC_Temp(15%)입니다."

---

## 7. Kafka Event Contract v4

### Kafka Topic 구성 (6개)

```
fdc.raw           # 원천 센서 데이터
fdc.prediction    # VM 예측 결과 + SHAP
fdc.alert         # SPC 위반, Outlier, Drift 이벤트
fdc.r2r           # R2R 보정 권고 및 적용 결과
fdc.agent         # Agent 분석 요청/결과, Evidence, Approval
fdc.mlops         # CT 재학습 권고 및 실행 결과
```

### 주요 Event Type

| Topic | Event Type | 목적 |
|-------|------------|------|
| `fdc.raw` | `SensorDataReceived` | FDC Trace 유입 |
| `fdc.prediction` | `WaferPredicted` | C65 예측 완료 |
| `fdc.alert` | `SPCViolationDetected` | Nelson Rule 위반 감지 |
| `fdc.alert` | `OutlierDetected` | 이상치 감지 |
| `fdc.alert` | `DriftScoreUpdated` | Drift Score 갱신 |
| `fdc.r2r` | `CompensationRecommended` | R2R 보정안 산출 |
| `fdc.r2r` | `RecipeApplied` | Recipe 보정 반영 완료 |
| `fdc.agent` | `AgentAnalysisRequested` | Agent 분석 요청 *(v4)* |
| `fdc.agent` | `EvidenceRetrieved` | RAG 검색 결과 저장 *(v4)* |
| `fdc.agent` | `AgentReportGenerated` | Agent 분석 리포트 완료 *(v4)* |
| `fdc.agent` | `ApprovalRequested` | 엔지니어 승인 요청 *(v4)* |
| `fdc.agent` | `ApprovalCompleted` | 승인/반려 결과 *(v4)* |
| `fdc.mlops` | `CTDecisionRecommended` | 재학습 권고 *(v4)* |

### JSON Contract 예시

```json
{
  "wafer_info": {
    "wafer_id": "C64_0681",
    "chamber_id": "E14_3",
    "equipment_id": "EQ_01",
    "equipment_type": "ETCH",
    "recipe_id": "ETCH_RCP_042"
  },
  "prediction": {
    "c65_score": 1450.5,
    "risk_level": "CRITICAL",
    "top_3_causes": [
      {"sensor": "RF_Vdc", "contribution": 0.58, "nelson_rule": "N3"},
      {"sensor": "Chamber_Pressure", "contribution": 0.27, "nelson_rule": null},
      {"sensor": "ESC_Temp", "contribution": 0.15, "nelson_rule": null}
    ]
  },
  "chamber_status": {
    "is_pm_drift_detected": true,
    "anomaly_score": 0.88,
    "days_since_last_pm": 94,
    "tttm_score": 4.1
  },
  "spc_metrics": {
    "tttm_score": 2.3,
    "tttm_reference": "E14_1",
    "active_nelson_rules": [
      {"rule": "N3", "sensor": "RF_Vdc", "severity": "WARNING", "started_at": "2026-06-24T14:30:00Z"}
    ]
  },
  "r2r_recommendation": {
    "recipe_adjustments": [
      {"param": "rf_bias_power", "current": 450.0, "proposed": 434.3, "unit": "W", "delta_pct": -3.5}
    ],
    "predicted_tttm_after": 1.2,
    "historical_success_rate": 0.92,
    "requires_approval": true,
    "recommended_validation": "5-Wafer Mini-Lot"
  },
  "agent_report": {
    "severity_score": 85,
    "suspected_root_causes": ["RF bias power drift", "post-PM chamber condition shift"],
    "parallel_options": {
      "r2r_option": {
        "action": "RF Bias Power -3.5%",
        "evidence_cards": [{"case_id": "CASE-2025-09-ETCH-014", "result": "C65 reduced by 18.5%"}]
      },
      "manual_option": {
        "action": "Inspect ESC O-ring",
        "evidence_cards": [{"manual_id": "MAN-ETCH-004", "result": "Resolves drift"}]
      }
    },
    "supervisor_recommendation": {
      "selected_option": "r2r_option",
      "reason": "Severity score is 85, but TTTM gap matches successful past R2R compensation.",
      "confidence": 0.88
    }
  }
}
```

---

## 8. 데이터베이스 설계

### 주요 테이블

| Table | Pipeline | 역할 |
|-------|----------|------|
| `wafer_predictions` | A | Wafer별 C65 예측 결과, SHAP Top-3 |
| `spc_violations` | C | Nelson Rule 위반 이벤트 |
| `tttm_comparisons` | C | Chamber 간 센서 비교 결과 |
| `r2r_recommendations` | D | Recipe 보정 제안 |
| `approval_records` | E | 엔지니어 승인/반려 이력 *(v4 신규)* |
| `historical_cases` | E | 과거 이상 사례 구조화 데이터 *(v4 신규)* |
| `rag_documents` | E | 매뉴얼/Case 문서 메타데이터 *(v4 신규)* |
| `agent_reports` | E | Agent가 생성한 분석 리포트 *(v4 신규)* |
| `ct_decisions` | MLOps | 재학습 권고 및 실행 결과 |

> **핵심**: `approval_records`가 쌓이면 Agent가 "어떤 추천이 승인/반려되었는가, 반려 사유는 무엇인가, 승인 후 실제 개선되었는가"를 학습할 수 있다. Approval Log 자체가 제조 지식 자산이 된다.

---

# III. MVP Scope · 로드맵 · 정리

## 1. 구현 범위 정의

사용자 요구에 따라 **Must + Should = 즉시 구현**, **Could = 확장으로 열어둠**.

### 즉시 구현 (Must + Should)

#### Pipeline A — Wafer 단위 C65 예측

| 항목 | 근거 |
|------|------|
| LightGBM + SHAP Top-3 기여 인자 산출 | VM 예측의 핵심. SHAP 설명 가능성 우선 |
| Optuna 하이퍼파라미터 최적화 | 예측 정확도 확보 |
| SHAP + Nelson Rule 연계 (Rule 위반 시 자동 SHAP Top-3 포함) | Pipeline C와의 연동으로 분석 Depth 강화 |

#### Pipeline B — Chamber 단위 Drift/Outlier 감지

| 항목 | 근거 |
|------|------|
| Autoencoder 기반 Anomaly Detection + Drift Score | PM Drift 감지 핵심 |
| PM Flag(C33) 기반 트리거 | PM 이벤트 식별 |
| TTTM 비교: 기준 Chamber 대비 센서 Scale 차이 계산 | Chamber Matching의 기초 |

#### Pipeline C — Smart SPC Engine

| 항목 | 근거 |
|------|------|
| Nelson Rules N1~N8 전체 구현 | SPC Engine의 핵심 |
| TTTM 비교 분석 (Chamber 간 센서 Scale 차이) | Chamber Matching의 기초 |
| SPC Dashboard (Control Charts + Nelson View) | 시각화 필수 |

#### Pipeline D — R2R Compensation Controller

| 항목 | 근거 |
|------|------|
| EWMA Feedback Controller (RF Bias Power) | Closed Loop 최소 증명 |
| Human-in-the-Loop Approval Gate | 엔지니어 신뢰 확보 전제 |
| R2R 보정 Simulation | 보정안 효과 사전 추정 |
| CT Trigger 이벤트 생성 | 재학습 자동화 연결 |

#### Pipeline E — RAG 기반 AI Agent *(v4 신규)*

| 항목 | 근거 |
|------|------|
| FAISS 기반 Vector DB | 유사 Case/Manual 검색 인프라 |
| RAG 기반 유사 Case 검색 | 이벤트 기반 자동 검색 |
| Error Manual RAG | Trouble Shooting 자동 참조 |
| Agent 기반 승인용 Brief 자동 생성 | Approval Gate의 UX 핵심 |
| Approval Workflow (승인/반려 + 사유 기록) | 피드백 축적 |
| Agent Tool API (get_spc_status, search_similar_cases 등) | Tool-Using Agent 동작 |

#### EAL — Equipment Abstraction Layer

| 항목 | 근거 |
|------|------|
| Schema Registry 구조 설계 + Bay A 3대 Chamber 등록 | EAL 존재 증명 |
| `EquipmentAdapter` 인터페이스 정의 및 Bay A Adapter 구현 | 추상화 동작 증명 |

#### MLOps — CT Loop

| 항목 | 근거 |
|------|------|
| PM Drift 감지 → Airflow Trigger → 자동 재학습 → MLflow 모델 버전 갱신 | "능동형" 핵심 |

#### Data Engineering

| 항목 | 근거 |
|------|------|
| Airflow 기반 전처리 → Mart 적재 | 데이터 파이프라인 기반 |
| Kafka Producer로 정적 CSV를 초 단위 스트리밍 모사 | 실시간 모사 |

### 확장으로 열어둠 (Could)

향후 시간이 남거나 프로젝트 확장 시 추가할 수 있는 기능.

| 항목 | 이유 |
|------|------|
| 1D-CNN 모델 | LightGBM + SHAP만으로 충분. Trace 형태가 살아있을 때만 의미 |
| LightGBM + CNN Ensemble | 발표 시 복잡도 증가, 검증 부담 |
| Hotelling T² / Q-statistics (MSPC) | 논문 수준 완성도. 구현 복잡도 높음 |
| Bay-Adaptive EWMA (Bay A/B별 λ 차등) | 시뮬레이션 데이터로 근거 확보 필요 |
| Bay B(구형) 시뮬레이션 데이터 생성 + Bay-Adaptive Control Limits | KL Divergence 검증 Gate 필요 |
| Multi-Agent 물리적 분리 | 논리적 분리로 충분. 물리 분리는 인프라 부담 |
| Slack/Teams 알림 연동 | UX 확장. 핵심 기능 아님 |
| Cross-Bay Chamber Assignment 추천 (Scenario B) | Fleet View 부가 기능 |
| Kafka → Spark 실시간 파이프라인 | Airflow Micro-Batch로 대체 가능 |

### Won't-have (명시적 배제)

| 항목 | 이유 |
|------|------|
| 실제 장비 Recipe 자동 반영 | Fab 현장에서 완전 자동 Recipe 변경은 매우 위험 |
| 완전 자동 Closed-Loop 제어 | "Human-in-the-Loop 기반 Semi-Closed Loop"가 현실적 |
| CQRS / Event Sourcing | 아키텍처 복잡도 과도 |
| Safe RL supervisory layer | 연구 수준. 프로젝트 범위 초과 |
| LLM이 직접 제어 파라미터를 임의 생성하는 구조 | 안전성 미확보 |
| Full Fleet Dashboard (10 Chamber+) | 6대면 충분 |

---

## 2. 8주 실행 계획

RAG/Agent를 포함한 5대 Pipeline 구현을 위한 Phase별 Deliverable.
> **진행 현황:** PM/PO가 Phase 1(기획·인프라·ML 모델링 조기 완료)을 **1주차에 조기 완료**하였으며, 2주차(인프라 연동 및 Consumer 뼈대)도 **완료**되었습니다. 이에 따라 팀원 A의 역할이 '실시간 추론 파이프라인(MLOps)'으로 전환되어 3주차부터 코어 로직에 집중합니다.

| Phase | 기간 | 핵심 Deliverable | 진행 상태 |
|-------|------|-----------------|-----------|
| **Phase 1: Data & Baseline** | 1~2주 | FDC CSV 스트리밍, Kafka Topic(6개), DB Schema, 앙상블 모델링(.pkl) 조기 완료, 팀원 A MLOps 추론 뼈대 | ✅ **완료** |
| **Phase 2: SPC/TTTM Core** | 3~4주 | Autoencoder Drift Detection, Nelson Rules N1~N8, TTTM 비교 API, Context Score 산출 | 🚀 **진행 예정 (3주차 차례)** |
| **Phase 3: RAG & Agent Layer** | 5~6주 | FAISS Vector DB, 유사 Case/Manual RAG 검색, 병렬 Agent(C, D) Tool API, Supervisor Agent 뼈대 | 📅 대기 |
| **Phase 4: R2R & E2E Demo** | 7~8주 | Supervisor Agent 로직 완성, 상태머신(Approve/Reject), E2E 빅뱅 통합, 최종 시연 | 📅 대기 |

### Phase별 핵심 증명 사항

```
Phase 1-2 (4주): "Etch FDC로 불량을 예측하고, SPC가 이상을 감지할 수 있다"
  ├─ Pipeline A: C65 Baseline (RMSE, SHAP Top-3)
  ├─ Pipeline B: Autoencoder Drift Detection + TTTM
  ├─ Pipeline C: Nelson Rules N1~N8 + TTTM Dashboard
  └─ EAL: Schema Registry + Bay A Adapter

Phase 3-4 (4주): "FDC → SPC → R2R → Agent가 하나의 Closed Loop로 연결된다"
  ├─ Pipeline D: EWMA Controller (RF Bias Power) + Approval Gate
  ├─ Pipeline E: RAG 검색 + Agent Brief + Approval Workflow
  └─ ★ MVP Core Demo:
     FDC 예측 → Nelson Rule 위반 → TTTM Gap 확인
     → RAG 유사 Case 검색 → R2R 제안 → Agent Brief
     → 엔지니어 승인 → Recipe 반영 → 피드백 축적
```

---

## 3. 기대 효과 및 비즈니스 임팩트

### 정량적 기대 효과

| 지표 | As-Is | To-Be | 기대 개선 |
|------|-------|-------|-----------|
| **가성 알람 비율** | 70% (FDC Interlock) | AI-SPC 1차 필터링 → 38~46% 감소 | 연간 엔지니어 1,200시간 절감 |
| **PM 후 모델 복구 시간** | 수동 재학습 3~5일 | 자동 CT + APC 보정 → 1일 이내 | Chamber Downtime 60% 감소 |
| **Blind Attack 기간** | Fab-Out까지 2개월 | SPC 조기 경보 + VM → 2주 이내 감지 | Excursion당 $1M+ 리스크 대폭 감소 |
| **이상 대응 시간** | 엔지니어 수동 과거 사례 검색 30분+ | Agent RAG 자동 검색 + Brief 생성 → 1분 이내 | 의사결정 속도 30× 향상 |
| **조치 신뢰도** | 엔지니어 개인 경험 의존 | 과거 성공률 + Evidence Card 기반 정량적 근거 | 승인 의사결정 품질 향상 |

### 기술적 의의

- **FDC → SPC → R2R → Agent Closed Loop**의 완전한 오픈소스 레퍼런스
- **Tool-Using AI Agent** — "말만 하는 AI"가 아니라 제조 데이터 파이프라인 위에서 행동하는 AI
- **RAG 기반 Manufacturing Knowledge Layer** — 단순 매뉴얼 검색을 넘어 4종 지식베이스 통합 검색
- **Human-in-the-Loop** — "모든 걸 자동화"가 아닌 "엔지니어의 판단을 데이터로 지원"
- **Approval Log as Knowledge Asset** — 승인/반려 이력 자체가 Agent 학습 데이터가 되는 선순환 구조

---

## 4. Success Metrics

### Tier 1 — 기술 완성도

| # | 지표 | 측정 방법 | Threshold |
|---|------|----------|-----------|
| M1 | C65 예측 정확도 | RMSE (valid_X 기준) | v2 Baseline 대비 10% 이상 개선 |
| M2 | PM Drift 감지 속도 | PM 후 Drift Score Threshold 초과 Wafer 수 | 10 Wafer 이내 |
| M3 | Nelson Rules 평가 성능 | N1~N8 전체 구현 + Latency | 8/8 커버리지, < 1초 |
| M4 | TTTM 비교 정확도 | Chamber 간 Scale 차이 감지 | Reference 대비 ±3% 이상 차이 감지 |
| M5 | R2R 보정 적절성 | Mini-Lot 5WF Post-Etch CD | 3/5 Target ±3% 통과 |
| M6 | RAG 검색 정확도 | 유사 Case Top-3 Relevance | Similarity > 0.7인 결과 포함 |
| M7 | Agent Brief 완성도 | 정보 항목 포함율 | Rule, SHAP, 과거 성공률, 추천 조치 4/4 포함 |
| M8 | E2E Latency | FDC → Dashboard Alert | < 5초 (스트리밍), < 5분 (CT) |

### Tier 2 — 비즈니스 임팩트 (시뮬레이션 기반)

| # | 지표 | Threshold |
|---|------|-----------|
| M9 | 가성 알람 감소율 | 35% 이상 감소 |
| M10 | PM 복구 시간 단축 | 데모에서 CT 완료 5분 이내 |
| M11 | Agent 의사결정 지원 품질 | Evidence Card + Approval Brief 포함 |

### 성공 판정

- **Green**: Tier 1 7/8 달성 + Tier 2 2/3 달성
- **Yellow**: Tier 1 5/8 달성 + Tier 2 1/3 달성
- **Red**: Tier 1 4/8 미만 또는 M1(C65 예측) 미달

---

## 5. Risk & Assumptions

### 핵심 가정

| # | 가정 | 깨졌을 때 대안 |
|---|------|---------------|
| A1 | Etch 데이터의 센서 패턴(가변 길이 Trace, Step별 통계)을 추출할 수 있다 | Feature Engineering 접근 전환 |
| A2 | PM Flag(C33)가 데이터에 존재한다 | Changepoint Detection으로 Fallback |
| A3 | LLM API가 Agent 시나리오의 자연어 추론에 충분하다 | Rule-Based Fallback (템플릿 메시지)로 전환 |

### 핵심 위험

| # | 위험 | 가능성 | 영향도 | 완화 전략 |
|---|------|--------|--------|----------|
| R1 | 과적합 — 단일 Chamber/Recipe 데이터로 일반화 실패 | Medium | High | 교차 검증, Regularization 강화 |
| R2 | PM Drift Threshold 설정 실패 | Medium | High | ROC Curve 기반 최적 Threshold 도출 |
| R3 | SPC/R2R/Agent 통합 복잡도 과다 | Medium | High | JSON Contract 사전 고정 후 병렬 개발 |
| R4 | RAG 검색 품질 부족 | Medium | Medium | 임베딩 모델 교체, 검색 결과 Reranking 추가 |
| R5 | LLM API 비용/할당량 초과 | Low | Low | Agent 호출은 Approval Gate에서만 발동, 유사 응답 Cache |

---

## 6. Competitive Differentiation

### 포지셔닝

> **우리는 상용 솔루션과 경쟁하는 것이 아니라, 상용 솔루션이 채우지 못하는 "설명 가능하고 오픈된 Agentic Closed Loop 레퍼런스"라는 빈 공간을 점유한다.**

### 상용 솔루션 대비 차별점

| 기능 영역 | Applied Materials | TensorBlue | 우리 |
|-----------|-------------------|------------|------|
| FDC (Fault Detection) | ✅ | ✅ | ✅ |
| SPC (Statistical) | ✅ | ✅ | ✅ |
| R2R / APC | ✅ | ✅ | ✅ |
| RAG Knowledge Layer | - | - | ✅ |
| Tool-Using AI Agent | △ | - | ✅ |
| Evidence Card 기반 근거 제시 | - | - | ✅ |
| Human-in-the-Loop AI | △ | - | ✅ |
| Approval Log → Agent 학습 | - | - | ✅ |
| Open Source | - | - | ✅ |

### 핵심 차별화 3가지

1. **RAG 기반 Manufacturing Knowledge Layer**: 상용 솔루션은 Rule-Based Alert(임계값 초과 → Email)이거나 완전 자동화된 APC. 과거 유사 사례·매뉴얼·Recipe 변경 이력을 RAG로 자동 검색하여 Evidence Card로 제시하는 시스템은 시장에 없다.

2. **Tool-Using AI Agent**: 단순 LLM 챗봇이 아니라, 제조 데이터 파이프라인의 API를 직접 호출하여 SPC 상태 조회·TTTM 비교·RAG 검색·R2R 시뮬레이션을 수행하는 Agent. "말만 하는 AI"가 아니라 "행동하는 AI".

3. **Approval Log as Knowledge Asset**: 승인/반려 이력이 축적되면서 Agent의 추천 품질이 지속적으로 개선되는 선순환 구조. 어떤 추천이 승인되었는가, 반려 사유는 무엇인가, 승인 후 실제 개선되었는가를 학습.

---

## 최종 정리

> **반도체 Etch 공정의 FDC Trace 데이터를 기반으로 C65 불량을 예측하고, SPC/TTTM으로 이상 원인을 분석하며, EWMA R2R Controller가 Recipe 보정안을 산출한다. 이후 RAG 기반 AI Agent가 과거 유사 사례·공정 매뉴얼·Recipe 변경 이력을 검색하여 엔지니어 승인용 근거 리포트를 생성하는 Human-in-the-Loop 제조 AI 플랫폼을 구축한다.**

이 시나리오는 **이벤트 → 분석 → 근거 검색 → 조치 제안 → 승인 → 피드백 축적**까지 보여주는 Agentic Closed Loop이다.

---

### 기술 스택 요약

| 영역 | 기술 |
|------|------|
| Streaming | Kafka (6 Topic) |
| API | FastAPI |
| Time-series DB | PostgreSQL / TimescaleDB |
| Vector DB | FAISS |
| ML | LightGBM + SHAP |
| DL | PyTorch Autoencoder |
| Workflow | Airflow |
| Agent Framework | LangGraph |
| Dashboard | Streamlit |
| Container | Docker Compose |
| MLOps | MLflow + Optuna |

---

*SK hynix · M&T Data Science · ASAC DE 2기 · Ver 4.0*
