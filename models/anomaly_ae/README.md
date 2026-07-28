# models/anomaly_ae — 이상탐지 AE 모델 (타입 그룹)

**목적**: `fdc.prediction`의 `drift_score`·`anomaly_score` 산출 (Autoencoder).
C65 예측(`models/c65_predictor/`)과 **다른 목적의 모델 계열**이라 타입-우선 구조에서 별도 그룹으로 분리 (헌법 4-1, 2026-07-21 개정).

**현재 상태**: **ae_v1 배치 완료** (2026-07-23 · z16_rev3_seg1 / calib_v1). consumer 실값 연동 가동 — `LEAN85_AE_MODE=live`로 `drift_score`·`anomaly_score` 실값 발행 (A3-3 · 2026-07-24 리허설·패리티 검증).

**배치 시 규칙**:
- 버전 폴더: `models/anomaly_ae/ae_v1/` 등 (헌법 4-1 — 덮어쓰기 금지, 새 버전은 새 폴더).
- `models/CHANGELOG.md`의 "이상탐지 AE" 섹션에 등재 (버전·날짜·담당자·임계값·변경 사유).
- consumer 연동: `LEAN85_AE_MODE=live` 시 `drift_score`·`anomaly_score` 실값 발행 (기본 `dummy` = 더미 폴백 유지 — 시연 안전망).

## 알려진 한계 — 챔버 오프셋 민감도 (v1 · 2026-07-24 실측)

AE 캘리브레이션은 VAL(**단일 챔버**, `merged_data_v3`·C24 상수) 정상 분포의 백분위 앵커 매핑이라, 입력이 그 분포에서 통째로 벗어나면 포화한다. 실연동 리허설에서 시뮬레이터의 챔버 복제 오프셋(`config/params.yaml → simulator.chamber_offset_sigma: 0.5`)이 앵커 범위를 넘겨 정상 wafer가 전부 `anomaly_score=1.000`으로 포화됐다 (offset 0으로 재실행 시 0.0~0.09 정상 복귀 — 원인=입력 분포, AE·번들·consumer 무결·패리티 확인).

- **성격**: 오작동 아님. AE는 "정상 분포 밖" 입력을 설계대로 최대치로 정직 보고한 것. 캘리의 급경사 tail(P98.5=0.2 → P99.9=1.0, `right=1.0` 클립)은 평상시 조용·희귀만 급등을 위한 **의도된 설계** → 평탄화 금지.
- **범위**: scorer/calib이 단일 챔버로 산출됨 → 다중 챔버의 상수 오프셋을 흡수 못 함.
- **대응**: (a) 데모·검증은 `offset_sigma`를 앵커 내로 하향(PM 소관), (b) 챔버별 baseline 재조정은 재학습/재캘리(CT②)라 v1 범위 밖 — 후속 안건.
- **근거**: 실연동 리허설 로그 2026-07-24 (offset 0.5 → anomaly 1.000 / offset 0.0 → 0.0~0.09 대조) · `Autoencoder/AE_실연동_P3_검증리포트_v1.md`.
