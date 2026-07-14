# AITCH 모델 & 산출물 버전 이력 (CHANGELOG)

> 모델, Qdrant 컬렉션 등 핵심 산출물의 버전을 추적합니다. (v4.5 기준 — FAISS는 Qdrant로 전환)
> 새 버전 생성 시 반드시 아래 양식에 따라 기록하세요.

---

## 앙상블 예측 모델 (.joblib / .pth)

### v1 — 초기 실무형 파이프라인 (현재 운영 중)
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
