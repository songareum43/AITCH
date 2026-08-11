# AITCH (AI + ETCH) — 프로젝트 헌법

> 이 문서는 AITCH 프로젝트의 **불변 원칙**을 정의합니다.
> 모든 코드 리뷰(로컬 Claude Code, PR 자동 리뷰)는 이 문서를 기준으로 판단합니다.
> 이 문서의 변경은 반드시 PM/PO 승인이 필요합니다.
> **개정 이력**:
> - 2026-07-02 — 기획서 v4.3(멘토 피드백) 반영: 이상 대응을 Recipe 보정(R2R)에서 FDC 실력치 보정 + 정비 조치 + Wafer Disposition으로 전환. 승인 상태머신 LangGraph 구현 명시. Incident 단위 처리 원칙 및 Vector DB Qdrant 전환(FAISS 대체) 추가.
> - 2026-07-02 — 기획서 v4.4(팀 리뷰) 반영: SHAP-Nelson 독립 채널 원칙, Pipeline C(판정·기록)/E(원인 추론) 역할 경계, E fast/slow-path 분리, CT 재학습 2종(LightGBM 자동+게이트 / AE Qual 검증+승인) 추가.
> - 2026-07-03 — 4인 체제 재편(팀원 1인 이탈): 구 C·D 역할을 팀원 C(신은비)가 통합 Agent Service로 겸임(논리적 병렬 Agent 2종 유지), 실력치 재산정 엔진은 팀원 B(송아름) 이관, **Supervisor Agent 판단 로직 개발 주체를 PM/PO → 팀원 C로 변경** (게이트 인프라는 PM/PO 유지).
> - 2026-07-03 — 멘토 확인 반영: 실력치 재산정 산식 = **rolling mean ± 3σ** (EWMA 폐기), 1-1에 **정기 리캘리브레이션 자동 적용 예외** 신설 (상한 내 + 이력 기록 조건).
> - 2026-07-06 — 기획서 v4.5(멘토 정정) 반영: **Recipe R2R 부활** — "전면 금지"는 오해였음이 확인되어 **무승인 자동 적용 금지**로 완화 (SHAP 기반 튜닝안 → 승인 → 적용 → 검증 루프 포함). Supervisor 3지선다 → **4지선다**. **Model R2R**(Cycle 내 Residual Bias 자동 보정, 상한+기록) 신설. CT① 트리거 = **PM Cycle 종료**(sliding window) 확정.
> - 2026-07-06 — 팀원 A 제안 반영 (PM 승인): **dev 통합 브랜치 도입** (main·dev 직접 push 금지, 릴리스 PR 전원 승인), **자주 하는 실수 섹션** 신설 (당사자 1인 승인 머지), **CLAUDE.local.md 개인 설정 분리**, **TSR 트러블슈팅 이력**(docs/adr/) 도입.
> - 2026-07-10 — 팀원 B 제안 반영 (PM 승인): 1-1에 **예외 2 신설** — 비정규(치우침) KEEP\* 그룹 한정 **분위수 관리선 허용** (결정 A·B 조합②, Scorecard 미탐 0건 가드·위반 시 ±3σ 회귀). 멘토 사후 공유 방식.
> - 2026-07-21 — 팀원 A 제안 (lean-85 v2 이관, **본 PR 리뷰의 PM 승인으로 확정**): 3-3 모델 포맷에 **프레임워크 네이티브 포맷(`.json`/`.ubj`)·네이티브 로더 명시, 단일 부스터는 네이티브 우선** — pickle의 버전 결박 회피(실증: 원 제작 py3.12.10 → 인수 py3.14.3 무사고 로드), 장기 보존(4-1) 정합.
> - 2026-07-21 — **4-1 모델 버전 규칙 타입-우선 개정 (PM 권한 위임 → 팀원 A 확정)**: `models/<타입>/<버전>/` — `c65_predictor/`(v1_ensemble·v2_lean85) · `anomaly_ae/`(AE, 배치 예정). 사유: AE 등 모델 종류 증가로 평면 `v1/v2` 구분 불가. v1·v2는 git mv 이동(이력 보존), 모델 경로는 `params.yaml`(`lean85.model_search_glob`) 키화(6-4).
> - 2026-07-22 — 팀원 A 요청 반영 (PM 승인): 최종 예측 모델 **XGBoost 확정** — 3-3 학습기 명칭(구 LightGBM)·모델 포맷(**네이티브 json**) 현행화. 상단 개정 이력의 과거 "LightGBM" 표기는 당시 기록으로 유지.
> - 2026-07-22 — 멘토 7/21 피드백 반영 (PM): **CT① 재학습 재확정**(일간 슬라이딩·창 365일+완결 요란 레짐 조항 — 구 pm_cycle_end·3 cycle 대체), **업무 용어 정합**(6-4 신설 — 현업 "실력치=센서값/스펙=정상범주", 코드·DB 유지·표시층만 정합, 망대/망소·가변=망목). 학습창 최종값은 A 구현 조율 대기.
> - 2026-07-29 — CT²(AE) 재학습 자동화 절충 반영 (A 제안·PM 확정): 3-3 ② **2단 분리**(생성 자동 — ChamberRequalified 트리거·R9 Brief 동의·firm 소급 필터·게이트 / **배포 승인 존치**), 1-4에 **모델 게이트 파생 thread** 신설. `ct.ct2_auto_generate` 기본 false — 챔버 스코프 선결 전 dry-run 한정. 설계 = `docs/CT2_배선_설계_v1.md`. **전환 조항**(게이트 3종+감시·롤백 실증 시 배포 승인 자동 대체 / 미탐 1건 시 회귀) 포함 — A 통합 도표 채택.
> - 2026-07-30 — CT² 배포 자동화 확정 (PM 확정 — 구 7/29 "배포 승인 존치" 대체): **3-3 ③ 신설**(배포는 자동 검증 게이트 전 항목 PASS 선행, 게이트 항목·임계는 헌법 미기재 — 단일 소스 `ae_pipeline/validate_bundle.py`+`ct.ct2_gate_*` 위임 서술), **1-1 예외 3 신설**(모델 게이트 자동 promote — 4조건 충족 시 Pending 미경유 APPROVED 직행, 물리 조치 확대 금지), **1-4 각주 보강**(파생 thread = FAIL 후 수동 재요청·차단기 회귀 전용). 사람 승인 = R9 1곳 한정. 설계 정본 = `docs/CT2_배선_설계_v2.md`. `ct.ct2_auto_promote` 기본 false.
> - 2026-07-31 — 소유권·스키마 운영 정비 (PR #70·#73 리뷰 지적 반영, PM 확정): 3-1에 **`src/gateway/`·`frontend/`·인프라 루트 파일**(docker-compose·Dockerfile·.dockerignore·.github) 등재 — 그동안 미등재라 소유가 불명했다. 3-2에 **마이그레이션 동반 의무** 신설 (`db/migrations/NNNN_*.sql` — init.sql은 신규 설치 전용이라 기존 DB에 컬럼이 안 붙던 문제를 세 파트가 각자 겪음). 규약 정본 = `db/migrations/README.md`.
> - 2026-08-06 — 멘토 8/5 확정 반영 (PM 승인): 1-1에 **예외 4 신설 — 챔버 inhibit(안전 정지) 자동 허용** (CRITICAL+suspect 한정 · `chamber_inhibits` 기록 · 해제는 requal 승인 하류만 · 오발동 1건 시 제안 모드 회귀). RTD 서사 "제안 단계 → 자동 승격" 확정 실행분. ※ 번호 정정: 7/30 신설된 "예외 3(CT² 모델 게이트 promote)"과의 충돌을 머지에서 발견해 본 조항을 **예외 4**로 재번호.
> - 2026-08-08 — 7장 2건 추가 (PM · 당사자 1인 승인 조항): **감시 장치의 경과 시간을 프로세스 메모리에 두지 말 것**(#137 — 3일 봉쇄 경고가 재시작마다 리셋돼 4챔버 영구 봉쇄에도 0건이었다) · **"금지"로 기억하는 조항을 원문 확인 없이 넓혀 적용하지 말 것**(A24 — 없어도 될 코드를 새로 쓸 뻔했고, 그 코드는 헌법 1-1 위반이었다).
> - 2026-08-08 — CT① 배포 근거 정비 (PM 확정 — #123 리뷰 PM 인수분·A22): 1-1에 **예외 5 신설**(CT① champion 자동 배포 — ⓐ게이트 PASS 선행 ⓑ`ct_decisions`+CHANGELOG ⓒ개통 조건 ⓓ미탐 회귀 · 예외 3 CT² 선례), 3-3 ①에 상호참조(수동 배포 경로도 게이트 PASS 판독 필수). 2-1 표 `fdc.alert` 구독자 **A(sink) 등재**(#123 선등재), 3-1 표 **`config/params.yaml`·`.gitignore` 등재**.
> - 2026-08-09 — TSR-0004·0005 등재 + 7장 12항 추가 (PM · 당사자 1인 승인 조항): "빈 결과" 우산 하위 3(`-SimpleMatch` 리터럴 `|` · 부분 grep "없다" 단정 · **로그 0건 ≠ 사건 없음**) + 신규 9(팬아웃 행수/개체수 비율 · 위치 기반 대리키 · CRLF 멀티라인 앵커 · 무조건 커밋 · git 한글 경로 게이트 · PS 5.1 내장 인용부 · 파생 수치의 자(尺) 세트 기록 · force-push 후 리뷰 재요청 · **조용한 상태 게이트 무노출 금지**). 배경: TSR-0005(Qual 승인 방치 → PHASE_0 고착 — 28시간 주입 무음 폐기).
> - 2026-08-09 — 3-1 표 **`infra/`·`scripts/` 등재** (#156 은비님 요청, PM 확정): 인프라 스텝 2 로 레포 루트에 `infra/` 가 생기며 미등재 소유 불명 자리가 둘 늘어난 것을 등재. applier 규칙은 #155(state key 단위)와 세트.
> - 2026-08-09 — **6-4 업무 ID 접두 `RLS` 신설** (C 제안 · **PM 승인 완료 — 2026-08-09 PR #154 리뷰**): RTD 해제 근거 Brief(`release_briefs.report_id`, 계약 §8-D-1). 함께 **접두 공유 규칙의 적용 범위를 명문화** — `LIM`·`RCP` 선례는 *"같은 대상을 두 각도에서"* 일 때만이고, **대상이 다르면 새 접두를 만든다**(초안이 `QUAL` 재사용이었는데 S7 한 화면에 QUAL- 이 세 개·두 뜻으로 떴다). 접두 추가 시 `supervisor._ID_RE`·접두 커버리지 테스트 동반을 조건으로 못박음.
> - 2026-08-10 — 7장 1항 추가 (PM · 당사자 1인 승인 조항): "빈 결과" 우산 하위 4 — **중단된(타임아웃) 탐색 명령의 무출력을 "없음"으로 읽지 말 것**. 배경: CT² 게이트 개정 v2 §7 구현 중 e4 학습 CSV(84MB, 레포에 실재)를 "없음"으로 오진해 재채점을 포기하고 타 팀원 이관을 권고. `find` 타임아웃 + glob 축약 2건이 같은 빈 화면으로 보였다.
> - 2026-08-12 — TSR-0006 등재 + 7장 6항 추가 (PM · 당사자 1인 승인 조항): **모듈 레벨 config 하드 서브스크립트 → 크래시 루프** · **바인드 마운트에서 워킹트리 미커밋 = 런타임 구성**(원복 명령의 역방향 칼날 포함) · **PS 는 실패해도 다음 줄을 실행**(게이트 무시) · **`git commit -- <경로>` 는 그 파일의 기존 변경까지 막지 않는다** · **stale 한 도구 뷰를 상태 판정 근거로 쓰지 말 것** · **Optional 인자를 `%f`/`%g` 로그 포맷에 그대로 → 로그 줄 통째 유실**(같은 날 후속 — recalc_writer `delta_sigma`, B 리뷰 대기). 배경: 대시보드 OFFLINE 하나에서 사고 3건 연쇄(params 블록 유실 · `.git/HEAD` NUL 손상 · Hyper-V VmSwitch 붕괴)와 **복구 과정이 만든 2차 사고 3건**.

---

## 1. 불변 원칙 (Constitution)

### 1-1. Human-in-the-Loop 필수
- **Recipe 변경(R2R), FDC 실력치(관리 기준선) 변경, 장비 정비 권고, wafer/LOT 스크랩·해제 판정은 반드시 엔지니어 승인을 거쳐야 한다.**
- AI Agent가 승인 없이 실력치(Control Limit)를 직접 변경하는 코드는 절대 허용하지 않는다.
  - **예외 (2026-07-03 개정, 멘토 확인)**: 무이상 상태의 **정기 리캘리브레이션**(최근 N 표본 rolling mean ± 3σ — 현업 자동 방식)은 ⓐ 변동폭 상한(config) 이내이고 ⓑ `limit_corrections`에 이력 기록(trigger_type='periodic')되는 경우에 한해 자동 적용을 허용한다. 상한 초과 또는 이상 대응 재설정(Incident 경로)은 예외 없이 승인 필수.
  - **예외 2 (2026-07-10 개정, B 제안·PM 승인 — 결정 A·B 조합②)**: 분포가 비정규(치우침)라 ±3σ가 구조적 오탐을 내는 **KEEP\* 그룹(현 6그룹, 전부 C6_0 — 오탐 실측 ±3σ 4.43% → 분위수 0.30%)에 한해 분위수 기반 관리선을 허용**한다. 해당 그룹의 Nelson은 σ-존 룰(N1·N5~N8) 제외, σ-무관 룰(N2·N3·N4)만 적용 + N1은 분위수 선으로 대체. **가드: Scorecard(M2·M8) 미탐 0건 — 미탐 발생 시 즉시 ±3σ 전체 룰로 회귀.** 정기 리캘리브레이션 자동 적용 예외(위)는 산식과 무관하게 동일 조건(ⓐ상한 ⓑ이력)으로 분위수 재산정에도 적용된다. 멘토 확정(±3σ) 이탈분은 ~~차기 멘토링에서 결과 보고~~ **멘토 확인 완료 (2026-07-11 멘토링 — "설득력 있으면 우리가 정한다" 원칙의 실행 사례로 종결)**.
  - **예외 4 (2026-08-06 신설, 멘토 8/5 확정 반영 — PM 승인 · 구 "예외 3"에서 재번호 — 7/30 CT² promote 예외 3과 충돌)**: **챔버 inhibit(안전 정지)는 자동을 허용한다.** 발동은 ⓐ `severity=CRITICAL` + **창 내 지속 이탈**(최근 창에서 관리선 이탈률이 임계를 넘는 센서가 복수 — 임계·창은 `rtd.*` config, 실측 근거 = 스톰 2센서/평시 0센서 분리) 조건 한정 *(2026-08-06 심야 판별축 교체 — 초판 ⓐ "`suspect_sensors ≠ ∅`"는 B 리뷰에서 장비 신호로 정정, 2판 "동시 위반 센서 수"는 실측에서 오·정탐이 겹쳐 **본 판정에서 폐기하고 사전 필터로 강등** — 단일 센서 노이즈를 DB 조회 전에 싸게 배제하는 용도로 존치한다(`rtd.min_violation_sensors`). *"폐기"로만 적었던 초판 문구를 B 리뷰 #118 지적으로 정합화(2026-08-07)*. 상세 = 설계 문서)* — 물리 세계를 바꾸는 조치가 아니라 **보수적 생산 중단**(가역)이며 현업 FDC interdiction 관행과 정합 (멘토: "정지는 자동이 맞다, **챔버 단위 디폴트** — up 시 샘플 확인 관행·RP 생산 조절로 오정지 비용 낮음"). 단 ⓑ `chamber_inhibits` 기록 필수, ⓒ **해제는 requal 승인(R9→ChamberRequalified) 하류만** — 자동 해제 경로 금지, ⓓ **오발동(순정상 챔버 정지) 1건 실증 시 즉시 제안 모드 회귀** + 원인 규명 전 재전환 금지 (예외 2의 '가드 걸고 허용, 위반 시 회귀' 선례). **스코프는 chamber 단위가 디폴트이되, 공용 설비 공통 원인이 확인되면 장비 단위도 허용한다** (멘토 8/6 추가 확인 — "챔버 단위로 정지하지만 장비 단위로도 정지한다"). 장비 승격 신호는 `tttm.reference_suspect`(경로① 공통 이동 = fleet median 오염 = 가스·전원·냉각 등 공용 설비 원인)이며, 스위치는 `rtd.allow_equipment_scope`. 장비 정지도 **기록은 챔버별 행**(`scope='equipment'` + 같은 incident_id)으로 남겨 해제·감사 경로를 하나로 유지한다. 설계 = `docs/RTD_자동정지_승격_설계_v1_2026-08-06.md`.
- **Recipe R2R은 서비스 범위에 포함하되 (v4.5 — 멘토 정정), 무승인 자동 적용은 절대 금지한다.** Agent는 SHAP+Process KB 기반 튜닝안을 생성만 하고, 적용(`fdc.correction`, correction_type='recipe' 발행)은 승인 게이트 통과 후에만 가능하다. 승인 없이 Recipe 파라미터를 변경·발행하는 코드는 PR 즉시 차단.
- **Model R2R(예측 Bias 보정)은 자동을 허용한다** — 물리 세계(장비·wafer)를 건드리지 않는 모델 출력 보정이므로. 단 ⓐ 보정폭 상한(config) 내에서만, ⓑ 매 갱신 `ct_decisions` 기록, ⓒ 상한 초과 격차는 적용하지 말고 Incident 신호로 전환.
- 모든 조치안은 `Pending` → `Approved` / `Rejected` 상태머신을 통과해야 한다.
  - 상태머신 구현: **LangGraph `interrupt()` + Postgres 체크포인터** (interrupt 중단 상태 = Pending, `Command(resume)` 재개 = Approve/Reject).
  - 단, `approval_records` 테이블 기록은 체크포인터로 대체할 수 없다. interrupt 시 Pending row 생성, resume 시 결과·사유 업데이트 필수 (감사 추적 + RAG 학습 자산).
  - **예외 3 (2026-07-30, PM 확정 — CT² 배포)**: AE 모델 번들 교체는 물리 세계(장비·wafer·Recipe)를 건드리지 않는 **모델 출력 경로 변경**이므로, 다음 4조건을 **전부** 만족할 때 엔지니어 승인 없는 자동 배포(Pending 미경유 `APPROVED` 직행 기록)를 허용한다. ⓐ `ct.ct2_auto_promote: true` ⓑ 자동 검증 게이트 전 항목 PASS (리포트 `gate_source` 발급자·`bundle_name` 대조 포함) ⓒ **상류 R9(`request_type='requalify'`) 승인 실존** — 자동 배포에서 인간 개입의 근거는 이 승인이며, R9 Brief에 "생성 + 자동 배포" 동의와 게이트 항목이 열거돼 있어야 한다 ⓓ 같은 Incident에 `ct2_deploy` **거부·대기 이력 부재** (거부 위의 자동 배포 금지). **감사는 면제되지 않는다** — `approval_records`에 `status='APPROVED'`·`approver='ct2_auto_gate'`·`decision_reason`에 게이트 리포트 경로를 남기고, `ct_decisions`(`AUTO_PROMOTED`)·`models/CHANGELOG.md`도 함께 기록한다. **이 예외는 모델 게이트에만 적용되며 물리 조치(Recipe·실력치·정비·wafer 판정)에는 확대할 수 없다.** `approval_records.status`는 스키마 정의값(**대문자** `PENDING`/`APPROVED`/`MODIFIED`/`REJECTED`/`ESCALATED`)을 쓴다 — 혼합 케이싱은 감사 조회 누락 원인.
  - **예외 5 (2026-08-08 신설, PM 확정 — CT① 배포 · #123 리뷰 PM 인수분)**: 예측 모델(XGBoost) champion 교체도 물리 세계(장비·wafer·Recipe)를 건드리지 않는 **모델 출력 경로 변경**이므로(예외 3과 동일 논거), 다음 조건을 **전부** 만족할 때 엔지니어 승인 없는 자동 배포를 허용한다. ⓐ **champion–challenger 평가 게이트 전 항목 PASS 선행** — 게이트 산출물(`validation.json`) 부재 또는 FAIL 상태에서 배포하는 코드는 PR 즉시 차단하며, **수동 배포 경로(`--manual-promote` 류)도 같은 PASS 판정을 읽어 FAIL 번들을 거부**해야 한다(사람 손을 빌린 게이트 우회 금지 — 1-4의 FAIL 승인 자동 개설 금지와 동일 취지). 게이트 항목·임계는 본 헌법에 기재하지 않는다 — 단일 소스는 CT① 파이프라인 검증 산출물과 `config/params.yaml`의 해당 `ct.*` 키다 (3-3 ③ ⓑ 위임 서술 선례). ⓑ 매 배포 **`ct_decisions` + `models/CHANGELOG.md` 기록**(버전·게이트 산출물 경로·사유 — 4-1 정합). ⓒ **개통 조건**: 자동 배포 스위치는 게이트 차단(FAIL 번들 거부) 실증 전 `true` 금지 — 실증 전에는 재학습·게이트 산출까지만 자동이고 배포는 수동이다. ⓓ **미탐·성능 회귀 1건 실증 시 즉시 수동 게이트로 회귀**하고 원인 규명 전 재전환 금지 (예외 2·3·4의 회귀 선례). **이 예외는 예측 모델 게이트에만 적용되며 물리 조치(Recipe·실력치·정비·wafer 판정)에는 확대할 수 없다.**
- 위반 시: PR 즉시 차단.

### 1-2. fdc.alert 단일 토픽 원칙
- 팀원 B가 발행하는 `fdc.alert` 토픽은 **유일한 이상 경보 채널**이다.
- 통합 Agent Service의 논리 Agent들(Recipe·실력치·정비 — 리포트 3종)은 반드시 `fdc.alert`를 경유해 트리거되며 **병렬로** 리포트를 생성한다.
- `fdc.alert`를 우회하여 직접 Agent를 호출하는 경로는 금지한다.

### 1-3. 데이터 누수(Leakage) 완전 차단
- **미래 정보로 과거를 예측하는 코드는 절대 허용하지 않는다.**
- LOT 단위 타겟 정보 누수 금지: `C65`(타겟)를 Feature로 사용하거나, LOT 평균에 타겟 정보가 섞이는 것을 금지한다.
- 학습/검증 분할은 반드시 **Wafer ID(C64) 기준 그룹 분할**을 사용한다.
- 위반 시: PR 즉시 차단.

### 1-4. Supervisor Agent 통합 구조
- 통합 Agent Service(C)가 병렬 생성한 **리포트 3종(Recipe·실력치·정비)**은 **반드시 Supervisor Agent를 통해 통합**된다 *(4인 재편 — 구 "C와 D 각각 생성" 통합)*. Supervisor의 판단 로직(4지선다·순위·Brief 통합)은 **팀원 C(신은비)가 개발**하고, 승인 게이트 인프라(LangGraph 상태머신·체크포인터·승인 API)는 **PM/PO가 개발**한다 *(2026-07-03 개정 — 4인 체제 재편)*.
- 개별 Agent가 독립적으로 엔지니어에게 직접 승인 요청을 보내는 것은 금지한다. LangGraph 그래프에서 승인 게이트(`interrupt`)는 **Supervisor 통합 뒤 한 곳만** 둔다.
- 최종 추천(Recommendation)은 Supervisor가 생성한다. Supervisor의 판단 프레임은 **4지선다** *(v4.5)*: "진짜 장비 이상(→ 정비 + 스크랩)인가, 공정 조건 이탈(→ Recipe R2R 튜닝안)인가, 기준선 노후(→ 실력치 재설정)인가, 모두 아닌가(→ 공정 검토 에스컬레이션 — 근거 패키지 전달)".
- **Incident 단위 처리 원칙**: 같은 `chamber_id` + 겹치는 시간창의 알람은 하나의 Incident로 그룹핑하며, 승인 요청은 **Incident당 동시 pending 1건**이다 (LangGraph `thread_id` = `incident_id`). 알람 1건마다 승인 요청을 생성하는 코드는 차단한다.
  - **해석 명문화 (2026-07-08, P3)**: "Incident당 1건"은 *동시에 열린 승인 요청이 1건*이라는 뜻이다. 하나의 Incident 수명 동안 **순차 승인은 여러 번** 필요할 수 있다 (예: 요란 전환 Incident에서 복귀 승인 → 신규 기준선 수립 승인(R9) → CT②(AE) 재학습 승인). 원칙은 "같은 Incident에서 두 승인 요청이 동시에 pending 상태로 병존하지 않는다"이며, 직전 승인이 resolve된 뒤 다음 요청을 연다. 동시 병존을 생성하는 코드는 차단한다.
  - **모델 게이트 승인 분리 (2026-07-29 개정 / 2026-07-30 역할 조정)**: Incident 종결(R9 완료) 후 발생하는 CT² 배포 승인 등 **모델 게이트 승인**은 종결 thread의 연장이 아니라 **파생 thread(`<incident_id>-CT2`)로 신규 invoke** 한다. "동시 pending 1건"은 물리 thread가 아니라 **Incident 기준**으로 오케스트레이터가 보장하며, 감사 정본은 `approval_records`(incident_id 참조)다(1-1). P3 예시의 "CT②(AE) 재학습 승인"은 이 분류를 따른다. **3-3 ③ 확정 이후 파생 thread의 역할**: 배포의 정상 경로는 자동 검증 게이트이므로, 파생 thread 승인은 ⓐ **게이트 FAIL 후 엔지니어 발의 수동 재요청** 및 ⓑ `ct2_auto_promote: false` 차단기 구간의 **PASS 회귀** 경로로만 쓴다. **게이트 FAIL 상태 번들의 승인 요청을 자동으로 여는 코드는 금지** — FAIL을 사람에게 떠넘겨 통과시키는 우회로가 되기 때문이다 (재요청 발의 주체는 사람).

---

## 2. Kafka 토픽 & JSON 스키마 계약 (Domain Contract)

> 상세 명세: `docs/API_Contract_명세서.md` 참조

### 2-1. 토픽 계약
| 토픽 | 발행자 | 구독자 | 변경 금지 필드 |
|---|---|---|---|
| `fdc.raw` | 시뮬레이터 | A, B | `wafer_id`, `chamber_id`, `step`, `timestamp` |
| `fdc.prediction` | 팀원 A | Dashboard | `wafer_id`, `predicted_c65`, `drift_score`, `shap_top3` |
| `fdc.alert` | 팀원 B | C, D (병렬) · A(sink) *(2026-08-08 등재 — #123 CT①)* | `wafer_id`, `chamber_id`, `rule_id`, `severity`, `context_score` |
| `fdc.correction` | C(권고) / 승인워크플로(적용) | **B(limit 한계 갱신)**, **시뮬레이터(recipe 적용)**, Dashboard | `incident_id`, `correction_type`(limit/recipe), `sensor`, `limit_version`, `effective_from` |

### 2-2. 스키마 변경 규칙
- 기존 필드의 **이름 변경 및 삭제는 금지**한다. (하위 호환성)
- 새 필드 추가는 가능하되, 반드시 PR에 사유를 명시하고 **소비자 측 팀원의 리뷰 승인**을 받아야 한다.
- 스키마 변경 시 `docs/API_Contract_명세서.md`를 **동시에 업데이트**해야 한다. 코드만 바꾸고 문서를 방치하면 리뷰에서 차단한다.

---

## 3. 아키텍처 규칙 (Architecture Rules)

### 3-1. 디렉토리 소유권
| 디렉토리 | 소유자 | 타 팀원 수정 시 |
|---|---|---|
| `src/simulator/` | PM/PO | PM 승인 필수 |
| `src/agent_a_mlops/` | 팀원 A | A 리뷰 필수 |
| `src/agent_b_spc/` | 팀원 B | B 리뷰 필수 |
| `src/agent_service/` | 팀원 C (신은비) | C 리뷰 필수 — *구 `agent_c_r2r`+`agent_d_manual` 통합 (2026-07-03, PM 승인). 통합 Agent Service: Recipe·실력치·정비 Agent(tool 3종 병렬 — v4.5) + Supervisor 판단 로직* |
| `src/orchestrator/` | PM/PO | PM 승인 필수 — *신규 (2026-07-13, P4-3): Incident 그루퍼 + LangGraph 승인 게이트(P4-1). 계약 §4 "[PM 백엔드]"* |
| `src/gateway/` | PM/PO | PM 승인 필수 — *표 등재 (2026-07-31, PR #70·#73 지적): REST/SSE 게이트웨이·피드·스택 러너. 그동안 미등재라 소유가 불명했다* |
| `frontend/` | PM/PO | PM 승인 필수 — *표 등재 (2026-07-31): 화면 정의서 S1~S11 구현. 화면은 전 파트의 산출물이 모이는 자리라 소유를 명시한다* |
| `db/init.sql` · `db/migrations/` | PM/PO | PM 승인 필수 — *마이그레이션 규약은 `db/migrations/README.md` (2026-07-31 신설)* |
| 인프라 루트 파일 (`docker-compose.yml` · `Dockerfile*` · `.dockerignore` · `.gitignore` · `.github/`) | PM/PO | PM 승인 필수 — *표 등재 (2026-07-31, PR #70 리뷰 제안): 서비스 블록 **추가**는 각 파트가 하되 PM 확인, 기존 서비스 정의 변경은 승인 필수* |
| `config/params.yaml` | PM/PO | **키 신설은 해당 파트가 직접**(6-1 매직 넘버 → params 원칙), **타 파트 소유 키 변경은 그 파트 리뷰 필수** — *표 등재 (2026-08-08, A22): 전 파트 공용인데 미등재라 소유 불명이었다* |
| `infra/` | 팀원 C (신은비) | **작성·운용 C / PM 리뷰 필수** — *표 등재 (2026-08-09, #156 요청): 앱·GPU 스택 Terraform. 파일은 C 가 쓰지만 AWS 자원(RDS 정본·전 파트 서비스)이 팀 공용이라 apply 전 PM 리뷰. applier 는 state key 단위 (#155 — 앱 스택 C 단독 · GPU `llm-ec2-experiment` PM 단독)* |
| `scripts/` | PM/PO | **각 파트 기여 가능, PM 확인** — *표 등재 (2026-08-09, #156 요청): 리허설·운용 스크립트(run_stack·rehearsal_check·app_stack 등)가 미등재라 소유 불명이었다. 스택 러너 계열(`*_stack.ps1`)은 작성 파트가 유지보수 주체* |
| `docs/` | PM/PO | PM 승인 필수 |

### 3-2. DB 테이블 규칙
- `db/init.sql`에 정의된 **전체 테이블**(v4.6 기준 17개 — 개수는 init.sql이 단일 소스)의 **컬럼명 및 타입 변경은 PM 승인 필수**이다. *(2026-07-07 정정: "6개"는 v4.2 잔재 / 2026-07-10: +control_limits / 2026-07-13: +incident_alerts — P4-3)*
- 새 테이블 추가는 가능하되, PR에 사유를 명시한다.
- 컬럼 추가(ALTER)는 가능하되, 기존 컬럼 삭제/이름 변경은 금지한다.
- **스키마 변경은 반드시 `db/migrations/NNNN_*.sql`을 동반한다** *(2026-07-31 신설 — PR #70·#73 공통 지적)*. `init.sql`은 전 테이블이 `CREATE TABLE IF NOT EXISTS`이고 compose 마운트도 데이터 디렉토리가 빌 때만 실행되므로, **이미 떠 있는 DB에는 아무 일도 일어나지 않는다** — 같은 벽에 세 파트가 각자 부딪혀 규약을 통일했다. init.sql(신규 설치 경로)과 마이그레이션(기존 DB 경로)을 **같은 PR에서** 갱신하며, 상세 규약·실행법은 `db/migrations/README.md`가 정본이다. `docker compose down -v`로 푸는 것은 금지한다 (재시딩 필요 + Qdrant KB 소실).

### 3-3. 모델 로딩 및 재학습 규칙
- 팀원 A는 `models/` 디렉토리의 모델 파일을 로드하여 추론한다 — **예측(XGBoost) = 프레임워크 네이티브 포맷(`.json`/`.ubj`, `xgb.Booster().load_model()`) / AE = `.pth`(torch.load) / v1 레거시 = `.joblib`(joblib.load, 보존용)**. **단일 부스터 모델은 네이티브 포맷을 우선**한다 — pickle(joblib)은 xgboost·python 버전에 결박되어 장기 보존(4-1)에 부적합 (실증: 원 제작 py3.12.10 → 인수 py3.14.3 무사고 로드). *(2026-07-21 A 개정 + 2026-07-22 XGBoost 확정 현행화 — 병합 2026-07-23)*
- 모델을 직접 학습(fit)하는 코드는 `src/agent_a_mlops/` 내에서 **CT 재학습 플래그 조건 하에서만** 허용한다.
- 모델 재학습 시 반드시 `models/CHANGELOG.md`에 버전, RMSE, 변경 사유를 기록한다.
- **모델 갱신 3종 원칙 (v4.5 / 학습기·캐던스 현행화 2026-07-22)**: ⓪ Model R2R(bias)은 자동이되 상한+`ct_decisions` 기록 필수 (1-1). ① **XGBoost**(예측 — 구 LightGBM) 재학습은 **일간 슬라이딩**(창 365일 + 완결 요란 레짐 조항 — 멘토 7/21 재확정, 구 "PM Cycle 종료 트리거")으로 자동이되 **champion–challenger 평가 통과 전 배포(모델 교체) 금지** — 통과 후 자동 배포의 승인 예외·조건은 **1-1 예외 5**를 따른다 *(2026-08-08 — 수동 배포 경로도 게이트 PASS 판독 필수, FAIL 번들 배포 금지)*. ② Autoencoder 재학습(CT²)은 **2단 분리한다 (2026-07-29 개정)**: **생성(challenger 섀도 재학습)은 자동 허용** — 단 ⓐ 트리거는 `ChamberRequalified`(요란 Incident R9 승인 하류) 한정 + **R9 Brief에 CT² 생성 동의 명시**(동의 부재·converged=False(미수렴 폴백)는 생성 금지·에스컬레이션), ⓑ 학습셋은 firm 관리선 **소급 필터** 통과분만 + 최소 표본 게이트(`ct.ct2_min_train_wafers`) — 미달 시 전방 연장 적재하되 **다음 요란 PM 도래 시 폐기**, ⓒ 매 실행 `ct_decisions` 기록, ⓓ 배포 부작용 없음(운영 번들·consumer 무변경), ⓔ 챔버별 번들 스코프 해결 전 자동 생성 발동 금지(dry-run만). **배포(번들 교체·consumer 반영)는 자동 검증 게이트 전 항목 PASS 없이 금지**한다 (아래 ③) — 게이트를 통과하지 못한 challenger는 보존·미배포하고 `ct_decisions`(BLOCKED) + 에스컬레이션(현 수준 = 로그 + `ct_decisions`, 알림 채널은 WP-C)으로 종결한다. 입력 드리프트(PSI·AE)는 재학습 트리거가 아니라 서빙 보호·에스컬레이션 (유지).
- **③ CT²(AE) 배포 게이트 (2026-07-30 신설 — 구 ② 말미 "배포 승인 존치"·"전환 조항" 대체)**: CT² challenger 번들의 배포(운영 번들 교체·consumer 반영)는 **자동 검증 게이트 전 항목 PASS를 선행 조건**으로 한다. ⓐ 게이트 실행 없이(리포트 부재) 배포하는 코드는 PR 즉시 차단. ⓑ **게이트 항목·임계는 본 헌법에 기재하지 않는다** — 단일 소스는 `src/agent_a_mlops/Autoencoder/ae_pipeline/validate_bundle.py`이고 임계는 `config/params.yaml` `ct.ct2_gate_*`다 (선례: "테이블 개수는 init.sql이 단일 소스"·"매직 넘버는 전부 params.yaml"). 항목 **추가·임계 강화**는 config·모듈 변경만으로 가능하되, **항목 삭제·완화는 PM 승인 + PR 사유 명시 필수**. ⓒ 게이트 PASS 후의 자동 배포는 1-1 예외 3의 조건을 전부 만족해야 하며, 매 배포 `ct_decisions`·`approval_records`·`models/CHANGELOG.md` 3중 기록을 남긴다. ⓓ **개통 조건**: 배포 후 감시·자동 롤백 구현 + 시뮬 Scorecard 프로브 미탐 0건 실증 전 `ct.ct2_auto_promote: true` 금지. **미탐 1건 발생 시 즉시 사람 게이트로 회귀**하고 원인 규명 전 재전환 금지 (1-1 예외 2의 '가드 걸고 허용, 위반 시 회귀' 선례). ⓔ **배포 후 감시·자동 롤백**의 신호·임계 단일 소스는 `src/agent_a_mlops/ct2_deploy_monitor.py`(`WATCH_DEFAULTS`) + `ct.ct2_watch_*`다 (ⓑ와 동일 위임 서술). 롤백은 직전 정상 번들로 promote 신호 재드롭(§8-E)이며 `ct_decisions(ROLLED_BACK)`·`approval_records(ct2_rollback)`·CHANGELOG 3중 기록. 감시·롤백 스위치(`ct2_watch_enabled`·`ct2_watch_auto_rollback`)도 실증 전 false.
- **SHAP 독립 채널 원칙 (v4.4)**: 룰 기반 로직이 SHAP 기여도 순위를 수정·재정렬하는 코드는 금지한다. Nelson 위반 센서는 별도 `spc_flags` 필드로 병렬 제공한다.

---

## 4. 버전 관리 규칙 (Versioning Convention)

### 4-1. 모델 버전 *(2026-07-21 개정 — 타입-우선 구조. 구 평면 `v1/`·`v2/`는 모델 종류 증가로 구분 불가)*
```
models/
├── c65_predictor/         ← 목적: C65(불량) 예측
│   ├── v1_ensemble/       ← 초기 앙상블 (PM/PO, OOF RMSE 76.12, legacy)
│   │   └── realistic_*.joblib / .pth
│   └── v2_lean85/         ← lean-85 (팀원 A, 시간축 99.84)
│       └── lean85_<stamp>_<tag>/     (재학습마다 새 stamp 폴더)
├── anomaly_ae/            ← 목적: 이상탐지 (drift/anomaly · AE) — 배치 예정
│   └── ae_v1/ ...
└── CHANGELOG.md           ← 타입별 버전 이력 추적
```
- **타입-우선**: `models/<타입 그룹>/<버전>/`. 목적이 다른 모델(C65 예측 vs 이상탐지)은 **다른 타입 그룹**으로 분리한다. 전역 버전번호(v1·v2…)는 그룹 내 접두로 유지.
- 기존 모델을 **덮어쓰지 않는다**. 새 버전은 새 디렉토리에 저장한다.
- **모델 경로는 코드에 하드코딩 금지** — `config/params.yaml`(예: `lean85.model_search_glob`) 경유로 해석 (6-4 정합).
- `CHANGELOG.md`에 반드시 기록: 버전, 날짜, 담당자, RMSE, 변경 사유, 사용한 피처 수.

### 4-2. Vector DB(Qdrant) 컬렉션 버전
- Vector DB는 **Qdrant**를 사용한다 (payload 필터 필요로 FAISS에서 전환 — v4.3).
- 팀원 C, D가 생성하는 Qdrant 컬렉션도 동일 버전 규칙 적용: 임베딩 모델을 교체하거나 청킹 방식을 변경하면 **새 컬렉션(`cases_v2` 등)으로 생성**하고 CHANGELOG에 기록. 기존 컬렉션 덮어쓰기 금지.
- 스냅샷으로 백업 후 변경한다.

### 4-3. 문서-코드 동기화
- 코드를 변경하면 관련 문서(`docs/`)도 **같은 PR에서** 업데이트해야 한다.
- 코드만 바꾸고 문서를 방치하는 PR은 리뷰에서 차단한다.

---

## 5. Git & PR 규칙 (Collaboration Rules)

### 5-1. 브랜치 전략 — 3계층 *(2026-07-06 개정: dev 통합 브랜치 도입)*
```
main                       ← 릴리스 브랜치 (직접 push 금지, 항상 시연 가능 상태)
└── dev                    ← 통합 브랜치 (직접 push 금지 — main과 동일)
    ├── feat/agent-a-consumer  ← 기능 개발
    ├── fix/kafka-timeout      ← 버그 수정
    ├── docs/update-rnr        ← 문서 수정
    └── exp/lstm-baseline      ← 실험 (머지 안 할 수도 있음)

흐름:  feat/* ──PR(1인 리뷰+CI)──▶ dev ──릴리스 PR(전원 승인)──▶ main
```
- **main·dev 모두 직접 push 금지.** 모든 변경은 예외 없이 PR을 거친다 (CI 리뷰가 PR에서만 실행되므로 직접 push는 헌법 검증 우회가 됨).
- `dev → main` 승격은 **마일스톤/릴리스 시점에만** (M1~M4, Code Freeze). 릴리스 PR은 **전원 승인 필수**.

### 5-2. 브랜치 네이밍 규칙
| 접두사 | 용도 | 예시 |
|---|---|---|
| `feat/` | 새 기능 개발 | `feat/agent-b-limit-engine` |
| `fix/` | 버그 수정 | `fix/drift-score-nan` |
| `docs/` | 문서 수정 | `docs/update-api-contract` |
| `exp/` | 실험 (머지 불확실) | `exp/transformer-baseline` |
| `refactor/` | 리팩토링 | `refactor/consumer-async` |

### 5-3. PR 규칙
- `main`·`dev` 직접 push 금지. 반드시 **PR → 리뷰 → 머지**. (평시 대상 브랜치는 `dev`)
- PR 제목: `[팀원X] 간결한 변경 설명` (예: `[팀원A] Kafka Consumer 실시간 추론 파이프라인 구현`)
- 최소 1인 이상 리뷰 승인 필수.
- CI(CodeRabbit + Claude) 리뷰 통과 필수.

### 5-4. 커밋 메시지 컨벤션
```
feat: Nelson Rule N1~N4 구현
fix: Drift Score NaN 예외 처리
docs: API Contract 명세서 fdc.alert 필드 추가
refactor: Consumer 비동기 처리 전환
test: SPC 단위 테스트 추가
```

---

## 6. 코드 품질 규칙 (Code Quality)

### 6-1. 공통
- 모든 함수에 **docstring** 작성 (최소 한 줄 설명).
- 하드코딩된 매직 넘버 금지. 상수는 파일 상단 또는 `.env`에 정의.
- `print()` 디버깅 금지. `logging` 모듈 사용.

### 6-2. Kafka Consumer/Producer
- Consumer는 반드시 **graceful shutdown** (SIGINT/SIGTERM 핸들링)을 구현한다.
- 메시지 역직렬화 실패 시 해당 메시지를 **스킵하고 로그를 남긴다** (전체 파이프라인이 죽지 않아야 함).

### 6-3. LLM/RAG (팀원 C, D)
- LLM API 호출은 반드시 **try-except**로 감싸고, 실패 시 fallback 메시지를 반환한다.
- LLM 응답은 반드시 **JSON 포맷을 강제**하고, 파싱 실패 시 재시도(최대 2회)한다.
- 프롬프트에 "반드시 JSON으로 응답하세요" + 예시를 포함한다.

### 6-4. 네이밍 컨벤션 (Naming Convention) *(2026-07-03 추가)*

**Python**
- 변수·함수: `snake_case` / 클래스: `PascalCase` / 상수: `UPPER_SNAKE_CASE` / 모듈·패키지: `snake_case`
- 비공개 내부 함수: `_leading_underscore`

**Kafka**
- 토픽: `fdc.<domain>` 소문자 점 표기 (예: `fdc.correction`) — 신규 토픽도 동일
- Event Type: `PascalCase` (예: `LimitCorrectionRecommended`, `ChamberRequalified`)
- Consumer Group: `consumer-group-<역할>` 케밥 표기

**DB (PostgreSQL)**
- 테이블: `snake_case` 복수형 (예: `limit_corrections`, `wafer_dispositions`)
- 컬럼: `snake_case`, PK는 `<entity>_id`, 타임스탬프는 `*_at` (예: `created_at`, `approved_at`), 불리언은 `is_*`
- 인덱스: `idx_<table>_<cols>`

**JSON (API/이벤트 페이로드)**
- 필드: `snake_case` (API Contract 준수 — camelCase 금지)
- 업무 ID 포맷: `<PREFIX>-<YYYYMMDD>-<CHAMBER>-<SEQ>` — PREFIX 고정: `ALERT` `INC` `LIM` `MNT` `SUP` `QUAL` `CT` `CASE` `MAN` `RCP` `RLS` *(RCP = Recipe Tuning 리포트 — 계약 §5 기사용 정합화, 2026-07-11 추가 / **RLS = RTD 해제 근거 Brief `release_briefs.report_id` — 2026-08-09 추가, 계약 §8-D-1**)*
  - 리포트 report_id와 correction ID는 같은 PREFIX를 공유한다 (`LIM` = 실력치 리포트 report_id · `limit_corrections.correction_id` / `RCP` = Recipe 리포트 report_id · `recipe_corrections.recipe_correction_id`). 두 ID 공간은 **필드명으로 구분**한다. correction ID의 **채번 주체는 B 엔진**이며, C 리포트·승인 워크플로는 그 값을 승계만 한다 (LLM 생성·재채번 금지). *(2026-07-21 명문화)*
  - ⚠️ **위 공유 규칙은 「같은 대상을 두 각도에서 볼 때」로 한정한다** *(2026-08-09 명문화 — RLS 신설 사유)*. `LIM`·`RCP`는 리포트와 correction이 **같은 제안 1건**을 가리키므로 필드명 구분이 성립한다. **대상이 다른데 접두만 같은 것은 이 규칙이 아니다** — 새 접두를 만든다. 실측: RTD 해제 근거 Brief를 `QUAL`로 발번했더니 S7 승인 화면 한 곳에 `report_id`(Brief)·`qual_id`(Qual 판정)·`release_qual_id`(과거 해제) **세 개가 QUAL- 로 나란히** 떠 로그 grep으로도 구분이 안 됐다. 접두 신설은 `_ID_RE`(인용 가드)·접두 커버리지 테스트 동반이 조건이다.
  - **접두 추가 시 반드시 함께 고칠 것**: `src/agent_service/app/supervisor.py` `_ID_RE` (빠진 접두는 인용 가드의 **무검사 통로**가 된다 — round18 `MAN-` 실측) + `src/agent_service/tests/test_observe.py` 접두 커버리지 테스트 목록.
- 버전 표기: `v1`, `v2` ... (limit_version, 모델, Qdrant 컬렉션 공통)

**센서 명칭 원칙 (중요)**
- **코드·DB·Kafka에서는 C코드(C11 등)를 그대로 사용**한다. 발표용 이름(DC_Bias 등)은 표시 계층(대시보드·리포트·프롬프트)에서만 변환하며, 매핑의 단일 소스는 `docs/데이터_사전_v1.md`(및 그로부터 생성되는 `config/sensor_map.yaml`)다. 코드에 발표용 이름을 하드코딩하면 리뷰에서 차단한다.

**업무 용어 정합 — "실력치 / 스펙" (현업 대비, 2026-07-22 멘토 7/21 피드백)**
- **현업 정의**: "실력치" = FDC 센서(상태)값 **그 자체** / "스펙" = 그 값이 들어와야 하는 **정상 범주(관리 한계)**. 즉 현업의 "실력치"는 우리가 `fdc.raw`로 받는 센서값이고, 현업의 "스펙"이 우리가 관리·재설정하는 관리 기준선이다.
- **본 프로젝트 관례**: "실력치"를 **관리 기준선(control limit)** 의미로 써왔다 (헌법 1-1, `limit_corrections`·`control_limits` 등). **코드·DB·계약·토픽은 그대로 유지**한다 — 센서 C코드 원칙과 동일 이유(대량 개명은 리뷰 리스크·하위호환 파괴). 표시 계층(발표·화면·리포트·프롬프트)에서만 현업 정합을 위해 **"관리 기준선(현업: 스펙)"**으로 표기한다.
- **한계 방향**: 단측 관리 항목은 **망대(upper limit only)**·**망소(lower limit only)**, 우리가 조정 가능한 가변 항목은 **망목(중심 목표 — 중앙이 이상적)**. 레시피 손잡이(setpoint)를 중심에 두는 D6 상한 논리와 정합.

**React / TypeScript**
- 컴포넌트: `PascalCase` (파일도 `ApprovalBrief.tsx`) / hooks: `useXxx` / 함수·변수: `camelCase` / 화면 라우트: 화면 정의서 ID 주석 병기 (`/incidents` ← S3)

**Config**
- `config/params.yaml` 키: `snake_case`, 환경변수: `UPPER_SNAKE_CASE` (`.env`)
- 매직 넘버는 전부 params.yaml — 근거는 `docs/config_파라미터_합의안_v1.md`

**Git**: 브랜치·커밋은 5-2·5-4 참조 (기존 규칙 유지).

---

## 7. 자주 하는 실수 (하지 말 것) *(2026-07-06 신설 — 팀원 A 제안)*

> 실수 발견 시 수정 PR과 함께 아래에 방지 규칙 한 줄을 추가한다. 형식: `❌ 실수 → ✅ 올바른 방법`
> 이 섹션 한정 **당사자 1인 승인으로 머지 가능** (단, 1장 불변 원칙과 충돌하는 항목 금지 · 월 회고 때 일괄 리뷰).

- ❌ Kafka 메시지 역직렬화 예외 미처리 → ✅ try-except 래핑 + 스킵 + 로그 기록 (6-2)
- ❌ LLM 응답을 regex로 파싱 → ✅ JSON 강제 프롬프트 + json.loads() + 재시도 2회 (6-3)
- ❌ 모델 재학습 후 CHANGELOG 미기록 → ✅ models/CHANGELOG.md에 버전·RMSE·사유 즉시 기록 (3-3)
- ❌ fdc.alert 우회하여 Agent 직접 호출 → ✅ 반드시 fdc.alert 토픽 경유 (1-2)
- ❌ 공용 파일 수정 후 문서 미동기화 → ✅ 코드·문서 같은 PR에서 업데이트 (4-3)
- ❌ 발표용 센서명(DC_Bias)을 판정 로직에 하드코딩 → ✅ C코드(sensor_id='C11') 사용, 표시 계층만 변환 (6-4)
- ❌ 한글 들어간 `.ps1`을 BOM 없는 UTF-8로 저장 → ✅ **UTF-8 with BOM**으로 저장 (Windows PowerShell 5.1은 BOM이 없으면 시스템 ANSI 코드페이지(한국어=cp949)로 읽어 한글이 깨진다. PowerShell 7은 안 깨져서 못 보고 지나치기 쉽다)
- ❌ torch/임베딩 쓰는 실 LLM 평가 라운드(`run_round.ps1`)를 **백그라운드(detached) 프로세스로 실행** → Windows 앱 제어 정책(WDAC)이 `_C` DLL을 차단해 KB 임베딩이 죽고 근거 0장으로 "성공"해 측정 무효 → ✅ 실측 라운드는 **사용자 인터랙티브 터미널에서 foreground로 실행**한다 (foreground는 torch·FlagEmbedding 정상. 상세 `docs/adr/TSR-0001`)
- ❌ `pm_log.json`에 tz-aware 시각 기입 → ✅ **naive UTC `"%Y-%m-%d %H:%M:%S"` 고정** (A `_parse_pm_entries`가 legacy 날짜문자열(naive)과 함께 `sorted` → aware/naive 비교 **TypeError로 A 추론 전체 다운**. 계약 §8-B-1)
- ❌ 공유 JSON 파일을 열어놓고 제자리 덮어쓰기 → ✅ 같은 디렉토리 tmp + `os.replace` 원자 교체 (읽는 쪽이 mtime+size 캐시라 부분 쓰기가 그대로 노출된다. Windows는 잠금 대비 짧은 backoff 재시도도 필요)
- ❌ `json.loads` 성공을 dict로 가정 (`"123"`·`[1,2]`·`null` 전부 유효 JSON) → ✅ 파싱 직후 `isinstance(dict)` 가드. **예외 핸들러 안에서도 `data.get()` 금지** — 핸들러가 다시 예외를 던지면 루프 밖으로 탈출해 프로세스가 죽는다 (6-2)
- ❌ 영속화 consumer를 자동 offset 커밋으로 운용 → ✅ `enable.auto.commit=False` + 적재 성공 후 커밋. 실패 경로는 커밋하지 않고 `seek` 되감기 (자동 커밋이면 DB 실패분이 조용히 유실)
- ❌ 장시간 subprocess(학습·검증)를 도는 consumer를 자동 offset 커밋으로 운용 → ✅ `enable.auto.commit=False` + **감사 행(`ct_decisions`) 기록 성공 후** 커밋 + `max.poll.interval.ms`를 처리 상한 이상으로 확대 (커밋만 나가고 기록이 없으면 재시도도 추적도 없는 무기록 유실. CT² 오케스트레이터가 retrain+validate로 최대 2.5h 블록하는 사례 — WP-B1)
- ❌ 누수·계약 가드를 `assert`로 작성 → ✅ 명시적 `raise ValueError` (`python -O` 실행 플래그 하나로 헌법 1-3 방어선이 통째로 사라진다)
- ❌ NaN/Inf를 그대로 Kafka에 발행 → ✅ 발행 길목에서 유한값 정규화 + `json.dumps(..., allow_nan=False)` (NaN은 표준 JSON이 아니라 대시보드 `JSON.parse`와 DB NOT NULL을 동시에 깨뜨린다)
- ❌ 분모가 되는 baseline·임계를 검증 없이 사용 → ✅ 산출·로드 양쪽에 캡+경고 (0 분모 → 매 건 예외 → 전량 폴백 = 조용한 기능 정지)
- ❌ Git Bash(MSYS)에서 `docker run -v vol:/models ... /models/hub/` 실행 → **경로가 조용히 치환**돼 `/models` → `C:/Program Files/Git/models` 가 되고, 볼륨이 아니라 **컨테이너 내부**에 받은 뒤 `--rm` 으로 사라짐 (2026-07-29: 4.7GB 를 받고도 볼륨이 비어 있었고, `--only-show-errors` 라 에러도 안 떴다) → ✅ **Git Bash 에서는 `MSYS_NO_PATHCONV=1` 을 앞에 붙이거나 PowerShell 로 실행**한다. 증상은 "성공했다는데 결과물이 없음" — 볼륨 크기부터 확인할 것
- ❌ 예외가 안 났으니 성공으로 간주 (`try/except`만으로 가드) → ✅ **상태를 직접 확인**한다. LangGraph는 재개 지점이 없는 thread에 `Command(resume)`을 보내도 예외 없이 조용히 통과하고 과거 상태를 그대로 돌려줘, 이미 결정된 Incident 재승인이 200 + 기록 무변화로 샜다 (엔지니어는 반려했다고 믿는데 감사 추적엔 없음 — 헌법 1-1). 가드는 `get_state().next`·DB PENDING 유무 같은 **상태**로 판정할 것 (상세 `docs/adr/TSR-0002`)
- ❌ "대시보드가 목업만 나옴" → `frontend/vite.config.js`가 없다고 판단해 재생성 → ✅ 정본은 `vite.config.ts`(react()+tailwindcss() 플러그인 포함, `/api` 프록시 동일). Vite는 설정파일 탐색 시 `.js`를 `.ts`보다 먼저 찾아 로드하므로, `.js`가 존재하면 플러그인 없는 부실 설정이 `.ts`를 조용히 가린다. **2026-07-22 한 번 삭제(5f4e80d)한 뒤 2026-07-24 리허설 중 "유실"로 오판되어 재발** — 증상 발생 시 먼저 `ls frontend/vite.config.*`로 중복 존재부터 확인할 것 (재발 원인은 미상 — 조사 필요, `docs/회의_브리핑_2026-07-24.md` §4-1 참조)
- ❌ 감사 컬럼 길이를 넘는 이름으로 산출물 폴더를 짓기 → ✅ **번들·모델 폴더명은 32자 이내** (`ct_decisions.model_version_after`·`approval_records.selected_option` 둘 다 VARCHAR(32)). 초과분을 절단하면 `ae_cand_retrain_20260802_postreset{,_robust,_wideval}`(34·41·42자)가 전부 같은 값으로 뭉개져 **어느 후보를 막았는지 감사에서 구분 불가**가 된다 (2026-08-03 개명으로 수습). `ct2_orchestrator` 주석이 경고해 뒀는데도 수동 경로에서 재발 — 이름을 짓는 시점에 세는 것이 유일한 방어 *(8/5 이관분)*
- ❌ 주입 정답지 라벨을 `C10`(시각) 순위로 되짚기 → ✅ **순번은 추정하지 말고 기록한다** (`dump_ae_input.py` 의 `_wafer_idx`). injector 는 **기록 순번**으로 주입 시점을 정하는데 그 순서는 C10과 다르다(챔버당 300건 이상 역행). 실측 CH2 일치율 80.2% — 주입 38장이 '정상'으로 학습에 유입됐고, 재학습·게이트·PM 보고를 전부 통과한 뒤에야 드러났다 *(8/5 이관분)*
- ❌ 라벨·정답지 가드를 **평균**으로 검사 → ✅ **wafer 단위로 대조**한다. 평균 증분은 라벨이 20% 뒤섞여도 여전히 크게 밀려 그대로 통과한다(실제로 통과했다). 또한 `sim−control` 에는 챔버 오프셋이 상수로 섞이므로 절대 임계도 못 쓴다 — 라벨 없이 두 군집을 가른 뒤 라벨과 비교할 것 (`build_clean_wafer_list.alignment_check`) *(8/5 이관분)*
- ❌ 수동으로 돌린 CT²·재보정을 `ct_decisions` 기록 없이 종결 → ✅ 자동 경로(`ct2_orchestrator`)를 우회하면 기록 코드도 함께 우회된다. 알림 채널(WP-C) 부재라 **그 행이 곧 에스컬레이션의 실체**이므로, 게이트 FAIL은 `scripts/record_ct2_blocked.py`로 BLOCKED를 남긴다 (헌법 3-3②ⓒ). 수동 경로 `ct_id` = `CT-<YYYYMMDD>-<CHAMBER|ALL>-<SEQ>-AE` *(8/5 이관분)*
- ❌ **검사를 "생략"과 "통과"를 같은 값으로 표현** (`pass=True` + detail에 "생략") → ✅ **판정은 3값**(PASS/FAIL/**SKIP**)이고 SKIP은 PASS가 아니다. 게이트 E1(오염 검사)이 `--labels` 미지정 시 `pass=True`로 통과해, 오염 검사가 **한 번도 실행되지 않은 채** `gate_pass: true`가 났다. 더 나쁜 건 이 실패가 **가장 필요할 때 잘 일어난다**는 것 — 오염이 심할수록 주입분이 학습에 흡수돼 평가 표본이 마르고, 그래서 SKIP 확률이 오른다 *(8/5 이관분)*
- ❌ 완화 감시를 **한쪽 방향만** 검사 (`l5_max <= 0`) → ✅ **상한류는 키우는 쪽이 완화**다. 상·하한 방향을 키마다 명시하고, 감지 결과를 리포트에 실어 승인자가 "임계가 완화된 채 PASS"를 보게 한다 (오타 한 줄로 게이트가 조용히 무력화된다) *(8/5 이관분)*
- ❌ 기본 경로를 **함수 인자 디폴트**로 지정 (`def f(d: Path = CONTROL_DIR)`) → ✅ 디폴트는 **import 시점**에 평가된다. 나중에 그 상수를 바꿔도(테스트·env 재설정) 옛 경로를 계속 보고, 상주 루프가 빈 목록만 보며 영원히 도는 **조용한 무동작**이 된다. `= None` 으로 받고 함수 안에서 해석할 것 *(8/5 이관분)*
- ❌ 신호 파일을 **이름순**으로 집어 처리 (`sorted(glob)[0]`) → ✅ **mtime 최신 1건만 적용**하고 나머지는 supersede. 이름순이면 ⓐ 오래된 모델이 먼저 올라와 스캔 주기만큼 서빙되고 ⓑ 롤백 신호(`promote_<id>-rollback.json`)가 자기 base 바로 뒤에 정렬돼 **뒤에 큐잉된 promote가 롤백을 즉시 되돌린다** *(8/5 이관분 — 같은 계열: `_resolve_ae_bundle`의 이름순 글롭이 `ae_v1`을 영구 선택한 2026-08-08 실측, PR ① 참조)*
- ❌ 파일을 썼으니 조치가 적용됐다고 간주 → ✅ **소비를 확인한다** (`processed/` 이동 여부). consumer가 멈췄거나 모드가 dummy면 신호는 쌓이기만 하는데 감사에는 ROLLED_BACK이 남아, 사람은 복귀했다고 믿는다 (TSR-0002 계열) *(8/5 이관분)*
- ❌ 테스트가 **리터럴끼리 비교** (`len("ct2_rollback") <= 32`) 하거나 구현을 호출하지 않고 결과를 손으로 재현 → ✅ 정본(`db/init.sql`·구현 함수)에서 읽어 비교한다. 전자는 컬럼이 VARCHAR(8)로 줄어도 green이고, 후자는 구현이 필터를 안 해도 green이다 — **감시①이 데이터 부재로 죽어 있던 내내 관련 테스트는 전부 초록이었다** *(8/5 이관분)*
- ❌ **6-1 `print()` 금지를 리포트 CLI 에까지 적용** → 사람이 읽으라고 만든 진단·분석 도구가 `logging` 으로 나가면 **포맷이 깨지고 표가 안 읽힌다** → ✅ **금지 대상은 「운영 경로(consumer·pipeline·tool)」의 디버깅 `print`** 다. `scripts/diagnose_*`·`analyze_quality`·`check_prompt_sync` 처럼 **출력 자체가 산출물인 CLI 는 `print` 를 쓴다** (2026-08-06 PR #122 리뷰에서 문언 해석 확인). 단 그 도구들도 **경고·실패는 `logging`** 으로 내고, 종료 코드로 결과를 알린다
- ❌ `.gitignore` 에 `.env`·`*.env` 만 두고 **접미 변형을 안 막음** → `.env.bak`·`.env.local` 이 그대로 커밋된다 (2026-08-06 실측: `.env.bak` 이 원격까지 올라갔다 — 비밀은 없었으나 **그 파일을 복사해 `.env` 로 쓰면 죽은 EC2 주소로 라운드를 돌게 된다**) → ✅ **`.env.*` + `!.env.example`**
- ❌ **프롬프트를 코드에서만 고치고 정본 문서를 방치** → 에러가 안 나서 아무도 모른다. 코드는 잘 돌고 문서는 잘 읽히며 **둘이 다를 뿐**이다 (2026-08-06 실측: 하루에 8번 고치고 문서는 0번 → 유사도 **supervisor 37%**. 그 문서엔 **이미 제거한 지침**이 살아 있어서, 정본대로 맞췄으면 그날 고친 것이 통째로 되돌아갈 뻔했다) → ✅ **펜스 안 = 코드가 정본 · 밖 = 문서가 정본**으로 역할을 가르고 **자동 검사**를 건다 (`scripts/check_prompt_sync.py` · `tests/test_prompt_sync.py` 가 CI 에서 강제). 4-3 의 *"같은 PR에서"* 를 사람 기억이 아니라 테스트가 지키게 한다
- ❌ 문서·계약에서 **형태·필드를 폐기하면서 그걸 읽는 코드를 안 찾음** → ✅ 같은 PR에서 폐기 대상 이름을 **grep 해 소비처를 소유자(3-1)와 함께 적고**, 못 고치는 건 후속 항목으로 남긴다. 4-3의 *코드→문서* 반대 방향이라 **에러가 안 난다** — 낡은 코드는 `.get()`이 None을 돌려줄 뿐이다 (실측: 계약 §5 중첩 형 삭제(7/16) → 게이트가 계속 읽어 **승인 payload 정량 필드 전량 null**, 8/3 발견)
- ❌ **필드를 신설하고 그 값을 읽는 하류를 안 따라감** → ✅ 새 필드는 **소비처 끝까지 한 번에 잇고, 왕복 테스트에 그 필드를 넣는다**. 4-3의 *"폐기하면서 읽는 코드를 안 찾음"* 과 **반대 방향**이라 더 안 보인다 — 폐기는 값이 None 이 되지만, **신설은 아무 일도 안 일어난다**(하류가 그 키를 모르니 예외도 경고도 없다). 실측: `applied_value`(장비에 실제 걸린 값)를 산출·승계·적재·프롬프트까지 4홉 하고 **어댑터 화이트리스트 1홉을 빠뜨려**, 승인 화면이 명목값 40.0 을 보이는 동안 장비엔 39.6 이 걸려 있었다. 테스트 782건 전원 통과 — 왕복 테스트 fixture 에 그 값이 **있었는데 통과 여부를 안 봤다**. ⚠️ 하류가 **다른 파트 소유**(3-1)면 우리 CI 로는 절대 안 잡히니, 그때는 **소유자 파일 상태를 `git show upstream/dev:<path>` 로 확인**한다 — 같은 함수 안에서도 블록마다 배선 시점이 다를 수 있어(위 사례는 8줄 간격·2주 차이) 옆 블록이 정합됐다고 이쪽도 됐다고 볼 수 없다
- ❌ `params.yaml` 에 **따옴표 없이 `off`/`on`/`yes`/`no` 를 적고 문자열로 읽음** → ✅ **`"off"` 로 인용**한다 (YAML 1.1 은 이 어휘를 **불리언**으로 파싱한다 — PyYAML `safe_load` 가 `False` 를 돌려준다). 문자열 모드 스위치(`ct.model_r2r.mode: off|shadow|active`)에서 실측. 코드 쪽도 미지의 값은 안전값으로 잠가 2중 방어할 것 — `str(False)`=`"false"` 는 어떤 모드와도 안 맞아 조용한 오작동이 되기 쉽다
- ❌ 1:N 팬아웃 테이블의 **행 수를 개체 수처럼** 비율·비교에 사용 → ✅ 분자·분모의 **개체가 같은지 먼저** 확인하고, 팬아웃 테이블은 `COUNT(DISTINCT 자연키)` 로 센다. **100% 초과 비율은 계산 실수의 신호**로 취급 ("분모 검증" 조항의 조사·보고판 — 코드만이 아니라 수치 인용에도 적용한다. 실측: `spc_violations` 는 1알람→센서×규칙×창 팬아웃(47행=12×4×2)인데 행 수로 나눠 "전환율 0.6%"로 오진, 실제 91.8%. 이틀간 같은 함정에 두 번)
- ❌ 식별자(대리키)를 **목록 위치(순번)** 로 생성 → 목록은 변한다 — `--exclude` 하나로 뒤 항목 전부가 남의 id 를 차지해 `duplicate key` (실측: 원장 적재 CLI 가 `BASE + 7*i` 로 채번) → ✅ **내용 기반**으로 — 자연키 UPSERT 또는 내용 해시(`sha1(source_ref)`)
- ❌ 멀티라인 앵커·패치 문자열을 `\n` 으로 하드코딩 → 파일이 **CRLF** 면 여러 줄 앵커가 전부 0 매칭이고, 그 실패가 "변경 없음"으로 조용히 흘러간다 → ✅ 파일 개행을 먼저 판정해 정규화한다: `NL = "\r\n" if "\r\n" in s else "\n"` (실측: 런북 패치에서 한 줄 앵커만 적용되고 멀티라인 앵커 전부 무매칭 — 그 상태로 커밋·PR 이 진행돼 본문과 diff 가 하루 어긋남)
- ❌ 스크립트 끝의 커밋·push 를 **무조건 실행**으로 작성 → 앞 단계가 실패한 상태가 그대로 커밋된다 (실측: 앵커 0 매칭 실패 상태로 커밋돼, 참조 컬럼이 없는 마이그레이션이 원격까지 push — amend + `--force-with-lease` 수습) → ✅ 커밋은 **검증값(테스트 rc·numstat·내용 확인)을 조건으로** 건다. 실패 시 커밋하지 않고 수치만 보고
- ❌ git 출력의 **경로 문자열**로 게이트·판정 (한글 경로 정규식 매칭 등) → git 은 non-ASCII 경로를 **8진수 이스케이프**(`"docs/\354\213\234..."`)로 출력해 한글 정규식은 항상 0건이고, 그 실패가 "변경 없음"으로 읽혀 커밋이 조용히 누락된다 (실측: PR 본문은 정정 3건을 주장하는데 diff 는 1파일 — 하루 방치) → ✅ 게이트는 경로 문자열이 아니라 **수치(numstat)·파일 내용**으로. 경로 표시가 꼭 필요하면 `git config core.quotepath false`
- ❌ PowerShell 5.1 네이티브 명령 인자에 **내장 큰따옴표** 전달 (`gh --jq "\"...\""` · `"` 가 든 본문을 `--body $var` 로) → PS 5.1 은 `\"` 를 문자열 종료로 읽어 **뒤 토큰이 별도 인자로 분해**된다 (`accepts at most 1 arg(s), received N` · jq 조각이 명령으로 실행) → ✅ jq 가 필요하면 `--json` + `ConvertFrom-Json`(변수 할당 후 순회), 리뷰·코멘트 본문은 **`--body-file <파일>`** 로
- ❌ 파생 수치(계수·오차율)를 **산정 규약(자) 없이** 저장 → 뒷날의 비교가 **개선인지 자 불일치인지 구별되지 않는다** (실측: 프라이어 "오차 72.1% → 1.23%"는 자기 개선이 아니라 서로 다른 자(Y 창 × 델타 기준선 3종)의 비교였다) → ✅ 파생 수치는 산정 창·기준선·모수를 **같은 행에 세트로** 기록한다 — 원장 스키마에 자 컬럼을 둔다
- ❌ force-push·리베이스 뒤 **기존 리뷰(사람·CI)를 유효로 간주** → CI 리뷰가 일부 diff 만 본 채 "완료"로 보인다 (실측 8/9: 워크트리 변경이 낀 PR 에서 부분 리뷰 발생 — 팀원 C 발굴) → ✅ 이력 재작성 후에는 **"재작성됨 — 최신 diff 기준 재검토 요청" 코멘트를 절차화**하고, **리뷰 시각 < 마지막 push 시각이면 그 리뷰는 미완**으로 취급한다
- ❌ 억제·차단 같은 **"조용한 상태 게이트"를 카운터만 두고 노출 없이** 운용 → 게이트가 걸린 동안 시스템 전체가 정상처럼 보이고 **산출물만 0** 이 된다 (실측: PHASE_0 억제가 DEBUG 로그 + 무노출 카운터뿐이라 **28시간의 주입이 무음 폐기** — `docs/adr/TSR-0005`) → ✅ 게이트의 차단 누적을 **N건마다 INFO** 로 노출하고(예측 조인 카운터와 동형), 게이트를 여는 열쇠(예: 미확정 Qual)의 **나이를 DB 에서 계산해 경고**한다 ("경과는 상태의 출처에서" 항목과 세트)
- ❌ config **기본값을 컷오버(플립)하면서 그 값을 못박은 테스트를 안 고침** → ✅ `params.yaml` 값 플립 시 그 값을 `assert`하는 테스트를 **grep 해 같은 PR에서 갱신**한다. config→테스트 방향 표류라 **런타임은 안 깨지고 CI만 red**로 남아 다른 PR 신호까지 더럽힌다 (실측: `publish_enabled` 7/30 PM 컷오버(false→true) → `test_config_load_from_real_params`가 `is False`를 붙잡아 며칠 red 방치, 8/5 정정)
- ❌ 시뮬 producer 를 **2개 띄움** (S11 RUN 이 이미 도는 producer 있어도 새로 기동) → 뒤처진 쪽 wafer 가 과거 시각으로 도착, consumer 단조성 가드가 **`timestamp 역전 → 드랍`으로 전량 폐기** — 예외·ERROR 없음, 판정 로그는 계속 찍혀 정상처럼 보이는데 **DB 적재만 0건** (실측 8/6: 40분 무기록 · 8/7: 42분 재발. incident_alerts 는 별 프로세스라 계속 쌓여 더 헷갈림) → ✅ **producer 자신이 OS 뮤텍스로 단일 기동을 강제**한다 (`src/simulator/single_instance.py` — 아래 "프로세스 단일 기동 가드" 항목). 가드 이전 버전 프로세스가 떠 있을 수 있으니 기동 전 `kafka_producer` 1개 확인은 유지하고, 이미 걸렸으면 `docker restart fdc-spc-consumer` 로 단조성 상태를 리셋한다. 관측은 `ts_reversal_drops` 카운터로 (B #133)
- ❌ 판정 임계를 **오탐(평시) 분포 꼬리만 보고** 확정 → 정탐이 그 축 어디 오는지 안 재서, 신호가 임계 미달인데 노이즈 꼬리는 임계 초과 (실측 8/6 RTD: 평시 상위 5.6%로 그은 "동시 위반 센서 ≥5" — 스톰 정탐이 3센서라 영원히 미발동, 평시는 최대 9센서까지 나와 오발동) → ✅ 임계는 **정탐·오탐 양쪽 분포를 같은 축에서 실측**한 뒤 분리가 확인되는 축·값으로 (RTD 판별축 교체가 사례 — 상황판 D-5)
- ❌ **빈 조회 결과를 "없음"으로 단정** → ✅ **"없거나, 잘못 물었거나"**를 먼저 의심한다. 조회는 실패해도 예외를 안 내고 빈 결과를 돌려주는 경우가 많아, 오답이 **정답과 똑같이 생겼다**. 2026-08-07 하루에 세 번 같은 뿌리로 오진했다 — 아래 두 항목이 그 실측 사례다
  - ❌ docker 로그를 **한글 패턴으로 grep** → 컨테이너 UTF-8 출력이 PowerShell 파이프에서 깨져(`역전` → `??쟾`) `Select-String "역전"` 이 **매치 0건**을 돌려주고, 그걸 "그런 로그 없음"으로 읽는다 → ✅ **ASCII 패턴**(`WARNING`·`wafer=`)으로 잡거나 `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8` 을 선행한다. 에러가 아니라 빈 결과라 **조용하다** (실측: 적재 정지 원인을 루프·커밋 누락으로 두 번 오진, 실제는 timestamp 역전 드롭이 로그에 가득했다)
  - ❌ `gh pr view <N> --json reviews` 가 `[]` 인 걸 **"리뷰 0건"으로 판단** → 그 필드는 Files changed 에서 제출한 **정식 리뷰**(APPROVE/REQUEST_CHANGES)만 담고, **대화 탭 코멘트는 `comments` 에 따로 있다**. 우리 팀은 코멘트로 리뷰하므로 `reviews` 는 사실상 항상 비어 있다 → ✅ `gh pr view <N> --comments` 로 볼 것. (헌법 5-3 "리뷰 승인"과 실제 운영(코멘트)이 어긋나 있다 — 관례로 유지하되 인지할 것)
  - ❌ `Select-String -SimpleMatch` 에 `|` 를 넣어 여러 패턴을 기대 → `-SimpleMatch` 는 `|` 를 **리터럴**로 찾아 매치 0건이 되고, 그 빈 결과를 "해당 없음"으로 읽는다 → ✅ 여러 패턴은 `-Pattern "a|b|c"`(정규식 모드)로. 빈 결과가 나오면 결론 전에 질의 자체부터 의심 (실측 8/8: "C12 는 감시 안 함" 오독 — psql 재확인으로 결론은 우연히 맞았으나 근거가 없었다)
  - ❌ **부분 grep 하나로 "없다·미배선·미강제"를 단정** → 강제는 직접 호출이 아니라 **테스트·CI 경로**로 걸릴 수 있고, 판정은 **사전 필터 층과 본판정 층**으로 나뉠 수 있고, 이름은 **연구명/배치명 층위**가 다를 수 있다 → ✅ "없다" 결론 전에 두 번째 경로 확인을 의무화: 심볼 grep → docstring → 같은 모듈의 다른 판정 함수 → config 키 전체 → 테스트/CI 포함 여부 (실측 8/8~8/9 이틀간 5건 — "D-5 미배선"(실제 `persistent_breach` 배선됨) · "check_prompt_sync 미강제"(실제 테스트 게이트가 매 PR 실행) · "ae_v3 리포에 없음"(연구명 ae_v3=배치 ae_v1) 등, 셋은 팀원에게 잘못된 요청을 보내기 직전 차단)
  - ❌ **로그 0건을 "그 사건은 없었다"로 읽음** → 상태 전이가 **무로그면 grep 은 원리적으로 0건**이다 → ✅ 먼저 그 사건이 로그를 남기는 종류인지 확인하고, 아니면 **관측 가능한 부산물**(DB 행·카운터·파생 상태)로 판정한다 (실측 8/9: `on_pm`(PHASE_0 진입)이 무로그라 "phase 전이 없었음"으로 가설을 성급 기각 — `docs/adr/TSR-0005`)
  - ❌ **중단된(타임아웃·kill) 탐색 명령의 무출력을 "없음"으로 읽음** → `find` 는 결과를 **완주 후가 아니라 흐르면서** 내보내므로, 타임아웃으로 죽으면 "아직 그 디렉토리에 도달하지 못한 것"과 "없는 것"이 **똑같이 빈 화면**이다. 실패도 아니고 예외도 아니라 더 조용하다 → ✅ **명령이 완주했는지(rc·소요시간)부터 확인**하고, 못 했으면 범위를 좁혀 다시 돌린다. "없다"의 확정은 탐색이 아니라 **직접 지목**(`ls <경로>`·`test -f`)으로 한다. ⚠️ 탐색 **도구가 짧게 답한 것도 증거가 아니다** — 결과 수 제한·정렬 절단·ignore 규칙으로 얼마든지 줄어든다(위 "부분 grep 하나로 단정" 항목과 세트). 실측 2026-08-10: 84MB `Data/ae_input_sim_postguard_full.csv` 가 **레포에 멀쩡히 있었는데** ⓐ `find` 가 90초 타임아웃 ⓑ 이어 돌린 glob 이 2건만 반환 → "레포에 없음"으로 단정하고 **재채점 불가 + 타 팀원에게 이관**이라는 잘못된 권고까지 갔다. `ls Data/` 한 줄이면 끝날 일이었다
- ❌ **프로세스 단일 기동 가드를 프로세스 메모리에 둠** (`self._proc` 같은 인스턴스 상태) → 그 프로세스가 **자기가 띄운 자식만** 알기 때문에 ⓐ CLI 직접 기동 ⓑ 관리자 재시작 후 살아남은 고아 두 경로가 뚫린다 → ✅ **OS 레벨 뮤텍스**(loopback 포트 bind — 프로세스가 어떻게 죽든 OS 가 해제해 stale lock 이 없다). 가드는 **띄우는 쪽이 아니라 떠지는 쪽**(대상 프로세스 자신)에 둔다. ⚠️ Windows 에서 `SO_REUSEADDR` 를 켜면 **중복 bind 가 허용돼 가드가 조용히 무력화**된다 (Linux 와 의미가 반대 — 옵션 없이 bind, 필요하면 `SO_EXCLUSIVEADDRUSE`). `0.0.0.0` 이 아니라 `127.0.0.1` 에만 bind 해야 방화벽 팝업이 없다 (실측: producer 2개 → 파티션 도착 순서 역전 → SPC 전량 드롭 → 적재 무기록 정지 40분·42분 2회)
- ❌ **"오래 막혀 있으면 알려준다"는 감시 장치의 경과 시간을 프로세스 메모리에 둠** → 그 프로세스는 **자기가 살아 있던 시간만** 알기 때문에 재시작마다 0 으로 리셋되고 **임계에 영원히 도달하지 못한다.** 바로 위 "단일 기동 가드" 와 같은 뿌리인데 이쪽이 더 조용하다 — 가드는 뚫리면 사고가 나서 들키지만, **감시는 안 울려도 아무 일도 안 일어나 없는 것과 구별되지 않는다** → ✅ 경과는 **상태의 출처(DB)에서 계산**한다(`NOW() - MIN(created_at)`). 뺄셈은 파이썬이 아니라 **SQL 에서** — DB `TIMESTAMPTZ` 와 주입형 clock(테스트는 FakeClock)은 기준이 달라 섞으면 tz·스큐가 붙는다 (실측 2026-08-08: 정기 리캘리가 4챔버 전부 미종결 incident 302건으로 **영구 봉쇄**인데 3일 경고는 **0건** — 개발 중 consumer 를 하루 몇 번씩 재시작했다. 운영에서도 배포·크래시·리밸런스 한 번이면 같다. #137)
- ❌ **"금지"로 기억하는 조항을 원문 확인 없이 넓혀 적용** → ✅ 막다른 길에 몰렸다고 느끼면 **금지 조항의 원문을 다시 연다.** 기억은 시간이 지나며 **넓어지는 쪽으로만** 틀어진다(`down -v` 금지 → "DB 초기화 금지"). 좁아지면 사고가 나서 교정되지만, **넓어지면 아무 일도 안 일어나므로 교정될 계기가 없다** — 대신 *"그건 못 하니 다른 방법을 찾자"* 가 되어 **없어도 될 코드를 새로 쓰게 된다.** 위험 신호는 *"이걸 하려면 새로 만들어야 하네"* 이고, 그때가 원문을 열 때다 (실측 2026-08-08: A24 를 풀려고 incident 자동 종결 코드를 설계했는데, 그건 G3 게이트를 무력화해 **이상 구간에서 관리선 재계산이 도는** 물건이었다 — 헌법 1-1 정면 위반. 실제 금지는 `docker compose down -v`(Qdrant KB 소실) 하나였고, 필요한 도구 `scripts/reset_demo_state.sql` 는 **이미 있었고 런북 A-2 "매 회차 필수" 로 등재돼 있었다**)
- ❌ 테스트 모듈이 전제 미충족 시 **모듈 레벨에서 `sys.exit()`** → 수집 단계에서 SystemExit 가 새어나가 자기 파일만 실패하는 게 아니라 **pytest 세션 전체를 INTERNALERROR 로 죽인다.** 팀 누구도 `pytest tests/` 를 못 돌리게 된다 → ✅ `pytest.skip(msg, allow_module_level=True)`. 스크립트 겸용 파일이면 `if "pytest" in sys.modules` 로 분기 (실측: 4개 파일 때문에 전체 스위트가 통째로 안 돌았고, CI 가 파일 단위라 한동안 안 드러났다 — 고친 뒤 339 passed)
- ❌ **공유 DB 를 쓰는 통합테스트의 teardown 을 조건 없는 DELETE 로 작성** → 그 조건이 라이브 데이터에도 맞으면 **테스트가 성공할 때마다 운영 데이터가 지워진다**. 삭제 대상이 읽기 전용 기준 데이터면 쓰기 실패가 없고, 소비자가 메모리 캐시면 **재시작 전까지 무증상** — 사고와 증상이 분리돼 인과를 잇기 어렵다 (실측 2026-08-09: `DELETE ... WHERE trigger_type='initial'` 이 라이브 관리선 180행을 삭제. 컨슈머는 캐시로 계속 판정을 냈고 DB 만 비어 있었다 — 재시작했으면 탐지 전멸) → ✅ **전용 스키마·DB 로 격리**하고, **격리됐는지를 fixture 가 조회로 확인**한다(가정 금지). 상세 `docs/adr/TSR-0003`
- ❌ **스냅샷·백업을 「어느 시점 것인지」 확인 없이 복구 소스로 사용** → **행 수·스키마가 맞는 것은 값이 맞다는 뜻이 아니다.** 복원 직후엔 전부 정상으로 보이고, 다음 측정에서야 드러난다 (실측 2026-08-09: 지워진 관리선을 `control_limits_backup_20260806` 에서 복원 → 행 376·활성 180·quantile 24 전부 일치하고 컨슈머 왕복 확인도 통과했으나, 그 백업은 **σ 재보정 직전 롤백용** 이라 center 가 576 어긋나 있었고 다음 라운드가 통째로 폐기됐다) → ✅ **재생성 가능한 소스가 있으면 그쪽이 우선**이다 (`seed_control_limits` — CSV·멱등·정의상 현재 정본). 백업은 "언제 찍혔나"를 알아야 쓸 수 있고, 롤백 전용 스냅샷은 **일반 백업이 아니다**
- ❌ **가드가 낸 실패를 "테스트가 깨졌다"로 읽고 가드 조건을 제거** → 가드는 자기 일을 한 것이고, 끄는 순간 막고 있던 사고가 실행된다 (위 실측의 방아쇠: `assert_no_conflicting_active` 가 *"해당 행을 먼저 정리하세요"* 라고 정확히 말했는데, 그 행을 정리해 가드를 통과시켰더니 teardown 이 라이브를 지웠다) → ✅ **실패 메시지가 지목한 상태를 먼저 확인**한다. TSR-0002(*"예외가 안 났으니 성공"*)와 대칭 — 둘 다 신호의 **유무**만 보고 **의미**를 안 봤다
- ❌ **연결 실패를 예외로 알려주지 않는 클라이언트를 "떴으니 붙었다"로 간주** → `confluent_kafka` producer 는 브로커에 못 붙어도 **예외 없이 로컬 큐에 쌓는다.** 프로세스 정상·로그 정상·**데이터만 0**. 같은 형태가 하루에 셋 났다 (실측 8/7: ⓐ 컨테이너 시뮬이 `localhost:9092` 를 봐 Kafka 미도달 ⓑ grouper 가 볼륨 없는 컨테이너 내부에 RTD 정지 신호를 **성공적으로** 씀 ⓒ 빈 `hf_cache` 로 임베딩 로드 실패 → **근거 0장 Brief** 가 무중단으로 생성) → ✅ 기동 확인은 "떴다"가 아니라 **왕복 1회**로 한다 — 보낸 게 반대편에 도착했는지를 채널마다 한 번씩 태운다 (인프라 설계 스텝 4 "파일 채널 왕복 3종" 이 그 실행분)
- ❌ 코드를 `try` 블록 **밖으로 옮기면서** 그 코드가 잃은 예외 보호를 안 봄 → ✅ 옮긴 자리에서 **예외가 어디까지 전파되는지** 확인한다. 상위 루프에 `except`가 없으면 프로세스가 죽고, 게다가 그 전파 경로에 `finally`(종료 flush 등)가 있으면 **거기서 던진 예외가 원래 예외를 대체**해 **죽은 이유가 트레이스백에 안 남는다**. 커밋 offset처럼 **누적이라 다음 성공분이 덮는** 작업은 삼키고 로그+카운터로 남기는 게 맞다 (실측: B7-1 §6-2에서 `_commit`을 min-hold 계산 때문에 `finally` 뒤로 옮겨 예외 보호가 사라짐 — PR #128 PM 리뷰)
- ❌ **"파티션 1개" 같은 전제를 주석·docstring에만** 적음 → ✅ 기동 시 실제 값을 조회해 어긋나면 **ERROR 로그**로 남긴다(가드가 기동을 막으면 역전이니 관측 전용). 전제가 깨져도 **예외가 안 나고 조용히 틀린다** — offset 커밋이 과다 진행되면 loss, 부족하면 영구 정체다 (실측: `fdc.raw` 파티션 1 전제가 `TopicPartition(topic, 0)` 하드코딩·파티션 무구분 `min()` 두 곳에 있었으나 docstring에만 기재 — PR #128 PM 리뷰)
- ❌ **config 를 모듈 레벨에서 하드 서브스크립트** (`PARAMS["operations"]["dashboard_poll_sec"]`) → 키 하나가 사라지면 **import 시점에 죽어** 앱 객체가 아예 안 만들어진다. 요청을 한 건도 안 받으니 액세스 로그도 없고, `restart` 정책이 성실히 되살려 **크래시 루프**가 된다 → ✅ 기동 경로의 config 접근은 **필수 키를 한 곳에서 모아 검증**하고(없으면 그 키 이름을 찍고 죽는다), 선택 키는 `.get()` + 기본값. ⚠️ 더 고약한 건 **같은 유실인데 증상이 갈린다**는 것 — 실측에서 `operations`·`retrieval`·`stack` 세 블록이 함께 사라졌는데 하드 서브스크립트인 `operations` 만 터졌고 `.get("stack") or {}` 는 **조용히 빈 목록**이 되어, 한 블록만 사라진 줄 알고 그것만 고쳤다 (`docs/adr/TSR-0006`)
- ❌ 바인드 마운트(`./:/app`) 환경에서 **"코드는 커밋된 그대로"라고 가정** → 컨테이너는 커밋이 아니라 **워킹트리**를 읽는다. 미커밋 편집 하나가 곧 런타임 구성이고 그래서 서비스를 죽인다 → ✅ 장애 판정 전에 `git status --short <경로>` 로 그 파일이 깨끗한지부터 본다. 정본은 HEAD 이므로 수습은 부분 패치가 아니라 `git checkout HEAD -- <경로>` **원복이 우선**. ⚠️ **역방향도 같은 칼날**이다 — 그 원복 명령은 **미커밋 작업을 조용히 지운다**. 실측: `docker-compose.yml` 에 8/11 작업분(`docker.sock` 마운트·`COMPOSE_PROJECT_NAME`)이 커밋 없이 워킹트리에만 있었고, 원복 한 번이면 회차 초기화 버튼이 `[Errno 2] 'docker'` 로 다시 죽었을 것이다 (`docs/adr/TSR-0006`)
- ❌ **앞 단계가 게이트인 절차를 PowerShell 에서 여러 줄 붙여 실행** → PS 는 네이티브 명령이 실패해도 **다음 줄을 그대로 실행한다**. 실측: `git switch` 가 `cannot switch branch while reverting` 으로 정확히 막았는데 뒤이은 `git commit` 이 실행돼 ⓐ 반쯤 진행된 revert 가 통째로 커밋되고(6줄 넣었는데 89줄 삭제) ⓑ **그 커밋이 revert 를 종료시켜 `git revert --abort` 탈출구가 사라졌다** → ✅ 게이트가 있는 절차는 한 줄씩 확인하며 진행하거나 `if ($LASTEXITCODE -ne 0) { return }` 를 명시한다. **"막혔다"는 출력을 봤으면 거기서 멈춘다** (`docs/adr/TSR-0006`)
- ❌ `git commit -- <경로>` 를 **"그 변경만 들어간다"로 이해** → 경로 지정은 **index 의 다른 파일**을 지켜줄 뿐, **그 파일 자체의 기존 워킹트리 변경까지는 못 막는다**. 남의 미커밋 작업이 조용히 동승한다 (실측: 10줄 예상 → 18줄 커밋, 차이 8줄이 타인 작업) → ✅ 커밋 전 `git diff --stat -- <경로>` 로 **줄 수를 예상값과 대조**한다. 어긋나면 커밋 전에 diff 를 읽는다
- ❌ **보조 도구(마운트·캐시·인덱서)가 보여주는 저장소 상태를 검증 없이 신뢰** → stale 한 뷰는 **오답이 정답과 똑같이 생겼다**. 실측: 호스트에서 고친 `.git/HEAD` 를 계속 손상판으로 보여줬고, 같은 `ls` 안에서 파일을 목록에 띄우면서 "No such file" 을 냈다 — 그걸 근거로 *"아직 안 고쳐졌다"* · *"누가 이미 복구를 시도한 흔적"*(유령) 두 번 오판했다 → ✅ 저장소·git 상태 판정은 **사용자 셸의 실제 출력**을 정본으로 한다. ⚠️ 신선도를 확인하겠다고 **자기가 쓴 파일**을 보면 안 된다 — 당연히 최신으로 보여 테스트가 성립하지 않는다. **반대편이 쓴 파일**로 확인할 것. (위 "빈 결과" 우산의 친척 — 그쪽은 *없는 것처럼 보임*, 이쪽은 *예전 것이 지금처럼 보임*)
- ❌ `float | None` 인자를 `%f`/`%g` 로그 포맷에 그대로 전달 → logging 내부 TypeError 로 **그 로그 줄이 통째로 유실**된다. 프로세스는 안 죽어서 가드보다 조용하다 — `--- Logging error ---` 와 내부 트레이스백만 남고 **어느 메시지가 죽었는지는 `Message:`·`Arguments:` 행까지 읽어야** 나온다 (grep 2회가 연속으로 트레이스백 앞부분에서 끊겨 지점을 두 번 놓쳤다 — `-Context` 를 줘도 창이 짧으면 같다). 하필 유실된 줄이 자동 리캘리(헌법 1-1 예외 1) 관측 로그였다 → ✅ Optional 인자는 `%s` + 호출부 포맷 (`"-" if x is None else format(x, ".3g")`). 탐색할 땐 `%.1f` 만 아니라 **`%.3g`·`%d` 계열까지** 같은 우산이다 (실측: recalc_writer `delta_sigma` — TSR-0006 후속, 후보 5줄을 `%f` grep 으로만 좁혔다가 전부 헛다리)

---

## 8. 개인 설정 & 트러블슈팅 이력 *(2026-07-06 신설 — 팀원 A 제안)*

**개인 설정 분리**
- 개인 메모·명령·작업 컨텍스트는 `CLAUDE.local.md`에 기록 (git 미추적 — .gitignore 등록).
- `CLAUDE.local.md.example`을 복사해서 시작. 팀 규약 변경은 이 파일이 아니라 CLAUDE.md PR로.

**트러블슈팅 이력 (TSR)**
- **30분 이상 소요된 디버깅은 `docs/adr/`에 TSR 작성 의무** (`TSR-NNNN-<kebab-case>.md`, 템플릿 참조).
- 작성 PR은 당사자 1인 승인으로 머지 가능. `docs/adr/README.md` 인덱스에 한 줄 추가.
- TSR의 재발 방지 항목 → 7장 실수 한 줄 추가까지 세트로 진행.
- 아키텍처 결정 기록은 `ADR-NNNN-` 접두사로 같은 디렉토리에 관리.
