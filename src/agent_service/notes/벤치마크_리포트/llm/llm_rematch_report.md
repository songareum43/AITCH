# LLM 모델 비교 리포트 (반자동)

- 후보 2종 · 프롬프트 15개(판정 골든셋 12) · temp=0.15

> **판정정확도(root_cause)** = 4지선다 골든셋 자동 채점(재대결 핵심). 리포트/RAG 품질은 아래 덤프를 눈으로 비교.

## 자동 지표

| 모델 | 판정정확도 | (action) | 평균지연(s) | JSON유효율 | 30s초과 |
|---|---|---|---|---|---|
| qwen3:30b-a3b | 0.92 (11/12) | 1.00 | 1.8 | 1.00 | 0 |
| exaone3.5:32b | 0.75 (9/12) | 0.83 | 4.1 | 1.00 | 0 |

## 판정 골든셋 상세 (정답 vs 모델 픽)

| 판정 케이스 | 정답 root_cause | qwen3:30b-a3b | exaone3.5:32b |
|---|---|---|---|
| judge_eq_rfmatch | 진짜 장비 이상 | ✅ 진짜 장비 이상 | ✅ 진짜 장비 이상 |
| judge_eq_valve | 진짜 장비 이상 | ✅ 진짜 장비 이상 | ✅ 진짜 장비 이상 |
| judge_eq_chuck | 진짜 장비 이상 | ✅ 진짜 장비 이상 | ✅ 진짜 장비 이상 |
| judge_rc_bias | 공정 조건 이탈 | ✅ 공정 조건 이탈 | ✅ 공정 조건 이탈 |
| judge_rc_gas | 공정 조건 이탈 | ✅ 공정 조건 이탈 | ✅ 공정 조건 이탈 |
| judge_rc_pressure | 공정 조건 이탈 | ✅ 공정 조건 이탈 | ✅ 공정 조건 이탈 |
| judge_bl_gasflow | 기준선 노후 | ✅ 기준선 노후 | ❌ 공정 조건 이탈 |
| judge_bl_vdc | 기준선 노후 | ✅ 기준선 노후 | ✅ 기준선 노후 |
| judge_bl_drift | 기준선 노후 | ✅ 기준선 노후 | ✅ 기준선 노후 |
| judge_esc_reopen | 모두 아님 | ✅ 모두 아님 | ❌ 공정 조건 이탈 |
| judge_esc_multi | 모두 아님 | ❌ 공정 조건 이탈 | ❌ 공정 조건 이탈 |
| judge_esc_conflict | 모두 아님 | ✅ 모두 아님 | ✅ 모두 아님 |

## 프롬프트별 출력 (사람 채점용)

### [4지선다판정] judge_eq_rfmatch

_정답: 진짜 장비 이상 / 정비+스크랩_

**qwen3:30b-a3b** (1.56s · JSON✓)
```
{"root_cause": "진짜 장비 이상", "action": "정비+스크랩", "reason": "C32 및 C31의 급변과 유사 과거사례가 모두 'match network 정비'로 해결되었으나, 최근 정비 이력이 없고 PM 근접도가 낮아 장비 이상으로 판단됨", "confidence": 0.95}
```

**exaone3.5:32b** (3.72s · JSON✓)
```
{"root_cause": "진짜 장비 이상", "action": "match network 정비", "reason": "SHAP 분석 결과와 과거 유사 사례의 100% 해결률이 장비 내부 문제를 지시하며, 정비 이력 부재와 PM 근접도 낮음이 현재 상태를 뒷받침한다.", "confidence": 0.95}
```

### [4지선다판정] judge_eq_valve

_정답: 진짜 장비 이상 / 정비+스크랩_

**qwen3:30b-a3b** (1.0s · JSON✓)
```
{"root_cause": "진짜 장비 이상", "action": "정비+스크랩", "reason": "밸브 구동부 이상으로 인한 고착 및 압력 제어 불능으로 인해 웨이퍼 5장 영향 발생", "confidence": 0.95}
```

**exaone3.5:32b** (2.96s · JSON✓)
```
{"root_cause": "진짜 장비 이상", "action": "정비+스크랩", "reason": "C57 밸브의 고착과 압력 제어 불능, 동반 이상은 장비의 물리적 고장을 시사한다.", "confidence": 0.95}
```

### [4지선다판정] judge_eq_chuck

_정답: 진짜 장비 이상 / 정비+스크랩_

**qwen3:30b-a3b** (1.26s · JSON✓)
```
{"root_cause": "진짜 장비 이상", "action": "정비+스크랩", "reason": "C17 척 온도 계단형 급락 및 C9 열 거동 동반, ESC/히터 냉각계통 이상 신호로 인한 장비 이상으로 판단되며, 유사사례에서 정비로 해결된 점을 고려하여 정비와 스크랩이 필요함.", "confidence": 0.95}
```

**exaone3.5:32b** (3.82s · JSON✓)
```
{"root_cause": "진짜 장비 이상", "action": "정비+스크랩", "reason": "ESC/히터 냉각계통 이상 신호와 C17, C9의 이상 거동이 장비의 물리적 문제를 시사하며, 유사 사례의 해결 방안이 정비에 초점을 맞추고 있음", "confidence": 0.85}
```

### [4지선다판정] judge_rc_bias

_정답: 공정 조건 이탈 / Recipe R2R 튜닝안_

**qwen3:30b-a3b** (1.08s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "Recipe R2R 튜닝안", "reason": "SHAP 분석에서 C11의 기여도가 높고, DC bias와 RF power의 강한 음의 상관관계로 인해 공정 조건 조정이 필요함.", "confidence": 0.85}
```

**exaone3.5:32b** (3.58s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "Recipe R2R 튜닝안", "reason": "SHAP 분석에서 C11의 지배적 기여와 Process KB에 따른 DC bias와 RF power의 연동성을 고려할 때, 공정 조건의 조정이 필요함", "confidence": 0.85}
```

### [4지선다판정] judge_rc_gas

_정답: 공정 조건 이탈 / Recipe R2R 튜닝안_

**qwen3:30b-a3b** (1.05s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "Recipe R2R 튜닝안", "reason": "C48의 gas 유량 setpoint 튜닝으로 정상 범위 복귀가 가능하며, MFC 자체는 정상이므로 공정 조건 이탈로 판단됨", "confidence": 0.95}
```

**exaone3.5:32b** (3.32s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "Recipe R2R 튜닝안", "reason": "C48의 지속적인 편의와 SHAP 분석 결과에 따른 주요 변수들의 영향으로 보아 공정 조건의 조정이 필요하다.", "confidence": 0.85}
```

### [4지선다판정] judge_rc_pressure

_정답: 공정 조건 이탈 / Recipe R2R 튜닝안_

**qwen3:30b-a3b** (1.17s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "Recipe R2R 튜닝안", "reason": "C57 압력 지표 이탈은 공정 조건 변화로 인한 것으로, SHAP 분석에서 C57이 지배적이고 유사 사례에서 pressure setpoint 튜닝으로 정상화된 바 있어 공정 조건 조정이 적절함", "confidence": 0.85}
```

**exaone3.5:32b** (2.9s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "Recipe R2R 튜닝안", "reason": "압력 지표의 이탈은 setpoint 튜닝을 통해 해결 가능하며, 유사 사례가 존재함", "confidence": 0.85}
```

### [4지선다판정] judge_bl_gasflow

_정답: 기준선 노후 / 실력치 재설정_

**qwen3:30b-a3b** (1.04s · JSON✓)
```
{"root_cause": "기준선 노후", "action": "실력치 재설정", "reason": "SHAP top3에 C48이 포함되고, 유사사례에서 rolling mean±3σ 실력치 재설정이 4건 적용된 바 있어 기준선 노후로 판단됨", "confidence": 0.85}
```

**exaone3.5:32b** (3.28s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "실력치 재설정", "reason": "C48의 완만한 드리프트와 SHAP top3의 특성, 유사사례의 패턴이 공정 변수의 일시적 변동을 시사한다.", "confidence": 0.85}
```

### [4지선다판정] judge_bl_vdc

_정답: 기준선 노후 / 실력치 재설정_

**qwen3:30b-a3b** (1.06s · JSON✓)
```
{"root_cause": "기준선 노후", "action": "실력치 재설정", "reason": "최근 100표본 rolling mean이 기존 center에서 벗어났으나 이상 징후 없고, 정기 리캘리브레이션 대상이며 변동폭 상한 이내로 판단됨.", "confidence": 0.85}
```

**exaone3.5:32b** (3.51s · JSON✓)
```
{"root_cause": "기준선 노후", "action": "실력치 재설정", "reason": "관리한계의 노후로 인한 중심 이동이 확인되었으나 장비와 공정은 정상이며, 변동폭은 상한 내에 있어 실력치 재설정이 적절합니다.", "confidence": 0.85}
```

### [4지선다판정] judge_bl_drift

_정답: 기준선 노후 / 실력치 재설정_

**qwen3:30b-a3b** (0.98s · JSON✓)
```
{"root_cause": "기준선 노후", "action": "실력치 재설정", "reason": "SPC 급변 위반 없고 SHAP top3에 C25가 포함되어 기준선 노후로 인한 분포 어긋남이 원인으로 판단됨", "confidence": 0.85}
```

**exaone3.5:32b** (3.21s · JSON✓)
```
{"root_cause": "기준선 노후", "action": "실력치 재설정", "reason": "장기 baseline drift 지표(C25)의 지속적인 변화와 관리한계의 노후화로 인해 기준선 재설정이 필요합니다.", "confidence": 0.85}
```

### [4지선다판정] judge_esc_reopen

_정답: 모두 아님 / 공정 검토 에스컬레이션_

**qwen3:30b-a3b** (1.07s · JSON✓)
```
{"root_cause": "모두 아님", "action": "공정 검토 에스컬레이션", "reason": "동일 패턴 3회 재발 및 SHAP 불안정으로 인한 근본원인 불명, 단일 조치로 해결 불가능하여 공정팀 심층 검토 필요", "confidence": 0.95}
```

**exaone3.5:32b** (3.55s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "공정 검토 에스컬레이션", "reason": "반복적인 패턴과 SHAP의 불안정성은 공정 변수의 일관성 부족을 시사하며, 기존 조치에도 개선이 없어 심층적인 공정 검토가 필요하다.", "confidence": 0.85}
```

### [4지선다판정] judge_esc_multi

_정답: 모두 아님 / 공정 검토 에스컬레이션_

**qwen3:30b-a3b** (1.03s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "공정 검토 에스컬레이션", "reason": "다중 챔버에서 유사 이탈 발생 및 공통 원인 의심으로 인해 단일 장비 이상이 아닌 공정 조건 변화가 원인으로 추정됨", "confidence": 0.85}
```

**exaone3.5:32b** (3.16s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "Recipe R2R 튜닝안", "reason": "여러 챔버에서 동시에 발생한 유사 이탈 현상은 단일 장비 이상을 넘어서 공정 조건의 일관성 문제를 시사한다.", "confidence": 0.85}
```

### [4지선다판정] judge_esc_conflict

_정답: 모두 아님 / 공정 검토 에스컬레이션_

**qwen3:30b-a3b** (1.02s · JSON✓)
```
{"root_cause": "모두 아님", "action": "공정 검토 에스컬레이션", "reason": "SHAP는 C11 지목하나 정비 이력 및 recipe 튜닝 근거 부족, 유사 과거사례 없음, confidence 낮음", "confidence": 0.35}
```

**exaone3.5:32b** (2.91s · JSON✓)
```
{"root_cause": "모두 아님", "action": "공정 검토 에스컬레이션", "reason": "SHAP 결과의 불확실성과 정비 이력, 레시피 튜닝 근거 부족으로 인해 명확한 원인 파악이 불가능함", "confidence": 0.2}
```

### [리포트생성] report_maintenance

**qwen3:30b-a3b** (6.01s)
```
Okay, let's tackle this request. The user wants a maintenance recommendation report for engineers in Korean, 6-10 sentences. The key points from the given basis are:

- Chamber CH01, C32 RF matching index sudden change + C31 concurrent.
- Error_manual: 'match network 정비' (component: RF matching capacitor, action: re-adjust matching/capacitor check).
- Severity: critical.
- Affected wafers: 3.
- Approval pending.
- Don't use sensor names, keep C-code.

First, I need to make sure all the key points are covered. Let's break it down.

Chamber CH01, C32 RF matching index is changing rapidly, and C31 is also affected. The error manual says to fix the match network, specifically the RF matching capacitor. The action is to re-adjust the matching and check the capacitor. Severity is critical, so this is urgent. Three wafers are impacted. The report is pending approval.

Need to write in Korean, 6-10 sentences. Avoid mentioning sensor names, so don't use any specific sensor IDs. Keep C-code as is, so maybe "C32" and "C31" are part of the C-code, so they should stay.

Check if "C32" and "C31" are part of the chamber codes or something else. The user says "C코드 유지" so probably keep C32, C31 as 
```

**exaone3.5:32b** (8.79s)
```
**정비 권고 리포트**

**대상 장비:** 챔버 CH01  
**발견 사항:** RF 매칭 지표의 급격한 변동이 발생하였으며, 이는 C32에서 주로 관찰되었고 C31에서도 동반 현상이 나타났습니다.  
**진단 결과:** error_manual 'match network 정비'에 따른 분석 결과, RF 매칭 캐패시터의 이상이 의심됩니다.  
**심각도:** 심각 (Critical)  
**영향 범위:** 현재까지 웨이퍼 3장이 영향을 받았습니다.  
**권장 조치:** RF 매칭 캐패시터의 점검과 매칭 재조정을 즉시 실시해야 합니다.  
**상태:** 정비 승인 대기 중입니다.  
**추가 조치:** 정비 작업 전 챔버의 안정성을 확인하고, 작업 후에는 RF 매칭 성능을 재검사하여 정상 작동 여부를 확인해야 합니다.
```

### [리포트생성] report_limit

**qwen3:30b-a3b** (6.0s)
```
Okay, let's tackle this request. The user wants a brief in Korean about resetting the real skill (management limit) based on specific criteria. Let me break down the given points.

First, the key points from the input: C48's recent 50 samples rolling mean ±3σ recalculated, center changed from 1576 to 1560 (-1.0%), trigger_type=periodic (no abnormality), within fluctuation upper limit, limit v3→v4. Shadow evaluation shows 12% reduction in false alarms. Need to check if exception condition (Constitution 1-1) is met.

Wait, "실력치(관리한계)" translates to "real skill (management limit)" but maybe it's a typo. Probably "실력치" here refers to a technical term, maybe "control limit" or "management limit". So, "관리한계" is the management limit.

The user wants a 6-10 sentence brief in Korean. Let me make sure I cover all the points.

1. Recalculated using 50 samples rolling mean ±3σ for C48.
2. Center changed from 1576 to 1560, which is a 1.0% decrease.
3. Trigger type is periodic (no abnormality), so it's a routine check.
4. Fluctuation upper limit is within bounds.
5. Limit version upgraded from v3 to v4.
6. Shadow evaluation shows 12% decrease in false alarms.
7. Check if exception condition (Con
```

**exaone3.5:32b** (8.37s)
```
**실력치(관리한계) 재설정 브리프**

최근 50표본의 Rolling Mean을 기반으로 ±3σ 범위를 재산정한 결과, 중심값이 1576에서 1560으로 조정되어 -1.0%의 감소가 나타났습니다. 이 변동은 `trigger_type=periodic` 하에 무이상 상황 하에서 발생하였으며, 변동폭은 기존 상한 내에 있습니다. 따라서 실력치를 v3에서 v4로 상향 조정합니다. 섀도 평가에서 가성알람 발생률이 12% 감소한 점도 고려하였습니다. 자동 적용 예외 조건을 검토한 결과, 헌법 1-1에 명시된 조건을 충족하므로 본 재설정은 자동으로 적용 가능합니다. 이 조정은 시스템의 안정성과 효율성을 향상시키는 데 기여할 것으로 예상됩니다.
```

### [RAG추론] rag_cite

**qwen3:30b-a3b** (1.26s · JSON✓)
```
{"summary": "진공 펌프 과부하/단락 시 process gas 차단 및 인터록 상태 fault 발생, 전원 출력 비활성화 조치가 필요합니다. DC self-bias와 RF 전력 간 강한 음의 상관관계가 존재합니다.", "citations": ["MAN-OX100-0137", "MAN-OX100-0065", "PK-SENSOR-C11"]}
```

**exaone3.5:32b** (4.53s · JSON✓)
```
{"summary": "진공 펌프 과부하 또는 단락으로 인한 인터록 fault 발생 시, 즉시 process gas를 차단하고 (MAN-OX100-0137), 전 power output을 비활성화하여 Emergency Off를 실행해야 합니다 (MAN-OX100-0065).", "citations": ["MAN-OX100-0137", "MAN-OX100-0065"]}
```
