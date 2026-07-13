# 팀 R&R 정의서 v3 — 4인 체제 (Alert 수렴·협업 모델 반영)

> 2026-07-06 개정 (v2 → v3). 사유: 회의 후속 설계 논의(협업 모델) + v4.5(Recipe R2R) 병합.
> **구성**: PM/PO 윤준호 · 팀원 A 김민지 · 팀원 B 송아름 · 팀원 C 신은비.
> **배분 원칙**: PM/PO 부하 집중은 허용하되, **A·B·C 3인의 task 양은 균등하게** 유지 (매주 금요일 게이트 재점검).
> 기준 문서: 기획서 **v4.5**, 서비스 전체흐름 팀브리핑 v1.
>
> **v3 반영 요지**: ① **Alert 2단 수렴 확정** — wafer 단위 판정(fdc.alert 발행)은 B, 사건 단위 조율(Incident 병합)은 PM. 별도 수렴 서비스 신설 안 함. ② **Context Score 입력 확정** — Nelson+TTTM+AE(drift_score) 확정, predicted_c65 포함 여부는 미확정(B7/config 안건). ③ **B의 `fdc.prediction` 구독 목적 명확화** — 예측치 보조 Nelson(가상 센서)·model_version 리셋. 단 Nelson/TTTM 본업은 `fdc.raw`만으로 성립. ④ **개발 협업 모델 신설** — Consumer A/B 핵심 로직은 오너 분할, **Kafka 배선·Alert(fdc.alert)·Context Score는 A(민지)+B(아름) 공동작업**(아름 요청 반영). ⑤ **공동작업 진행 방식** — 인터페이스 계약 먼저 고정 후 함께 구현, 물리적 안착 지점은 B(SPC) 도메인. ⑥ **v4.5 병합 (7/6 — 멘토 정정)**: Recipe R2R 부활 → C 리포트 3종·Supervisor 4지선다, **정량은 B·근거는 C 패턴을 Recipe에도 적용**(B 튜닝 정량 엔진 — 회의 합의 필요), A에 Model R2R·R² 검증, PM에 recipe 적용 인터페이스, RAG 개정(Vision LLM·Qwen·1만건).
>
> (v2 대비 역할 배분 자체는 불변 — 경계·협업 방식만 정교화)

---

## 역할 분담

### 👑 PM/PO & Product Engineer — 윤준호

| 영역 | 담당 업무 |
|------|----------|
| 총괄 | JSON API Contract·EAL 설계, DB 스키마(incidents, limit_corrections, wafer_dispositions, sim_events), 문서 관리 |
| **시뮬레이터** | 확장 1차(멀티챔버 복제 + 시나리오 주입기) / 2차(QUAL 모드 + 시나리오 라이브러리 + Scorecard) + **fdc.correction(recipe) 구독→setpoint 반영 인터페이스** *(v4.5)* — `docs/시뮬레이터_스펙_v1.md` |
| **승인 워크플로 인프라** | LangGraph 그래프 골격 + 상태머신(interrupt + Postgres 체크포인터), 승인 API(`/incidents/{id}/decision`), **Incident 그룹핑 + lifecycle 백엔드** (★B에서 이관). Supervisor **판단 로직은 C 소유** — PM은 그래프에 노드로 탑재·계약 검증 |
| **Alert 2단 수렴 中 사건 단위** *(v3 명확화)* | **Incident 병합 = PM 소유.** alert 자체는 B가 발행하고, 같은 챔버·시간창 alert들을 사건 1건으로 묶는 조율은 PM의 Incident 백엔드가 담당. "wafer 판정은 B(데이터가 모인 곳), 사건 조율은 중립 지대(PM)" 원칙 |
| **Kafka / 계약** *(v3 개정)* | Kafka **계약 정의**(토픽·직렬화·Consumer Group)는 **API Contract 단일 진실원**으로 PM 소유. **배선/구현은 A+B 공동작업** — 단, **계약 포크 금지** |
| **React 대시보드** | S0~S7 + S11 (Must 9화면). S8~S10은 여유 시 |
| 발표 | 데모 대본, PPT, Dry Run 주관 |

> ⚠️ **부하 경고**: React 전환 + 시뮬레이터 확장 + Supervisor 탑재 + Incident 백엔드가 PM에 집중. 완충: ① 차트/컴포넌트 라이브러리 적극 사용, ② S8~S10 과감히 포기 가능, ③ W7에 조1 대시보드 지원 투입.

### 🔍 조1 — 감지 스쿼드 (팀원 A, B)

#### 팀원 A: MLOps Engineer — 추론 파이프라인 + CT 2종 + Qual 취합

| 영역 | 담당 업무 |
|------|----------|
| 추론 파이프라인 | `fdc.raw` 구독 → wafer 버퍼링 → Step×Window별 Feature 추출 → 앙상블 추론(C65) → SHAP Top-3 + `spc_flags` 병렬 → `fdc.prediction` 발행 |
| Autoencoder | Drift/Anomaly Score 산출 (→ `fdc.prediction`에 실려 **Context Score 입력**으로 공급), **CT②**: Qual 데이터 기반 재학습 잡 (승인 트리거 연동) |
| **Model R2R ★** *(v4.5)* | Cycle(C33 리셋) 초반 Residual 추적 → Bias 자동 update (상한 clamp + ct_decisions 기록, 초과분 Incident 신호). + **★긴급: R² 검증**(누수 여부 — 헌법 1-3) |
| **Qual 취합 ★** | Qual 4지표(AE Score·C65는 자체 산출, TTTM·Nelson은 B API) 취합 → S7 판정 데이터 공급 |
| **CT①** | 실측 Y 채점 → **PM Cycle 종료 트리거, sliding window(3개월 상당)** 자동 재학습 *(v4.5 멘토 확정)* → champion–challenger 평가 → MLflow 버전 관리 (배포 게이트 — 헌법 3-3) |
| 운영 | 멀티챔버 병렬화, Consumer 멱등 처리, Dockerfile |
| **Kafka 실무** *(v3 note)* | Consumer A의 프로듀서/컨슈머 배선이 곧 실제 Kafka 실무 경험 — 별도 확보 불요 |
| **공동작업 ★** *(v3)* | **Kafka 배선 · Alert(fdc.alert) · Context Score를 B(아름)와 공동 구현**. 단순 로직도 함께 진행하며 경험 공유 — 물리적 안착 지점은 B 서비스 |

#### 팀원 B: Smart SPC Engineer — 판정 엔진 + 실력치 엔진 + **Context Score/Alert**

| 영역 | 담당 업무 |
|------|----------|
| Nelson Rules | N1~N8 판정 → `spc_violations` 기록. **Window 단위 집계**(과도 C42=1 / 정착). **입력은 `fdc.raw` 센서 실측값 — C65 불필요** *(v3)* |
| TTTM | fleet median 기본 + Qual 스냅샷 보조, 역방향 룰(다수 동시 이탈 → 참조 의심). **챔버 간 분포 비교 — C65 불필요** *(v3)* |
| **공동작업: Kafka·Alert·Context Score ★** *(v3 개정)* | **Kafka 배선 · Context Score 산출 · 단일 `fdc.alert` 발행을 A(민지)와 공동 구현** (물리적 안착은 B/SPC 도메인, Alert 2단 수렴 中 wafer 단위). 입력: **Nelson+TTTM+AE(drift_score) 확정**, `predicted_c65` 포함은 **미확정 — B7/config 안건**. Incident 그룹핑은 PM 백엔드 |
| 실력치 엔진 | **rolling mean±3σ 재산정** (멘토 확인 — EWMA 폐기), 2트랙(정기 자동 리캘리브레이션 + 이상 대응 승인), 재설정 폭 상한, 섀도 평가, **`fdc.correction` 구독 → 한계 즉시 갱신** |
| **Recipe Tuning 정량 엔진** *(v4.5, 회의 합의 필요)* | A의 SHAP 상위 센서 + sensor_map → 감도 통계로 **delta 산출 API** + 상한(D6) 체크 — 실력치와 동일한 '정량은 B' 패턴. 부담 시 폴백: A(모델 what-if) |
| **예측치 보조 모니터링** *(v3 신규)* | `fdc.prediction` 구독 → `predicted_c65`를 챔버별 rolling 버퍼에 **"가상 센서 1개"**로 쌓아 동일 Nelson 엔진 재적용(모델 출력 추세 추적). **model_version 변경 시 예측치 버퍼 리셋** 필수(재학습 후 가짜 추세 방지). **Nelson/TTTM 본업과 무관한 부가 기능** — 없어도 본업 성립 |
| Qual 지원 | TTTM 갭·Nelson 산출만 (4지표 취합·판정 화면 공급은 A) |

> **B의 개발 순서 원칙** *(v3)*: Nelson·TTTM 본업은 **`fdc.raw`만으로 완전 개발·테스트 가능**. `fdc.prediction` 구독(예측치 보조 모니터링)은 그 위에 얹는 **통합 단계** 작업이므로, **A의 지연이 B 본업을 막지 않는다** (병렬 개발 보장).

### 🤖 조2 — Agent 스쿼드 (팀원 C 신은비, 1인)

#### 팀원 C (신은비): RAG & Agent Engineer — 통합 Agent Service (구 C·D 역할 겸임)

| 영역 | 담당 업무 |
|------|----------|
| **RAG 인프라** | Qdrant 전환(payload 필터), **KB 5타입 구축·시딩** *(2026-07-07 — 벡터 3컬렉션 + PG 이력 2종 겸용)*, PDF/PPT 페이지 청킹→Vision LLM→적재 (**파서·임베딩 모델은 C 벤치 후 확정 — D7 위임**), Historical Case 합성 시딩 ≥1만 건(생성은 PM 제공) |
| **통합 Agent Service** | `fdc.alert` 구독 → **논리적 Agent 3종을 하나의 서비스 내 tools로 병렬 실행** *(v4.5)*: ① Recipe Tuning Agent(수치는 B 튜닝 엔진 API, C는 Process KB 근거+리포트), ② Limit Correction Agent(수치는 B 엔진 API), ③ Maintenance Agent(Error Manual RAG) |
| 원인 추론 | Root Cause Analysis — spc_violations + Process Knowledge DB 결합 |
| Evidence Card | 옵션별 근거 카드 + Disposition 권고, JSON 포맷 강제 + 재시도(헌법 6-3), 환각 제어 |
| **Supervisor Agent ★** | **4지선다** 판정(진짜 이상 / 공정 조건 이탈(Recipe) / 기준선 노후 / 에스컬레이션) *(v4.5)* + 세 옵션 순위 + Approval Brief 통합 — PM의 LangGraph 골격에 판단 노드로 탑재 |
| 수합 규격 | 병렬 tool 3종 → Supervisor 입력 규격 자체 설계 (자기 완결) |
| 트랙 집중 *(v3)* | Kafka·Alert·Context Score 공동작업은 A·B 담당 — C는 Agent 트랙(RAG·Supervisor)에 집중 |

---

## 개발 협업 모델 *(v3 신규)*

작업을 **소유자 분할**과 **공동작업(co-work)** 두 방식으로 나눈다.

| 대상 | 방식 | 근거 |
|------|------|------|
| **Consumer A / B 핵심 로직** | **오너 분할** (A=ML 모델·LightGBM/AE / B=Nelson·TTTM·실력치 엔진) | 요구 전문성이 완전히 다르고 덩치가 큼 — 겹쳐 짤 이유 없음 |
| **Kafka 배선 · Alert(fdc.alert) · Context Score** | **공동작업 (A 민지 + B 아름)** *(v3 개정 — 아름 요청)* | 단순 로직도 함께 구현하며 경험 공유. 세 항목 모두 예측치·센서·drift가 만나는 A·B 접점이라 공동 구현이 자연스러움 |

> Kafka **계약 정의**(토픽·직렬화·Consumer Group)는 여전히 PM 소유(API Contract 단일 진실원). **배선/구현**만 A+B 공동 — 계약 포크 금지.

### 공동작업 진행 방식

1. **인터페이스(계약) 먼저 단일 고정** — alert 페이로드 입력 스키마(Nelson·TTTM·drift_score·(옵션)c65) + Kafka 토픽/Consumer Group을 API Contract에 확정. **계약 포크 금지.**
2. **A·B가 함께 구현** — 페어/분담은 두 사람 자율. 물리적 안착 지점은 B 서비스(SPC 도메인) — `fdc.alert`가 B에서 발행되므로.
3. **검증** — 시뮬레이터 `sim_events`(정답 라벨) + Scorecard로 오탐/미탐 자동 채점.
4. **설계 결정은 공동**, 통합 충돌 조정 기준은 B(안착 도메인 오너).

### 공동작업 원칙

- 공동작업 항목도 **인터페이스 계약은 단일** — 포크 금지.
- 자기 크리티컬 패스(납품 task)를 위협하지 않는 선에서. 특히 인력 25% 감소·Code Freeze 8/13 제약 하에서 분산 리스크 주의.

---

## 헌법 관련 확인 사항

- 헌법 1-2 (v4.5 개정: "논리 Agent들 — Recipe·실력치·정비 리포트 3종") → **논리적 Agent 3종의 병렬 실행으로 충족** (물리 담당자는 신은비 1인)
- 헌법 1-4 **개정 완료(2026-07-03)**: Supervisor 판단 로직 = 팀원 C / 게이트 인프라 = PM. 승인 게이트가 Supervisor 통합 뒤 한 곳뿐이라는 원칙은 불변
- 헌법 1-2 "fdc.alert 단일 채널" + "승인은 Incident당 **동시 pending 1건**" ↔ **Alert 2단 수렴 구조와 정합** *(v3 확인)*: 단일 alert 발행=B, Incident 병합=PM. 알람당 승인 생성 금지 원칙 유지 (순차 승인은 여러 번 가능 — 헌법 1-4 P3, 2026-07-08)
- C 부하 보정: Cold Start 시딩용 **시뮬레이션 사례 데이터 생성은 PM(시뮬레이터 소유자)이 제공** — C는 적재·인덱싱만
- `src/agent_c_r2r/`·`src/agent_d_manual/` → 통합 서비스 디렉토리(`src/agent_service/`) 재편 시 **PM 승인 필요** (헌법 3-1)
- 스코프 가드: Must = 시연 시나리오 1·2의 E2E + Must 화면 9개. **Should(S8 KPI, S9 자연어 질의, Slack 알림)는 W7 여유 시에만**
- **미확정 항목**: Context Score의 `predicted_c65` 포함 여부 → 오늘 회의 config 안건 **B7**에서 확정 (권장: 예측치는 단독 알람 아닌 심각도 가중+HOLD 트리거로, 센서 기반 알람을 주 채널로 유지)
