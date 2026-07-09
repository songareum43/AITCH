# 임베딩 모델 비교 리포트

- device: **cuda** · 골든셋 47문항 · top-10

## 종합

| 모델 | dim | docs/sec | query ms | hit@1 | hit@3 | hit@5 | MRR |
|---|---|---|---|---|---|---|---|
| bge_m3_hybrid | 1024 | 6.4 | 90.3 | 0.85 | 0.96 | 0.96 | 0.901 |
| bge_m3_dense | 1024 | 741.4 | 19.6 | 0.85 | 0.94 | 0.94 | 0.890 |
| korpatent | 1024 | 814.7 | 20.0 | 0.74 | 0.87 | 0.87 | 0.808 |
| qwen3 | 4096 | 38.6 | 57.6 | 0.83 | 0.94 | 0.98 | 0.887 |

## 컬렉션별 hit@3

| 컬렉션 | bge_m3_hybrid | bge_m3_dense | korpatent | qwen3 |
|---|---|---|---|---|
| error_manual | 0.89 | 0.89 | 0.94 | 0.94 |
| process_knowledge | 1.00 | 1.00 | 0.67 | 0.83 |
| historical_case | 1.00 | 1.00 | 0.83 | 0.92 |
| limit_change_log | 1.00 | 1.00 | 1.00 | 1.00 |
| recipe_r2r_log | 1.00 | 0.83 | 0.83 | 1.00 |

## 오답 예시 (어느 모델이든 top-5 안에 정답 없음)

### [error_manual] 공정 챔버 진공을 배기하는 터보분자펌프
- 기대(gold): `{'phrase': 'atp900'}`
- **bge_m3_hybrid** (정답 없음):
    - ❌ `oxford_plasmalab80#c0004` — NANOSYSTEM FABRICATION FACILITY (NFF), HKUST
Backing and turbo pumps: process through the 
    - ❌ `oxford_100_manual#c0259` — Alcatel turbo pumps fitted with bake-out collars
Some systems incorporate a bake-out colla
    - ❌ `oxford_100_manual#c0341` — Plasmalab
Specimen See substrate. Substrate / wafer / The item to be processed in the vacu
- **bge_m3_dense** (정답 없음):
    - ❌ `oxford_plasmalab80#c0004` — NANOSYSTEM FABRICATION FACILITY (NFF), HKUST
Backing and turbo pumps: process through the 
    - ❌ `oxford_100_manual#c0259` — Alcatel turbo pumps fitted with bake-out collars
Some systems incorporate a bake-out colla
    - ❌ `oxford_100_manual#c0341` — Plasmalab
Specimen See substrate. Substrate / wafer / The item to be processed in the vacu
- **korpatent** (rank 3):
    - ❌ `oxford_100_manual#c0346` — Systems without turbomolecular pumps:
4) Pump the system for one hour with a small N₂ flow
    - ❌ `oxford_plasmalab80#c0004` — NANOSYSTEM FABRICATION FACILITY (NFF), HKUST
Backing and turbo pumps: process through the 
    - ✅ `oxford_100_manual#c0081` — Vacuum system
The vacuum system is shown in Fig 3.4. The process chamber is pumped by an A
- **qwen3** (rank 3):
    - ❌ `oxford_plasmalab80#c0004` — NANOSYSTEM FABRICATION FACILITY (NFF), HKUST
Backing and turbo pumps: process through the 
    - ❌ `oxford_100_manual#c0346` — Systems without turbomolecular pumps:
4) Pump the system for one hour with a small N₂ flow
    - ✅ `oxford_100_manual#c0081` — Vacuum system
The vacuum system is shown in Fig 3.4. The process chamber is pumped by an A

### [error_manual] 뷰포트로 볼 때 자외선 노출 위험 안전
- 기대(gold): `{'phrase': 'uv exposure'}`
- **bge_m3_hybrid** (정답 없음):
    - ❌ `oxford_100_manual#c0018` — Electromagnetic Radiation
View ports on Plasmalab systems and on certain lonfab systems ar
    - ❌ `oxford_100_manual#c0020` — WARNING
ULTRA VIOLET RADIATION - EXPOSURE CAN CAUSE SEVERE EYE DAMAGE OR BURNS Ensure that
    - ❌ `oxford_100_manual#c0038` — Vacuum
Do not enter large vacuum chambers. Process chambers and load locks under vacuum re
- **bge_m3_dense** (정답 없음):
    - ❌ `oxford_100_manual#c0018` — Electromagnetic Radiation
View ports on Plasmalab systems and on certain lonfab systems ar
    - ❌ `oxford_100_manual#c0020` — WARNING
ULTRA VIOLET RADIATION - EXPOSURE CAN CAUSE SEVERE EYE DAMAGE OR BURNS Ensure that
    - ❌ `oxford_100_manual#c0038` — Vacuum
Do not enter large vacuum chambers. Process chambers and load locks under vacuum re
- **korpatent** (rank 8):
    - ❌ `oxford_100_manual#c0020` — WARNING
ULTRA VIOLET RADIATION - EXPOSURE CAN CAUSE SEVERE EYE DAMAGE OR BURNS Ensure that
    - ❌ `oxford_100_manual#c0010` — Introduction
This section must be read and understood before the system is approached or o
    - ❌ `oxford_100_manual#c0019` — WARNING
LASER RADIATION - EXPOSURE CAN CAUSE SEVERE EYE DAMAGE OR BURNS Before operating t
- **qwen3** (rank 4):
    - ❌ `oxford_100_manual#c0020` — WARNING
ULTRA VIOLET RADIATION - EXPOSURE CAN CAUSE SEVERE EYE DAMAGE OR BURNS Ensure that
    - ❌ `oxford_100_manual#c0021` — WARNING
Be careful if the service history of the system is not fully known. It is possible
    - ❌ `oxford_100_manual#c0010` — Introduction
This section must be read and understood before the system is approached or o

### [historical_case] TTTM 챔버 매칭 불량 비교 사례
- 기대(gold): `{'pred': {'trigger_signal': 'TTTM'}}`
- **bge_m3_hybrid** (rank 1):
    - ✅ `CASE-SEED-0239-c0` — E14_1 Chamber C11(RF_Vdc, DC Self-Bias 전압)에서 TTTM Score 3.8 (기준 E14_3 대비, >3=Critical) 감지.
    - ✅ `CASE-SEED-0131-c0` — E14_2 Chamber C11(RF_Vdc, DC Self-Bias 전압)에서 TTTM Score 3.5 (기준 E14_4 대비, >3=Critical) 감지.
    - ✅ `CASE-SEED-0130-c0` — E14_4 Chamber C11(RF_Vdc, DC Self-Bias 전압)에서 TTTM Score 3.5 (기준 E14_3 대비, >3=Critical) 감지.
- **bge_m3_dense** (rank 1):
    - ✅ `CASE-SEED-0131-c0` — E14_2 Chamber C11(RF_Vdc, DC Self-Bias 전압)에서 TTTM Score 3.5 (기준 E14_4 대비, >3=Critical) 감지.
    - ✅ `CASE-SEED-0280-c0` — E14_2 Chamber C11(RF_Vdc, DC Self-Bias 전압)에서 TTTM Score 3.2 (기준 E14_1 대비, >3=Critical) 감지.
    - ✅ `CASE-SEED-0130-c0` — E14_4 Chamber C11(RF_Vdc, DC Self-Bias 전압)에서 TTTM Score 3.5 (기준 E14_3 대비, >3=Critical) 감지.
- **korpatent** (rank 1):
    - ✅ `CASE-SEED-0138-c0` — E14_1 Chamber C11(RF_Vdc, DC Self-Bias 전압)에서 TTTM Score 3.8 (기준 E14_2 대비, >3=Critical) 감지.
    - ✅ `CASE-SEED-0266-c0` — E14_1 Chamber C11(RF_Vdc, DC Self-Bias 전압)에서 TTTM Score 3.8 (기준 E14_2 대비, >3=Critical) 감지.
    - ✅ `CASE-SEED-0239-c0` — E14_1 Chamber C11(RF_Vdc, DC Self-Bias 전압)에서 TTTM Score 3.8 (기준 E14_3 대비, >3=Critical) 감지.
- **qwen3** (정답 없음):
    - ❌ `CASE-SEED-0025-c0` — E14_2 Chamber C18(RF_Match_Err, RF 매칭 과도 편차)에서 Nelson Rule N3(6점 연속 증감(추세)) 감지. 현재값 0.75-,
    - ❌ `CASE-SEED-0174-c0` — E14_3 Chamber C18(RF_Match_Err, RF 매칭 과도 편차)에서 Nelson Rule N3(6점 연속 증감(추세)) 감지. 현재값 1.23-,
    - ❌ `CASE-SEED-0325-c0` — E14_2 Chamber C18(RF_Match_Err, RF 매칭 과도 편차)에서 Nelson Rule N3(6점 연속 증감(추세)) 감지. 현재값 1.62-,

### [historical_case] 가스 유량 실력치 재산정 사례
- 기대(gold): `{'pred': {'sensor': 'C48', 'action_type': 'limit_correction'}}`
- **bge_m3_hybrid** (rank 1):
    - ✅ `CASE-SEED-0470-c0` — E14_1 Chamber C48(Main_GasFlow, 메인 가스 유량 설정)에서 Nelson Rule N6(5점 중 4점 ±1σ 초과) 감지. 현재값 1588
    - ✅ `CASE-SEED-0229-c0` — E14_3 Chamber C48(Main_GasFlow, 메인 가스 유량 설정)에서 Nelson Rule N6(5점 중 4점 ±1σ 초과) 감지. 현재값 914.
    - ✅ `CASE-SEED-0475-c0` — E14_2 Chamber C48(Main_GasFlow, 메인 가스 유량 설정)에서 Nelson Rule N6(5점 중 4점 ±1σ 초과) 감지. 현재값 1588
- **bge_m3_dense** (rank 1):
    - ✅ `CASE-SEED-0229-c0` — E14_3 Chamber C48(Main_GasFlow, 메인 가스 유량 설정)에서 Nelson Rule N6(5점 중 4점 ±1σ 초과) 감지. 현재값 914.
    - ✅ `CASE-SEED-0470-c0` — E14_1 Chamber C48(Main_GasFlow, 메인 가스 유량 설정)에서 Nelson Rule N6(5점 중 4점 ±1σ 초과) 감지. 현재값 1588
    - ✅ `CASE-SEED-0119-c0` — E14_4 Chamber C48(Main_GasFlow, 메인 가스 유량 설정)에서 Nelson Rule N6(5점 중 4점 ±1σ 초과) 감지. 현재값 1588
- **korpatent** (정답 없음):
    - ❌ `CASE-SEED-0383-c0` — E14_1 Chamber C48(Main_GasFlow, 메인 가스 유량 설정)에서 Nelson Rule N2(9점 연속 동일 방향) 감지. 현재값 1588scc
    - ❌ `CASE-SEED-0038-c0` — E14_1 Chamber C48(Main_GasFlow, 메인 가스 유량 설정)에서 Nelson Rule N2(9점 연속 동일 방향) 감지. 현재값 1588scc
    - ❌ `CASE-SEED-0357-c0` — E14_3 Chamber C48(Main_GasFlow, 메인 가스 유량 설정)에서 Nelson Rule N2(9점 연속 동일 방향) 감지. 현재값 1588scc
- **qwen3** (rank 1):
    - ✅ `CASE-SEED-0119-c0` — E14_4 Chamber C48(Main_GasFlow, 메인 가스 유량 설정)에서 Nelson Rule N6(5점 중 4점 ±1σ 초과) 감지. 현재값 1588
    - ✅ `CASE-SEED-0125-c0` — E14_4 Chamber C48(Main_GasFlow, 메인 가스 유량 설정)에서 Nelson Rule N2(9점 연속 동일 방향) 감지. 현재값 1029.2s
    - ✅ `CASE-SEED-0129-c0` — E14_1 Chamber C48(Main_GasFlow, 메인 가스 유량 설정)에서 Drift Score 0.57 임계 초과(분포 이동) 감지. 현재값 1016.

### [historical_case] 진짜 장비 이상으로 웨이퍼 스크랩 동반한 사례
- 기대(gold): `{'pred': {'action_type': 'maintenance', 'wafer_disposition': 'scrap'}}`
- **bge_m3_hybrid** (rank 2):
    - ❌ `CASE-SEED-0210-c0` — E14_3 Chamber C11(RF_Vdc, DC Self-Bias 전압)에서 Autoencoder Anomaly Score 0.31 임계 초과 감지. 현재값 
    - ✅ `CASE-SEED-0379-c0` — E14_2 Chamber C17(Chuck_Temp, 히터/척 온도)에서 Nelson Rule N2(9점 연속 동일 방향) 감지. 현재값 288.38C, 정상 기
    - ❌ `CASE-SEED-0189-c0` — E14_1 Chamber C11(RF_Vdc, DC Self-Bias 전압)에서 Drift Score 0.3 임계 초과(분포 이동) 감지. 현재값 -212.68V
- **bge_m3_dense** (rank 3):
    - ❌ `CASE-SEED-0210-c0` — E14_3 Chamber C11(RF_Vdc, DC Self-Bias 전압)에서 Autoencoder Anomaly Score 0.31 임계 초과 감지. 현재값 
    - ❌ `CASE-SEED-0189-c0` — E14_1 Chamber C11(RF_Vdc, DC Self-Bias 전압)에서 Drift Score 0.3 임계 초과(분포 이동) 감지. 현재값 -212.68V
    - ✅ `CASE-SEED-0181-c0` — E14_1 Chamber C62(RF_Vpp, RF 전극 전압(Vpp))에서 Autoencoder Anomaly Score 0.76 임계 초과 감지. 현재값 18
- **korpatent** (정답 없음):
    - ❌ `CASE-SEED-0269-c0` — E14_3 Chamber C11(RF_Vdc, DC Self-Bias 전압)에서 Autoencoder Anomaly Score 0.6 임계 초과 감지. 현재값 -
    - ❌ `CASE-SEED-0484-c0` — E14_4 Chamber C11(RF_Vdc, DC Self-Bias 전압)에서 Autoencoder Anomaly Score 0.9 임계 초과 감지. 현재값 -
    - ❌ `CASE-SEED-0016-c0` — E14_2 Chamber C11(RF_Vdc, DC Self-Bias 전압)에서 Autoencoder Anomaly Score 0.28 임계 초과 감지. 현재값 
- **qwen3** (rank 2):
    - ❌ `CASE-SEED-0368-c0` — E14_1 Chamber C17(Chuck_Temp, 히터/척 온도)에서 Drift Score 0.4 임계 초과(분포 이동) 감지. 현재값 287.49C, 정상 
    - ✅ `CASE-SEED-0159-c0` — E14_2 Chamber C17(Chuck_Temp, 히터/척 온도)에서 Drift Score 0.27 임계 초과(분포 이동) 감지. 현재값 230.53C, 정상
    - ❌ `CASE-SEED-0307-c0` — E14_3 Chamber C17(Chuck_Temp, 히터/척 온도)에서 Drift Score 0.45 임계 초과(분포 이동) 감지. 현재값 277.7C, 정상 

### [recipe_r2r_log] 밸브 제어 압력 setpoint 튜닝
- 기대(gold): `{'pred': {'parameter_id': 'C57'}}`
- **bge_m3_hybrid** (rank 1):
    - ✅ `RCPLOG-SEED-0012-c0` — Recipe R2R 튜닝 로그. Chamber E14_2, recipe C6_0 Step 4, 파라미터 C57 down -2.4%. 근거: SHAP 기여 상위 C
    - ❌ `RCPLOG-SEED-0034-c0` — Recipe R2R 튜닝 로그. Chamber E14_1, recipe C6_1 Step 4, 파라미터 C4 up +1.3%. 근거: SHAP 기여 상위 C48 
    - ✅ `RCPLOG-SEED-0037-c0` — Recipe R2R 튜닝 로그. Chamber E14_1, recipe C6_0 Step 4, 파라미터 C57 down -2.9%. 근거: SHAP 기여 상위 C
- **bge_m3_dense** (정답 없음):
    - ❌ `RCPLOG-SEED-0034-c0` — Recipe R2R 튜닝 로그. Chamber E14_1, recipe C6_1 Step 4, 파라미터 C4 up +1.3%. 근거: SHAP 기여 상위 C48 
    - ❌ `RCPLOG-SEED-0057-c0` — Recipe R2R 튜닝 로그. Chamber E14_3, recipe C6_1 Step 4, 파라미터 C4 down -2.2%. 근거: SHAP 기여 상위 C4
    - ❌ `RCPLOG-SEED-0021-c0` — Recipe R2R 튜닝 로그. Chamber E14_3, recipe C6_1 Step 4, 파라미터 C4 down -2.3%. 근거: SHAP 기여 상위 C4
- **korpatent** (rank 1):
    - ✅ `RCPLOG-SEED-0051-c0` — Recipe R2R 튜닝 로그. Chamber E14_2, recipe C6_1 Step 4, 파라미터 C57 down -1.8%. 근거: SHAP 기여 상위 C
    - ✅ `RCPLOG-SEED-0024-c0` — Recipe R2R 튜닝 로그. Chamber E14_3, recipe C6_1 Step 4, 파라미터 C57 down -1.7%. 근거: SHAP 기여 상위 C
    - ✅ `RCPLOG-SEED-0037-c0` — Recipe R2R 튜닝 로그. Chamber E14_1, recipe C6_0 Step 4, 파라미터 C57 down -2.9%. 근거: SHAP 기여 상위 C
- **qwen3** (rank 1):
    - ✅ `RCPLOG-SEED-0025-c0` — Recipe R2R 튜닝 로그. Chamber E14_2, recipe C6_0 Step 4, 파라미터 C57 down -2.0%. 근거: SHAP 기여 상위 C
    - ✅ `RCPLOG-SEED-0006-c0` — Recipe R2R 튜닝 로그. Chamber E14_2, recipe C6_0 Step 4, 파라미터 C57 down -2.5%. 근거: SHAP 기여 상위 C
    - ✅ `RCPLOG-SEED-0023-c0` — Recipe R2R 튜닝 로그. Chamber E14_3, recipe C6_1 Step 4, 파라미터 C57 down -2.4%. 근거: SHAP 기여 상위 C

### [recipe_r2r_log] 검증 성공한 recipe 튜닝 사례
- 기대(gold): `{'pred': {'is_success': True}}`
- **bge_m3_hybrid** (rank 1):
    - ✅ `RCPLOG-SEED-0047-c0` — Recipe R2R 튜닝 로그. Chamber E14_1, recipe C6_1 Step 4, 파라미터 C1 up +1.7%. 근거: SHAP 기여 상위 C11 
    - ✅ `RCPLOG-SEED-0077-c0` — Recipe R2R 튜닝 로그. Chamber E14_4, recipe C6_0 Step 4, 파라미터 C4 up +2.2%. 근거: SHAP 기여 상위 C48 
    - ✅ `RCPLOG-SEED-0042-c0` — Recipe R2R 튜닝 로그. Chamber E14_1, recipe C6_0 Step 4, 파라미터 C1 up +2.6%. 근거: SHAP 기여 상위 C11 
- **bge_m3_dense** (rank 1):
    - ✅ `RCPLOG-SEED-0047-c0` — Recipe R2R 튜닝 로그. Chamber E14_1, recipe C6_1 Step 4, 파라미터 C1 up +1.7%. 근거: SHAP 기여 상위 C11 
    - ✅ `RCPLOG-SEED-0042-c0` — Recipe R2R 튜닝 로그. Chamber E14_1, recipe C6_0 Step 4, 파라미터 C1 up +2.6%. 근거: SHAP 기여 상위 C11 
    - ✅ `RCPLOG-SEED-0016-c0` — Recipe R2R 튜닝 로그. Chamber E14_3, recipe C6_1 Step 4, 파라미터 C1 up +1.2%. 근거: SHAP 기여 상위 C11 
- **korpatent** (정답 없음):
    - ❌ `RCPLOG-SEED-0037-c0` — Recipe R2R 튜닝 로그. Chamber E14_1, recipe C6_0 Step 4, 파라미터 C57 down -2.9%. 근거: SHAP 기여 상위 C
    - ❌ `RCPLOG-SEED-0034-c0` — Recipe R2R 튜닝 로그. Chamber E14_1, recipe C6_1 Step 4, 파라미터 C4 up +1.3%. 근거: SHAP 기여 상위 C48 
    - ❌ `RCPLOG-SEED-0012-c0` — Recipe R2R 튜닝 로그. Chamber E14_2, recipe C6_0 Step 4, 파라미터 C57 down -2.4%. 근거: SHAP 기여 상위 C
- **qwen3** (rank 1):
    - ✅ `RCPLOG-SEED-0038-c0` — Recipe R2R 튜닝 로그. Chamber E14_3, recipe C6_0 Step 4, 파라미터 C1 up +1.9%. 근거: SHAP 기여 상위 C11 
    - ✅ `RCPLOG-SEED-0011-c0` — Recipe R2R 튜닝 로그. Chamber E14_3, recipe C6_0 Step 4, 파라미터 C1 up +1.5%. 근거: SHAP 기여 상위 C11 
    - ✅ `RCPLOG-SEED-0041-c0` — Recipe R2R 튜닝 로그. Chamber E14_3, recipe C6_1 Step 4, 파라미터 C1 up +1.2%. 근거: SHAP 기여 상위 C11 

### [process_knowledge] Main Gas Flow 설정값 센서 (실측 반전, 이산 레벨)
- 기대(gold): `{'phrase': '235/1576/258'}`
- **bge_m3_hybrid** (rank 1):
    - ✅ `PK-SENSOR-C48#c0001` — 정착 구간 완전 고정(std=0) wafer 74.5% + recipe·step별 이산 레벨(235/1576/258). '정착 중 상수'=설정값. 팀 매핑(C16
    - ❌ `PK-SENSOR-C62#c0001` — wafer 99.4%에서 첫 샘플 음수(-3553)→정착 양수(+1800) 점화 반전. 전극 전압 점화 과도의 전형이 전수 재현.
    - ❌ `PK-SENSOR-C1#c0001` — recipe·step별 이산 계단으로 완전 결정(step1·4=118/119, step5=100, step6=99, step7=0). -1은 OFF. RF 전력 
- **bge_m3_dense** (rank 1):
    - ✅ `PK-SENSOR-C48#c0001` — 정착 구간 완전 고정(std=0) wafer 74.5% + recipe·step별 이산 레벨(235/1576/258). '정착 중 상수'=설정값. 팀 매핑(C16
    - ❌ `PK-SENSOR-C62#c0001` — wafer 99.4%에서 첫 샘플 음수(-3553)→정착 양수(+1800) 점화 반전. 전극 전압 점화 과도의 전형이 전수 재현.
    - ❌ `dram_engineering_roles#c0006` — Misalignment 인자: Wafer(구부러짐·Shift), Reticle(Lens 조사 시 사이즈 감소·미세 Rotation).
Photo Key:
Wafe
- **korpatent** (정답 없음):
    - ❌ `PK-SENSOR-C15#c0001` — Step4에서만 164, 정착 구간 내 요동(std>0 wafer 66%) — 실측의 정의적 특징. 어떤 가스(A/B 실체)인지 불명.
    - ❌ `PK-SENSOR-C17#c0001` — step 프로파일 107→248(가열)→감쇠, wafer 내 연속 상승 후 하강. 측정 지점(척/벽/배기) 불명.
    - ❌ `dram_engineering_roles#c0018` — Data: SpotFire.
Electrical: Mosaid, ADVAN(M7 Advan T5363 Manual Test), THEMOS/PHEMOS(적외선 카
- **qwen3** (rank 4):
    - ❌ `dram_engineering_roles#c0010` — 정의: Main Chip 동작 특성을 예측/확인하려고 소자·공정 Issue를 성분별로 세분화해 전기 측정 가능하게 만든 모듈.
용도: 공정 적절성 파악, DR V
    - ❌ `PK-SENSOR-C58#c0001` — 전 스텝 median 11.98~11.99 완전 동일 — 가스 유량이 스텝 간 7배 바뀌어도 불변이라 챔버 공정 압력 기각. He backside는 클램핑 내내 
    - ❌ `PK-SENSOR-C1#c0001` — recipe·step별 이산 계단으로 완전 결정(step1·4=118/119, step5=100, step6=99, step7=0). -1은 OFF. RF 전력 

### [process_knowledge] DRAM 저장노드 커패시터 High-K 유전체 EOT scaling 구조
- 기대(gold): `{'phrase': 'metal-insulator-metal'}`
- **bge_m3_hybrid** (rank 1):
    - ✅ `dram_device_overview#c0007` — ΔV↑ 위해 Cs 확보. 미세화로 면적↓ → High-K 유전체로 EOT(등가산화막두께) scaling.
구조: SIS → MIM(Metal-Insulator-M
    - ❌ `dram_engineering_roles#c0013` — ① On 특성: High Speed = High On Current (cf. Ring Oscillator Delay).
② Off 특성: Low Power = L
    - ❌ `dram_device_overview#c0006` — 기본: WL로 선택된 Cell Tr을 On → BL로 Cell Cap에 Write/Read (0 or 1). 저장은 Higher Potential(Vcore).

- **bge_m3_dense** (rank 1):
    - ✅ `dram_device_overview#c0007` — ΔV↑ 위해 Cs 확보. 미세화로 면적↓ → High-K 유전체로 EOT(등가산화막두께) scaling.
구조: SIS → MIM(Metal-Insulator-M
    - ❌ `dram_engineering_roles#c0013` — ① On 특성: High Speed = High On Current (cf. Ring Oscillator Delay).
② Off 특성: Low Power = L
    - ❌ `dram_device_operation#c0002` — PN 접합: Forward 도통·Reverse 차단(다이오드). DRAM은 S/D junction 형태. 내장전위 Vbi= φFn + φFp , 공핍폭은 농도에 
- **korpatent** (정답 없음):
    - ❌ `dram_engineering_roles#c0013` — ① On 특성: High Speed = High On Current (cf. Ring Oscillator Delay).
② Off 특성: Low Power = L
    - ❌ `dram_device_overview#c0002` — DRAM = Dynamic Random Access Memory: 임의 번지를 동일 시간에 R/W 가능(Random Access), 커패시터 전하가 새어 주기적 
    - ❌ `dram_device_physics#c0006` — 정의: P형·N형 반도체 접합. 순방향 도통·역방향 차단의 다이오드 특성. DRAM에선 주로 S/D 접합 형태 → 소자 동작 해석의 기초.
공핍영역(Depleti
- **qwen3** (rank 1):
    - ✅ `dram_device_overview#c0007` — ΔV↑ 위해 Cs 확보. 미세화로 면적↓ → High-K 유전체로 EOT(등가산화막두께) scaling.
구조: SIS → MIM(Metal-Insulator-M
    - ❌ `dram_device_overview#c0013` — ISO(Isolation): STI(Si-Substrate를 Trench로 파 Active 간 분리) / LOCOS. ISO Hard Mask→Etch→Gap-F
    - ❌ `dram_device_overview#c0015` — 표준 DRAM 구조·동작·공정 지식(1T1C, ΔV 전하분배, Refresh 7.8μs/64ms/8K, 8F²→4F², SADP/SAQP, damascene Cu
