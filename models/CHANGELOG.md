# AITCH 모델 & 산출물 버전 이력 (CHANGELOG)

> 모델, Qdrant 컬렉션 등 핵심 산출물의 버전을 추적합니다. (v4.5 기준 — FAISS는 Qdrant로 전환)
> 새 버전 생성 시 반드시 아래 양식에 따라 기록하세요.
>
> **디렉토리 구조 (타입-우선 — 헌법 4-1, 2026-07-21 개정)**: `models/<타입 그룹>/<버전>/`
> — `c65_predictor/`(C65 예측: `v1_ensemble`·`v2_lean85`…) · `anomaly_ae/`(이상탐지 AE) · Qdrant 컬렉션.

---

## C65 예측 모델 (`models/c65_predictor/`)

### v1_ensemble — 초기 실무형 앙상블 (legacy · champion 후보는 v2_lean85)
- **날짜**: 2026-07-01
- **담당자**: PM/PO (윤준호)
- **파이프라인**: `gpu_realistic_pipeline_advanced_optuna_v2.py`
- **OOF RMSE**: **76.12**
- **구성**:
  | 모델 | 피처 수 | OOF RMSE | 파일 |
  |---|---|---|---|
  | LightGBM (5-Fold) | 24 | 79.16 | `realistic_lgbm_fold_0~4.joblib` |
  | XGBoost (5-Fold) | 18 | 77.58 | `realistic_xgb_fold_0~4.joblib` |
  | CatBoost (5-Fold) | 20 | 78.02 | `realistic_cat_fold_0~4.joblib` |
  | 1D-CNN (5-Fold) | 21 (시퀀스) | - | `realistic_cnn_fold_0~4.pth` |
  | Meta Ridge | 4 (OOF) | - | `realistic_meta_ridge.joblib` |
  | Isotonic | 1 | - | `realistic_isotonic.joblib` |
- **특이사항**:
  - LOT 단위 타겟 정보 누수 완전 차단 (Realistic Pipeline)
  - Target Clipping + Missing Indicator + Isotonic 보정 적용
  - Optuna 100회 튜닝 완료된 최적 하이퍼파라미터 사용
  - 피처 목록: `realistic_selected_features.joblib` 참조
  - CNN Scaler: `realistic_scaler_cnn.joblib` 참조
- **변경 사유**: 최초 모델 생성

---

### v2_lean85 — lean-85 C65 예측 (handoff 이관, champion 후보)
- **날짜**: 2026-07-20
- **담당자**: 팀원 A (김민지)
- **모델**: lean-85 = Conservative-GA(99) − 시간불안정 14 (v13 REPORT_12) · XGBoost 동결 파라미터(v13 M5) · 246 rounds · seed 42
- **피처 수**: 85 (필수 5센서 floor {C17:2, C11:5, C31:3, C15:3, C16:1})
- **성능 수치 (v5.2 인용 규칙 — 형식 준수 필수)**:
  - **발표 헤드라인** = 시간축 단일컷 **RMSE 76.543 @ 80/19** — ⚠ *항상 컷 단서 + 민감도 세트로만* (컷 스윕: 60/40 → 102.6 · 70/30 → 89.7 · 80/19 → 75.8~76.5)
  - **운영 성능** = 주간 rolling 재학습 pooled **≈98~100** (민지 99.84 / 아름 98.36 · honest R²≈0.85) — steady-state 인용 숫자
  - **강건성 스토리** = "컷 민감도 76~103을 주간 재학습이 98~100으로 흡수"
- **로컬 venv 재현 (2026-07-20)**: 수용검사 pooled **100.080 PASS** (기준 99.84±0.5 · R6 공식 판정 = 로컬 venv). env: python 3.14.3 / xgboost 3.3.0
- **저장 포맷**: `lean85_model.json` (XGB Booster) + `manifest.json` — ⚠ joblib 아님 (헌법 3-3 문구 개정은 회의 안건)
- **위치**: `models/c65_predictor/v2_lean85/lean85_20260720_163040_initial/`
- **인용 규칙 (필수)**: 발표 헤드라인 76.543은 **반드시 "80/19 컷" 단서 + 컷 민감도 표와 세트**(맨몸 인용 금지). 76.543을 "운영 성능"으로 쓰지 말 것 — 운영 숫자는 rolling **≈98~100**. **lot-CV 66.8~67.0 인용 금지**(same-era 후향 낙관치). 무재학습 254.9는 "재학습 전제" 근거로만. ⚠ 80/19 정확값 = 75.8(A 컷스윕) vs 76.543(멘토 헤드라인) → **캐노니컬 런 1개로 확정 필요**.
- **변경 사유**: handoff_lean85 v1.0 이관 (C65 예측 champion 후보). Phase 0 인수 검증(A1/A2/A3 재현 + 수용검사) 통과.
- **이전 버전 대비**: v1(OOF 76.12, same-era)과 **평가축이 달라 직접 비교 불가** — v1=same-era OOF, v2=시간축 honest. champion 승격은 champion–challenger 시간축 walk-forward 동일 프로토콜로 (계획 §4).

#### 실험 전체 로그 (원 프로젝트 `defect_test_prediction_MK`, baseline → v14 → lean-85)

> lean-85까지 이른 **전 실험 기록**. RMSE 축이 버전마다 달라 **반드시 축과 함께** 읽을 것.
> **축 범례** — **[대회]** 대회 valid/test(train과 Lot 공유 = same-era 낙관) · **[lot-CV]** GroupKFold(C20=Lot), 신규-Lot same-era(⚠ 현업 인용 금지) · **[시간축]** rolling 재학습·미래 1주(**정본 인용**).

| 버전 | 핵심 시도 | 결과 (축) | 판정·발견 |
|---|---|---|---|
| baseline | WF 통계 집계 + 수동 파라미터 (315 feat) | test **61.15** [대회] | 출발선 |
| v2 | Step(C7)별 센서 집계 (816) | test 61.25 [대회] | 악화 — 무차별 피처 = 노이즈 |
| **v3** | Optuna 100 trials 튜닝 (299) | test **60.51** [대회] | tabular 최선 (튜닝 여지 ~0.5pt) |
| v4 | 피처 근본 재설계 5그룹·FFT (901) | test 61.19 [대회] | 악화 — 노이즈 폭증·짧은 시계열 |
| v5 | Row-level 예측 + C23 재발굴 | valid **61.38** [대회] | Valid 최선·Test 정체 = tabular 천장. **Lot 누수 최초 진단** |
| v6 | 1D-CNN 시퀀스 딥러닝 | test 66.04 [대회] | 악화 → 딥러닝 종료 |
| v7 | 물리검증 클린 리빌드 (생성·미실행) | — | 목표 재조정 "RMSE 돌파"→**실무형**. ~60 바닥 4중 확인 |
| **v8** | **시간/레짐/PM 백본 10피처(core10) 구현·G1 확정** | valid ~36 [대회] | **core10 탄생** — 시간축이 지배 신호 |
| v9 | Step+LOT 집계 + Optuna 스태킹 | OOF **33.27** [대회] | ⚠ **LOT 집계 누수** — GKF(C20)서 44.6→**122.9 붕괴**. 대회 전용 |
| v10 | combined(192) + Lot 타깃인코딩 `C20_te` | valid **34.29** [대회] | ⚠ Lot 공유 누수(안정적). 신규-Lot 아님 |
| v11 | v10 − 시간/레짐 7개 (186) | valid 34.70 [대회] | 시간피처 빼면 손해 재확인 |
| v12 | FULL 192 결합 + 누수 검증 | wafer 48.76 vs **Lot-CV(C20) 72.06** | 누수 정량화 — 신규-Lot 실제 성능 72 |
| **v13** | Cons-GA 99 → XGB 챔피언 → **lean-85(85) 정의** → 시간분할·B2′ | champ99 66.98 [lot-CV] · **B2′ lean-85 99.84** [시간축] / 무재학습 254.9 | 시간분할서 챔피언 파국(77~105) → 레짐시프트(PM 638→1217) 진단 → lean-85 파시모니 → **B2′ 기각**(core10 98.36 우세)·정직 종료 |
| v14 | 시간축 하니스 + 정상성 변환 P1~P4 스크리닝 | core10 **98.36** [시간축] · 6후보 개선 **0개** | 센서 무가치 시간축 독립 재확인 → **정직 최종 종료** |
| → **handoff → AITCH v2** | XGB 동결 246r 패키지화 (2026-07-19 사용자 확정) | 로컬 재현 pooled **100.080 PASS** [시간축] | AITCH 채택 (SHAP 설명 위해 센서 포함) |

- **실험 아크 3막**: ① **baseline~v6** — WF-집계 tabular로 대회 ~60 천장 확인(피처 추가·튜닝·딥러닝 모두 무돌파). ② **v8~v12** — 시간/레짐 백본(core10) 발견 + LOT 누수의 유혹과 정직한 폐기(대회 31~34는 누수, 신규-Lot 실제 72). ③ **v13~v14** — 정직한 시간축 재평가 → lean-85 정의 + "센서는 미래-Lot 예측 운영가치 낮음, core10+재학습 권장" 정직 종료.
- **정직 맥락**: 시간축에서 lean-85(99.84)는 core10(센서無 10피처, 98.36)에 근소 열세였고 원 연구는 core10을 권장했으나, **AITCH는 SHAP 기반 설명·이상 성격 판별이 서비스 핵심**이라 센서 포함 lean-85를 채택.
- **인용 규칙**: 발표 헤드라인 = **76.543 @ 80/19 (컷 단서·민감도 세트 필수)**, 운영 = rolling **≈98~100**(honest R²≈0.85). **[대회]·[lot-CV] 수치(31~71)는 전부 인용 금지**(Lot 공유/same-era 낙관치). σ(C65)=261.7 (honest R² 분모).
- 원문(고정): `defect_test_prediction_MK/` — `README.md`·`SESSION_LOG.md`, `modeling_v8~v14/REPORT/`, `modeling_v14/v13_v14_통합_FINAL_REPORT.md`.

---

## 이상탐지 AE (`models/anomaly_ae/`)

### ae_v1 — z16_rev3_seg1 / calib_v1 (ae_v3 실연동 배치)
- **날짜**: 2026-07-23
- **담당자**: 팀원 A (김민지)
- **아키텍처**: 집계 MLP-AE (D→64→32→z16→32→64→D · GELU·LayerNorm·dropout 0.05) + 조건화 잔차 Mahalanobis 스코어 (단일 `ae_raw` 계약 · 불가침 12)
- **번들 7파일**(한 몸·버전 동기): `model_seed42.pt · scaler.pkl · scorer.npz · calib.json · drift.json · feature_spec.json · manifest.json`
- **핵심 지표** (회귀 RMSE 해당 없음 — 이상탐지 모델):
  | 항목 | 값 | 비고 |
  |---|---|---|
  | ae_score Qual 임계 | **0.2** | VAL P98.5 (calib_v1) · `qual.pass_ae_max`·`ct.ae_anomaly_threshold` 연동 |
  | L5 오경보율 (VAL ae_score>0.2) | **1.53%** | ≤2% 목표 충족 (REPORT_05) |
  | drift baseline_B0 | **0.130** | 정상 EWMA P99 · per-chamber · α=0.05 |
  | 입력 피처 수 | **83** | 물리신호만(부록 A) · C65 입력금지(불가침 1·7) |
- **게이트**: G1 PASS(REPORT_03) · G3 PASS(REPORT_05) · FINAL CONFIRMED(REPORT_06) · CT② 정상화(seg2 recon 1.046→0.332) 검증
- **배치 경로**: `models/anomaly_ae/ae_v1/` — config `anomaly_ae.bundle_search_glob: models/anomaly_ae/ae_*` 로 자동 선택
- **변경 사유**: ae_v3 최종 모델 실연동 — consumer `fdc.prediction`의 drift_score·anomaly_score 실값 소스 (계획 `AE_실연동_구현계획_v1`)
- **⚠ 배치 절차**: frozen 번들은 scorer.npz(`build-scorer`)·drift.json+manifest.json(`make_drift`) 생성 후 `models/anomaly_ae/deploy_bundle.py`로 `ae_v1/`에 복사(로컬 실행). 개별 파일 교체 금지 — 세트 단위(불가침 12).
- 상세: `models/anomaly_ae/README.md`.

---

## Qdrant 컬렉션 (구 FAISS — v4.3에서 전환)

### (아직 생성되지 않음)
- 팀원 C: KB 5타입 체계 *(2026-07-07 개정)* — Qdrant 벡터 3컬렉션(error_manual_v1 / process_knowledge_v1 / historical_case_v1) + PG 이력 2종(limit·recipe corrections 겸용). 임베딩 모델은 C 벤치 후 확정(D7), 페이지 단위 청킹. 컬렉션 버전 규칙: 헌법 4-2


---

## 버전 기록 양식 (복사해서 사용)

```markdown
### vN — 변경 제목
- **날짜**: YYYY-MM-DD
- **담당자**: 이름
- **OOF RMSE**: ?.????
- **변경 사유**: (예: PM 후 Drift 감지로 CT 재학습)
- **변경 내용**: (예: LightGBM 피처 2개 추가, learning_rate 조정)
- **이전 버전 대비**: (예: RMSE 76.12 → 74.50, 2.1% 개선)
```
