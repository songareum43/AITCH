# 일정 v3 — Task 단위 상세 (4인 체제, ~8/19)

> 2026-07-06 개정 (v2 → v3, v4.5 병합). 종료(발표): **8/19(수)**. 잔여 약 6주.
> 표기: 담당-주차-순번 (예: B3-2 = 팀원 B, W3, 2번). 담당: A=김민지, B=송아름, C=신은비, P=PM 윤준호. ⛓ = 선행 의존성, ✅ = 완료 기준(DoD).
> **마일스톤**: M1 알람 관통(W4末) → M2 승인 루프 관통·시나리오1 알파(W5末) → M3 시나리오2 관통·컨테이너화(W6末) → M4 E2E 통합(W7末) → **Code Freeze 8/13(목)** → 발표 8/19.
>
> **v3 반영 요지**: ① **Kafka 배선·Alert(fdc.alert)·Context Score = A+B 공동작업** — 인터페이스 계약 단일 고정 후 A·B가 함께 구현, sim_events Scorecard로 검증, 물리적 안착 B(D0-1·D0-2·B4-1). ② **B 예측치 보조 모니터링** 신설(B5-3) — 가상 센서 + model_version 리셋. ③ **B 본업 병렬 개발 보장 명시** — Nelson/TTTM(B3-1·B4-2)은 `fdc.raw`만 의존, A 지연과 무관. ④ **공동작업 규칙** 완충에 추가. ⑤ **v4.5 병합 (7/6)**: Recipe R2R task군(B5-4 정량 엔진·C 리포트 3종·P5-3 적용 인터페이스·P6-4 시나리오3 관통), Model R2R(A4-3), R² 긴급 검증(A3-R), CT①=PM Cycle 종료 트리거, RAG 개정(Vision LLM·Qwen·1만건).

---

## W2 (6/29~7/5) — 완료

| ID | 담당 | Task | ✅ 완료 기준 |
|----|------|------|------------|
| A2-1 | A | EDA 심화 분석 (데이터 사전 v3 기반 — Step×Window 구조, C42 과도/정착 분리 검증) | EDA 노트북 + Feature 후보 목록 공유 |
| A2-2 | A | 모델링 개선 실험 (v1 RMSE 76.12 대비 — window 분리 feature 효과 측정) | 실험 결과 표 (M1 지표 방향성) |
| B2-1 | B | EDA 심화 — 센서별 실력치 초기값 산출 검증 (Chamber×Recipe×Step×Window 통계) | 초기 실력치 테이블 초안 |
| C2-1 | C | RAG 구축 (진행 중) — Qdrant 전환 착수, 매뉴얼 청킹 재점검 | Qdrant 로컬 기동 + 기존 임베딩 이관 계획 |
| P2-1 | PM | 문서 세트 확정 (기획서 **v4.5**·RnR v3·일정 v3·데이터 사전 v3) 팀 공유 + 헌법 합의 | 팀 리뷰 승인 |
| P2-2 | PM | `fdc.correction`·`is_qual` 스키마 확정 배포 (헌법 2-2 소비자 리뷰) | API_Contract 명세서 갱신 |
| **D0-1** | **P(계약)+A+B** | **Alert 페이로드 입력 스키마 단일 고정** (Nelson·TTTM·drift_score·(옵션)c65) — 공동작업 계약 경계. **계약 포크 금지** *(v3)* | API_Contract에 alert 입력 스키마 확정 |
| **D0-2** | **A+B 공동** | **Kafka 공통 배선** (프로듀서/컨슈머 유틸·직렬화·Consumer Group 배선) 공동 구현. 토픽·계약 정의는 PM(P2-2) *(v3 신규)* | A·B가 같은 유틸로 발행/구독 동작 |

## W3 (7/6~7/12) — 코어 착수 ★현재 주

| ID | 담당 | Task | ⛓ | ✅ |
|----|------|------|----|----|
| A3-1 | A | 추론 파이프라인 실시간화: fdc.raw 구독 → wafer 버퍼 → Step×Window Feature → 추론 → fdc.prediction 발행 | P2-2 | 라이브 스트림에서 wafer당 예측 1건 발행 |
| A3-2 | A | SHAP Top-3 + `spc_flags` 병렬 채널 구현 (순위 개입 금지 — 헌법 3-3) | A3-1 | prediction 페이로드 검증 |
| A3-R | A | **★긴급: R² 검증** *(v4.5)* — 현 모델 R² 비정상 고평가 → 누수(헌법 1-3) 여부 점검, RMSE+R² 리포트 | — | 검증 리포트 (이번 주 내) |
| A3-3 | A | AE Drift/Anomaly Score 산출 연동 (→ Context Score 입력으로 공급) | A3-1 | 스코어가 fdc.alert 입력으로 공급 |
| B3-1 | B | Nelson N1~N8 전체 구현 + **Window 단위 집계**(C42 기반 2윈도우). **입력 = fdc.raw만 (C65 불필요)** *(v3)* | B2-1 *(A 무관)* | 유닛테스트 8/8 룰 통과 |
| B3-2 | B | spc_violations·tttm_comparisons DB 적재 | B3-1 | 라이브 적재 확인 |
| C3-1 | C | Qdrant 마이그레이션 완료 + KB 구축 — **5타입 체계** *(2026-07-07 C 제안 채택)*: 벡터 3컬렉션(error_manual·process_knowledge·historical_case, `_v1`) + PG 이력 2종(limit·recipe corrections) 겸용 (payload: equipment/chamber/sensor/rule_id/PM근접 + **doc_id/case_id 페어링 키**) | C2-1 | 필터+벡터 검색 쿼리 동작 |
| C3-2 | C | Cold Start 시딩 — 공개 매뉴얼(**페이지 청킹→Vision LLM 캡션→적재**, 파서·임베딩은 C 벤치 후 확정 — D7 위임) + 시뮬레이션 사례 적재 (**사례 생성은 PM 제공** — `generate_synthetic_cases.py` 전달됨, W6까지 누적 합성 ≥1만 건 목표) | C3-1, P3-1 | KB별 최소 문서 수 확보 |
| P3-1 | PM | 시뮬레이터 확장 1차: 멀티챔버 복제(오프셋+노이즈) + 시나리오 주입기(YAML) | P2-2 | drift 시나리오 1개 주입 → B의 알람 발생 |
| P3-2 | PM | React 스캐폴드 + FastAPI Gateway 뼈대 + WebSocket/SSE 채널 | — | S0 레이아웃 + /health 연동 |

> **병렬 개발 보장** *(v3)*: B3-1·B3-2 및 W4의 B4-2(TTTM)는 **`fdc.raw`만 의존** — A3-x가 늦어도 B 본업은 착수·완료 가능. B가 A 산출물(`fdc.prediction`)에 의존하는 건 예측치 보조 모니터링(B5-3)뿐이며 이는 부가 기능.

## W4 (7/13~7/19) — 알람 파이프라인 관통 ★M1

| ID | 담당 | Task | ⛓ | ✅ |
|----|------|------|----|----|
| A4-1 | A | 예측 결과 DB 적재 + FastAPI 조회 엔드포인트 + 멀티챔버 병렬화 | A3-1 | S1 데이터 소스 제공 |
| A4-2 | A | CT① 채점 파이프라인 뼈대 (실측 Y 대조 → RMSE·R² 로그) | A3-1 | 채점 리포트 자동 생성 |
| A4-3 | A | **Model R2R** *(v4.5)* — Cycle(C33 리셋) 초반 residual 추적 → bias 자동 update (상한 clamp + ct_decisions 기록, 초과=Incident 신호) | A4-2 | bias 보정 동작 + 기록 확인 |
| **B4-1** | **A+B 공동** (안착 B) | **Context Score + 단일 fdc.alert 공동 구현**: D0-1 계약 위에서 A·B가 함께 scoring 구현 → **sim_events Scorecard로 오탐/미탐 검증**, 물리적 안착 B 서비스. 입력 = **Nelson+TTTM+AE(drift_score) 확정**, `predicted_c65` 포함 여부는 **B7/config 결정 반영** *(v3 개정)* | B3-1, A3-3, D0-1 | scoring 확정 + alert 페이로드 계약 검증 |
| P4-3 | PM | **Incident 그룹핑 백엔드** (chamber+시간창 → incident_id, 병합 규칙) ★B에서 이관 — Alert 2단 수렴 中 사건 단위 | B4-1 | alarm storm 시나리오에서 Incident 1건 |
| B4-2 | B | TTTM: fleet median 참조 + 역방향 룰(다수 동시 이탈 → 참조 의심 플래그). **입력 = fdc.raw만** *(v3)* | P3-1 *(A 무관)* | multi_chamber 시나리오 검증 |
| B4-3 | B | **실력치 엔진 1차**: rolling mean±3σ 재산정 (멘토 확인 산식) + 재설정 폭 상한 + 정기 리캘리브레이션(자동) | B2-1 | 재산정안 산출 API |
| C4-1 | C | fdc.alert 구독 + **병렬 tool 3종** 뼈대 *(v4.5: +Recipe Tuning — 수치는 B5-4 API)* (실력치 리포트: B4-3 API / 정비 리포트: Error Manual RAG) | B4-1, C3-1 | alert 1건 → 리포트 3건 생성 |
| C4-2 | C | Evidence Card 포맷 + JSON 강제·재시도 (헌법 6-3) | C4-1 | 스키마 검증 통과율 측정 |
| P4-1 | PM | LangGraph 상태머신 (interrupt + Postgres 체크포인터) + approval_records 연동 | — | Pending 생성→resume 동작 |
| P4-2 | PM | React S1(모니터링)·S2(SPC 차트 — 실력치 오버레이) | A4-1, B3-2 | 라이브 차트 렌더 |

## W5 (7/20~7/26) — 승인 루프 관통, 시나리오 1 알파 ★M2

| ID | 담당 | Task | ⛓ | ✅ |
|----|------|------|----|----|
| A5-1 | A | CT① champion–challenger 평가 + MLflow 버전 관리 — **트리거 = PM Cycle 종료, sliding window 3개월 상당 (v4.5 멘토 확정)**. **model_version을 fdc.prediction에 명시** (B5-3 리셋용) *(v3)* | A4-2 | challenger 탈락/승격 자동 판정 + version 필드 발행 |
| A5-2 | A | AE 재학습 잡 (CT② — Qual 데이터 입력, 승인 트리거 대기 형태) | A3-3 | 수동 트리거로 재학습 완료 |
| B5-1 | B | 실력치 엔진 완성: 섀도 평가 + **fdc.correction 구독 → 한계 즉시 갱신** | B4-3, P2-2 | 승인→한계 갱신→차트 반영 E2E |
| B5-2 | B | Qual 지표 중 TTTM 갭·Nelson 산출부 | B4-2 | API로 2지표 제공 |
| **B5-3** | **B** | **예측치 보조 모니터링** *(v3 신규)*: fdc.prediction 구독 → `predicted_c65`를 챔버별 rolling 버퍼에 "가상 센서"로 적재 → 기존 Nelson 엔진 재적용. **model_version 변경 시 예측치 버퍼 리셋**. *부가 기능 — 지연 시 강등 가능* | A5-1, B3-1 | 예측치 추세 룰 동작 + 버전 변경 시 리셋 확인 |
| **B5-4** | **B** | **Recipe Tuning 정량 엔진** *(v4.5, 회의 합의 필요)*: A의 SHAP 상위 센서 + sensor_map(센서→setpoint) → 과거 데이터 감도 통계로 delta 산출 + 상한(D6) 체크 — 보정 엔진의 Recipe 확장, '정량은 B·근거는 C' 패턴 | B4-3, A3-2 | 튜닝안 산출 API (파라미터·delta·근거 통계) |
| A5-3 | A | **Qual 4지표 취합** (AE·C65 자체 + B의 2지표) → S7 판정 데이터 공급 ★B에서 이관 | A5-2, B5-2 | qual 시나리오 입력 시 4지표 통합 출력 |
| C5-1 | C | Root Cause Analysis + **Recipe Tuning 리포트 조립** (수치는 B5-4 API — C는 Process KB 근거+서술) *(v4.5)* | C4-1, B5-4 | 원인 후보+튜닝안+근거 출력 |
| C5-2 | C | 병렬 tool 3종 → Supervisor 입력 규격 확정 + 환각 제어 튜닝 | C4-2 | 스키마 검증 통과 |
| C5-3 | C | **Supervisor Agent 판단 로직** — **4지선다** *(v4.5)* + 세 옵션 순위 + Approval Brief 통합 ★PM에서 이관 (헌법 1-4) | C5-2 | Brief 1건 생성 (세 옵션+순위+근거) |
| P5-1 | PM | LangGraph 그래프에 C의 Supervisor 노드 탑재 + 승인 API (approve/modify/reject/escalate) 완성 | P4-1, C5-3 | **시나리오 1 알파: 주입→알람→Brief→승인→실력치 반영 관통** |
| P5-2 | PM | React S3(승인 큐)·S4(Brief)·S5(수정 승인 모달) | P5-1 | 화면에서 승인 실행 |
| P5-3 | PM | 시뮬레이터 확장 2차: QUAL 모드 + qual_pass/fail 시나리오 + **fdc.correction(recipe) 구독→setpoint 반영** *(v4.5)* | P3-1 | is_qual wafer 발행 + recipe 반영 동작 |

## W6 (7/27~8/2) — 시나리오 2 관통 + 컨테이너화 ★M3

| ID | 담당 | Task | ⛓ | ✅ |
|----|------|------|----|----|
| A6-1 | A | CT② 승인 연동 완성 (S7 승인 → AE 재학습 → 모델 교체) | A5-2, P6-2 | 시나리오 2 내 재학습 동작 |
| A6-2 | A | Dockerfile + Consumer 멱등 처리 + 예외 핸들링 | A4-1 | 재시작 시 중복 Incident 0건 |
| B6-1 | B | Qual 통과 시 실력치 재산정 + Qual 스냅샷 저장 | B5-1 | 시나리오 2 연동 |
| B6-2 | B | Dockerfile + 장시간 스트리밍 안정화 | — | 24h 무중단 테스트 착수 |
| C6-1 | C | Disposition 권고 로직 (wafer별 SCRAP/RELEASE + 근거) | C5-1 | S6 데이터 공급 |
| C6-2 | C | 비동기(asyncio) 최적화 + LLM 실패 예외 처리 + Dockerfile | C4-1 | slow-path 지연 목표 내 |
| P6-1 | PM | Incident lifecycle 백엔드 (verifying→closed/reopened) + 타임아웃 정책 | P5-1 | reopen 시나리오 동작 |
| P6-2 | PM | React S6(Disposition)·S7(Qual) + **시나리오 2 관통** | P5-3, B5-2 | 주입→Qual 화면→승인→재학습+재산정 E2E |
| P6-3 | PM | S11(시뮬레이터 패널) 1차 — 시나리오 리스트+실행 | P5-3 | 화면에서 시나리오 발동 |
| P6-4 | PM | **시나리오 3 관통 (Recipe R2R Closed Loop — v4.5)**: 공정 이탈 주입 → C 튜닝안 → 승인 → fdc.correction(recipe) → 시뮬레이터 반영 → 효과 검증(B 섀도 평가 재활용) | P5-3, C5-1, B5-1 | 주입→승인→setpoint 반영→분포 정상화 E2E |

## W7 (8/3~8/9) — E2E 통합 ★M4

| ID | 담당 | Task | ✅ |
|----|------|------|----|
| ALL7-1 | 전원 | **E2E 빅뱅 통합**: docker-compose 전체 기동, 시나리오 라이브러리 전 항목(drift/qual×2/spike/storm/multi-chamber) 실행 | Scorecard 전 항목 산출 |
| ALL7-2 | 전원 | 버그 픽스 스프린트 (M12 라우팅 커버리지 100% / M13 중복 승인 0건 달성) | Tier 1 지표 측정표 |
| P7-1 | PM | Scorecard 뷰(S11 탭) + 지표 자동 채점 | 정답 대조표 생성 |
| P7-2 | PM | (여유 시) S8 KPI·S9 자연어 질의 — **미착수여도 실패 아님** | — |
| A7-1 | A | 24h+ 스트리밍 OOM/타임아웃 디버깅 | 무중단 통과 |
| C7-1 | C | 엣지 케이스 LLM 예외 (유사 사례 0건, KB 미커버 알람) | 예외 시 서비스 무중단 |

## W8 (8/10~8/16) — 폴리싱 & Freeze

| ID | 담당 | Task | ✅ |
|----|------|------|----|
| ALL8-1 | 전원 | 시연 리허설 1차 (8/11) → 버그 우선순위 픽스 | 리허설 로그 |
| P8-1 | PM | UX 폴리싱 + 데모 대본 + PPT 초안 | 대본 v1 |
| ALL8-2 | 전원 | **Code Freeze 8/13(목)** — 이후 치명 버그만 hotfix | main 태깅 |
| ALL8-3 | 전원 | 문서화 마감 (아키텍처 다이어그램, 각 모듈 README, CHANGELOG) | 문서-코드 동기화 (헌법 4-3) |
| ALL8-4 | 전원 | 리허설 2차 (8/14) + PPT 확정 | Dry Run 통과 |

## 최종 주 (8/17~8/19)

| 날짜 | Task |
|------|------|
| 8/17(월) | 최종 리허설 (풀 시나리오 2회) + 데모 환경 스냅샷 백업 |
| 8/18(화) | 예비일 (환경 이슈·발표 자료 미세 수정만) |
| **8/19(수)** | **최종 발표** — 시나리오 1(Drift→실력치) + 시나리오 2(Qual→재학습) + 시나리오 3(Recipe R2R Closed Loop — v4.5) + Scorecard 공개 |

---

## 리스크 & 완충 규칙

1. **PM 부하 초과 시**: S8~S10 즉시 포기 → 그래도 초과 시 S11 Scorecard를 화면 대신 노트북 리포트로 대체
2. **C(신은비, 1인 Agent) 지연 시**: 우선순위 = Supervisor(C5-3) > Evidence Card > Root Cause(C5-1 축소 가능) — Supervisor가 원인 추론 없이 순위만 내도 시연 성립. 그래도 지연 시 Supervisor를 PM이 인수
3. **모델 개선(A2-2) 실패 시**: v1(RMSE 76.12) 유지로 진행 — M1은 개선 실험 기록으로 방어
4. **공동작업(D0-1·D0-2·B4-1) 관련** *(v3)*: Kafka 배선·Context Score 공동작업은 **D0-1 계약 고정 후에만** 착수 — 계약 없이 착수 금지. 예측치 보조 모니터링(B5-3)은 **부가 기능**이라 일정 압박 시 W7 이후로 강등/생략 가능(본업 무영향)
5. **공동작업/학습** *(v3)*: 공동작업 항목도 인터페이스 계약은 단일(포크 금지). 자기 크리티컬 패스 위협 시 즉시 축소 (인력 25%↓·Code Freeze 8/13 제약)
6. **주간 게이트**: 매주 금요일 마일스톤 점검 — 2주 연속 지연 항목은 Won't로 강등 (PM 결정)
7. ~~멘토 답변 대기~~ **전 항목 해소 (7/6)**: 참조 방식(Box Plot)·관리 단위(Step)·산식(rolling±3σ)·재학습(Cycle)·R2R(부활) 확정. 이후 신규 답변은 W5 이전 도착분만 설계 반영
8. **B5-4(Recipe 정량 엔진)는 회의에서 B 본인 동의 필요** — 부담 시 폴백: A가 모델 what-if 방식으로 산출 (Model R2R과 묶음)

---

## 빌드 백로그 — 기획 마감(2026-07-08) 시 이월된 구현 항목

> 사이클 세계관은 `사이클_정의_v1.md`로 동결됨. 아래는 설계는 확정됐고 **해당 task 착수 시 자연 편입**될 구현 세부 — 미리 스키마/코드를 뜯지 말고, 착수 시점에 반영한다. (잊음 방지용 고정 메모)

| # | 항목 | 붙는 task | 내용 |
|---|------|----------|------|
| BL1 | **incidents.incident_type 컬럼 추가** | P4-3 / P6-1 (Incident 백엔드) | 신규 결정 10(레짐 전환 Incident) — `incident_type` 컬럼 신설(ALTER, 헌법 3-2 허용), `regime_transition` 값 사용. 종결 = Phase 2 + R9 완료 |
| BL2 | **전이 원장 테이블 신설** | A4-3 (Model R2R) | 신규 결정 9(라벨-프리 프라이어) — 요란 전이마다 (Δ채널 벡터·ΔY 점근·τ·A) 기록 → 기울기·템플릿·임계 재캘리브레이션. 신규 테이블(헌법 3-2 허용), CHANGELOG 기록 |
| BL3 | **프라이어 주입 서브태스크** | A4-3 (bias 초기값) / P5-3 (시뮬 QUAL) | 신규 결정 9 — 요란 판정 시 C17 프라이어를 bias 초기값으로 주입 + '추정' 플래그, D+60 라벨 도착 시 rolling 인수. 스크립트 검증분(check_c17_prior·check_prior_ensemble v1·v2·check_transient_tracker) 재료 활용 |
| BL4 | **hour 프로파일 적용** | P5-3 / 합성 Y 생성기 | `config/hour_profile_v1.csv`(진폭 41) — **합성 Y 생성 단계에서만** 적용(리플레이엔 이중 계상 금지, 사이클_정의 §3) |
| BL5 | **pm_log verdict 필드 + 플래그 트리거 전환** | A 모델링 (리네임) | `is_high_regime` 트리거를 유형(major) → **Qual 요란 판정**으로. pm_log에 verdict 필드 추가. 현 데이터 값 동일 — 민지님 모델링 완료 후 |

> 외부 확정 대기(멘토 Q5·Q6, B의 P1 σ-단위, C25 채택)는 `사이클_정의_v1.md` §5-1 보류 칸 참조 — 도착 시 config·문서 갱신.
