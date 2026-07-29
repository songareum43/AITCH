# 능동형 제조 AI 플랫폼 v4 — 시스템 간 데이터 통신 규약 (API & Event Contract)

**버전**: v4.5 (Recipe R2R 부활 + Model R2R + Cycle 기반 CT — 2026-07-06 개정) / **v4.6 초안 (2026-07-10 확장)**: ① `fdc.actual`(실측 C65 지연 피드백) 신설 ② `QualVerdictConfirmed` 이벤트(§8-B — 레짐 스위치 단일 소스) ③ CorrectionApplied recipe형 예시(§6) ④ §0 C54·C56 Window 정정 — **소비자 A·B 리뷰 대기 (7/15, 헌법 2-2)** + §0은 C 확인 1건 / **v4.6-b (2026-07-22)**: ⑤ **§8-C `ChamberRequalified` 스키마 신설** + §0 B 구독 필터 갱신 + §8-B quals 복구 갭 각주 (B6-3-c 요청 — 소비자 = 요청자 B라 리뷰 충족)
**목적**: 팀원 A, B, C가 서로의 코드 완성을 기다리지 않고, 이 문서의 JSON 포맷만 믿고 즉시 병렬 개발을 시작할 수 있도록 한다.
**v4.2 → v4.4 주요 변경**: ① `fdc.r2r` → **`fdc.correction`** (Recipe 보정 폐기 → 실력치 재설정), ② `fdc.raw`에 **`is_qual`** 필드 추가, ③ prediction에 **`spc_flags`** 독립 채널 추가, ④ **`incident_id`** 도입 (승인은 Incident당 1건), ⑤ 컬럼 의미를 데이터 사전 v3 기준으로 정정 (C11=Vdc 등), ⑥ chamber_id는 **시뮬레이터가 부여하는 가상 챔버**(SIM_CH_1~4 — *2026-07-20 6→4 정정, 장비 1대=4PM 멘토 확정·시뮬 스펙 v1.3*).
**v4.4 → v4.5 변경**: ⑦ `fdc.correction`에 **`correction_type`**(limit/recipe) 추가 — recipe면 **시뮬레이터가 구독해 setpoint 반영**, ⑧ Agent 리포트 옵션 3종(Recipe/실력치/정비) + Supervisor 4지선다, ⑨ CT① 트리거 = ~~PM Cycle 종료~~ **일간 슬라이딩·창 365일 (2026-07-22 재확정, 멘토 7/21 — CT① 캐던스는 계약 필드가 아닌 A 내부 동작)**, Model R2R(bias)은 ct_type='ct0_bias'로 기록, ⑩ C33 = **RF time**(리셋=PM).

---

## 0. 컬럼 매핑 테이블 (C코드 → 물리적 의미)

> 전체 근거·신뢰도: `docs/데이터_사전_v1.md` (v3) 참조. **v4.2 계약의 컬럼 의미 다수가 정정되었음** — 아래가 최신.

### 핵심 식별자

| C코드 | 물리적 의미 | 비고 |
|-------|-----------|------|
| **C64** | Wafer ID | 기준키 (C38 중복) |
| **C20** | Lot ID | 기준키 (+C34 FOUP 슬롯 1~25) → LOT HOLD 파생 |
| **C6** | **Recipe ID** | 2종. ⚠️ Chamber 아님 (v4.2 오류 정정) |
| **C7** | Step 번호 | 1,4,5,6,7 — **Step 4가 메인 플라즈마** |
| **C24** | Chamber | 실데이터는 1종 — **가상 챔버는 시뮬레이터가 부여** |
| **C33** | **RF time** (RF 누적 시간 — 멘토 확인 v4.5) | 리셋 = PM 이벤트, PM Cycle 식별 기준 |
| **C42** | Step 4 안정화 플래그 | 1=점화 과도(첫 9초), 0=정착 — **Window 축의 기준** |
| **C41** | Step 내 경과 시간(초) | = C10 − C39 |
| **C65** | Target (Y) | Defect Test. **실시간 스트림에 포함 안 됨** |

### 핵심 센서 (판정·발표용 명칭)

| C코드 | 물리적 의미 (데이터 사전 v3) | 발표용 이름 | SPC 대상 |
|-------|--------------------------|-----------|---------|
| **C1** | RF Power 설정값 ✅확정 | RF_Power_Set | 설정값 — 참고용 |
| **C31** | RF 출력 실측 (Vdc와 -0.978 동행, 단위 미상) | RF_Forward | ✅ |
| **C32** | RF Reflected (디지털) ✅확정 | RF_Reflect | ✅ |
| **C61** | RF 음(-)측 피크 전압 후보 (~~Reflected 아날로그~~ 기각) | RF_Vneg | ✅ |
| **C62** | RF 전극 전압 (Vpp 계열) ✅확정 | RF_Vpp | ✅ |
| **C11** | **DC Self-Bias 전압 (Vdc)** ✅확정 (~~압력~~ 기각) | DC_Bias | ✅ ★핵심 |
| **C12** | Step 단위 갱신 Vdc 기준값 | DC_Bias_Ref | 참고용 |
| **C17 / C9** | 히터·척 온도 / 동일 열 거동 쌍 | Chamber_Temp / Temp_Aux | ✅ |
| **C15 / C16** | Gas Flow A 실측 / Gas B 변동신호(실측) | Gas_A / Gas_B_Actual | ✅ |
| **C48** | Main Gas Flow **설정값** (~~실측~~ 반전 정정) | Gas_B_Set | 설정값 |
| **C4 / C5** | 가스 Setpoint A/B ✅확정 (recipe·step 함수) | Gas_Set_A/B | 설정값 |
| **C57 / C58** | He Backside 제어/압력 후보 (~~챔버 압력~~ 기각) | He_Valve / He_Pressure | ✅ |
| **C18 / C27 / C54 / C56** | 매칭 과도편차 ✅ / 잔류편차 / Match 축 위치 | Match_* | C18·C27 과도 Window / **C54·C56 과도 Window (2026-07-12 재정정 — B raw-std 오류 발견: wafer-mean 기준 정착 480 vs 과도 148, 정착 ±3σ 광폭·타 step dead. 7/10 정착 이동 번복·PM 승인)** |
| **C25** | 베이스라인 드리프트 지표 (노후도 보조) | Baseline_Drift | 참고용 |
| **C59/C60** | 2채널 교대 판독 (상호배타) — `active=where(C59>1000,C59,C60)` + 채널 플래그로 재구성 | DualCh_Value | 재구성 후 |
| **C63** | 미상 (step별 운전점 계단 + 상승 드리프트) | Aux_63 | ✅ |
| **C50** | Step4 종료 이벤트 카운트 (Endpoint 후보) | EndEvent | 참고용 |

### Drop (모델 Input 제외 — 20개 + 중복 4개)

- 전체 NULL(8): C2, C13, C26, C37, C43, C47, C53, C55
- 상수(12): C3, C8, C14, C19, C21, C24, C28, C29, C30, C44, C45, C51
- 중복 → 기준키만 사용: C36(=C7), C35(=C34), C38(=C64), C40(=C10)

---

## Kafka 토픽 구성 (6개 + 초안 1개)

```
fdc.raw           ← 시뮬레이터(PM/PO) 발행 · A, B, GW(대시보드 표시 전용) 구독  [is_qual 필드 추가 — v4.4]
fdc.prediction    ← 팀원 A 발행 · B, Dashboard, A-sink(DB 적재 — #37) 구독
fdc.alert         ← 팀원 B 발행 (단일 경보 채널) · C(통합 Agent), PM(Incident 그룹핑) 구독
fdc.correction    ← C(권고) / 승인워크플로(적용) 발행 · B(limit 한계 갱신), 시뮬레이터(recipe 적용), Dashboard 구독   [v4.5: correction_type=limit|recipe]
fdc.agent         ← 승인 워크플로(PM 인프라 + C의 Supervisor) 발행 · Dashboard 구독
fdc.mlops         ← 팀원 A 발행 (CT 트리거·결과)
fdc.actual        ← 시뮬레이터 발행 (label_delay 경과 후) · A, A-sink(actual_c65 UPDATE) 구독 (Model R2R bias·CT① 채점)   [v4.6 초안 — A 소비 구현 개시(#37 sink), 발행측(시뮬) 구현 시 최종화]
```

### Consumer Group 규칙 (4인 체제)

```
팀원 A: consumer-group-prediction   → fdc.raw + fdc.actual(v4.6 초안 — Model R2R·CT 채점용) + fdc.agent(QualVerdictConfirmed만 — is_post_loud_pm·bias 리셋, v4.6)
팀원 A(sink): consumer-group-db-sink → fdc.prediction + fdc.actual — wafer_predictions UPSERT 적재 (모델 consumer 와 분리 프로세스, DB 장애 격리 — #37 등재, 2026-07-23)
팀원 B: consumer-group-spc          → fdc.raw + fdc.prediction + fdc.correction(limit만 처리) + fdc.agent(QualVerdictConfirmed + ChamberRequalified — 가한계 Phase 전환 / verify 30장 경계·Y-임계 1회 write. §8-C, 2026-07-22 추가)
시뮬레이터: consumer-group-simulator → fdc.correction(recipe만 처리 — 승인된 튜닝을 챔버 setpoint에 반영, v4.5)
팀원 C: consumer-group-agent        → fdc.alert  (통합 Agent Service 1개 — 내부에서 tool 3종 병렬 실행, v4.5)
PM/PO:  consumer-group-incident     → fdc.alert  (Incident 그룹핑 백엔드)
Dashboard(GW): consumer-group-dashboard → fdc.prediction  (읽기 전용 링버퍼 — S1 실배선 P5-4. 무커밋·earliest 재생: 재기동 시 토픽 재생 후 최근 N만 유지. 스키마 소비만 — 필드 변경 없음, 2026-07-22 등재)
Dashboard(GW): consumer-group-dashboard-raw → fdc.raw  (읽기 전용 링버퍼 — S1 센서 실곡선 W6-①. wafer 단위 settled 집계 → 현행 관리선 σ 환산(대표 스텝 **고정** 규칙: PREFER 4 → 없으면 최소 스텝. wafer마다 재선택 안 함 — 스텝 혼합 방지. 대표 스텝 표본 없으면 sig 생략·eng only). 무커밋·latest: raw는 row 물량이 커서 재생 없이 접속 이후만 소비 — 재기동 시 이력 리셋(대시보드 최근 창 특성). 스키마 소비만 — 필드 변경 없음, 2026-07-27 등재)
```

> v4.2의 "C와 D가 다른 Consumer Group" 규칙은 폐기 — 통합 Agent Service가 한 번 수신해 내부에서 **논리적 Agent(tool) 3종(Recipe·실력치·정비 — v4.5)**을 병렬 실행한다 (헌법 1-2의 병렬성은 서비스 내부에서 보장. ~~2종~~은 v4.4 잔재).

---

## 1. 🏭 [시뮬레이터 → A, B (+GW 표시 전용)] 원천 센서 데이터 — `fdc.raw`

- 전송 단위: Row(3초 샘플) 1건 / 키: `chamber_id` *(2026-07-21 변경 — 구 wafer_id. 챔버=파티션=순서 보장: backlog 소비 시 파티션 인터리빙으로 순서 역전 → Nelson 정상 wafer 65% 드롭 실측(B). Incident 그룹핑 축과 일치, 소비자 A·B 리뷰)*

```json
{
  "wafer_id": "C64_1",
  "lot_id": "C20_1",
  "slot_no": 24,
  "chamber_id": "SIM_CH_3",
  "recipe_id": "C6_0",
  "step": 4,
  "seq_in_step": 2,
  "elapsed_in_step": 3.0,
  "stabilization_flag": 1,
  "pm_count": 24,
  "is_qual": false,
  "timestamp": "2026-07-13T10:00:00.000Z",
  "sensors": { "C1": 118.0, "C11": -335.0, "C62": 1809.0, "...": "..." }
}
```

> ⚠️ `chamber_id`는 시뮬레이터가 부여하는 **가상 챔버**(SIM_CH_1~4, v1.3). `is_qual=true`는 QUAL 모드 wafer (시뮬레이터 스펙 3절). C65는 이 스트림에 없음 — 실측은 `fdc.actual`(1-B, label_delay 지연)로만 도착.
> **wafer_id 접미사 규칙 *(P3-1, 2026-07-07)***: 멀티챔버 복제 시 중복 방지를 위해 원본 wafer_id에 챔버 접미사가 붙는다 — 예: `C64_516_CH_3`. 원본 번호가 필요하면 `_CH_` 앞부분을 취할 것 (소비자 A·B 파싱 주의).
> **변경 금지 필드**: wafer_id, chamber_id, step, timestamp (헌법 2-1)

## 1-B. 🧾 [시뮬레이터 → A] 실측 C65 지연 피드백 — `fdc.actual` *(v4.6 초안 — 오늘(7/7) 회의의 Model R2R 확정 + 소비자 A 리뷰 후 최종화)*

- 전송 단위: wafer 1건 / 키: `wafer_id` / DB: **`wafer_predictions` UPDATE** (`actual_c65`·`measured_at` — 별도 테이블 신설 취소, 2026-07-07) / 발행 시점: 해당 wafer 처리 후 **label_delay** 경과 시 — E6 비율 정의: `PM_cycle_wafers × (2개월/PM주기)` ≈ 13,900 wafer 상당 (231/일×60일 — `config/params.yaml`, 2026-07-08 처리율 정정)

```json
{
  "wafer_id": "C64_1",
  "lot_id": "C20_1",
  "chamber_id": "SIM_CH_3",
  "actual_c65": 1234,
  "processed_at": "2026-07-13T10:00:00.000Z",
  "measured_at": "2026-09-11T09:00:00.000Z",
  "pm_count": 24,
  "label_delay_wafers": 13900
}
```

> **설계 근거**: fail bit(C65)는 fab out(WT) 후에만 확보 — 실시간 스트림(`fdc.raw`)에 C65 미포함 원칙은 유지하고, 지연 도착만 이 채널로 모사한다. 용도는 ① A의 **Model R2R** rolling residual 갱신 (`ct_type='ct0_bias'`, `ct_decisions` 기록, 상한 = config C7), ② **CT① 재학습** 채점·학습 라벨.
> ⚠️ **누수 가드 (헌법 1-3)**: `actual_c65`를 예측 Feature로 사용 금지 — bias 보정·채점·재학습 라벨로만 사용. 도착 시점에 이미 처리 완료된 과거 wafer의 라벨이므로 시간 순서상 누수 없음.
> **변경 금지 필드**: wafer_id, actual_c65, measured_at

## 2. 🤖 [A → B, Dashboard] 예측 결과 — `fdc.prediction`

- 전송 단위: Wafer 완료 시 / 키: `wafer_id` / DB: `wafer_predictions`

```json
{
  "wafer_id": "C64_1",
  "chamber_id": "SIM_CH_3",
  "predicted_c65": 715.2,
  "drift_score": 0.85,
  "anomaly_score": 0.12,
  "shap_top3": [
    {"sensor": "C11", "name": "DC_Bias", "contribution": 0.58},
    {"sensor": "C62", "name": "RF_Vpp", "contribution": 0.27},
    {"sensor": "C17", "name": "Chamber_Temp", "contribution": 0.15}
  ],
  "spc_flags": [ {"sensor": "C11", "rule": "N3"} ],
  "is_qual": false,
  "model_version": "lean85_20260720_163040_initial",
  "low_confidence": 0,
  "timestamp": "2026-07-13T10:00:10.000Z"
}
```

> **`spc_flags`는 SHAP과 독립 채널** — SHAP 순위에 룰 개입 금지 (헌법 3-3). 변경 금지 필드: wafer_id, predicted_c65, drift_score, shap_top3

> **`drift_score`·`anomaly_score` 산출 (2026-07-24 실값 전환 — A3-3)**: `LEAN85_AE_MODE=live` 시 AE 번들(`models/anomaly_ae/ae_v1` · z16_rev3_seg1/calib_v1)의 실추론값으로 발행한다. `anomaly_score` = `ae_score` [0,1] (**0.2 = Qual/알람 참조 임계** — `qual.pass_ae_max`·`ct.ae_anomaly_threshold`와 동일값). `drift_score` = `ae_drift_score` [0,1] (per-chamber EWMA · 0.2 알람선 정규화). ⚠ **1단계는 스키마 불변·의미 변경**(더미 난수 → 실분포) — 소비자 B·Dashboard 공지 필수. AE 미가동/실패 시 더미 난수 폴백(안전망 — 파이프라인 생존, 헌법 6-2). 확장필드(`ae_raw`·`ae_top_channels`·`ae_model_version`·`ae_calib_version`·`transient_context`)는 2단계 — 계약 §2-2 승인 후 `AE_PUBLISH_EXT=1`로만 발행.

#### 신규 필드 (2026-07-23 추가 — 헌법 2-2, 소비자 B·Dashboard 리뷰 대상)

| 필드 | 타입 | 발행 조건 | 사유 |
|---|---|---|---|
| `model_version` | string | **항상** | 예측 출처 추적. 값 = lean-85 재학습 stamp 폴더명(`lean85_<stamp>_<tag>`) = 모델 버전 단위(헌법 4-1). 더미 폴백 시 `"dummy"` — 실모델 예측과 구분해야 채점·Model R2R에서 오염되지 않음. `wafer_predictions` 적재 시 함께 저장 |
| `low_confidence` | int (0/1) | **`LEAN85_PUBLISH_LOW_CONFIDENCE=1`일 때만** (기본 0 = 미발행) | 요란 PM 직후 레짐-온셋 구간(`params.yaml` `lean85.onset_days`) 예측의 신뢰도 저하 표시. **참고용 신호이며 판정 근거 아님** — B의 SPC 판정·알람 로직 변경 불필요 |

> **하위 호환**: 두 필드 모두 **추가**이며 기존 필드의 이름 변경·삭제 없음(헌법 2-2). `low_confidence`는 소비자 승인 전까지 env 플래그로 **발행 차단**되어 있어 기존 소비자에 영향 없음 — 승인 후 플래그를 1로 전환한다.
> **변경 금지 필드에는 미포함** — 신규 필드이므로 소비자 승인 후 재평가.
> `lot_id`·`recipe_id`는 `wafer_id` 종속이라 이벤트에 싣지 않고 wafer 마스터 조인으로 해석한다(정규화 — 2026-07-23 A 결정).

## 3. 🚨 [B → C, PM] SPC 경보 — `fdc.alert` (단일 경보 채널)

- 전송 단위: 위반 즉시 / 키: `chamber_id` / DB: `spc_violations`

```json
{
  "alert_id": "ALERT-20260713-001",
  "timestamp": "2026-07-13T10:05:00.000Z",
  "chamber_id": "SIM_CH_3",
  "violations": [
    {
      "rule_id": "N3",
      "sensor": "C11",
      "sensor_name": "DC_Bias",
      "window": "settled",
      "severity": "WARNING",
      "description": "6 points continuously increasing",
      "current_value": -302.0,
      "limit_version": "v1",
      "control_limit_upper": -280.0,
      "control_limit_lower": -340.0
    }
  ],
  "tttm": {
    "reference": "fleet_median",
    "score": 2.3,
    "top_gap_sensor": "C11",
    "gap_pct": 4.1,
    "reference_suspect": false
  },
  "context_score": 72,
  "suspect_window": { "start_wafer": "C64_9981", "end_wafer": "C64_1", "basis": "N3 추세 시작점 소급", "member_wafers": ["C64_9981","C64_9983","C64_9990","C64_1"] },
  "prediction_context": { "wafer_id": "C64_1", "predicted_c65": 715.2, "anomaly_score": 0.31, "shap_top3": ["C11","C62","C17"], "spc_flags": [{"sensor":"C11","rule":"N3"}] }
}
```

- `violations[].window`: `"transient"`(C42=1) / `"settled"` — **Window 축** (v4.4)
- `tttm.reference_suspect=true`: 다수 챔버 동시 이탈 → 참조/공통 원인 의심 (역방향 룰)
- Context Score 구간·Agent 가동 조건(< 31 미가동)은 v4.2와 동일
- **변경 금지 필드**: wafer_id, chamber_id, rule_id, severity, context_score

> **additive 2건 등재 (2026-07-29 — B 요청 `B4-1_계약필드_반영요청_C_v1` · 소비자 C 수용)**
> 둘 다 **optional**이라 미발행 시에도 기존 소비자는 그대로 동작한다 (§2-2 하위호환).
>
> | 필드 | 타입 | 규격 |
> |---|---|---|
> | `suspect_window.member_wafers` | `list[str]` (optional) | 구간 내 **실재** wafer 목록 — **끝점 포함 · 여러 위반 창의 합집합 · dedup · wafer 번호(=시간) 오름차순**. 번호를 연번 전개한 값이 **아니다**(실데이터 결손률 62.4%). Nelson 엔진이 위반 판정에 실제로 쓴 룰 창의 레코드 목록이다. |
> | `prediction_context.anomaly_score` | `float` (optional) | **[0,1]** — A `ae_score` 를 ECDF 캘리브레이션한 값. **`0.2` = VAL P98.5 = Qual 임계**로 `qual.pass_ae_max`·`ct.ae_anomaly_threshold` 와 **동일 눈금**이라 config 임계와 직접 비교가 성립한다. B9 원문의 `3×기준`(`spc.crazy_wafer.anomaly_score_multiplier`)과는 **다른 축**이므로 3.0 과 비교하지 않는다. |
>
> **소비자(C) 동작**: `member_wafers` 는 wafer별 처분 대상 목록의 **1순위 출처**(미도착 시 A 예측 ∩ 구간 → 끝점 폴백). `anomaly_score` 는 **값의 유무가 아니라 임계 비교**로 "이중 확인 동반"을 판정한다(`spc.crazy_wafer.anomaly_score_min`). ⚠️ **그 하한은 현재 미확정이라 config 미등재** — 확정 전까지 SCRAP 을 내지 않는다(fail-safe, 합의안 B9-a).

## 4. 🧩 [PM 백엔드] Incident 그룹핑 — DB `incidents`

`fdc.alert`를 구독해 같은 `chamber_id` + 겹치는 시간창의 알람을 **Incident 1건**으로 병합. 승인 요청은 Incident당 1건 (헌법 1-4). LangGraph `thread_id` = `incident_id`.

```json
{ "incident_id": "INC-20260713-SIMCH3-001", "chamber_id": "SIM_CH_3", "alert_ids": ["ALERT-...-001","ALERT-...-002"], "lifecycle": "analyzing", "claimed_by": null, "reopen_count": 0 }
```

> **멤버십 저장 (P4-3, 2026-07-13)**: 알람↔Incident 편입은 `incident_alerts`(신규 테이블 — **정본**)에 기록. `spc_violations.incident_id`는 B 엔진 가동 후 옵션 스탬프(정본 아님). 병합축은 dev에서 **시간**(params `incident.merge_gap_sec`) — mock `timestamp`=wall-clock이라 wafer-gap(B5) literal 불가, 실물 정합은 params 주석. 채번 `INC-<YYYYMMDD>-<CHAMBER>-<SEQ>`, 구현 `src/orchestrator/incident_grouper.py`(PM 소유). 오프셋 at-least-once(수동 커밋) + `alert_id` UNIQUE로 idempotent.

### 4-A. Lifecycle 전이 정본 (P6-1, 2026-07-28 — 전이 주체 명문화)

| 전이 | 주체 | 시점 |
|---|---|---|
| (생성)→`open` | 그루퍼 | 신규 incident 생성 (모든 alert — 크기 1·저점수 포함) |
| `open`→`analyzing` | 승인 그래프 | merge_reports 진입 (리포트 수합 시작) |
| `analyzing`→`pending` | 승인 그래프 | 게이트 `interrupt()` = PENDING 오픈 (Incident당 동시 1건 — 헌법 1-4) |
| `pending`→`actioned` | 승인 그래프 | approve/modify 판정 커밋 (원자 — approval_records와 단일 트랜잭션) |
| `actioned`→`verifying` | 승인 그래프 | `fdc.correction` 발행 직후 = 효과 관측 창 시작 (actioned는 순간 상태·감사 기록은 유지) |
| `verifying`→`reopened` | 그루퍼 | 관측 창 내 같은 챔버 알람 재병합 = 재발 (B6 — reopen_count++) |
| `verifying`→`closed` | 그루퍼 sweep | `incident.verify_close_sec` 무재발 경과 시 자동 종결 (PM 결정 2026-07-28 — 시간 기반, B 30장 관측 이벤트 연동은 후속) |
| `pending`→`analyzing`/`closed` | 승인 그래프 | reject (재분석/종료 = 엔지니어 선택) |
| `pending`→`reopened` | 승인 그래프 | escalate (근거 패키지 + reopen_count++) |

**pending 타임아웃 = 표시만** (PM 결정 2026-07-28): `incident.pending_timeout_sec` 초과 시 `/approvals/pending` 응답에 `is_aged=true` 동봉 — 자동 전이·자동 escalate 없음 (헌법 1-1 HITL: 결정은 항상 사람).

### 4-B. incident_type + B9 crazy 라우팅 (P6-1, 2026-07-28)

- **`incidents.incident_type`** (신규 컬럼 — 3-2 ALTER ADD): `NULL`=일반 SPC 사건 / **`crazy_spot`**=B9 crazy 1장 격리 건 / `regime_transition`=요란 PM 전환 건(BL1 — Qual 경로 작업 시 기입). S3(조사 큐)·S6(처분 화면) 분기와 Scorecard 채점 소스.
- **B9 마커 라우팅**: `violations[]`에 `rule_id="B9"`(합성 마커 — §3, Nelson 룰 아님·`sensor="C65"`는 종류 마커라 **control_limits 조회 금지**)가 있으면 그루퍼가 ⓐ 신규 생성 시 `incident_type='crazy_spot'` (기존 incident 병합 시엔 기존 type 유지) ⓑ 처분 **잠정 행 자동 INSERT** (아래 상태 전이 모델). 멱등: 같은 (wafer_id, incident_id) 재전달 시 skip.
- **"1장=HOLD·연속=R2R" 성립 구조** (기획서 v4.5 라우팅 룰): 그루퍼는 모든 alert에 incident를 만들므로(크기 1로 태어나 병합으로 성장) 스팟도 incident_id를 자연 확보 — `wafer_dispositions.incident_id`·`approval_records.incident_id` NOT NULL과 승인 상태머신(thread_id=incident_id)을 그대로 재사용한다 (nullable 완화안 반려, PM 2026-07-28). 2장째 crazy가 병합 창 안에 오면 같은 incident로 병합 = 연속 경로 자연 승격.

**wafer 처분 행 상태 전이 모델 (P6-1 커밋2, 2026-07-28 — incident lifecycle과 대칭)**: `wafer_dispositions` 행은 **잠정 → 확정** 두 상태를 가지며, 작성 주체·컬럼 역할이 분리된다.

| 상태 | 작성 주체·시점 | 채우는 컬럼 | 비우는 컬럼 |
|---|---|---|---|
| **잠정** | 그루퍼 — B9 alert 수신 즉시 (자동 보호, 승인 전) | `status='HOLD'` · `hold_reason`(격리 사유+B9 arm 수치 코드 인용) · `system_recommendation='SCRAP'`(판정 트리 STEP4 코드 판정 후보) | `recommendation_basis`·`decided_*` — **확정 몫** |
| **확정** | 승인 게이트 — manual 승인 resume 시 Brief `per_wafer[]` 순회 (§6) | `status`=장별 판정 · `system_recommendation`·`recommendation_basis`(C 코드 조립 정형 문구 — 정본) · `decided_by`·`decided_at` | — |

- 전이 규칙 = **`finalize_dispositions`**: 행 있으면(잠정 선행) **UPDATE**, 없으면(비-B9 경로 — N3 추세 incident의 처분 등) 확정 상태로 **INSERT**. 멱등(같은 확정값 재기입 무해 — resume 재시도 안전). **두 작성자가 같은 컬럼을 경쟁하지 않는다** — grouper는 `hold_reason`만, 승인은 `recommendation_basis`만.
- SCRAP/RELEASE **확정은 항상 사람**(승인 게이트 경유 — 헌법 1-1). 잠정 HOLD는 물리 조치가 아닌 보호 기록. DB 스키마 무변경(테이블 이미 wafer당 1행 grain).
- **표시 규약 (C 소비자 리뷰 확인 2 — PM 채택 2026-07-29)**: 잠정/확정은 `decided_at IS NULL`로 구분한다. 잠정 행의 `system_recommendation`은 "STEP 4 **후보** 마커"지 판정이 아니다 — 최종 판정은 예측값 비교(STEP 2)를 거쳐 갈릴 수 있다(예: predicted_c65 ≤ 임계면 RELEASE). 표시 계층(S6)은 미확정 행을 **후보 표기**(예: 'SCRAP 후보' + 잠정 배지)로 렌더한다.

## 5. 🔧 [C 통합 Agent → Supervisor 노드] 병렬 리포트 3종 *(v4.5 / 2026-07-16 슬림화 — 스키마 정본 일원화, C 요청)*

- 전달: DB `recipe_corrections`(옵션①), `limit_corrections`(옵션②), `agent_reports`(옵션③ 및 통합) 적재 → 그래프 내 수합 / `fdc.correction`에 권고 로깅
- **스키마 정본 = `docs/Agent_프롬프트_라이브러리_v1.md`** — 옵션① Recipe Tuning은 라이브러리 §1, 옵션② 실력치 재설정은 §2, 옵션③ 정비는 §3의 "출력 스키마(guided_json)"가 유일한 필드 정의다 (소유 C). 본 절에 있던 구 JSON 예시 2건은 정본과 불일치(중첩 `recipe_tuning` 구조 · `report_id`에 CHAMBER 누락 · `hypothesis` enum 축소 등)로 **삭제** (2026-07-16, C 요청 — 이중 유지보수 방지). 이후 리포트 필드 변경은 라이브러리 PR로만 하며, §2-2 스키마 변경 규칙(소비자 리뷰 승인)을 동일 적용한다.
- 계약이 강제하는 **불변 요건** (라이브러리가 바뀌어도 유지):
  - 공통 필수 키: `report_id` · `incident_id` · `hypothesis` · `confidence` · `rag_evidence[]`
  - `report_id` = 6-4 업무 ID 포맷 **`<PREFIX>-<YYYYMMDD>-<CHAMBER>-<SEQ>`** (옵션① `RCP` / ② `LIM` / ③ `MNT`)
  - 수치의 출처: 옵션①은 **B5-4 Recipe 정량 API**, 옵션②는 **B 실력치 재산정 API** 산출값을 그대로 사용 — C가 수치를 재계산·수정하는 것 금지 ('정량은 B, 근거는 C' RnR 경계)
  - 옵션③ 계보: 구 v4.4 "옵션②"에서 번호 이동, v4.2의 5절 포맷 계승 (`alert_id` → `incident_id` 치환, `hypothesis: "true_fault"`)

## 6. 📑 [Supervisor(C 로직) → 승인 게이트 → Dashboard] 통합 Brief — `fdc.agent`

- DB: `agent_reports` / 트리거: **리포트 3종(recipe·limit·manual) 수합 완료 시** Supervisor 노드 실행 → `interrupt()` = PENDING *(v4.5 정정 — 구 "두 리포트"는 v4.4 잔재)*

```json
{
  "report_id": "SUP-20260713-001",
  "incident_id": "INC-20260713-SIMCH3-001",
  "context_score": 72,
  "suspected_root_causes": ["PM 직후 정상 상태 이동 (C33 리셋 12 wafer 전)"],
  "parallel_options": {
    "limit_option": { "report_id": "LIM-...", "action": "C11 실력치 +4.1% 재설정", "feasibility": "HIGH (다운타임 없음)", "confidence": 0.88 },
    "manual_option": { "report_id": "MNT-...", "action": "Focus Ring 검사", "feasibility": "LOW (8h 정지)", "confidence": 0.79 }
  },
  "supervisor_recommendation": {
    "decision_frame": "4지선다",
    "selected": "limit_option",
    "reason": "PM 직후 + 과거 정상 이동 사례 일치, 진성 열화 증거 부족",
    "confidence": 0.88
  },
  "wafer_disposition": {
    "held_wafers": ["C64_995", "C64_1001"],
    "recommendation": "SCRAP",
    "reason": "HOLD 2장 중 1장 예측 초과 — 스크랩 검토, 나머지 해제 권고",
    "per_wafer": [
      {"wafer_id": "C64_995",  "recommendation": "RELEASE", "predicted_c65": 701.3,
       "reason": "predicted_c65 701.3 ≤ B9 임계 1572 — 품질 근거 없음"},
      {"wafer_id": "C64_1001", "recommendation": "SCRAP", "predicted_c65": 1650.0, "anomaly_score": 0.83,
       "reason": "predicted_c65 1650 > B9 임계 1572 · anomaly 0.83 ≥ 임계 0.5 동반 — 이중 확인 충족(1장 spot)"}
    ]
  },
  "approval_status": "PENDING"
}
```

> **`per_wafer` (2026-07-28 등재 — C 요청·PM 승인, 헌법 2-2 추가만·기존 3필드 불변)**: wafer별 개별 판정 목록 — 판정 트리(기획서 §4-3 정본) STEP 3·4가 "초과 **장수**"로 갈리므로 장별 판정이 구조적으로 필요 (crazy 1장=스크랩 / 여러 장=R2R). **top-level `recommendation`은 `per_wafer` 중 최중 판정(SCRAP>HOLD>RELEASE)을 코드가 파생**한 요약(파생 주체 = C `apply_disposition` 한 곳 — 어긋남 방지)이고, `per_wafer[].reason`은 **코드가 조립하는 정형 문구**(수치 인용 — 감사 추적, LLM 무관). top-level `reason`만 LLM 서술. 승인 시 게이트가 `per_wafer`를 순회해 처분 행을 **잠정→확정 전이**한다 (§4-B 상태 전이 모델 — wafer당 1행, DB 스키마 무변경). `predicted_c65`·`anomaly_score`는 대응 컬럼 없이 정형 문구에 인용(집계 쿼리 필요 시 ALTER는 3-2 허용 범위, 현 범위 밖). 미지원 소비자는 무시 가능(default `[]`). **정형 문구 규약 (C 소비자 리뷰 2026-07-29 반영)**: SCRAP reason **형식**은 계약 고정 — `predicted_c65 {값} > B9 임계 {P99} · anomaly {값} ≥ 임계 {anomaly_score_min} 동반 — 이중 확인 충족(1장 spot)`. **임계 숫자는 config 현행값 인용**(계약이 숫자를 고정하지 않음 — 코드가 조립 시 반영). anomaly '동반'은 값 유무가 아니라 **임계 비교**다 — 유무 판정이면 anomaly 0.01(정상)도 동반이 되어 SCRAP 과잉 발동 (C 지적 승인).

- 승인 액션: `POST /incidents/{id}/decision` `{action: approve|modify|reject|escalate, option, modified_value?(modify), reason(reject 필수), reanalyze?(reject 전용: true→analyzing 재분석 / false→closed 종료 — 엔지니어 선택, 자동 루프가드 없음)}` → LangGraph `Command(resume)`
- 승인 시 → **`fdc.correction`에 CorrectionApplied 발행** (`correction_type` 포함): limit이면 **B가 한계 즉시 갱신**, recipe면 **시뮬레이터가 setpoint 반영 후 효과 검증 개시** (v4.5)
- **변경 금지 필드** (`fdc.correction`): incident_id, correction_type, sensor, limit_version, effective_from (헌법 2-1)
- **추가 필드 (2026-07-21 — B 요청·소비자 B 리뷰, 헌법 2-2 추가만)**: limit형 `correction_id` (= `limit_corrections` PK — B `apply_approved`가 적용 행을 집는 참조 키) · recipe형 `recipe_correction_id` (대칭, `recipe_corrections` PK). **채번 주체 = B 엔진(RecalcProposal)** — C 리포트·승인 워크플로는 값 승계만 (LLM 생성·재채번 금지, 헌법 6-4). 포맷 = `LIM-`/`RCP-<YYYYMMDD>-<CHAMBER>-<SEQ>`

**Brief·리포트 확장 필드 *(v4.6 추가 2026-07-11 — 프롬프트 라이브러리 v1과 동시 정의, P4-6 리뷰 일괄)***: 리포트 3종(§5)에 `report_id`(recipe는 `RCP-` — 6-4 정합)·`rationale`·`escalate_reason`·`evidence_cards`·`uncertainty`, Brief(§6)에 `supervisor_recommendation.verdict`(enum: equipment_fault/process_shift/baseline_aging/escalate)·`evidence[]`(정확히 3)·`counter_evidence`(정확히 1)·`parallel_options.*.rejected_because` — **전부 추가만(기존 필드 불변, 하위 호환)**. 스키마 단일 소스 = `docs/Agent_프롬프트_라이브러리_v1.md` §1~§5 (소유 C). 소비자 = Dashboard(S4 렌더).

**CorrectionApplied 예시 — `correction_type='recipe'`** *(2026-07-10 추가 — 시뮬레이터 구독부(P5-3 선행) 구현과 동시 명문화. limit형은 sensor·limit_version 사용, recipe형은 parameter_id·delta 사용 — 미사용 필드는 null 유지(이름 삭제 금지)):*

```json
{
  "incident_id": "INC-20260713-SIMCH3-001",
  "correction_type": "recipe",
  "recipe_correction_id": "RCP-20260713-SIMCH3-001",
  "chamber_id": "SIM_CH_3",
  "recipe_id": "C6_0",
  "step": 4,
  "parameter_id": "C1",
  "value_current": 118.0,
  "value_proposed": 116.5,
  "delta_pct": -1.3,
  "sensor": null,
  "limit_version": null,
  "effective_from": "2026-07-13T11:00:00.000Z",
  "approved_by": "engineer_01"
}
```

> **modify(수정 승인) 정본 규칙 (2026-07-23 — B5-1 수정승인 필드규칙 스펙 안ⓐ, PM 승인)**: 엔지니어 수정값의 **적용 정본은 `limit_corrections.center_modified / ucl_modified / lcl_modified`**다. 승인 워크플로가 이 컬럼들을 fdc.correction **발행 전에 커밋** 기입한다(순서 규약 — 뒤집히면 B가 원안을 적용하는 레이스). B `apply_approved`는 `COALESCE(수정값, 원안 *_after)`로 읽으며 원안은 불변(감사: AI 원안 vs 엔지니어 보정 병존). `value_proposed`는 **표시·감사용 정보성 필드**로, B는 적용에 사용하지 않는다. 구조 가드 실패 시 `limit_corrections.status='APPLY_FAILED'`(미적용·대시보드 노출·재입력 유도). recipe형 수정값의 DB 반영은 B5-4 후속.
> **APPLY_FAILED 재처리 (P6-1, 2026-07-28 — B5-1 스펙 §5-3 규약의 오케스트레이터 구현)**: 엔지니어 재입력 시 게이트웨이 `POST /corrections/{correction_id}/retry`가 [`*_modified` 갱신 + `status→PROPOSED` 되돌림 + `approval_records` MODIFIED 감사 행]을 단일 트랜잭션으로 처리한 뒤 **fdc.correction을 재발행**한다 — 재발행 페이로드는 본 절 형태 + `retry_of: "APPLY_FAILED"`(신규 정보성 필드 — 소비자 무시 가능). B는 재발행분을 받아 `apply_approved` 재실행(PROPOSED+`*_modified` 재검증 — B 코드 무변경, 통과=APPROVED_APPLIED / 재실패=다시 APPLY_FAILED 루프). 상태 전이 소유: `APPLY_FAILED→PROPOSED`·재발행=**오케스트레이터** / `PROPOSED→APPROVED_APPLIED`·`→APPLY_FAILED`=**B**.


> 시뮬레이터 적용 규칙 (v4.5): (chamber×recipe×step×parameter) 스코프로 setpoint 이동 — `value_current/proposed` 있으면 절대 delta, 없으면 `delta_pct` 배율. **|delta_pct| > D6(±3%)는 수신 측에서도 거부** (무승인 초과 방어선 이중화). 적용 이력은 sim_events 기록 → Scorecard "튜닝 후 분포 정상화" 채점.

## 7. 🔄 [A → 워크플로] CT 트리거·결과 — `fdc.mlops`

v4.2 포맷 유지 + 추가: `ct_type: "ct1_lgbm" | "ct2_ae"`, CT①은 `champion_challenger_result` 필드(승격/탈락), CT②는 `qual_id` 연동 (승인 후에만 실행 — 헌법 3-3).

## 8. 🧪 Qual 판정 데이터 (A 취합 → S7 화면)

```json
{
  "qual_id": "QUAL-20260713-SIMCH3-001",
  "chamber_id": "SIM_CH_3",
  "wafers": ["Q1","Q2","Q3","Q4","Q5"],
  "metrics": {
    "ae_anomaly_mean": 0.14,
    "tttm_gap_pct": 0.7,
    "nelson_violations": 0,
    "c65_within_normal": true
  },
  "thresholds": { "ae": 0.2, "tttm_pct": 1.0, "nelson": 0, "c65": "P95" },
  "proposed_verdict": "PASS",
  "approval_status": "PENDING"
}
```

승인 → CT②(AE 재학습) + 실력치 재산정 + Qual 스냅샷 저장(`qual_snapshots` — TTTM 절대 비교 참조) → `ChamberRequalified`.

### 8-B. QualVerdictConfirmed 이벤트 — 레짐 스위치의 단일 소스 *(v4.6 추가 2026-07-10 — 소비자 A·B 리뷰 대기, P4-6 일괄)*

S7 판정(조용/요란)이 엔지니어 승인으로 확정되는 순간, 승인 워크플로가 **`fdc.agent`에 발행**:

```json
{
  "event_type": "QualVerdictConfirmed",
  "qual_id": "QUAL-20260713-SIMCH3-001",
  "chamber_id": "SIM_CH_3",
  "verdict": "loud",
  "incident_id": "INC-20260713-SIMCH3-001",
  "pm_count": 25,
  "confirmed_at": "2026-07-13T11:00:00.000Z",
  "approved_by": "engineer_01"
}
```

- `verdict`: `"loud"`(요란) / `"quiet"`(조용). `incident_id`: 요란 시 레짐 전환 Incident(신규 결정 10), 조용이면 null
- **소비 3곳**: **A** = `is_post_loud_pm` 갱신(gain 1·2위 피처 합 77% — BL5)·Model R2R **bias=0 리셋·이전 라벨 차단**(신규 결정 5) / **B** = 가한계 Phase 0→1 진입·TTTM 유예·median 제외(신규 결정 3·8) / **Dashboard** = S7 상태
- 필터 관례: `fdc.agent`의 타 메시지(Brief)는 `event_type`으로 skip — `fdc.correction`의 type 필터와 동일 패턴
- **부트스트랩·재시작 복구 = `quals` 테이블 조회** (이벤트 유실 대비 멱등 — 헌법 6-2). 신규 토픽·기존 필드 변경 없음(추가만 — 하위 호환)
  - ⚠ **갭 인정 (2026-07-22, B 지적)**: 현 `quals`는 판정 후보(PASS/FAIL)만 보유 — **확정 verdict의 영속 소스가 없음**. P6-1에서 `quals`에 `confirmed_verdict`·`confirmed_at`·`approved_by` 컬럼 추가(ALTER — 헌법 3-2 허용, PM 소유)로 복구 원칙을 실체화한다. 그 전까지 verdict의 유일 소스 = 본 이벤트.

### 8-C. ChamberRequalified 이벤트 — 재인증 완료 경계 *(2026-07-22 신설 — B6-3-c 요청·PM 확정. §8-A 말미 "→ ChamberRequalified"의 스키마 구체화)*

**발행 시점 (권위 정의)**: R9(신규 기준선 수립) 승인 resume에서 **firm corrections(`fdc.correction`, 그룹별 여러 건)의 발행이 모두 완료된 직후, 마지막에 1회** — regime_transition Incident 종결(신규 결정 10: 종결 = Phase 2 + R9 완료)과 동시. 토픽 = **`fdc.agent`**.

```json
{
  "event_type": "ChamberRequalified",
  "incident_id": "INC-20260713-SIMCH3-001",
  "chamber_id": "SIM_CH_3",
  "qual_id": "QUAL-20260713-SIMCH3-001",
  "pm_count": 25,
  "corrections_applied": ["LIM-20260713-SIMCH3-002", "LIM-20260713-SIMCH3-003"],
  "limit_version": "v4",
  "requalified_at": "2026-07-13T18:30:00.000Z",
  "approved_by": "engineer_01"
}
```

- **멱등 키 = `incident_id`** — Incident당 정확히 1회 발행, 소비자는 재수신 시 skip
- `requalified_at` = **verify 창(firm 적용 후 30장 — B6)의 카운트 시작 경계이자 Y-임계 1회 write의 권위 신호**
- `corrections_applied` = 함께 적용된 firm correction ID 목록 (B 채번 승계값 — 수신 측 크로스체크용)
- 소비: **B**(verify 경계·`y_thresholds` write) · **Dashboard**(S7 복귀 표시·F8 진행바 종결) · **A — CT² 오케스트레이터**(자동 생성 트리거 — §8-E, 2026-07-29) · *(후속·선택)* 시뮬레이터(QUAL→RUN 게이팅 — 시뮬 스펙 §93. 현 시뮬은 대기 없이 재개하므로 데모 영향 없음)
- **발행 구현 = P6-1 (7/28, orchestrator — PM)**. 그 전 소비자 배선 테스트는 콘솔 프로듀서 수동 발행으로 (개발 가이드 1 참조)

### 8-D. R9(신규 기준선 수립) 승인 페이로드 — 정본 규약 *(P6-1 신설 2026-07-28 — 구 "잠정안" 확정. 이 절이 명문 정본)*

**역할 경계 (확정)**: **조립 = orchestrator(PM)** · **데이터 정본 = B `limit_corrections` PROPOSED 패키지** · **C 무관** (R9는 Qual→Phase 2 재수립 경로 — RAG 근거 불요, 수치는 전부 B 엔진 산출. 헌법 1-2의 alert 채널·6-4 채번 승계 원칙과 정합).

- **정본 데이터**: 대상 챔버의 `limit_corrections` `status='PROPOSED'` 행 전체(그룹별 여러 건 — B `record_proposed` 적재분). orchestrator는 **조회·수합·표시만** 하며 수치 재계산 금지 ("정량은 B"). `correction_id`는 B 채번 승계 (6-4 — 재채번 금지).
- **승인 단위**: 챔버 재수립 1회 = 승인 요청 1건 (그룹별 개별 승인 아님). `thread_id` = 해당 regime_transition `incident_id` — **순차 승인 규약**(헌법 1-4 해석 명문화 2026-07-08: 동시 pending 1건, 복귀 승인→R9→CT② 순차).
- **페이로드 형태** (S7 카드 렌더 소스):

```json
{
  "request_type": "requalify",
  "incident_id": "INC-20260713-SIMCH3-001",
  "chamber_id": "SIM_CH_3",
  "qual_id": "QUAL-20260713-SIMCH3-001",
  "corrections": [
    { "correction_id": "LIM-20260713-SIMCH3-002", "sensor_id": "C11", "step": 4,
      "center_before": 115.2, "center_after": 118.9, "ucl_after": 125.1, "lcl_after": 112.7,
      "calc_window_n": 812, "settle_converged": true }
  ],
  "settle_converged": true,
  "approval_status": "PENDING"
}
```

- **`settle_converged` 경고 규약** (#53 연동): 패키지 대표값 = 행들의 AND. **`false`(상한 폴백 — 미수렴)면 승인 화면(S7)에 경고 배지 필수** — "정착 미수렴 상태의 재수립 제안, 승인 검토 주의" (B 로그와 동일 문구 계열). `null`=비-재수립 경로(해당 없음).
- **승인 후**: resume이 firm corrections를 `fdc.correction`으로 그룹별 발행 → 전부 완료 후 **`ChamberRequalified` 1회**(§8-C) → B가 firm apply + verify 경계 + Y-임계 write. 거부 시 PROPOSED 유지(재검토) 또는 폐기 = 엔지니어 선택 (reject 규약 준용).

### 8-E. CT²(AE) 배포 승인 — 모델 게이트 규약 *(2026-07-29 신설 — 헌법 3-3② 개정·1-4 파생 thread. 설계 정본 = `docs/CT2_배선_설계_v1.md`)*

- **분류**: Incident 알람 승인이 아니라 **모델 게이트 승인** — 종결(R9 완료)된 Incident의 후속. `approval_records`에 `request_type='ct2_deploy'` 적재 (incident_id 참조 = 감사 연결, 헌법 1-1).
- **thread**: LangGraph `thread_id = <incident_id>-CT2` (파생 — 본편 thread 무접촉·재invoke 불요, C 확인 2026-07-29). 그래프 = `src/orchestrator/ct2_deploy_approval.build_ct2_graph` (gate→promote/reject **2지선다, modify 불허**).
- **resume**: 기존 `POST /approvals/{incident_id}` 재사용 — gateway가 PENDING row의 `request_type`을 보고 ct2 그래프+파생 thread로 라우팅. `incidents.lifecycle`은 **무접촉** (종결 상태기계 보호 — P6-1).
- **promote 효과**: `control/ct2/promote_<incident>.json` 신호 드롭 → A consumer가 스캔 주기마다 감지해 **관리형 리로드** (AE 번들 재적재 = DriftTracker 리셋) + `ct_decisions` PROMOTED + `models/CHANGELOG.md` 기록. reject = challenger 보존·미배포.
- **생성 동의 (v1)**: R9 승인 실존 = 동의 승계. R9 페이로드(§8-D)에 `ct2_consent` 명시 필드 추가는 후속 (2-2 절차 — S7 표시 포함).


---

## 9. 🌐 게이트웨이 REST API (P6-1 신설 2026-07-28 — 전 엔드포인트 등재. 코드 정본 `src/gateway/main.py`·`predictions_router.py`)

> #54 리뷰 후속 합의: REST가 계약 문서에 0건이던 것을 본 절로 해소. **이후 라우트 추가·변경 시 본 표 동시 갱신** (헌법 4-3). 모든 응답 JSON. 프론트는 `/api` 프록시 경유(vite — `/api` 접두 제거).

| 메서드·경로 | 역할 | 비고 |
|---|---|---|
| GET `/health` | 게이트웨이 생존 확인 | 배선 실패에도 유지 |
| GET `/events` | SSE 푸시 (S0 상단바) | text/event-stream |
| GET `/approvals/pending` | 승인 대기 목록 (S3) | `age_sec`·`is_aged`(P6-1 에이징 — 표시만)·`incident_type` 동봉 |
| POST `/approvals/{incident_id}` | 결정 resume — approve/modify/reject/escalate | 계약 §6 4액션. 재개 불가 시 409 |
| POST `/corrections/{correction_id}/retry` | **APPLY_FAILED 재처리** (P6-1) | §6 재처리 각주 — `*_modified` 갱신+PROPOSED 되돌림+재발행 |
| GET `/predictions` · `/predictions/chambers/summary` · `/predictions/wafer/{wafer_id}` | 예측 이력·요약·단건 (DB 영속 — A4-1) | predictions_router (A) |
| GET `/predictions/recent` · `/predictions/stream` | 예측 실시간 링버퍼 + SSE (S1 — P5-4) | 인메모리 (재기동 리셋) |
| GET `/raw/recent` · `/raw/stream` | 센서 wafer 점 이력 + SSE (S1 실곡선 — W6-①) | σ 환산 동봉·재기동 리셋 |
| GET `/limits/active` | 현행 관리선 (F3 버전 칩) | is_active·settled |
| GET `/limits/corrections` | correction 이력 (F2 승인 마커) | 최신순 n≤50 |
| POST `/qual/verdict` | Qual 판정 확정 (S7) | QualVerdictConfirmed 발행 경로 |
| POST `/requalify/{incident_id}` | R9 재수립 승인 (S7) | §8-D 페이로드·§8-C 발행 규약 |
| GET `/simulator/scenarios` · `/status` · `/logs` | 시나리오 목록·상태·로그 (S11) | |
| POST `/simulator/scenarios/{sid}/run` · `/simulator/stop` | 시나리오 실행·정지 (S11 RUN) | 버튼=CLI 동일 (P6-3) |

---

## 💡 개발 가이드

1. 위 JSON을 더미 `.json`으로 저장해 병렬 개발 → 통합 시 Kafka 구독 한 줄 교체 (v4.2와 동일)
2. **스키마 변경 절차**: 필드 추가 = PR 사유 + 소비자 리뷰 / 이름 변경·삭제 금지 / 이 문서 동시 갱신 (헌법 2-2)
3. 매직 넘버 금지 — threshold류는 전부 `config/params.yaml` + `.env` (→ `docs/config_파라미터_합의안_v1.md`)
