# lean-85 (C65 예측 모델) main 머지 계획 v1

> **대상**: `handoff_lean85` v1.0 (2026-07-19, 파트 A 김민지) → AITCH `dev` → `main`(M2 릴리스)
> **작성**: 2026-07-20 · **근거**: CLAUDE.md(헌법) · API_Contract §2 · 일정_v5 · 사이클_정의_v1 · handoff README
> **핵심**: main 직접 머지는 헌법 5-1 위반. **feat PR → dev(1인 리뷰+CI) → M2 릴리스 PR(전원 승인) → main** 2단계로 간다.

---

## 0. 전제 & 현황

- handoff는 **미러 미검증본**(정적 검토만) — 실행 검증(Phase 0)이 첫 관문.
- 기존 v1 앙상블(OOF RMSE 76.12)은 **보존** — 덮어쓰기 금지(헌법 4-1). lean-85는 `models/v2/`로.
- **평가축 주의**: v1 76.12(OOF·same-era) vs lean-85 99.84(시간축·honest)는 **직접 비교 불가**. 인용은 **시간축 99.84 / R² 0.8545**만 (handoff §6 — lot-CV 66.8~67.0 현업 인용 금지).
- 현 로컬 main 작업트리에 미커밋 수정분 있음 → 착수 전 별도 브랜치로 분리(직접 push 금지).
- consumer.py는 현재 Dummy Random Prediction — 이번에 실추론으로 교체(범위 포함).

```
feat/agent-a-lean85-core     ──PR①──▶ dev ──┐
feat/agent-a-lean85-consumer ──PR②──▶ dev ──┴─ M2 릴리스 PR(7/24 금, 전원 승인) ──▶ main
```

---

## 1. Phase 0 — 인수 검증 (PR 전 · A 로컬 venv · 7/20)

- [ ] venv 구성 (xgboost 등 — 버전을 manifest 기록과 일치시킴)
- [ ] 노트북 셀2: **A1/A2 피처 재현이 동결본과 일치** 확인
- [ ] 셀3: 최초 버전 학습·저장 (`lean85_model.json` + `manifest.json`)
- [ ] 셀6 `RUN_ACCEPT=True`: **B2′ 수용검사 pooled 99.840±0.5** (R6 — 공식 판정 = 로컬 venv)
- [ ] 외부 의존 확인: `train_data.csv` 경로(→ repo `Data/문제1(하)/`), pm_log 운영본 위치
- 오류 시: handoff 규약대로 메시지 → 즉시 수정. **30분 이상 소요 디버깅은 TSR 작성**(헌법 8장, `docs/adr/`).
- ⚠ A1/A2 대조 원본(`modeling_v13/…`)은 원 프로젝트 폴더에만 있음 → 인수 검증은 원 폴더에서 수행, repo에는 결과 요약만 반영.

---

## 2. Phase 1 — PR① 패키지 이관 + 헌법 정합화 (7/20~21)

### 2-1. 파일 배치

| handoff | AITCH 배치 | 비고 |
|---|---|---|
| `lean85_pipeline.py` / `retrain_lean85.py` / `predict_lean85.py` | `src/agent_a_mlops/lean85/` | A 소유 디렉토리(헌법 3-1) |
| `frozen/` 3종 | `src/agent_a_mlops/lean85/frozen/` | 동결 스펙 — 수정 금지 유지 |
| `handoff_lean85.ipynb` | `src/agent_a_mlops/lean85/` | 인수 재현용 |
| `REPORT/` | `src/agent_a_mlops/lean85/REPORT/` | 스냅샷 고정. `docs/` 이동은 PM 승인 필요라 A 디렉토리 유지 |
| 최초 학습 산출물 | `models/v2/lean85_<stamp>_initial/` | 새 디렉토리(4-1), v1 파일 불변 |
| `__pycache__/` | 제외 | .gitignore 기적용 |

### 2-2. models/CHANGELOG.md v2 등재 (필수 — 헌법 3-3·4-1)

버전 v2 · 날짜 · 담당자(팀원 A 김민지) · **시간축 pooled RMSE 99.84 / honest R² 0.8545 (주간 재학습 전제)** · 피처 85 (필수 5센서 floor {C17:2, C11:5, C31:3, C15:3, C16:1}) · XGB 동결 파라미터 246r · 사유: handoff 이관, champion 후보. **인용 규칙(§6)도 명기**: lot-CV 66.8~67.0 인용 금지, 무재학습 254.9는 "재학습 전제" 근거로만.

### 2-3. 헌법 정합화 체크리스트

| 항목 | 헌법 | 현재 | 조치 |
|---|---|---|---|
| 누수 차단 | 1-3 | GKF(C20=Lot) 분할 + R2 assert(C64/C20/fold 피처 미포함) | **준수** — 단 PR 본문에 "Lot 분할 ⊇ C64 wafer 분할(wafer는 lot 내 상수)" 논거를 명시해 CI 리뷰 통과 대비 |
| print 금지 | 6-1 | `walkforward_acceptance` 등 print 사용 | logging 전환 |
| 매직 넘버 | 6-4 | `RETRAIN_DAYS=7`, `ONSET_DAYS=7`, `BENCH 99.840±0.5`, PSI 0.25 하드코딩 | `config/params.yaml` 등재 + `config_파라미터_합의안` 같은 PR 갱신(4-3) |
| 경로 하드코딩 | 6-1 | `../문제1(하)/…`, 루트 pm_log 자동 탐색 | params.yaml 경로 키로 치환 |
| 모델 포맷 | 3-3 | XGB json + manifest (joblib 아님) | PR에 사유 명시 (또는 joblib 병행 저장). 3-3 문구 개정은 안건(§6) |
| 학습(fit) 코드 | 3-3 | retrain CLI 포함 | A 디렉토리 내 + `should_retrain` 트리거 게이트 조건 명시 → 허용 범위 |
| 센서명 C코드 | 6-4 | C코드 사용 | ✅ 준수 |
| 문서 동기화 | 4-3 | — | CHANGELOG·합의안 **같은 PR** |

### 2-4. PR① 정보

- 브랜치: `feat/agent-a-lean85-core` (dev에서 분기) · 제목: `[팀원A] lean-85 C65 예측 모델 이관 (models/v2)`
- 리뷰: 1인 이상 + CI(CodeRabbit+Claude). `config/`·문서 터치 → **PM 리뷰 포함 권장**.

---

## 3. Phase 2 — PR② consumer 실연동 (7/21~23, A3-1~3 체인)

### 3-1. fdc.prediction 계약 매핑 (🔒 = 변경 금지 필드)

| 계약 필드(§2) | 소스 | 상태 |
|---|---|---|
| `wafer_id` 🔒 / `chamber_id` | 버퍼 키 / fdc.raw | 기존 골격 |
| `predicted_c65` 🔒 | lean-85 `pred_C65` | PR②에서 연결 |
| `drift_score` 🔒 / `anomaly_score` | A3-3 AE (모델 생성 ✅ 7/18, 산출·연동 잔여) | **선행 필요** |
| `shap_top3` 🔒 | XGB TreeExplainer — handoff에 미구현 | **A3-2에서 신규**. SHAP-Nelson 독립 채널(3-3): 룰 개입 금지 |
| `spc_flags` | Nelson 위반 병렬 채널 | A3-2 |
| `low_confidence` 🆕 | 요란 PM 후 7일 온셋 플래그 | **§2-2 절차**: 추가 사유 명시 + 소비자(B·Dashboard) 리뷰 승인 + API_Contract **같은 PR** 갱신 |

### 3-2. 작업 목록

1. Dummy 제거 → `models/v2` manifest 로드. **모델 경로는 config 스위치**(시연 안전망 — 문제 시 더미 폴백).
2. 피처는 `lean85_pipeline.build_wafer_table()` 재사용 — **피처 정의 단일 소스, consumer에 재구현 금지**.
3. **라이브 PM 상태 결정(핵심)**: `days_since_last_pm`·`is_high_regime`·`high_regime_days`를 라이브에서 어떻게 채울지.
   - 후보: fdc.raw `pm_count` + `fdc.agent` QualVerdictConfirmed 구독(v4.6 — A가 이미 구독 예정, is_post_loud_pm·bias 리셋용)
   - 기존 안건과 통합: 사이클_정의 "레짐 플래그 재조정" — `is_high_regime`(작업유형) → `is_post_loud_pm`(요란 판정 기반, pm_log verdict). 현재 값 동일, **갱신 규칙만 변경** → 이번에 같이 확정.
   - `frozen/pm_log_snapshot.json`은 재현 대조 전용 — 운영 소스 아님.
4. 헌법 6-2: graceful shutdown·역직렬화 실패 스킵+로그 — 기존 골격 점검.
5. 검증: dry_run/시뮬레이터 주입 → **wafer당 예측 1건 발행** (A3-1 DoD).
- 브랜치: `feat/agent-a-lean85-consumer` (PR① 머지 후 dev에서 분기).

---

## 4. Phase 3 — 재학습 SOP ↔ CT① 정렬 (회의 안건 · 코드는 후속)

| 항목 | 헌법/확정 | handoff SOP | 정리 방향(안) |
|---|---|---|---|
| 트리거 | CT① = PM Cycle 종료 (C3=pm_cycle_end, 멘토 확정) | 정기 7일 + 요란 PM 즉시 + PSI≥0.25 | "요란 PM 즉시"는 pm_cycle_end와 정합. 정기 7일·PSI를 **보조 트리거**로 둘지 PM 결정 → CLAUDE.md 3-3 개정(PM 승인) |
| 학습기 표기 | "LightGBM 자동+게이트" | XGBoost | v2 champion 승격 시 문구 현행화 (헌법 개정 PR) |
| 배포 게이트 | champion–challenger 통과 전 배포 금지 | B2′ 수용검사 | A5-1(W7 이월 허용)에서 c-c 정식화. **그 전까지 자동 재학습은 '생성만', 서빙 교체는 수동** |
| c-c 평가축 | — | v1(OOF)과 비교 불가 | c-c는 **시간축 walk-forward 동일 프로토콜**로 |

---

## 5. Phase 4 — dev → main 릴리스 (M2 · 7/24 금)

> ※ 일정 문서엔 "7/24 목"으로 표기돼 있으나 실제 2026-07-24는 **금요일** (7/19=일 정합). 팀 문서 표기 정정 권장.

- 릴리스 PR: **전원 승인** + Code Freeze (헌법 5-1). main = 항상 시연 가능 상태.
- 승격 전 관통 확인: 시뮬레이터 → fdc.raw → lean-85 추론 → fdc.prediction → Dashboard.
- **PR②가 7/23까지 미완이면 PR①만 릴리스에 포함** (consumer 더미 유지 = 시연 가능 상태 보존). 이월분은 M3 사이클로.

---

## 6. 회의 상정 안건 (요약)

1. `low_confidence` 필드 추가 승인 — §2-2 (소비자 B·Dashboard)
2. 라이브 PM 소스 확정 (QualVerdictConfirmed vs pm_log 파일) + 레짐 플래그 재조정(is_post_loud_pm) 동시 종결
3. CT① 트리거(정기 7일·PSI 보조 인정 여부)·학습기 문구 — CLAUDE.md 개정(PM 승인)
4. v2 champion 승격 기준 — c-c 시간축 프로토콜
5. (선택) 헌법 3-3 모델 포맷 문구에 XGB json 추가

## 7. 리스크 & 롤백

| 리스크 | 대응 |
|---|---|
| 미러 미검증본 첫 실행 오류 | Phase 0에서 조기 발견 → 즉시 수정, 30분+ 시 TSR |
| shap_top3·drift_score 🔒 미완 → 발행 불가 | A3-2·A3-3이 PR② 선행 조건. 지연 시 소비자 B와 임시 처리 협의 (필드 삭제는 불가) |
| 라이브 PM 소스 미결 | W5 회의 1순위 안건 (§6-2) |
| A 일정 부하 (W4 리베이스 이력) | PR 2분할 + PM 주말 페어(일정 규칙 13 — 오너십 이동 없음) |
| 서빙 문제 | v1·구버전 보존(4-1) + config 스위치로 더미/직전 버전 즉시 폴백 |

## 8. 일정 제안 (오늘 7/20 월 기준)

| 일자 | 작업 |
|---|---|
| 7/20(월) | Phase 0 인수 검증 + PR① 착수 |
| 7/21(화) | PR① 리뷰·dev 머지 → PR② 착수 |
| 7/21~23 | consumer 연동 + A3-2(SHAP)·A3-3(AE) + 계약 필드 소비자 리뷰 |
| 7/23(목) | dry_run 관통 검증 (A3-1 DoD) |
| 7/24(금) | **M2 릴리스 PR(전원 승인) → main** |
