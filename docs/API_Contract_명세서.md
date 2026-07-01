# 능동형 제조 AI 플랫폼 v4 — 시스템 간 데이터 통신 규약 (API & Event Contract)

**버전**: v4.2 (병렬 Agent + Supervisor 아키텍처 반영)
**목적**: 팀원 A, B, C, D가 각자의 코드가 완성되기를 기다리지 않고, 이 문서에 정의된 JSON 포맷만 믿고 즉시 병렬 개발을 시작할 수 있도록 합니다.

---

## 0. 컬럼 매핑 테이블 (C코드 → 물리적 의미)

실제 CSV는 `C1~C65`로 익명화되어 있습니다. 코드에서는 C코드를 그대로 사용하되, **발표 및 리포트에서는 아래 의미 있는 이름을 사용**합니다.

### 핵심 식별자

| C코드 | 물리적 의미 | 비고 |
|-------|-----------|------|
| **C64** | Wafer ID | 11,939개 고유 웨이퍼 |
| **C6** | Recipe ID | C6_0, C6_1 (2종) |
| **C7** | Process Step 번호 | 1, 4, 5, 6, 7 (**Step 4가 메인 플라즈마 공정**) |
| **C14** | Equipment ID | 현 데이터는 C14_0 (1종) |
| **C33** | PM 경과 카운터 | PM 후 누적 사용 횟수 (1~74) |
| **C65** | Target (Y값) | Defect Test 후 측정되는 불량 수치. **실시간 스트림에 포함 안 됨** |

### 핵심 센서 (Output Parameter — SPC/R2R 대상)

| C코드 | 물리적 의미 | 발표용 이름 | SPC 대상 |
|-------|-----------|-----------|---------|
| **C1** | RF Power 설정값 (W) | RF_Power | ✅ |
| **C31** | RF Forward Power 실측 (W) | RF_Forward | ✅ |
| **C32** | RF Reflected Power (정수) | RF_Reflect | ✅ |
| **C61** | RF Reflected Power (아날로그) | RF_Reflect_Analog | ✅ |
| **C62** | RF Vpp (Peak-to-Peak 전압) | RF_Vpp | ✅ |
| **C63** | RF Load Impedance (Ω) | RF_Impedance | ✅ |
| **C25** | DC Self-Bias 전압 (V) | DC_Bias | ✅ |
| **C11** | 챔버 내부 압력 | Chamber_Pressure | ✅ |
| **C17** | 챔버 온도 (°C) | Chamber_Temp | ✅ |
| **C48** | Main Gas Flow 실측 (sccm) | Gas_Flow_Actual | ✅ |
| **C57** | Throttle Valve 개도 (%) | Throttle_Position | ✅ |

### 제거 대상 (모델 Input에서 Drop)

전체 NULL(8개): C2, C13, C26, C37, C43, C47, C53, C55
단일 상수(6개): C3, C8, C19, C44, C45, C51
단일 ID(4개): C14, C24, C28, C29
그 외 상수(2개): C21, C30

---

## Kafka 토픽 구성 (6개)

```
fdc.raw           ← PM/PO 시뮬레이터가 발행
fdc.prediction    ← 팀원 A가 발행
fdc.alert         ← 팀원 B가 발행 (단일 토픽, C와 D가 동시 구독)
fdc.r2r           ← 팀원 C가 발행
fdc.agent         ← PM/PO Supervisor Agent가 발행
fdc.mlops         ← 팀원 A가 발행 (재학습 트리거)
```

> **핵심**: `fdc.alert`를 팀원 C와 D가 **서로 다른 Consumer Group**으로 동시에 구독합니다. 같은 Group을 쓰면 한쪽만 받으니 주의!

---

## 1. 🏭 [PM/PO → 팀원 A, B] 원천 센서 데이터

* **토픽**: `fdc.raw`
* **전송 단위**: **Row(Step) 1건씩** (현업 Fab과 동일)
* **키(Key)**: `wafer_id` (같은 Wafer의 Step이 같은 파티션에 순서대로 도착)
* **발행 주체**: PM/PO 시뮬레이터 (`kafka_producer.py`)

```json
{
  "wafer_id": "C64_1",
  "chamber_id": "C6_0",
  "equipment_id": "C14_0",
  "recipe_id": "C6_0",
  "step": 4,
  "pm_count": 24,
  "timestamp": "2026-07-01T10:00:00.000Z",
  "sensors": {
    "C1": 118.0,
    "C9": 60.481,
    "C11": -1.0,
    "C12": -345.0,
    "C17": 188.0,
    "C25": -0.062,
    "C31": 0.0,
    "C32": 0.0,
    "C48": 0.0,
    "C49": -12.0,
    "C50": 0.0,
    "C52": 19.0,
    "C54": 0.0,
    "C56": 0.0,
    "C57": 11.0,
    "C58": 11.99,
    "C59": 24.0,
    "C60": 785198.0,
    "C61": -248.0,
    "C62": -3664.0,
    "C63": 201.0
  }
}
```

> **주의**: `C65`(Defect Test 결과)는 Fab-out 후 별도 측정이므로 `fdc.raw`에 **포함하지 않음**. 모델 재학습(CT Loop) 시에만 DB에 배치로 적재합니다.

---

## 2. 🤖 [팀원 A → 팀원 B, 대시보드] 예측 결과

* **토픽**: `fdc.prediction`
* **전송 단위**: Wafer 1장 완료 시 (Step 전체를 모아 Feature 추출 후 예측)
* **키(Key)**: `wafer_id`
* **DB 테이블**: `wafer_predictions`

```json
{
  "wafer_id": "C64_1",
  "chamber_id": "C6_0",
  "equipment_id": "C14_0",
  "predicted_c65": 715.2,
  "drift_score": 0.85,
  "anomaly_score": 0.12,
  "shap_top3": [
    {"sensor": "C62", "name": "RF_Vpp", "contribution": 0.58},
    {"sensor": "C11", "name": "Chamber_Pressure", "contribution": 0.27},
    {"sensor": "C17", "name": "Chamber_Temp", "contribution": 0.15}
  ],
  "timestamp": "2026-07-01T10:00:10.000Z"
}
```

---

## 3. 🚨 [팀원 B → 팀원 C & D 동시] SPC 경보 + Context Score

* **토픽**: `fdc.alert` **(단일 토픽, C와 D가 병렬 수신)**
* **전송 단위**: 이상 감지 시 즉시
* **키(Key)**: `chamber_id`
* **DB 테이블**: `spc_violations`

```json
{
  "alert_id": "ALERT-20260701-001",
  "timestamp": "2026-07-01T10:05:00.000Z",
  "chamber_id": "C6_0",
  "equipment_id": "C14_0",

  "violations": [
    {
      "rule_id": "N3",
      "sensor": "C62",
      "sensor_name": "RF_Vpp",
      "severity": "WARNING",
      "description": "6 points continuously increasing",
      "current_value": -3580.0,
      "control_limit_upper": -3500.0,
      "control_limit_lower": -3800.0
    }
  ],

  "tttm": {
    "reference_chamber": "C6_1",
    "score": 2.3,
    "top_gap_sensor": "C62",
    "gap_pct": 4.1
  },

  "context_score": 72,

  "prediction_context": {
    "wafer_id": "C64_1",
    "predicted_c65": 715.2,
    "shap_top3": ["C62", "C11", "C17"]
  }
}
```

### Context Score 해석 기준

| 구간 | 의미 | Supervisor 추천 경향 |
|------|------|---------------------|
| **0 ~ 30** | 정상 범위 | 모니터링만 (Agent 미가동) |
| **31 ~ 60** | 주의 (Minor) | R2R 보정 추천 확률 ↑ |
| **61 ~ 85** | 경고 (Major) | R2R 또는 정비 검토 필요 |
| **86 ~ 100** | 위험 (Critical) | 수동 정비 추천 확률 ↑ |

> **Context Score < 31이면 Agent를 가동하지 않습니다.** 불필요한 LLM API 호출을 줄이기 위함입니다.

---

## 4. 🔧 [팀원 C → Supervisor] R2R 보정 리포트

* **전달 방식**: DB `r2r_recommendations` 테이블에 적재 후 Supervisor가 폴링
* **토픽**: `fdc.r2r` (로깅 및 이력 보존용 발행)

```json
{
  "report_id": "R2R-20260701-001",
  "alert_id": "ALERT-20260701-001",
  "chamber_id": "C6_0",
  "timestamp": "2026-07-01T10:05:08.000Z",

  "r2r_analysis": {
    "target_param": "C1",
    "target_param_name": "RF_Power",
    "current_value": 118.0,
    "proposed_value": 113.9,
    "delta_pct": -3.5,
    "ewma_lambda": 0.3,
    "predicted_effect": "RF_Vpp scale gap 감소 및 C65 예측값 안정화"
  },

  "rag_evidence": [
    {
      "case_id": "CASE-2025-09-ETCH-014",
      "similarity": 0.91,
      "matched_conditions": "C62(RF_Vpp) Nelson N3, gap 3.8%",
      "action": "RF_Power -3.0%",
      "result": "C65 18.5% 감소, 성공",
      "source": "Historical Case DB"
    }
  ],

  "feasibility": "HIGH",
  "confidence": 0.88
}
```

---

## 5. 🛠️ [팀원 D → Supervisor] 수동 정비 리포트

* **전달 방식**: DB `agent_reports` 테이블에 적재 후 Supervisor가 폴링

```json
{
  "report_id": "MNT-20260701-001",
  "alert_id": "ALERT-20260701-001",
  "chamber_id": "C6_0",
  "timestamp": "2026-07-01T10:05:12.000Z",

  "maintenance_analysis": {
    "suspected_cause": "Focus Ring 마모에 따른 RF Vpp 점진적 상승",
    "recommended_action": "Focus Ring 육안 검사 및 교체 검토",
    "estimated_downtime_hours": 8
  },

  "rag_evidence": [
    {
      "manual_id": "MAN-ETCH-004",
      "section": "3.2 Focus Ring Replacement",
      "similarity": 0.85,
      "matched_symptom": "RF_Vpp 점진적 상승 + Nelson N3",
      "resolution": "Focus Ring 교체 후 RF Vpp 정상 복귀",
      "source": "Error Manual DB"
    }
  ],

  "feasibility": "LOW (장비 정지 필요)",
  "confidence": 0.79
}
```

---

## 6. 📑 [PM/PO Supervisor → 대시보드] 최종 통합 리포트

* **토픽**: `fdc.agent`
* **DB 테이블**: `agent_reports`
* **트리거**: 팀원 C와 D의 리포트가 **둘 다 DB에 도착한 후** Supervisor Agent가 합쳐서 생성

```json
{
  "report_id": "SUP-20260701-001",
  "alert_id": "ALERT-20260701-001",
  "chamber_id": "C6_0",
  "timestamp": "2026-07-01T10:05:15.000Z",

  "context_score": 72,
  "suspected_root_causes": [
    "RF Vpp drift (Focus Ring 마모 가능성)",
    "PM 경과 카운터 68/74 — PM 임박"
  ],

  "parallel_options": {
    "r2r_option": {
      "report_id": "R2R-20260701-001",
      "action": "RF Power -3.5% (118W → 113.9W)",
      "evidence_count": 1,
      "top_evidence": "CASE-2025-09: 유사 패턴에서 C65 18.5% 감소",
      "feasibility": "HIGH",
      "confidence": 0.88
    },
    "manual_option": {
      "report_id": "MNT-20260701-001",
      "action": "Focus Ring 검사 및 교체 검토",
      "evidence_count": 1,
      "top_evidence": "MAN-ETCH-004: Focus Ring 교체 후 RF Vpp 정상 복귀",
      "feasibility": "LOW (장비 정지 필요)",
      "confidence": 0.79
    }
  },

  "supervisor_recommendation": {
    "selected_option": "r2r_option",
    "reason": "Context Score 72 (경고 구간). TTTM gap 4.1%는 과거 R2R 보정 성공 사례와 일치. 장비 정지 없이 보정 가능하므로 R2R 우선 시도를 권고.",
    "confidence": 0.88
  },

  "approval_status": "PENDING",
  "approved_by": null,
  "rejection_reason": null
}
```

---

## 7. 🔄 [팀원 A → PM/PO] 재학습 트리거

* **토픽**: `fdc.mlops`

```json
{
  "trigger_id": "CT-20260701-001",
  "timestamp": "2026-07-01T12:00:00.000Z",
  "trigger_reason": "drift_threshold_exceeded",
  "drift_score": 0.92,
  "current_model_version": "lgbm_v1.0",
  "recommended_action": "retrain_with_recent_500_wafers"
}
```

---

## 💡 팀원별 개발 가이드

### 개발 순서
1. 위 JSON 포맷을 `.json` 파일로 저장하여 **더미 데이터**로 사용
2. 본인의 비즈니스 로직이 더미 데이터로 정상 동작하도록 개발
3. 통합 테스트(7주차)에서 더미 파일 → Kafka 토픽으로 한 줄만 교체

### Consumer Group 규칙 (중요!)
```
팀원 A: consumer-group-prediction     → fdc.raw 구독
팀원 B: consumer-group-spc            → fdc.raw + fdc.prediction 구독
팀원 C: consumer-group-r2r-agent      → fdc.alert 구독
팀원 D: consumer-group-manual-agent   → fdc.alert 구독
PM/PO:  consumer-group-supervisor     → fdc.r2r + fdc.agent 구독 (DB 폴링도 병행)
```

> C와 D는 **반드시 다른 Consumer Group**을 사용해야 같은 `fdc.alert` 메시지를 둘 다 받을 수 있습니다.
