# EDA 결과 보고서

## 데이터 요약

| 항목 | 값 |
|------|-----|
| 전체 행 | 123,614 |
| 웨이퍼 수 | 11,939 |
| LOT 수 | 1,217 |
| 레시피 | 2종류 (C6_0, C6_1) |
| 배치 그룹 (C23) | 28종류 |
| Target (C65) | 503 ~ 1678, Mean=973, Std=262, Skew=0.05 (대칭) |

---

## 1. Target (C65) 분포

![Target Distribution](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_01_target.png)

- 503~1678 범위, 거의 **정규분포** (Skewness=0.05)
- Recipe 0와 Recipe 1 간 Y값 차이 존재

---

## 2. Feature-Target 상관관계 Top 20

![Correlation Top20](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_02_corr_top20.png)

> [!IMPORTANT]
> **가장 강한 상관관계 Top 5:**
> 
> | Rank | Feature | Corr | 의미 |
> |------|---------|------|------|
> | 1 | **C17_max** | **-0.805** | 온도 최대값↑ → 결함↓ |
> | 2 | **C17_mean** | **-0.801** | 온도 평균↑ → 결함↓ |
> | 3 | **C17_min** | **-0.769** | 온도 최소↑ → 결함↓ |
> | 4 | **C63_std** | **-0.731** | 임피던스 변동↑ → 결함↓ |
> | 5 | **C61_min** | **+0.695** | 반사전력 최소(음수)↑ → 결함↑ |
>
> → **온도(C17)가 압도적으로 중요한 피처!** 상위 3개가 모두 C17 관련.

---

## 3. PM (예방정비) 드리프트

![PM Drift](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_03_pm_drift.png)

- PM Count(C33)와 Y의 상관: **Corr = -0.013 (거의 없음)**
- PM 경과와 결함 사이에 단순 선형 관계는 없지만, **비선형 패턴**이 있을 수 있음

---

## 4. C23 (배치 그룹) vs Target — 가장 큰 변동 원인

![C23 vs Target](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_04_c23_vs_target.png)

> [!CAUTION]
> **C23별 Y 평균 범위: 604 ~ 1246 (차이 642!)**
> 
> Y의 전체 std=262인데, C23만으로 설명되는 변동폭이 642나 됩니다.
> 배치 그룹 간 차이가 결함의 **가장 큰 원인**입니다.

---

## 5. Step4 RF 시계열 — 플라즈마 안정화 과정

![Step4 Time-Series](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_05_step4_timeseries.png)

- **빨간 음영** = C42=1 (안정화 구간)
- RF Forward Power(C31): 안정화 중 높다가 정상 운전에서 감소
- RF Reflected(C61): 안정화 시 양수 스파이크 → 수렴
- RF Vpp(C62): -3700에서 +1800으로 급변 후 유지

---

## 6. 핵심 FDC 센서 vs Target 산점도

![Scatter Key Features](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_06_scatter_key.png)

- **C17_mean(온도)**: 가장 깨끗한 선형 관계 (Corr=-0.80)
- **C33(PM)**: 패턴 없음
- **C61_std, C62_std**: 약한 양의 상관

---

## 7. 시간순 Y값 추이 (장비 드리프트)

![Time Drift](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_07_time_drift.png)

- Y값이 시간에 따라 **큰 폭으로 변동** — PM 주기와 연동
- 이동평균(MA-50)이 700~1300 사이를 왔다갔다 → 장비 상태 변화

---

## 8. 상관행렬 히트맵

![Heatmap](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_08_heatmap.png)

주요 발견:
- C17(온도)과 C65(결함): **-0.80** (가장 강한 관계)
- C63(임피던스)과 C65: **-0.65**
- C62(Vpp)와 C63: **+0.51** (물리적으로 연관)
- C59, C60 카운터는 Y와 약한 상관

---

## 9. FOUP 슬롯 위치 효과

![Slot Effect](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_09_slot_effect.png)

- 슬롯별 Y 평균 차이가 **매우 작음** (960~989 범위)
- 가장자리 슬롯(1, 23~25)이 약간 높은 경향 → 미미한 edge effect

---

## 🔑 핵심 인사이트 정리

### 모델링에 가장 중요한 피처 (우선순위):

| 순위 | 피처 | 관계 | 이유 |
|------|------|------|------|
| 1 | **C17 (온도)** | Corr=-0.80 | 압도적 1위. mean/max/min 모두 강력 |
| 2 | **C63 (임피던스)** | Corr=-0.65~-0.73 | std가 특히 중요 |
| 3 | **C23 (배치 그룹)** | 범주형, Y 범위 642 | one-hot 또는 target encoding 필수 |
| 4 | **C61 (반사전력)** | Corr=+0.70 (min) | 안정화 구간 최소값이 핵심 |
| 5 | **C62 (Vpp)** | Corr=+0.44 (max) | 전압 최대값 |
| 6 | **C11 (압력)** | Corr=+0.34 (min) | 진공도 |

### 피처 엔지니어링 제안:

1. **Step4 안정화(C42=1) vs 정상(C42=0) 분리 집계** — 안정화 구간의 C61, C62 변동폭
2. **C17 시간 미분** — 온도 변화 속도
3. **C31/C63 비율** — 전력/임피던스 = 전류² 관련
4. **C23 target encoding** — 배치 그룹별 Y 평균으로 인코딩
5. **C33 × C17 교호작용** — PM 경과에 따른 온도 효과 변화

---

## 10. 안정화(C42=1) vs 정상(C42=0) — 어떤 구간이 더 예측력이 높은가?

![Stab vs Steady](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_10_stab_vs_steady.png)

> [!IMPORTANT]
> **정상 구간(C42=0)이 안정화 구간(C42=1)보다 예측력이 더 높음!**
>
> | 구간 | 최강 피처 | Corr |
> |------|----------|------|
> | 안정화 (C42=1) | C17_mean | -0.789 |
> | **정상 (C42=0)** | **C17_mean** | **-0.804** |
> | **정상 (C42=0)** | **C61_mean** | **+0.748** ← 안정화에선 약함 |
> | **정상 (C42=0)** | **C63_mean** | **-0.724** ← 안정화에선 -0.538 |
>
> → 정상 운전 중의 센서값이 결함을 더 잘 예측합니다. 특히 C61(반사전력)은 **정상 구간에서만** 강한 상관.

---

## 11. Recipe 0 vs Recipe 1

![Recipe Compare](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_11_recipe_compare.png)

- Recipe 1은 전체의 ~1%로 극소수 (약 100개 WF)
- Recipe 0와 Recipe 1의 온도·전력 범위가 겹치지 않는 경우 있음
- 모델링 시 Recipe별 분리 또는 레시피 피처 포함 필요

---

## 12. Outlier 탐지

![Outliers](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_12_outliers.png)

- IQR 기준 Y값 Outlier: **0건 (0%)** → 이상치 없음, 클리닝 불필요
- C17-Y 공간에서도 극단적 이탈 없음
- 데이터 품질 양호

---

## 13. C23 × C17 교호작용

![Interaction](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_13_interaction.png)

> [!CAUTION]
> **C23 그룹마다 C17(온도) 범위가 완전히 다릅니다!**
>
> → C23이 Y에 미치는 영향의 상당 부분은 **C17(온도)을 통해** 매개됨
> → C23 → C17 → C65 인과 경로 가능성. 순수 C23 효과 vs 온도 효과 분리 필요

---

## 14. 다중공선성 (Feature Redundancy)

![Multicollinearity](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_14_multicollinearity.png)

**|Corr| > 0.8인 쌍 (웨이퍼 레벨):**

| Feature A | Feature B | Corr | 조치 |
|-----------|-----------|------|------|
| C16 | C48 | **0.978** | 하나만 사용 |
| C31 | C32 | **0.892** | C61이 더 정밀하므로 C32 제거 가능 |
| C17 | C63 | **0.829** | 물리적 관계 (온도↔임피던스). 둘 다 유지 권장 |

→ 심각한 다중공선성은 3쌍뿐. 대부분의 센서는 독립적 정보를 제공.

---

## 15. 웨이퍼 내 변동성(std) vs Target

![Variability](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_15_variability.png)

- **C63_std(임피던스 변동)**이 Y와 가장 강한 상관 → 공정 안정성의 핵심 지표
- C17_std, C61_std 등도 의미 있는 상관
- **mean뿐 아니라 std도 피처로 반드시 포함해야 함**

---

## 16. LOT 단위 분석

![LOT Analysis](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_16_lot_analysis.png)

- LOT당 1~24개 WF (대부분 8~12개)
- LOT 평균 Y: 525~1655 (LOT 간 차이 매우 큼)
- LOT 내 분산이 작고, LOT 간 분산이 큼 → **LOT-level 피처가 중요**

---

## 17. Step별 기여도

![Per Step](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_17_per_step.png)

- **Step 4**(56,586행)가 데이터의 45.8% → 메인 공정
- C17-Y 상관은 **모든 Step에서 유사** (-0.74~-0.80)
- Step 4가 가장 강하지만, Step 1/5/6/7도 정보를 갖고 있음

---

## 🏁 EDA 종합 결론

### 데이터 특성
- ✅ 이상치 없음, 클리닝 불필요
- ✅ Target 정규분포 (회귀에 유리)
- ⚠️ Recipe 1은 극소수 → 불균형 주의
- ⚠️ C23이 C17을 매개 → 교란변수 주의

### 모델링 전략 제안

| 전략 | 근거 |
|------|------|
| **C42=0 (정상 구간) 피처 중심** | 안정화보다 예측력 높음 |
| **mean + std 모두 사용** | std가 독립적 예측력 보유 |
| **C23 target encoding** | 28그룹, Y와 극심한 관계 |
| **C16/C48 중 하나 제거** | Corr=0.978 중복 |
| **Step 4 중심 + 다른 Step 보조** | Step 4가 핵심이나 다른 Step도 기여 |
| **LOT-level aggregation** | LOT 간 분산이 WF 내 분산보다 큼 |

---

## 18. Train vs Test 분포 비교

![Train vs Test](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_18_train_vs_test.png)

> [!TIP]
> **Train과 Test의 분포가 거의 완벽하게 동일합니다!**
>
> | 항목 | 결과 |
> |------|------|
> | 센서값 Shift | 모든 컬럼 **< 2.5%** (data drift 없음) |
> | Step 비율 | Step4 Train=45.8% / Test=45.7% (동일) |
> | C23 비율 | 주요 그룹(C23_2=51.5%) 동일 |
> | **LOT 겹침** | **100%** — Test LOT 전부가 Train에도 존재! |
> | C23 겹침 | 25/25 (Test에만 있는 C23 없음) |
>
> → **Data leakage 걱정 없음. 안심하고 모델링 가능.**
> → LOT 100% 겹침 = LOT-level 피처(LOT 평균 Y 등)를 활용할 수 있음!

---

## 19. Baseline 모델 + Feature Importance

![Feature Importance](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_19_feature_importance.png)

**Baseline 성능:**

| 모델 | 5-Fold CV RMSE | R² |
|------|---------------|-----|
| Random Forest | 123.4 | 0.778 |
| **Gradient Boosting** | **114.1** | **0.810** |
| Naive (평균 예측) | 261.7 | 0.000 |

> [!IMPORTANT]
> **RF Feature Importance — 충격적 결과:**
>
> | Rank | Feature | Importance |
> |------|---------|-----------|
> | 1 | **C11_min** (압력 최소값) | **76.7%** ← 혼자서 76% 설명!!! |
> | 2 | **C33** (PM 카운터) | **20.4%** |
> | 3~10 | 나머지 전부 | 합산 3% |
>
> → 상관분석에서 1위였던 **C17(온도)이 RF에서는 밀림** = C11_min이 C17 정보를 흡수
> → C11_min과 C33 두 개만으로 **97% 설명**
> → 트리 모델은 상관분석과 다른 관점을 제공!

---

## 20. Y 자기상관 (Autocorrelation) — ⭐ 핵심 발견!

![Autocorrelation](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_20_autocorrelation.png)

> [!CAUTION]
> **Y Lag-1 자기상관 = 0.983!!!**
>
> | Lag | Autocorrelation |
> |-----|----------------|
> | 1 (이전 WF) | **0.9831** |
> | 2 | 0.9767 |
> | 5 | 0.9584 |
> | 10 | 0.9207 |
>
> → **이전 웨이퍼의 Y값이 현재 Y를 거의 완벽하게 예측!**
> → 같은 LOT 내 연속 웨이퍼들은 거의 같은 결함 수치를 가짐
> → 이것은 **C17(온도)와 C23(배치 그룹)이 LOT 단위로 결정**되기 때문

**모델링 시사점:**
- LOT 내 다른 WF의 Y를 사용하면 성능 폭발적 향상 가능
- 단, **경진대회에서 허용되는지 확인 필요** (target leakage 가능성)
- 안전한 방법: LOT 평균 센서값을 피처로 사용

---

## 21. C59/C60 누적 카운터

![Counters](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_21_counters.png)

- C59, C60은 톱니파 형태 — **PM 주기마다 리셋**
- Y와 직접적 선형 관계는 약하지만, RF feature importance에서 상위권
- log 변환해도 상관 변화 미미 → **비선형 관계** (트리 모델이 잘 잡음)

---

## 22. 개별 피처 분포

![Distributions](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_22_distributions.png)

- 대부분 피처가 **쌍봉(bimodal) 분포** — Step/Recipe에 따른 두 모드
- C18(매칭 에러): 극심한 right-skew → 대부분 0, 가끔 큰 값
- C25(DC bias): 매우 좁은 범위 (-0.07 ~ -0.05)
- 정규화/스케일링보다 **트리 모델이 적합**한 분포 특성

---

## 🏁 전체 EDA 최종 결론

### 핵심 발견 요약

| # | 발견 | 영향도 |
|---|------|--------|
| 1 | **Y 자기상관 0.983** — 이전 WF Y가 거의 완벽한 예측자 | ⭐⭐⭐⭐⭐ |
| 2 | **C11_min이 RF에서 76.7%** — 압력 최소값이 지배적 | ⭐⭐⭐⭐⭐ |
| 3 | **C17(온도) Corr=-0.80** — 선형 상관 1위 | ⭐⭐⭐⭐⭐ |
| 4 | **Train=Test 분포 동일**, LOT 100% 겹침 | ⭐⭐⭐⭐ |
| 5 | **C23 그룹간 Y 차이 642** — 배치 효과 거대 | ⭐⭐⭐⭐ |
| 6 | **정상 구간(C42=0)이 안정화보다 예측력 높음** | ⭐⭐⭐⭐ |
| 7 | Outlier 0건, Target 정규분포 | ⭐⭐⭐ |
| 8 | 다중공선성 3쌍만 존재 | ⭐⭐⭐ |

### Baseline 대비 개선 방향

| 전략 | 예상 효과 | 위험 |
|------|----------|------|
| LOT-level 센서 평균 피처 추가 | RMSE 20~30% 감소 | 없음 |
| C42=0 구간 분리 집계 | RMSE 5~10% 감소 | 없음 |
| 이전 WF Y를 피처로 | RMSE 50%+ 감소 | Target leakage 가능 |
| LightGBM/XGBoost 사용 | RMSE 10~15% 감소 | 없음 |
| C23 target encoding | RMSE 5% 감소 | CV 구조 주의 |

---

## 23. Step 간 전이 분석

![Cross Step](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_23_cross_step.png)

**C17(온도) Step4-Step1 차이 → Y와 Corr=-0.706!** 피처 엔지니어링 필수.

---

## 24. LOT 내 웨이퍼 순서 효과

![LOT Order](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_24_lot_order.png)

LOT 내 순서 효과 미미 → 피처 불필요.

---

## 25. Top 피처 Pair Plot

![Pair Plot](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_25_pairplot.png)

C17-C63 강한 공선성(r=0.83). Target 색상으로 명확한 클러스터 구분.

---

## 26. 비선형 변환

![Non-linear](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_26_nonlinear.png)

C17xC63=-0.791, C11_range=-0.224. 원래 피처가 더 강함.

---

## 27. 안정화 시간

![Stab Duration](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_27_stab_duration.png)

안정화 시간 vs Y: **Corr=0.003 (무관)**. 센서값 자체가 중요.

---

## 28. 처리시간

![Duration](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_28_duration.png)

처리시간 vs Y: Corr=0.095 (약함). 주요 피처 아님.

---

## 29. Cross-Step 차이 심화

![Cross Step Deep](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_29_cross_step_deep.png)

C17_s4-s1(-0.706), C17_s5-s4(-0.627), C52_s4-s1(-0.458), C9_s4-s1(-0.372)

---

## 30. Partial Correlation (C17 제거)

![Partial Corr](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_30_partial_corr.png)

> [!CAUTION]
> - **C63**: Raw=-0.654 → Partial=-0.020 (C17 때문이었음!)
> - **C25**: Raw=-0.036 → Partial=**+0.345** (숨겨진 강자!)
> - **C62**: Raw=+0.136 → Partial=+0.130 (C17과 독립적)

---

## 최종 피처 확정

| 피처 | 기여도 |
|------|--------|
| C17_mean (C42=0) | ⭐⭐⭐⭐⭐ |
| C17_diff_s4_s1 | ⭐⭐⭐⭐⭐ |
| C11_min | ⭐⭐⭐⭐⭐ |
| C25_mean (숨은 강자) | ⭐⭐⭐⭐ |
| C23 target encoding | ⭐⭐⭐⭐ |
| C63_std | ⭐⭐⭐⭐ |
| C62_mean (독립적) | ⭐⭐⭐⭐ |
| C61_mean (C42=0) | ⭐⭐⭐⭐ |
| C33, C52_diff, C11_range | ⭐⭐⭐ |

---

## 31. Step4 내 센서 기울기 (Slope) — 새로운 강력 피처!

![Slopes](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_31_slopes.png)

> [!IMPORTANT]
> **C63_slope(임피던스 변화율) = Corr -0.588, C17_slope(온도 변화율) = -0.481!**
>
> | Slope Feature | Corr | 해석 |
> |--------------|------|------|
> | **C63_slope** | **-0.588** | Step4 중 임피던스 변화 속도 → 새 강력 피처! |
> | **C17_slope** | **-0.481** | Step4 중 온도 변화 속도 |
> | C62_slope | -0.083 | Vpp 변화 (약함) |
>
> → **기울기(slope)가 mean/std 못지않은 예측력!** 반드시 피처에 포함

---

## 32. C42 전환 시점 센서값 (Transition Jump)

![Transition](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_32_transition.png)

| Transition Feature | Corr | 해석 |
|-------------------|------|------|
| C63_transition_jump | -0.318 | 안정화→정상 전환 시 임피던스 변화 |
| C17_transition_jump | -0.229 | 전환 시 온도 변화 |

→ 중간 정도 예측력. slope보다는 약함.

---

## 33. PM × 온도 교호작용

![PM Interaction](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_33_pm_interaction.png)

PM 초기(1~10)와 후기(51~74)에서 C17-Y 관계의 기울기가 유사 → **교호작용 약함**, 온도 효과는 PM 단계와 무관하게 일정.

---

## 34. LOT-level 센서 집계 — WF보다 강력!

![LOT Sensors](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_34_lot_sensors.png)

> [!TIP]
> **LOT 평균 C17 → Y 상관 = -0.812 (WF 레벨 -0.800보다 강함!)**
>
> | LOT-level Feature | Corr |
> |-------------------|------|
> | **LOT_C17** | **-0.812** |
> | LOT_C63 | -0.654 |
> | LOT_C61 | +0.349 |
> | LOT_C62 | +0.253 |
>
> → LOT 단위 집계가 노이즈를 줄여 더 깨끗한 신호 제공

---

## 35. 잔차(Residual) 분석

![Residuals](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_35_residuals.png)

- 큰 에러 WF (Top 100): 평균 |잔차|=**432** → C33=14(PM 초기), C17=238(낮은 온도)
- 작은 에러 WF (Bottom 100): 평균 |잔차|=0 → C33=30(PM 중기), C17=288
- **PM 초기 + 낮은 온도 WF에서 모델이 가장 많이 틀림** → 이 영역 피처 보강 필요

---

## 36. WF별 행 수 패턴

![Row Patterns](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_36_row_patterns.png)

- Step4 행 수 최빈값: **5행** (64%)
- **비정상 행 수 WF: 4,313개 (36%)** → 적지 않음!
- 행 수가 다른 WF의 Y 분포는 정상 WF와 유사 → 행 수 자체는 Y 예측에 무관

---

## 37. 고차 통계량 (Skewness/Kurtosis)

![Higher Stats](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_37_higher_stats.png)

- 모든 skewness/kurtosis 상관이 |Corr| < 0.13
- **고차 통계량은 피처로 쓸 가치 없음** → mean, std, slope으로 충분

---

## 38. Recipe 심층 비교

![Recipe Deep](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_38_recipe_deep.png)

> [!WARNING]
> **Recipe 1은 93개 WF뿐이며, 센서 프로파일이 완전히 다름:**
>
> | 센서 | Recipe 0 | Recipe 1 | 차이 |
> |------|----------|----------|------|
> | C17(온도) | 262 | **236** | 26° 낮음 |
> | C31(RF전력) | 222 | **135** | 40% 낮음 |
> | C12(압력) | -340 | **-231** | 압력 높음 |
> | C16(가스) | 985 | **1173** | 가스 많음 |
> | C62(Vpp) | 722 | **1136** | 전압 높음 |
>
> → Recipe 1은 완전히 다른 공정. **별도 모델 또는 Recipe 피처 필수**

---

## 🏁 전체 EDA 최최종 요약 (38개 분석)

### 최종 피처 확정 (업데이트)

| 피처 | 출처 | 기여도 |
|------|------|--------|
| C17_mean (C42=0) | #2, #10 | ⭐⭐⭐⭐⭐ |
| C17_diff_s4_s1 | #23 | ⭐⭐⭐⭐⭐ |
| C11_min | #19 | ⭐⭐⭐⭐⭐ |
| **C63_slope** (NEW!) | #31 | ⭐⭐⭐⭐⭐ |
| **C17_slope** (NEW!) | #31 | ⭐⭐⭐⭐ |
| C25_mean | #30 | ⭐⭐⭐⭐ |
| C23 target encoding | #4 | ⭐⭐⭐⭐ |
| C63_std | #15 | ⭐⭐⭐⭐ |
| C62_mean (독립적) | #30 | ⭐⭐⭐⭐ |
| C61_mean (C42=0) | #10 | ⭐⭐⭐⭐ |
| **LOT_C17** (NEW!) | #34 | ⭐⭐⭐⭐ |
| **C63_transition_jump** (NEW!) | #32 | ⭐⭐⭐ |
| C33, C52_diff, C11_range | #19, #29, #26 | ⭐⭐⭐ |

---

## 39. Target 상위/하위 10% 프로파일 비교

![Extremes](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_39_extremes.png)

결함 상위 10%와 하위 10%의 센서 분포 비교. C17(온도)에서 가장 극명한 차이.

---

## 40. Quantile 피처

![Quantiles](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_40_quantiles.png)

> [!IMPORTANT]
> **C61_q25 = Corr +0.793!** (mean보다 강함!)
>
> | Quantile Feature | Corr |
> |-----------------|------|
> | **C61_q25** | **+0.793** |
> | C61_q10 | +0.753 |
> | C17_q90 | -0.805 |
> | C62_q75 | +0.582 |
>
> → **Q25, Q75 등 분위수가 mean보다 더 강한 피처가 될 수 있음!**

---

## 41. Step4 첫 값 / 마지막 값

![First Last](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_41_first_last.png)

> [!TIP]
> | Feature | Corr | 발견 |
> |---------|------|------|
> | **C17_last** | **-0.800** | 마지막 온도 = mean과 거의 동급 |
> | **C63_delta** (last-first) | **-0.630** | 임피던스 변화량 → 새 강력 피처! |
> | **C61_last** | **+0.677** | 마지막 반사전력 |
> | **C17_delta** | **-0.472** | 온도 변화량 = slope과 유사 |
>
> → **C63_delta = -0.630** — slope(-0.588)보다 약간 강함. first/last도 피처 후보.

---

## 42. 시간대(Hour-of-Day) 효과

![Temporal](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_42_temporal.png)

- 시간대별 Y 평균 범위: **114** (전체 std=262 대비 중간)
- 68일간의 데이터
- 시간대 효과 존재하지만, C17/C23에 의한 교란 가능성

---

## 43. WF-to-WF 센서 변화

![WF Delta](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_43_wf_delta.png)

- 모든 센서의 WF간 delta: **|Corr| < 0.004** → 완전 무관
- **연속 WF간 센서 차이는 피처로 쓸 가치 없음**

---

## 44. LOT 내 센서 분산

![LOT Variance](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_44_lot_variance.png)

LOT 내 센서 변동이 클수록 LOT 내 Y 변동도 큰지 확인. 약한 양의 상관 존재.

---

## 45. 안정화 비율 (C42=1 fraction)

![Stab Ratio](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_45_stab_ratio.png)

- Stab ratio vs Y: **Corr = 0.007 (완전 무관)**
- 안정화 시간(#27)에 이어 비율도 무관 확인

---

## 46. Mutual Information — 비선형 관계 발견! ⭐

![Mutual Info](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_46_mutual_info.png)

> [!CAUTION]
> **C12_mean(압력): MI=0.620이지만 |Corr|=0.324 → 숨겨진 비선형 관계!**
>
> | Feature | MI | |Corr| | 비선형 Gap |
> |---------|-----|-------|-----------|
> | **C12_mean** | **0.620** | 0.324 | **0.563** ← 최대! |
> | C32_std | 0.224 | 0.013 | 0.334 |
> | C27_std | 0.201 | 0.033 | 0.273 |
> | C61_std | 0.166 | 0.049 | 0.199 |
>
> → **C12(압력)는 선형 상관만 보면 약해 보이지만, 비선형으로는 C17 다음으로 강력!**
> → 트리 모델이 이를 자동 포착. 선형 모델 사용 시 변환 필수.

---

## 47. C59-C60 카운터 차이

![Counter Phase](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_47_counter_phase.png)

- C59-C60 차이: Corr=0.029 → 무관
- PM 그룹별 C59 패턴은 존재하나 Y와의 직접적 관계 약함

---

## 🏁 전체 EDA 최종 요약 (47개 분석)

### 최종 피처 확정 (최종 업데이트)

| 피처 | 출처 | 기여도 |
|------|------|--------|
| C17_mean / last (C42=0) | #2, #41 | ⭐⭐⭐⭐⭐ |
| C17_diff_s4_s1 | #23 | ⭐⭐⭐⭐⭐ |
| C11_min | #19 | ⭐⭐⭐⭐⭐ |
| **C12_mean (비선형!)** | **#46** | ⭐⭐⭐⭐⭐ |
| C63_slope / delta | #31, #41 | ⭐⭐⭐⭐⭐ |
| **C61_q25** (NEW!) | **#40** | ⭐⭐⭐⭐⭐ |
| C17_slope | #31 | ⭐⭐⭐⭐ |
| C25_mean | #30 | ⭐⭐⭐⭐ |
| C23 target encoding | #4 | ⭐⭐⭐⭐ |
| C63_std | #15 | ⭐⭐⭐⭐ |
| C62_mean / q75 | #30, #40 | ⭐⭐⭐⭐ |
| C61_mean (C42=0) | #10 | ⭐⭐⭐⭐ |
| LOT_C17 | #34 | ⭐⭐⭐⭐ |
| **C32_std, C27_std (비선형)** | **#46** | ⭐⭐⭐ |
| C33, C52_diff, C11_range | #19, #29, #26 | ⭐⭐⭐ |

---

## 48. PCA 및 군집화 (Clustering)

![PCA Clustering](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_48_pca_clustering.png)

Step 4 센서 주성분 분석 결과, PC1이 전체 변동성의 핵심축을 담당하며 타겟(Y) 결함수와 강한 연속적 그래디언트를 형성합니다.

---

## 49. Step별 독립 센서 예측력 (Step 1 ~ 6)

![Step Correlations](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_49_step_correlations.png)

Step 4 외에도 Step 5에서의 온도(C17) 및 임피던스(C63) 상관도가 매우 높게 유지됨을 확인하였습니다.

---

## 50. 분산 분해 (ANOVA / Variance Decomposition) 🔥 최대 발견!

![Variance Decomposition](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_50_variance_decomposition.png)

> [!CAUTION]
> **타겟(Y) 변동성의 94.6%가 LOT(C20) 간 차이에서 발생합니다!**
>
> | 분산 요인 | 비율 | 설명 |
> |-----------|------|------|
> | **Batch 간 차이 (C23)** | **4.8%** | 장비/배치 그룹 간 편차 |
> | **LOT 간 차이 (C20 within C23)** | **94.6%** | 동일 배치 내 LOT 간 극심한 품질 편차 |
> | **Wafer 간 차이 (within LOT)** | **0.6%** | LOT 내 개별 웨이퍼 간 편차는 미미 |
>
> **전략적 시사점:**
> 1. 모델링의 핵심은 개별 웨이퍼의 노이즈를 맞추는 것이 아니라, **LOT 평균 Y를 정확히 예측하는 것**입니다!
> 2. 교차 검증(CV) 시 반드시 **GroupKFold(group=C20 또는 C23)**를 사용하여 Data Leakage를 방지해야 합니다.
> 3. 모든 웨이퍼 피처에 **LOT 평균(LOT_mean)** 파생 변수를 추가하면 예측력이 비약적으로 상승합니다.

---

## 51. 물리적 도메인 비율 (Physical Ratios)

![Physical Ratios](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_51_physical_ratios.png)

전압/임피던스(C62/C63) 등 물리적 조합 피처들이 유의미한 예측력을 제공함을 확인하였습니다.

---

## 52. LOT 내 이동 평균 (Rolling Trend)

![Rolling Trend](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_52_rolling_trend.png)

LOT 내 3-Wafer 이동 평균 온도(C17_rolling3)의 상관계수가 -0.802로, 공정 진행에 따른 누적 열적 트렌드가 결함과 직결됩니다.

---

## 53. 센서 변동계수 (CV = Std / Mean)

![Sensor CV](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_53_sensor_cv.png)

센서값의 절대적 편차(Std) 대비 평균 상대 비율(CV)을 검토한 결과, 반사전력(C61) 및 DC Bias(C25)의 불안정성이 결함에 유의미한 영향을 미칩니다.

---

## 54. 다변량 이상치 웨이퍼 분석

![Multivariate Outliers](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_54_outliers_target.png)

- 정상 웨이퍼(Inliers) 평균 결함수: **984.0개**
- 다변량 이상치 웨이퍼(Top 5% Outliers) 평균 결함수: **767.9개**
- 이상치 프로파일을 가진 웨이퍼들이 오히려 결함수가 낮거나 특정 특수 레시피 모드로 작동함을 확인하였습니다.

---

## 55. GBM 비선형 반응 곡선 (SHAP / Dependence Proxy)

![GBM Curves](file:///C:/Users/HP/.gemini/antigravity/brain/c949a009-d003-43e4-a1b7-2c9ae0633e8f/eda_55_lgbm_curves.png)

Gradient Boosting 모델이 학습한 온도(C17) 및 압력(C12)의 반응 곡선을 통해, 트리 모델 특유의 계단식 비선형 임계점(Threshold)을 시각적으로 확인하였습니다.

---

## 🏁 전체 EDA 최종 마스터 요약 (총 55개 심층 분석 완료)

### 모델링을 위한 핵심 4대 결론
1. **분산의 압도적 지배자 (LOT 효과)**: 결함 변동성의 94.6%가 LOT 단위에서 결정되므로, **LOT 평균 피처(LOT_C17, LOT_C63 등)**와 **이동 평균 피처**가 모델 성능의 핵심 열쇠입니다.
2. **강력한 Cross-Step 및 기울기 피처**: 공정 전이(Step 1→4 온도 상승폭 `C17_diff`)와 Step 4 내 변화율(`C63_slope`, `C17_slope`)이 단순 평균치를 능가하는 강력한 예측력을 가집니다.
3. **숨겨진 비선형 강자 발견**: 압력(`C12_mean`)과 DC Bias(`C25_mean`)는 선형 상관계수는 낮지만 Mutual Information 및 Partial Correlation 분석을 통해 트리 모델에서 필수적인 핵심 피처 임이 입증되었습니다.
4. **엄격한 CV 검증 필수**: 웨이퍼들이 LOT 및 배치를 공유하므로, 일반 K-Fold 사용 시 심각한 Data Leakage가 발생합니다. 반드시 **GroupKFold(group=C20)**를 적용해야 실전 Test 셋에서 과적합을 피할 수 있습니다.





