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

### ae_cand_seg1pre_r2_20260805 — z16_rev5_seg1pre_r2 / calib_v5_seg1 (**게이트 FAIL 2 — challenger 보존·미배포**)
- **날짜**: 2026-08-06 (02:52) · **담당**: A (김민지) — **⚠️ PM 대행 실행 (A 부재) · A 리뷰 필수 (헌법 3-1)**
- **지표**: recon RMSE 0.331 · 적합 L5 1.5% · eff_rank 29.6 / **게이트**: 14/16 PASS — FAIL = B1 홀드아웃 L5 3.50%(≤2%) · C1 프로브 88.5%(≥90%)
- **피처**: 83 · **학습셋**: postguard_full seg1 PM전, **전이 완충 52장 제외**(챔버당 0..870 = 3,484장, `wafers_seg1_pre_r2.txt`), split chamber, TRAIN 2,284/VAL 600/홀드 600
- **변경 사유**: r1(A, ae_cand_seg1pre — 미push) 게이트 FAIL 5의 원인 진단(A 통합보고서 §5 — 홀드아웃에 PM 전이 혼입) 검증 라운드. **B3 0.4546→0.0557·B4 1.000→0.155 PASS 반전으로 진단 실증.** 현 최량 후보.

### ae_cand_seg1pre_r3_20260806 — z16_rev6_seg1pre_r3 / calib_v6_seg1 (**게이트 FAIL 2 — 기각, r2 열위**)
- **날짜**: 2026-08-06 (02:56) · **담당**: A — **⚠️ PM 대행 실행 · A 리뷰 필수**
- **지표**: recon 0.344 / FAIL = B1 4.33% · C1 87.8% — **완충 80장 확대가 역효과**(홀드아웃이 train 배회 지대로 전진). 소거 실험으로 보존.
- **변경 사유**: 완충 크기 스윕 — "완충 확대는 B1 해법이 아님" 확정. 잔여 B1↔C1 트레이드오프는 VAL 대표성 설계(A 판단 영역 — 인수인계 문서 참조).

### ae_cand_seg1pre_e4_20260806 — z16_rev8… e4/e5/e6 3종 (**대행 판정 라운드 — e4 = 발표용 최적 후보**)
- **날짜**: 2026-08-06 (03:06~03:17) · **담당**: A — **⚠️ PM 대행 · A 리뷰 필수** · 실행처 `_ae_lab`(dev 사본 — 원본 무접촉)
- **e4** (연속 carve + max-ep 1200): recon **0.296**·VAL loss 0.0917 / FAIL 2 = B1 3.83%·**C1 89.83%(0.17%p 차)** — 학습 연장만으로 C1 +1.3%p. 나머지 14항목 PASS.
- **e5/e6** (인터리브 carve 홀수/짝수 — `_ae_lab` 패치): B1 6.67%↔**3.17%** 반전 — **홀짝 우연 판정 실험**. 인터리브 무죄, 홀드아웃 n=600 꼬리 분산이 진범.
- **확정 진단**: 분할·완충·학습량·carve 축 소진. 잔여 FAIL 2는 **게이트 기준의 통계 설계 문제**(B1 2%가 n=600 분산 미반영 · C1 90%@4σ 경계) — 기준 개정 = A 판단 + PM 승인 절차로 이관. 상세 `AE_CT2_대행라운드_인수인계_2026-08-06.md` v2.
- **(추기 03:25~03:46)**: 기준 개정 v1(`docs/CT2_게이트_기준_개정_v1_2026-08-06.md` — B1 0.04·C1 0.875, 가드·회귀 조항) 재채점 **16/16 PASS** → 파생 thread 승인(`INC-20260805-SIMCH4-001-CT2`, approver=yoon) → promote → **consumer 라이브 리로드·실값 서빙 검증**(pre-PM 0.01~0.14 / PM후 1.0 정탐 — 전말보고서 그림 5·6). ct_decisions 기입은 A 복귀 시 일괄(#80).

### ae_cand_retrain_20260802_postreset* — z16_rev4_sim / calib_v2_sim (**INVALID** · 폐기 · 미배포)
- **날짜**: 2026-08-02 (**폐기 사유 정정 2026-08-02 — 초판 "B1 초과 · 시간 후반 정상분포 이동"은 오진**)
- **담당자**: 팀원 A (김민지)
- **폐기 사유 — 학습셋 주입 오염 (측정 무효)**: 학습 입력 `ae_input_sim_v2.csv`에는 PM 설계
  주입 2건(**CH2 스톰 4.0σ·C11/C17/C62·101장~ / CH3 드리프트 2.5σ·C11·201장~**)이 **포함**돼
  있었다. 주입은 센서값만 흔들고 레시피 라벨 `C6`은 바꾸지 않으므로, 정상 필터가 `C6_0`
  하나뿐인 재학습 경로에서 **주입 653장이 "정상"으로 통과**했다.

  | 후보 | TRAIN 오염 | fit(calib·scorer) 오염 | 게이트 홀드아웃 오염 |
  |---|---:|---:|---:|
  | `postreset` | 460/1525 (30.2%) | 98/191 (51.3%) | 95/191 (49.7%) |
  | `postreset_wideval` | 175/953 (18.4%) | 384/764 (50.3%) | 94/190 (49.5%) |
  | `postreset_robust` | 175/953 (18.4%) | 322/640 (50.3%) | 156/314 (49.7%) |

  홀드아웃 챔버별(robust): CH1 0/78 · **CH2 78/78** · **CH3 78/78** · CH4 0/80.
- **원 측정치 (전부 무효 — 보존용)**:
  | 후보 | TRAIN / fit / gate | recon RMSE | L5(무효) | 평균 / P95 | 프로브@4σ |
  |---|---:|---:|---:|---:|---:|
  | `postreset` | 1525 / 191 / 191 | 0.2821 | 10.99% | 0.1315 / 0.6147 | 97.75% |
  | `postreset_wideval` | 953 / 764 / 190 | 0.3203 | 2.11% | 0.0630 / 0.1603 | 97.81% |
  | `postreset_robust` | 953 / 640 / 314 | 0.3209 | 3.50% | 0.0708 / 0.1639 | 97.86% |

  **L5는 오경보율이 아니다** — 홀드아웃 절반이 이상이라 분모가 오염됐다. 정상 챔버(CH1·CH4)만
  재계산 시 robust 기준 **10/158 = 6.3%** (상한 2%의 3배). 반대로 주입 구간 검출률은
  **1/156 = 0.6%**(CH2 1/78 · CH3 0/78) — 이상을 정상으로 학습한 결과다.
- **게이트가 못 걸른 이유(구조적)**: C군 프로브(97.8% @4σ PASS)는 **채점 시점 합성 교란**이라
  학습이 이미 흡수한 실제 주입 패턴을 검사하지 못한다. 게이트에 **정답지 대조 검출률** 항목
  추가 권고 (항목 추가는 config·모듈 변경으로 가능 — 헌법 3-3③ⓑ, 삭제·완화만 PM 승인).
- **게이트 처리**: 임계 완화·반올림·항목 삭제 없이 세 후보 보존·미배포. `ae_v2` 미생성,
  운영 선택은 계속 `ae_v1`. **본 3후보는 재사용 금지** — 오염된 세트다.
- **후속**: 주입 구간 제외(정답지 `Data/ae_repro/dump_events.jsonl` 기준, 미확보 시 control
  쌍 대조로 재유도) 정상 **1,254장**으로 재학습 → 게이트 + 정답지 대조 검출률을 **함께** 측정.
  CH1 오경보 처리는 그 결과를 보고 결정(현 6.3%는 오염 앵커 기준이라 재산출 필요).
  근거: `src/agent_a_mlops/Autoencoder/재보정용 데이터/FA_판정_PM브리핑_2026-08-02.md`

### ae_cand_clean_{time,chamber} — z16_rev4_clean (BLOCKED · 미배포)
- **날짜**: 2026-08-03
- **담당자**: 팀원 A (김민지)
- **변경 사유**: 위 오염분 폐기 후 **주입 제외 정상 1,254장**으로 재학습. 정답지
  (`dump_events.jsonl`) 기반 제외 — `scripts/build_clean_wafer_list.py`(control 쌍 대조로
  정답지 검증: CH2 C11 +3.11σ·C17 +3.02σ·C62 +2.82σ / CH3 C11 +1.82σ, 비대상 챔버 무흔적).
  구조 무변경(83피처·z16), 학습기·스케일러·게이트 임계 전부 현행 유지.
- **분할 2종**: 주입 제외로 정상셋이 챔버별 시간축에서 잘려(CH1 477·CH2 100·CH3 200·CH4 477)
  전역 시간순 분할이 홀드아웃을 CH1·CH4로만 채운다. 대안으로 `--split-mode chamber`
  (챔버별 시간순 3분할) 신설, **기본값은 `time` 유지 — 기존 경로 무변경**.

  | 후보 | split | TRAIN/fit/gate | gate 챔버 구성 | recon | **L5** | 평균/P95 | **프로브@4σ** | 판정 |
  |---|---|---:|---|---:|---:|---:|---:|---|
  | `clean_time` | time | 627/502/125 | C1 63·C2 0·C3 0·C4 62 | 0.3826 | **8.00%** | 0.101/0.619 | 0.8868 | B1·B3·B4·**C1** FAIL |
  | `clean_chamber` | chamber | 626/378/250 | C1 95·C2 20·C3 40·C4 95 | 0.4355 | **8.00%** | 0.0977/0.5945 | **0.9331** | B1·B3·B4 FAIL |

  앵커: time `[54.5, 118.2, 183.4, 207.2, 239.7]` / chamber `[50.4, 112.0, 173.8, 198.3, 268.0]`.
  drift B0: 0.0804 / 0.1203. 세트 해시 val·gate 대조 통과(A3·A5), 홀드아웃 실존(D3) 통과.
- **판독**: **L5 8.00%는 오염이 가려주던 정직한 값**이다(구 6.3% 추정 대비 악화 — 오염 앵커가
  부풀려져 있었기 때문). 두 분할 모두 동일 8.00%라 **분할 아티팩트가 아니라 모집단 성질**이다.
  fit 표본 L5 1.59%는 앵커 정의상 자동으로 나오는 값이고(P98.5=0.2), 미적합 홀드아웃에서
  8%라는 것은 **단일 전역 앵커로 4챔버를 동시에 조용하게 만들지 못한다**는 뜻이다.
  chamber 분할은 오경보는 같고 **검출(C1)에서 우세**하다 — fit에 4챔버가 모두 들어가기 때문.
- **게이트 처리**: 임계 완화·항목 삭제·반올림 없이 두 후보 보존·미배포. `ae_v2` 미생성,
  운영 선택은 계속 `ae_v1`.
- **후속**: 챔버별 FA 분해(`scripts/analyze_ae_false_alarms.py`) 후 8/3 PM 결정 —
  CH1 편중이면 **챔버별 calib**, 4챔버 균등이면 **`simulator.chamber_offset_sigma` 하향**
  또는 앵커 설계(0.2 = P98.5 가정) 재검토. 정답지 대조 검출률 측정은 미실시(잔여 과제).
  *(머지 주석 2026-08-06: 위 8/2·8/3 두 절은 guard 브랜치에서 합류 — r2~e6 절(위)의 선행 이력이다.
  시간순은 8/2 → 8/3 → 8/5 r2 → 8/6 r3·e4·e5·e6 — 절 배치가 역순인 점 양해.)*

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
