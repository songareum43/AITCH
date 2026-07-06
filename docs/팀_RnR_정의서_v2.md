# 팀 R&R 정의서 v2 — 4인 체제 재편

> 2026-07-03 개정. 사유: 조2 팀원 1인 이탈(작업 착수 전 이탈 — 인수인계 부담 없음) → **총 4인** 체제로 재편.
> **구성**: PM/PO 윤준호 · 팀원 A 김민지 · 팀원 B 송아름 · 팀원 C 신은비.
> **배분 원칙**: PM/PO 부하 집중은 허용하되, **A·B·C 3인의 task 양은 균등하게** 유지한다 (매주 금요일 게이트에서 재점검).
> 기준 문서: 기획서 v4.4 (실력치 보정 체계, React 대시보드, LangGraph 승인 상태머신).
> v1 대비 핵심 변화: ① 구 C·D 역할을 **팀원 C(신은비) 1인이 "통합 Agent Service" 하나로 겸임** (논리적 병렬 Agent 2종은 유지 — 헌법 1-2 준수), ② **실력치 재산정 엔진(정량 계산)은 팀원 B(송아름)로 이관**, ③ **Supervisor Agent 판단 로직 → 팀원 C** (본인 희망 + Agent 트랙 일원화. 게이트 인프라는 PM 유지 — 헌법 1-4 개정 완료), ④ 균형 보정: **Incident 그룹핑 백엔드 → PM**, **Qual 4지표 취합 → 팀원 A(김민지)**, ⑤ Should 항목 자동 강등 (S8/S9, Slack 알림 등은 여유 시에만).

---

## 역할 분담

### 👑 PM/PO & Product Engineer — 윤준호

| 영역 | 담당 업무 |
|------|----------|
| 총괄 | JSON API Contract·EAL 설계, DB 스키마(v4.4: incidents, limit_corrections, wafer_dispositions, sim_events), 문서 관리 |
| **시뮬레이터** | 확장 1차(멀티챔버 복제 + 시나리오 주입기) / 2차(QUAL 모드 + 시나리오 라이브러리 + Scorecard) + **fdc.correction(recipe) 구독 → setpoint 반영 인터페이스 (v4.5)** — `docs/시뮬레이터_스펙_v1.md` |
| **승인 워크플로 인프라** | LangGraph 그래프 골격 + 상태머신(interrupt + Postgres 체크포인터), 승인 API(`/incidents/{id}/decision`), **Incident 그룹핑 + lifecycle 백엔드** (★B에서 이관). Supervisor **판단 로직은 C 소유** — PM은 그래프에 노드로 탑재·계약 검증 |
| **React 대시보드** | S0~S7 + S11 (Must 9화면) — `docs/프론트_화면_정의서_v1.md`. S8~S10은 여유 시 |
| 발표 | 데모 대본, PPT, Dry Run 주관 |

> ⚠️ **부하 경고**: React 전환 + 시뮬레이터 확장 + Supervisor가 모두 PM에 몰려 있음. 완충 장치: ① 차트/컴포넌트 라이브러리 적극 사용, ② S8~S10 과감히 포기 가능, ③ W7(E2E 주간)에 조1이 대시보드 지원 투입 가능하도록 설계 (API 계약 우선 확정)

### 🔍 조1 — 감지 스쿼드 (팀원 A, B) *~이번 주(W2)까지 EDA 심화 + 모델링 진행 중*

#### 팀원 A (김민지): MLOps Engineer — 추론 파이프라인 + CT 2종 + Qual 취합

| 영역 | 담당 업무 |
|------|----------|
| 추론 파이프라인 | `fdc.raw` 구독 → wafer 버퍼링 → Step×Window별 Feature 추출 → 앙상블 추론(C65) → SHAP Top-3 + `spc_flags` 병렬 → `fdc.prediction` 발행 |
| Autoencoder | Drift/Anomaly Score 산출, **CT②**: Qual 데이터 기반 재학습 잡 (승인 트리거 연동) |
| **Model R2R ★v4.5** | Cycle 초반 Residual 추적 → Bias 자동 update (상한 clamp + ct_decisions 기록, 초과분 Incident 신호). CT①은 **PM Cycle 종료 트리거** + sliding window로 재정의 |
| **Qual 취합 ★** | Qual 4지표(AE Score·C65는 자체 산출, TTTM·Nelson은 B API) 취합 → S7 판정 데이터 공급 |
| **CT①** | 실측 Y 채점 → 자동 재학습 → champion–challenger 평가 → MLflow 버전 관리 (배포 게이트 — 헌법 3-3) |
| 운영 | 멀티챔버 병렬화, Consumer 멱등 처리, Dockerfile |

#### 팀원 B (송아름): Smart SPC Engineer — 판정 엔진 + **실력치 엔진** ★이관

| 영역 | 담당 업무 |
|------|----------|
| Nelson Rules | N1~N8 판정 → `spc_violations` 기록. **Window 단위 집계** (과도 C42=1 / 정착 — v4.4 신규) |
| TTTM | fleet median 기본 + Qual 스냅샷 보조, 역방향 룰(다수 동시 이탈 → 참조 의심) |
| Context Score | 심각도 산출 + **단일 `fdc.alert` 발행** (Incident 그룹핑은 PM 백엔드가 수행 — 균형 보정) |
| **실력치 엔진 ★** | **rolling mean±3σ 재산정** (멘토 확인 — EWMA 폐기), 2트랙(정기 자동 리캘리브레이션 + 이상 대응 승인), 재설정 폭 상한, 섀도 평가, **Recipe Tuning 정량 엔진(delta 산출 — v4.5, 실력치와 동일한 '수치는 B' 패턴)**, **`fdc.correction` 구독 → 한계 즉시 갱신** — *SPC 한계와 동일 도메인이라 B로 이관* |
| Qual 지원 | TTTM 갭·Nelson 산출만 (4지표 **취합·판정 화면 공급은 A** — 균형 보정) |

### 🤖 조2 — Agent 스쿼드 (팀원 C 신은비, 1인) *현재 RAG 구축 중*

#### 팀원 C (신은비): RAG & Agent Engineer — 통합 Agent Service (구 C·D 역할 겸임)

| 영역 | 담당 업무 |
|------|----------|
| **RAG 인프라** | Qdrant 전환(payload 필터), 4종 KB 구축·시딩, **PDF/PPT 페이지 단위 청킹 → Vision LLM → 적재, 임베딩 Qwen 계열 (v4.5 — 멘토 조언)**, Historical Case 합성 시딩 ≥1만 건 (사례 데이터 생성은 PM 시뮬레이터 지원) |
| **통합 Agent Service** | `fdc.alert` 구독 → **논리적 Agent를 하나의 서비스 내 tools로 병렬 실행 (리포트 3종 — v4.5)**: ① Recipe Tuning Agent(수치는 **B의 튜닝 엔진 API**, C는 Process KB 근거+리포트 — v4.5 신설), ② Limit Correction Agent(실력치 리포트 — 수치는 B 엔진 API), ③ Maintenance Agent(정비 리포트 — Error Manual RAG) |
| 원인 추론 | Root Cause Analysis — spc_violations + Process Knowledge DB 결합 |
| Evidence Card | 옵션별 근거 카드 + Disposition 권고, JSON 포맷 강제 + 재시도(헌법 6-3), 환각 제어 |
| **Supervisor Agent ★** | **4지선다** 판정(진짜 이상 / 공정 조건 이탈(Recipe) / 기준선 노후 / 에스컬레이션) + 세 옵션 순위 + Approval Brief 통합 생성 — PM의 LangGraph 골격에 판단 노드로 탑재 *(v4.5: Recipe 옵션 추가)* |
| 수합 규격 | 병렬 tool 3종 → Supervisor 입력 규격 자체 설계 (자기 완결) |

> **겸임이 성립하는 근거**: C와 D는 "같은 구조(alert 구독 → KB 검색 → 리포트)의 Agent 2개"라 하나의 서비스로 자연 통합되고, v4.4가 이미 "하나의 Agent Service 안에 tools로 구현"을 명시. 유일하게 이질적이던 **정량 계산(실력치 재산정)만 B로 분리**하면 C는 순수 RAG/LLM 트랙이 됨.

---

## 헌법 관련 확인 사항

- 헌법 1-2 "팀원 C(실력치)와 D(Manual) 병렬 구독" → **논리적 Agent 2종의 병렬 실행으로 충족** (물리 담당자는 신은비 1인). 헌법 문구 수정 불요, 해석 합의만 기록
- 헌법 1-4 **개정 완료(2026-07-03)**: Supervisor 판단 로직 = 팀원 C / 게이트 인프라 = PM. 승인 게이트가 Supervisor 통합 뒤 한 곳뿐이라는 원칙은 불변
- C 부하 보정: Cold Start 시딩용 **시뮬레이션 사례 데이터 생성은 PM(시뮬레이터 소유자)이 제공** — C는 적재·인덱싱만
- `src/agent_c_r2r/`·`src/agent_d_manual/` 디렉토리 → 통합 서비스 디렉토리(예: `src/agent_service/`)로 재편 시 **PM 승인 필요** (헌법 3-1) — 팀 결정 사항
- 스코프 가드: Must = 시연 시나리오 1·2의 E2E + Must 화면 9개. **Should(S8 KPI, S9 자연어 질의, Slack 알림)는 W7 여유 시에만** — 인력 25% 감소의 공식 완충
