# 팀 R&R 정의서 v4 — 4인 체제 (W3 리베이스·기획 마감 확정분 반영)

> 2026-07-10 개정 (v3 → v4). 사유: **일정 v4 리베이스라인**(A·B W3 = 모델링 심화 실적 공식화) + **기획 마감(7/8) 확정분 역할 편입**(`사이클_정의_v1.md` 동결).
> **구성**: PM/PO 윤준호 · 팀원 A 김민지 · 팀원 B 송아름 · 팀원 C 신은비.
> **배분 원칙 (v4 한시 수정)**: PM/PO 부하 집중은 허용. A·B·C 균등 원칙은 유지하되, **W4~W6은 A·B 크런치 구간으로 한시 허용** — P·C의 지원 슬롯 투입으로 보정 (매주 금요일 게이트 재점검, W7부터 균등 복원).
> 기준 문서: 기획서 **v4.5**, **사이클_정의_v1 (🔒 동결)**, 일정 **v4**.
>
> **v4 반영 요지**: ① **크런치 지원 모델 신설** — P·C 조기 완료 시 지정 슬롯 투입, 오너십 이동 없음. ② **B**: Qual 지표 'TTTM 갭' → **'σ-갭 판정식'** 대체(F12), **가한계 3단계·Y-임계 레짐 갱신·TTTM 유예**(신규 결정 1·2·3·4·8) 신규 소유, config 결정 2건. ③ **A**: Model R2R **확정 방식**(당 사이클 rolling bias·fdc.actual 구독·라벨-프리 프라이어·전이 원장 — 신규 결정 5·7·9), 성능 평가 = **레짐 홀드아웃 기준화**, pm_log verdict(BL5). ④ **C**: **LLM 서빙 인프라**(vLLM 셀프호스팅 — 외부 API 미사용) 신설, **레시피 손잡이 매핑 테이블**(F16). ⑤ **PM**: mock alert publisher·fdc.actual publisher·합성 사례 재생성·시나리오 4·레짐 전환 Incident(신규 결정 10). ⑥ B5-4 = **B 확정(7/10 합의 종결)**, 폴백은 일정 지연 시에만(A what-if 폐기 → W7 이월+PM 지원).
>
> (v3 대비 **역할 배분 골격 불변** — 신규 task 소유·지원 슬롯·지표 대체만 반영. v3의 협업 모델·Alert 2단 수렴·병렬 개발 보장 전부 유효)

---

## 역할 분담

### 👑 PM/PO & Product Engineer — 윤준호

| 영역 | 담당 업무 |
|------|----------|
| 총괄 | JSON API Contract·EAL 설계, DB 스키마(incidents, limit_corrections, wafer_dispositions, sim_events, quals), 문서 관리, **사이클_정의_v1 관리(동결 — 재오픈은 Incident 방식)** |
| **시뮬레이터** | 확장 1차(멀티챔버+주입기) / 2차(QUAL 모드 — 모든 개방 후 5장·고정 표준 조건 R7 + 시나리오 라이브러리 + Scorecard) + fdc.correction(recipe) 구독→setpoint 반영 + **fdc.actual publisher**(label_delay 2개월, Qual wafer 미발행) *(v4)* + **mock fdc.alert publisher**(D0-1 계약 그대로, C·Incident 백엔드 조기 착수용 — B4-1 완료 시 오프) *(v4)* + **합성 사례 재생성**(Q6 is_success='개선' 재정의 → C 전달) *(v4)* + (여유 시) **시나리오 4: BM→정비** *(v4)* |
| **승인 워크플로 인프라** | LangGraph 골격 + 상태머신(interrupt + Postgres 체크포인터), 승인 API, Incident 그룹핑 + lifecycle 백엔드 + **레짐 전환 Incident(신규 결정 10·BL1: incident_type 컬럼, 요란~Phase2+R9 수명, 후속 알람 병합)** *(v4)*. Supervisor 판단 로직은 C 소유 — PM은 노드 탑재·계약 검증 |
| **Alert 2단 수렴 中 사건 단위** | Incident 병합 = PM 소유 (wafer 판정은 B, 사건 조율은 중립 지대) — v3와 동일 |
| **Kafka / 계약** | 계약 정의는 API Contract 단일 진실원으로 PM 소유. 배선/구현은 A+B 공동 — 계약 포크 금지. **mock publisher도 동일 계약 사용(포크 아님)** + **fdc.actual 스키마 v4.6 확정·소비자 A 리뷰(P4-6 — P2-2 후속, 헌법 2-2)** *(v4)* |
| **React 대시보드** | S0~S7 + S11 (Must 9화면). S8~S10은 여유 시 |
| **지원 슬롯** *(v4)* | 자기 주간 task 조기 완료 시: A4-1(Gateway 연동)·A4-3(프라이어 스크립트 check_c17_prior 등 모듈화 인계)·A6-2(compose)·C4-3(AWS 계정·비용, 상시) |
| 발표 | 데모 대본, PPT, Dry Run 주관 |

> ⚠️ **부하 경고 (v4 갱신)**: React + 시뮬레이터 확장(actual·mock·QUAL) + Incident 백엔드 + 지원 슬롯이 PM에 집중. 완충: ① 차트/컴포넌트 라이브러리, ② S8~S10 포기 가능, ③ 지원 슬롯은 '조기 완료 시'에만 — PM 자신의 크리티컬 패스(P4-1·P5-1·P5-3) 우선.

### 🔍 조1 — 감지 스쿼드 (팀원 A, B)

#### 팀원 A: MLOps Engineer — 추론 파이프라인 + CT 2종 + Model R2R + Qual 취합

| 영역 | 담당 업무 |
|------|----------|
| **모델링 (W3 실적)** *(v4)* | 시간(레짐) 기준 재분할·C23_te 재계산, **레짐 홀드아웃 평가**(A3-R R² 누수 검증 흡수 — 원인: 랜덤 CV 레짐 착시+C23 프록시), 피처 유지 계약(시간 6종+C6+C17 필수, C11 wf_min 권장), C25 결정(기각 확정 7/10 — 레짐 프록시). **이후 모든 성능 주장은 레짐 홀드아웃 기준** (신규 결정 6) |
| 추론 파이프라인 | fdc.raw 구독 → wafer 버퍼링 → Step×Window Feature → 앙상블 추론(C65) → SHAP Top-3 + spc_flags 병렬 → fdc.prediction 발행 (확정 피처셋 기준) |
| Autoencoder | Drift/Anomaly Score 산출 (→ Context Score 입력), CT②: Qual 데이터 재학습 잡 — **정식 재학습 시점 = Phase 2 예약** (R6) *(v4)* |
| **Model R2R ★ (확정 방식)** *(v4)* | **당 사이클 rolling bias 한정**(이전 사이클 잔차 전이 기각 — F8 실증), **fdc.actual 구독**(label_delay 2개월), 상한 clamp(±1×RMSE)+ct_decisions 기록, 초과=Incident 신호(기존 레짐 Incident 귀속), 경계=**요란 판정 PM**(신규 결정 5), 자동 적용 최소 표본 50. **+라벨-프리 프라이어**(요란 시 C17 델타×앵커 기울기 → bias 초기값+'추정' 플래그, 감쇠 템플릿, D+60 rolling 인수 — 신규 결정 9) **+전이 원장 테이블**(BL2) **+pm_log verdict 필드**(판정 기반 플래그 전환 — BL5) |
| **Qual 취합 ★** | Qual 4지표(AE·C65는 자체 — **C65는 proxy 예측값, 과도기 기여 없음 명시** / **σ-갭·Nelson은 B API** *(v4 — 구 TTTM 갭 대체)*) 취합 → S7 판정 데이터 공급 |
| **CT①** | 실측 Y 채점 → **일간 슬라이딩 재학습**(창 365일 + 완결 요란 레짐 조항 — *2026-07-22 재확정, 멘토 7/21. 구 "PM Cycle 종료·3개월"*) → champion–challenger(**평가셋 = 레짐 홀드아웃 + 최근 라벨 가중** *(v4)*) → MLflow 버전 관리 (배포 게이트 — 헌법 3-3). 입력 드리프트(PSI·AE)는 재학습 아닌 서빙 보호·에스컬레이션 |
| 운영 | 멀티챔버 병렬화, Consumer 멱등, Dockerfile (지원 슬롯: P) |
| **공동작업 ★** | Kafka 배선 · Alert(fdc.alert) · Context Score를 B와 공동 구현 — v3와 동일 |

#### 팀원 B: Smart SPC Engineer — 판정 엔진 + 실력치 엔진 + Context Score/Alert + 가한계

| 영역 | 담당 업무 |
|------|----------|
| **모델링 심화 협조 (W3 실적)** *(v4)* | 배포 bias 검증 예측 산출(F8 실증 협조) + P1 σ-단위 상한 검토 |
| Nelson Rules | N1~N8 판정 → spc_violations 기록. Window 단위 집계(과도 C42=1/정착). 입력 = fdc.raw만 — C65 불필요 *(7/10 착수, W4 초 완료)*. **KEEP\* 6그룹은 σ-존 룰(N1·N5~N8) 제외·σ-무관(N2·N3·N4)만 + N1 분위수 대체 (결정 B-2 확정 7/10, Scorecard 미탐 0건 가드)** |
| TTTM | fleet median 기본 + Qual 스냅샷 보조, 역방향 룰. **가한계 챔버 유예 + median 표본 제외**(M1 — 신규 결정 8, B6-3에서 부착) *(v4)* |
| **공동작업: Kafka·Alert·Context Score ★** | A와 공동 구현 (물리적 안착 B) — v3와 동일. predicted_c65는 **심각도 가중 항으로 확정 (7/10)** — 단독 발동 불가, **가한계 Phase 0~1 가중 자동 0**, 가중치 값은 B4-1 착수 시 config(`context_score_pred_weight`) 기입 |
| 실력치 엔진 | rolling mean±3σ 재산정 — **KEEP\* 6그룹은 분위수 관리선 (결정 A 조합② 확정 7/10, 헌법 1-1 예외 2 — q값 config 등재 예정)**, 2트랙(정기 자동 리캘리 + 이상 대응 승인), 재설정 폭 상한, **섀도 평가(소급 채점 — drift 재설정·상한 초과만, Phase 2 제외·대기 없음, A5 11차 2026-07-22)**, fdc.correction 구독→한계 즉시 갱신. **현행 선 저장 = `control_limits`(v4.6 — method 컬럼·is_active, 초기 시딩 = initial_limits_v1 + 챔버 오프셋 shift)** |
| **가한계(Provisional) 3단계 ★** *(v4 신설 — 사이클_정의 편입)* | **Phase 0**(개방~Qual: 알람 억제) → **Phase 1**(중심 이동·광폭 4~5σ·provisional 플래그·**정기 리캘리 비활성** R2) → **Phase 2**(정착 1,000장: 정식 재산정 + **스냅샷 리베이스 R5** + Y-임계 1차 갱신). A7 차등(조용 10/요란 1,000 — 신규 결정 4), **신규 기준선 수립 분류**(A2·A3 상한 미적용, R9 승인 연동 — 신규 결정 2), **Y-임계 레짐 갱신**(B9 챔버별 — 신규 결정 1). *구 'Qual 통과 시 재산정+스냅샷 저장'(B6-1) 포함* |
| **Qual 지표** *(v4 개정)* | **σ-갭 판정식**(스냅샷 대비, 기준 산포=직전 사이클 전체·C12 제외·3σ·과도 제외 — F12·R1, 부트스트랩=seg1 시딩 R3) **+ Nelson** 산출 API (구 'TTTM 갭' 대체. 4지표 취합·화면 공급은 A) |
| **Recipe Tuning 정량 엔진 ★** | SHAP 상위 센서 + sensor_map → 감도 통계 delta API + 상한(D6) 체크 — 실력치와 동일한 '정량은 B' 패턴. **B 확정 (7/10 — 합의 안건 종결)**. 폴백은 담당 문제가 아니라 일정 지연 시에만 *(v4)*: A what-if 폐기 → W7 이월 + PM 지원 |
| 예측치 보조 모니터링 | fdc.prediction 구독 → 가상 센서 Nelson, model_version 리셋 — 부가 기능, W6 후순위(밀리면 W7 B7-1). 강등 조항 유지 |
| **config 결정 2건** *(v4)* | P1 σ-단위 상한(A2·A3 %→σ) + A4 rolling window N 재검토(처리율 231 정정) — B4-4 |

> **B의 개발 순서 원칙** (v3 유지): Nelson·TTTM 본업은 fdc.raw만으로 성립 — A 지연과 무관. 예측치 보조 모니터링만 A 산출물 의존(부가 기능).

### 🤖 조2 — Agent 스쿼드 (팀원 C 신은비, 1인)

#### 팀원 C (신은비): RAG & Agent Engineer — 통합 Agent Service

| 영역 | 담당 업무 |
|------|----------|
| **RAG 인프라** | Qdrant 전환 + **KB 5타입 구축·시딩 ✅(W3 완료)** — 임베딩 벤치(D7: bge-m3 기본+Qwen3·KORPatent hit@k) 포함. **시딩 ≥1만 건 7/11 선행 달성** (합계 13,481청크 — W6 목표 3주 앞당김). 잔여 = P4-5 v2분(`cases_synthetic_v2.jsonl`) **v2 컬렉션 재시딩** (4-2 덮어쓰기 금지) |
| **LLM 서빙 인프라 ★** *(v4 신설)* | 외부 API 미사용 — 로컬 셀프호스팅. **7/9~10 벤치 확정**: 임베딩 **bge-m3 hybrid**(MRR 0.901)·생성 **qwen3:30b-a3b**(판정 11/12·지연 1.8s)·**g5.xlarge 단일**(dual/g6e 불필요). **잔여**: 운영 vLLM+guided_json 전환 검증(벤치는 Ollama)·양자화(C4-3). 지원: PM(AWS 계정·비용) |
| **통합 Agent Service** | fdc.alert 구독 → 논리 Agent 3종 tools 병렬: ① Recipe Tuning(수치는 B API, C는 Process KB 근거+리포트) ② Limit Correction(수치는 B API) ③ Maintenance(Error Manual RAG). **mock alert(P4-4)로 조기 착수 — 실제 fdc.alert 토픽 경유라 헌법 1-2 정합** *(v4)* |
| **레시피 손잡이 매핑 테이블 ★** *(v4 신설)* | **SHAP 축→레시피 손잡이 변환의 단일 소스** (Process KB 적재, 튜닝안 리포트가 소비 — C6-3). **확정 손잡이 (7/11, 데이터 사전 🎛맵)**: 가스=C4·C5(모델 gain 3중 수렴)·파워=**C1**(C31은 실측이라 knob 아님)·시간=C41. **금지**: C12(Vdc 도장)·C17(온도 모니터) — SHAP 등장 시 레짐 신호. **temp·pressure**: setpoint 수집 밖 → 에스컬(W5까지), **temp는 W5부터 목표 지정형(BL8 채택)** |
| 원인 추론 | Root Cause Analysis — spc_violations + Process KB 결합 |
| Evidence Card | 옵션별 근거 카드 + Disposition 권고, JSON 강제+재시도(헌법 6-3), 환각 제어 |
| **Supervisor Agent ★** | 4지선다 판정 + 세 옵션 순위 + Approval Brief 통합 — PM의 LangGraph 골격에 판단 노드로 탑재 (헌법 1-4) |
| 수합 규격 | 병렬 tool 3종 → Supervisor 입력 규격 자체 설계 |
| **지원 슬롯** *(v4)* | 자기 주간 task 조기 완료 시: B4-3(rolling 통계)·B6-3(가한계 로직) — **자기 크리티컬 패스(Supervisor)가 항상 우선** (완충 규칙 2) |

---

## 개발 협업 모델 (v3 유지 + v4 크런치 지원 신설)

| 대상 | 방식 | 근거 |
|------|------|------|
| Consumer A/B 핵심 로직 | 오너 분할 (A=ML / B=SPC) | v3와 동일 |
| Kafka 배선 · Alert · Context Score | 공동작업 (A+B) | v3와 동일 |
| **크런치 지원 (W4~W6)** *(v4 신설)* | **P·C → A·B 지원 슬롯** | W3 모델링 심화 투입으로 A·B 코어가 1주 이월 — "일찍 끝나면 돕는다"를 사전 지정 슬롯으로 구조화 |

### 크런치 지원 슬롯 규칙 *(v4)*

1. **오너십 이동 없음** — 지원은 페어·리뷰·모듈 인계 방식. 설계 결정·최종 판단·DoD 책임은 오너.
2. **투입 조건** = 지원자 본인의 해당 주 task 조기 완료 (자기 크리티컬 패스 우선 — PM: P4-1·P5-1·P5-3 / C: C5-3 Supervisor).
3. **슬롯 우선순위**: ① A4-1(P) ② A4-3(P — 프라이어 스크립트 인계) ③ B4-3(C) ④ B6-3(C) ⑤ A6-2(P) ⑥ C4-3(P — 상시).
4. 지원 투입 여부는 **금요일 주간 게이트에서 차주 확정** (임의 투입으로 인한 이중 작업 방지).

### 공동작업 진행 방식·원칙 (v3 유지)

1. 인터페이스(계약) 먼저 단일 고정 — 계약 포크 금지 (mock publisher 포함).
2. A·B 함께 구현, 물리적 안착은 B 서비스.
3. 검증 = sim_events + Scorecard 자동 채점.
4. 설계 결정은 공동, 충돌 조정 기준은 B(안착 도메인 오너).

---

## 헌법 관련 확인 사항

- 헌법 1-2 (fdc.alert 단일 채널) ↔ **mock publisher(P4-4) 정합** *(v4)*: mock은 발행 지점만 시뮬레이터로 임시 대체하고 **실제 `fdc.alert` 토픽을 경유** — Agent 직접 호출 우회가 아님. B4-1 완료 시 오프
- 헌법 1-1 ↔ **가한계 3단계(B6-3) 정합** *(v4)*: Phase 1 가한계는 '신규 기준선 수립' 경로로 **Qual 승인 게이트 경유** (신규 결정 2 — A2·A3 상한 미적용은 레짐 전환 수립에만). Phase 0~1 중 정기 자동 리캘리 비활성(R2)은 1-1 예외 조건(무이상 상태)의 보수적 적용
- 헌법 1-4 (Incident당 동시 pending 1건) ↔ **레짐 전환 Incident(신규 결정 10)** 정합: 복귀→R9 신규 수립→CT②는 **순차 승인** (P3 해석 명문화, 2026-07-08)
- 헌법 1-4 개정(2026-07-03): Supervisor 판단 로직 = C / 게이트 인프라 = PM — 불변
- 헌법 3-2: B6-3의 quals·스냅샷 관련 컬럼 추가는 ALTER 허용 범위, BL1·BL2 신규 컬럼/테이블은 PR 사유 명시
- C 부하 보정: 합성 사례 생성은 PM 제공(P4-5 재생성 포함) — C는 적재·인덱싱만
- 스코프 가드: Must = 시나리오 1·2 E2E + Must 9화면 (v4에서도 불변 — 시나리오 3은 High, 시나리오 4는 Stretch)
- **미확정 항목** *(7/11 회의 후 최종 — 결정 대기 0건, 전부 시점부)*: ① 시점부 config 값 2건 — q_low/q_high(결정 A 구현 착수 시)·context_score_pred_weight(B4-1 착수 시), 둘 다 B 기입 ② **프라이어 ⓟ1 v8 재실측** (A — 감쇠 템플릿 거취, A4-3 착수 전) ③ 계약 v4.6 소비자 리뷰 (A·B·C — **월요일 슬랙 컨펌으로 대체**, 컨펌 즉시 actual publisher 온·P4-6 종결) ④ ~~BL8 채택 여부~~ **채택 확정 (7/11 PM)** — 목표 지정형 temp 축, 구현 = W5 P5-3(합성 Y 모드 편입)
- **7/11 회의 종결분**: 일정 v4·RnR v4 리베이스 전원 승인 · C3478 멘토 확정(선진행 값 그대로)+min_labels 50 컨펌 · 신규 결정 9·10 확정 · C2 σ-갭 교체 확정 · 결정 A·B 조합② 멘토 확인(헌법 1-1 예외 2 종결) · C54·C56 §0 C 리뷰 · task 소유 전건 확인
- **7/10 종결분** (참조): predicted_c65 = 심각도 가중 확정(Phase 0~1 가중 0) · B5-4 수임 확정 · 결정 A·B 조합② 확정(헌법 1-1 예외 2) · C25 기각 · control_limits DDL 승인(v4.6, 16테이블) · 파라미터 8종+B7 가중치 등재 · C6_1 baseline 제외 · D_CH5960 SPC 제외 · C54·C56 정착 이동 (**7/12 과도 재정정** — B raw-std 오류·PM 승인) · chamber 복제+오프셋 전달
