# models/anomaly_ae — 이상탐지 AE 모델 (타입 그룹)

**목적**: `fdc.prediction`의 `drift_score`·`anomaly_score` 산출 (Autoencoder).
C65 예측(`models/c65_predictor/`)과 **다른 목적의 모델 계열**이라 타입-우선 구조에서 별도 그룹으로 분리 (헌법 4-1, 2026-07-21 개정).

**현재 상태**: 미배치. A3-3 AE 모델은 생성됨(2026-07-18)이나 이 repo로 이관 전.

**배치 시 규칙**:
- 버전 폴더: `models/anomaly_ae/ae_v1/` 등 (헌법 4-1 — 덮어쓰기 금지, 새 버전은 새 폴더).
- `models/CHANGELOG.md`의 "이상탐지 AE" 섹션에 등재 (버전·날짜·담당자·임계값·변경 사유).
- consumer 연동: `LEAN85_AE_MODE`/`drift_score`·`anomaly_score` 실값 전환 (현재 더미).
