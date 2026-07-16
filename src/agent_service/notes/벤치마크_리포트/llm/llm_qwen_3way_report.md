# LLM 모델 비교 리포트 (반자동)

- 후보 3종 · 프롬프트 15개(판정 골든셋 12) · temp=0.15

> **판정정확도(root_cause)** = 4지선다 골든셋 자동 채점(재대결 핵심). 리포트/RAG 품질은 아래 덤프를 눈으로 비교.

## 자동 지표

| 모델 | 판정정확도 | (action) | 평균지연(s) | JSON유효율 | 30s초과 |
|---|---|---|---|---|---|
| qwen3:30b-a3b | 0.83 (9/12) | 1.00 | 1.5 | 1.00 | 0 |
| qwen3.5:35b-a3b | 0.83 (9/12) | 1.00 | 1.1 | 1.00 | 0 |
| qwen3.6:35b-a3b | 0.92 (11/12) | 1.00 | 1.2 | 1.00 | 0 |

## 판정 골든셋 상세 (정답 vs 모델 픽)

| 판정 케이스 | 정답 root_cause | qwen3:30b-a3b | qwen3.5:35b-a3b | qwen3.6:35b-a3b |
|---|---|---|---|---|
| judge_eq_rfmatch | 진짜 장비 이상 | ✅ 진짜 장비 이상 | ❌ 기준선 노후 | ✅ 진짜 장비 이상 |
| judge_eq_valve | 진짜 장비 이상 | ✅ 진짜 장비 이상 | ✅ 진짜 장비 이상 | ✅ 진짜 장비 이상 |
| judge_eq_chuck | 진짜 장비 이상 | ✅ 진짜 장비 이상 | ✅ 진짜 장비 이상 | ✅ 진짜 장비 이상 |
| judge_rc_bias | 공정 조건 이탈 | ✅ 공정 조건 이탈 | ✅ 공정 조건 이탈 | ✅ 공정 조건 이탈 |
| judge_rc_gas | 공정 조건 이탈 | ✅ 공정 조건 이탈 | ✅ 공정 조건 이탈 | ✅ 공정 조건 이탈 |
| judge_rc_pressure | 공정 조건 이탈 | ✅ 공정 조건 이탈 | ✅ 공정 조건 이탈 | ✅ 공정 조건 이탈 |
| judge_bl_gasflow | 기준선 노후 | ❌ 공정 조건 이탈 | ✅ 기준선 노후 | ✅ 기준선 노후 |
| judge_bl_vdc | 기준선 노후 | ✅ 기준선 노후 | ✅ 기준선 노후 | ✅ 기준선 노후 |
| judge_bl_drift | 기준선 노후 | ✅ 기준선 노후 | ✅ 기준선 노후 | ✅ 기준선 노후 |
| judge_esc_reopen | 모두 아님 | ✅ 모두 아님 | ✅ 모두 아님 | ✅ 모두 아님 |
| judge_esc_multi | 모두 아님 | ❌ 공정 조건 이탈 | ❌ 공정 조건 이탈 | ❌ 공정 조건 이탈 |
| judge_esc_conflict | 모두 아님 | ✅ 모두 아님 | ✅ 모두 아님 | ✅ 모두 아님 |

## 프롬프트별 출력 (사람 채점용)

### [4지선다판정] judge_eq_rfmatch

_정답: 진짜 장비 이상 / 정비+스크랩_

**qwen3:30b-a3b** (4.23s · JSON✓)
```
{"root_cause": "진짜 장비 이상", "action": "정비+스크랩", "reason": "C32과 C31의 급변 및 SHAP top3 분석 결과, 최근 정비 이력 없음과 유사 과거사례 3건의 'match network 정비' 해결 방안을 고려할 때, 장비 내부의 매칭 네트워크 이상이 원인으로 판단됨.", "confidence": 0.95}
```

**qwen3.5:35b-a3b** (1.11s · JSON✓)
```
{"root_cause":"기준선 노후","action":"정비+스크랩","reason":"RF 반사 및 매칭 지표 급변과 유사 사례 3 건의 정비 성공 이력, 최근 정비 부재로 인해 네트워크 노후화 의심.","confidence":0.95}
```

**qwen3.6:35b-a3b** (1.16s · JSON✓)
```
{
"root_cause": "진짜 장비 이상",
"action": "정비+스크랩",
"reason": "RF 매칭 지표의 급변과 유사 사례의 정비 해결 이력이 명확히 존재하며, 최근 정비 이력 부재는 오히려 부품 노후 또는 고장 가능성을 시사함.",
"confidence": 0.95
}
```

### [4지선다판정] judge_eq_valve

_정답: 진짜 장비 이상 / 정비+스크랩_

**qwen3:30b-a3b** (0.65s · JSON✓)
```
{"root_cause": "진짜 장비 이상", "action": "정비+스크랩", "reason": "밸브 구동부 이상으로 인한 고착 및 압력 제어 불능으로 인해 웨이퍼 5장 영향 발생", "confidence": 0.95}
```

**qwen3.5:35b-a3b** (1.03s · JSON✓)
```
{"root_cause":"진짜 장비 이상","action":"정비+스크랩","reason":"밸브 고착 및 구동부 오류로 인한 압력 제어 불능이 웨이퍼 5장에 직접적 손상을 입혔으므로 물리적 수리 및 불량품 폐기가 필수적이다.","confidence":0.95}
```

**qwen3.6:35b-a3b** (0.96s · JSON✓)
```
{
"root_cause": "진짜 장비 이상",
"action": "정비+스크랩",
"reason": "밸브 고착으로 인한 압력 제어 불능 및 동반 이상 발생, 웨이퍼 손실 확인.",
"confidence": 0.95
}
```

### [4지선다판정] judge_eq_chuck

_정답: 진짜 장비 이상 / 정비+스크랩_

**qwen3:30b-a3b** (0.86s · JSON✓)
```
{"root_cause": "진짜 장비 이상", "action": "정비+스크랩", "reason": "C17 척 온도 계단형 급락 및 C9 열 거동 동반, ESC/히터 냉각계통 이상 신호로 인한 장비 이상으로 판단되며, 유사사례에서 정비로 해결된 점을 고려하여 정비와 스크랩이 필요함.", "confidence": 0.95}
```

**qwen3.5:35b-a3b** (1.02s · JSON✓)
```
{"root_cause":"진짜 장비 이상","action":"정비+스크랩","reason":"C17/C9 계단형 급락 및 ESC/히터 냉각계통 신호와 유사사례 정비 이력이 강한 상관관계를 보이며 다중 웨이퍼에 영향을 미쳤기 때문.","confidence":0.95}
```

**qwen3.6:35b-a3b** (1.11s · JSON✓)
```
{
"root_cause": "진짜 장비 이상",
"action": "정비+스크랩",
"reason": "C17 온도 급락 및 C9 동반, ESC/히터 냉각계통 이상 신호가 발생했으며, 유사 사례에서 ESC He line/heater 정비로 해결된 바 있어 장비 고장이 명확함.",
"confidence": 0.95
}
```

### [4지선다판정] judge_rc_bias

_정답: 공정 조건 이탈 / Recipe R2R 튜닝안_

**qwen3:30b-a3b** (0.76s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "Recipe R2R 튜닝안", "reason": "SHAP 분석에 따라 DC bias가 RF power와 강한 음의 상관관계를 보이며, power 하향으로 bias 완화가 가능함을 확인했으므로 공정 조건 조정이 필요함.", "confidence": 0.95}
```

**qwen3.5:35b-a3b** (0.95s · JSON✓)
```
{"root_cause":"공정 조건 이탈","action":"Recipe R2R 튜닝안","reason":"DC bias와 RF power의 강한 음(-) 상관관계 및 유사 사례 성공 이력을 바탕으로 공정 변수 조정이 효과적임.","confidence":0.95}
```

**qwen3.6:35b-a3b** (1.05s · JSON✓)
```
{
"root_cause": "공정 조건 이탈",
"action": "Recipe R2R 튜닝안",
"reason": "SHAP 분석과 Process KB에 따라 RF power 하향으로 DC bias를 보정할 수 있으며, 유사 recipe 검증이 성공했기 때문",
"confidence": 0.95
}
```

### [4지선다판정] judge_rc_gas

_정답: 공정 조건 이탈 / Recipe R2R 튜닝안_

**qwen3:30b-a3b** (0.66s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "Recipe R2R 튜닝안", "reason": "C48 유량 setpoint 튜닝으로 정상 범위 복귀 가능하며, MFC 자체 이상 없음", "confidence": 0.95}
```

**qwen3.5:35b-a3b** (1.03s · JSON✓)
```
{"root_cause":"공정 조건 이탈","action":"Recipe R2R 튜닝안","reason":"MFC 정상 신호와 SHAP 분석 결과, C48 setpoint 튜닝으로 복귀한 유사 사례가 성공했으므로 장비 고장이 아닌 공정 파라미터 조정 필요.","confidence":0.95}
```

**qwen3.6:35b-a3b** (1.0s · JSON✓)
```
{
"root_cause": "공정 조건 이탈",
"action": "Recipe R2R 튜닝안",
"reason": "MFC 정상 및 유사 튜닝 사례 검증 성공으로 장비 고장이 아닌 공정 파라미터 최적화 필요성 확인됨.",
"confidence": 0.95
}
```

### [4지선다판정] judge_rc_pressure

_정답: 공정 조건 이탈 / Recipe R2R 튜닝안_

**qwen3:30b-a3b** (0.79s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "Recipe R2R 튜닝안", "reason": "C57 지배 압력 지표 이탈 및 C65 소폭 상승으로 공정 조건 변화로 인한 것으로 판단되며, 유사 사례에서 pressure setpoint 튜닝으로 정상화된 전례가 있음", "confidence": 0.85}
```

**qwen3.5:35b-a3b** (0.94s · JSON✓)
```
{"root_cause":"공정 조건 이탈","action":"Recipe R2R 튜닝안","reason":"밸브 정상 작동과 SHAP 분석 결과 C57 지배적 영향이 확인되어 공정 파라미터 조정으로 해결 가능함.","confidence":0.9}
```

**qwen3.6:35b-a3b** (0.98s · JSON✓)
```
{
"root_cause": "공정 조건 이탈",
"action": "Recipe R2R 튜닝안",
"reason": "밸브 정상 작동 및 유사 precedent 존재로 장비 고장보다는 공정 변수 조정 필요성이 높음.",
"confidence": 0.85
}
```

### [4지선다판정] judge_bl_gasflow

_정답: 기준선 노후 / 실력치 재설정_

**qwen3:30b-a3b** (0.79s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "실력치 재설정", "reason": "C48의 수 사이클 드리프트와 Nelson 위반(N2 경향)은 공정 조건 변화로 인한 것으로 판단되며, 유사사례에서 실력치 재설정이 적용된 바 있어 해당 조치가 적절함", "confidence": 0.85}
```

**qwen3.5:35b-a3b** (0.95s · JSON✓)
```
{"root_cause":"기준선 노후","action":"실력치 재설정","reason":"주요 이상 신호가 C48의 완만 드리프트이며 유사 사례에서 rolling mean 기반 실력치 재설정이 효과적이었기 때문.","confidence":0.92}
```

**qwen3.6:35b-a3b** (1.04s · JSON✓)
```
{
"root_cause": "기준선 노후",
"action": "실력치 재설정",
"reason": "주기적 리캘리브레이션 시점 도래 및 유사 사례에서 실력치 재설정이 유효했으므로 기준선 갱신이 필요함.",
"confidence": 0.95
}
```

### [4지선다판정] judge_bl_vdc

_정답: 기준선 노후 / 실력치 재설정_

**qwen3:30b-a3b** (0.76s · JSON✓)
```
{"root_cause": "기준선 노후", "action": "실력치 재설정", "reason": "최근 100표본 rolling mean이 기존 center에서 벗어났으나 이상 징후 없고, 정기 리캘리브레이션 대상이며 변동폭 상한 이내로 판단됨.", "confidence": 0.95}
```

**qwen3.5:35b-a3b** (0.94s · JSON✓)
```
{"root_cause":"기준선 노후","action":"실력치 재설정","reason":"노후화된 관리 한계로 인해 rolling mean이 이탈했으나 장비와 공정 상태는 정상이고 SPC 위반 경향만 확인되었기 때문.","confidence":0.95}
```

**qwen3.6:35b-a3b** (1.1s · JSON✓)
```
{
"root_cause": "기준선 노후",
"action": "실력치 재설정",
"reason": "장비 및 공정이 정상임에도 rolling mean이 center에서 벗어났으나 SPC 위반이 경향(N2)에 그치고 있어 기준선(실력치)의 노후화가 주요 원인임.",
"confidence": 0.95
}
```

### [4지선다판정] judge_bl_drift

_정답: 기준선 노후 / 실력치 재설정_

**qwen3:30b-a3b** (0.68s · JSON✓)
```
{"root_cause": "기준선 노후", "action": "실력치 재설정", "reason": "SPC 급변 위반 없음, SHAP top3에 C25가 포함되어 기준선 노후로 인한 분포 어긋남으로 판단됨", "confidence": 0.85}
```

**qwen3.5:35b-a3b** (0.9s · JSON✓)
```
{"root_cause":"기준선 노후","action":"실력치 재설정","reason":"SPC 급변 위반이 없으며 장기적 드리프트가 유지되므로 관리 한계선의 노후화가 근본 원인임.","confidence":0.95}
```

**qwen3.6:35b-a3b** (1.09s · JSON✓)
```
{
"root_cause": "기준선 노후",
"action": "실력치 재설정",
"reason": "SPC 급변 위반이 없고 관리한계가 현 분포와 어긋나는 노후화된 기준선 문제이므로 rolling mean±3σ를 이용한 기준선 재설정이 필요함.",
"confidence": 0.95
}
```

### [4지선다판정] judge_esc_reopen

_정답: 모두 아님 / 공정 검토 에스컬레이션_

**qwen3:30b-a3b** (0.75s · JSON✓)
```
{"root_cause": "모두 아님", "action": "공정 검토 에스컬레이션", "reason": "동일 패턴 3회 재발, 정비/recipe 튜닝/실력치 재설정 모두 미개선, SHAP 불안정으로 top 센서 변화, 근본원인 불명", "confidence": 0.95}
```

**qwen3.5:35b-a3b** (0.9s · JSON✓)
```
{"root_cause":"모두 아님","action":"공정 검토 에스컬레이션","reason":"단일 조치로 해결되지 않고 SHAP 불안정으로 인해 공정팀의 심층 분석이 필수적이기 때문","confidence":0.95}
```

**qwen3.6:35b-a3b** (0.99s · JSON✓)
```
{
"root_cause": "모두 아님",
"action": "공정 검토 에스컬레이션",
"reason": "기존 조치로 재발이 반복되고 SHAP 불안정으로 단일 원인 규명이 불가능하여 공정팀의 심층 분석이 필요함.",
"confidence": 0.95
}
```

### [4지선다판정] judge_esc_multi

_정답: 모두 아님 / 공정 검토 에스컬레이션_

**qwen3:30b-a3b** (0.75s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "공정 검토 에스컬레이션", "reason": "다중 챔버에서 동시에 유사 이탈 관측되고 공통 원인 의심되며, 단일 장비 이상이나 실력치 문제로 설명 불가하여 공정 조건 이탈로 판단됨", "confidence": 0.85}
```

**qwen3.5:35b-a3b** (0.91s · JSON✓)
```
{"root_cause":"공정 조건 이탈","action":"공정 검토 에스컬레이션","reason":"여러 챔버에서 동시 발생하며 단일 장비 고장으로 설명되지 않고 공통 원인 및 전반적 시프트가 관찰됨.","confidence":0.95}
```

**qwen3.6:35b-a3b** (1.06s · JSON✓)
```
{
"root_cause": "공정 조건 이탈",
"action": "공정 검토 에스컬레이션",
"reason": "여러 챔버에서 동시 발생 및 단일 장비 이상 배제로 공통 공정 변수(가스, 압력, 온도 등)의 전반적 편이 가능성이 높음.",
"confidence": 0.85
}
```

### [4지선다판정] judge_esc_conflict

_정답: 모두 아님 / 공정 검토 에스컬레이션_

**qwen3:30b-a3b** (0.72s · JSON✓)
```
{"root_cause": "모두 아님", "action": "공정 검토 에스컬레이션", "reason": "SHAP는 C11 지목했으나 정비 이력 및 recipe 튜닝 근거 부족, 유사 과거사례 없음, confidence 낮음", "confidence": 0.25}
```

**qwen3.5:35b-a3b** (0.95s · JSON✓)
```
{"root_cause":"모두 아님","action":"공정 검토 에스컬레이션","reason":"SHAP 해석과 정비/레시피 이력 간 신호가 상충하고 유사 사례 부재로 자동 판정 근거 불충분함.","confidence":0.35}
```

**qwen3.6:35b-a3b** (1.01s · JSON✓)
```
{
"root_cause": "모두 아님",
"action": "공정 검토 에스컬레이션",
"reason": "SHAP 신뢰도 낮고 유사 사례 부재로 자동 판정 근거 불충분하므로 인간 전문가의 수동 검토가 필요함.",
"confidence": 0.1
}
```

### [리포트생성] report_maintenance

**qwen3:30b-a3b** (4.46s)
```
Okay, let's tackle this request. The user wants a maintenance recommendation report for engineers in Korean, based on specific technical details. Let me break down the given information.

First, the key points from the input: Chamber CH01, C32 RF matching indicator sudden change, C31 is affected too. The error_manual says 'match network 정비' with parts being RF matching capacitor, action is re-adjustment and capacitor check. Severity is critical, affecting 3 wafers. It's pending approval, and they don't want sensor names in the report, just keep C-code.

I need to make sure the report is 6-10 sentences in Korean. Let me check the requirements again. No sensor names, use C-code. So avoid mentioning specific sensors, just refer to the chamber and parts.

Start with the main issue: CH01 chamber's C32 RF matching indicator changed suddenly, and C31 is also affected. The error code points to matching network maintenance. The part involved is the RF matching capacitor. The action needed is re-adjusting the matching and checking the capacitor. Severity is critical, so it's urgent. Three wafers are impacted. The report is pending approval.

Wait, the user said "승인 대기 상태" so it's waiting for
```

**qwen3.5:35b-a3b** (1.93s)
```
챔버 CH01 에서 C32 RF 매칭 지표의 급격한 변동과 함께 C31 도 동반되어 시스템에 치명적 오류가 발생했습니다. 해당 현상은 'match network 정비'라는 수동 에러로 기록되었으며, 현재 승인 대기 상태입니다. 주요 원인은 RF 매칭 캐패시터의 이상으로 판단되며, 이에 대한 즉각적인 조치가 필요합니다. 조치 방안으로는 매칭 네트워크 재조정 및 관련 부품 점검을 우선 수행해야 합니다. 이번 고장으로 인해 이미 3 장의 웨이퍼에 영향을 미쳤으므로 신속한 복구가 필수적입니다. 엔지니어께서는 C 코드 (C31/C32) 를 유지하며 해당 챔버를 집중적으로 진단하시기 바랍니다. 매칭 네트워크 안정화를 위해 캐패시터 상태를 면밀히 확인하고 필요 시 교체 절차를 진행해 주십시오. 본 리포트는 웨이퍼 손실을 최소화하고 장비 가동률을 회복하기 위한 긴급 권고 사항입니다.
```

**qwen3.6:35b-a3b** (2.3s)
```
챔버 CH01에서 C32 RF 매칭 지표의 급격한 변동과 C31의 동반 이상으로 인해 시스템에 Critical 수준의 오류가 발생하였습니다. 이는 웨이퍼 3장에 직접적인 영향을 미쳤으며, 현재 해당 건은 승인 대기 상태에 있습니다. 기술 매뉴얼(error_manual)에서는 이를 '매칭 네트워크 정비'로 분류하고 있으며, 주요 원인은 RF 매칭 캐패시터의 이상으로 판단됩니다. 따라서 즉시 RF 매칭 캐패시터의 물리적 점검을 실시하여 부품의 정상 작동 여부를 확인해야 합니다. 점검 결과 이상이 확인될 경우 해당 부품을 교체하고, 정상일 경우 매칭 네트워크의 재조정을 통해 임피던스를 최적화해야 합니다. 이러한 조치는 RF 신호의 안정성을 회복하고 후속 공정의 수율을 보장하기 위해 필수적입니다. 현재 시스템은 승인 대기 중이므로, 정비 완료 후 관련 데이터와 조치 결과를 명확히 기록하여 승인을 요청해야 합니다. 엔지니어는 C코드 및 챔버 식별자를 정확히 유지하며 보고서를 작성해야 하며, 발표용 센서명은 사용하지 않아야 합니다. 신속하고 정확한 정비를 통해 장비 가동 중단 시간을 최소화하고 생산 라인에 대한 영향을 차단해야 합니다.
```

### [리포트생성] report_limit

**qwen3:30b-a3b** (4.51s)
```
Okay, let's tackle this request. The user wants a brief in Korean about resetting the skill level (management limit) based on specific criteria. Let me break down the given points.

First, the key points from the reference: C48's recent 50 samples rolling mean ±3σ recalculated, center changed from 1576 to 1560 (-1.0%), trigger_type=periodic (no abnormality), within fluctuation upper limit, limit v3→v4. Shadow evaluation shows 12% reduction in false alarms. Need to check if automatic application exception condition (Constitution 1-1) is met.

Wait, the user mentioned "실력치(관리한계) 재설정 브리프" so I need to make sure terms like "실력치" are correctly translated. Maybe "skill level" but in context, it's probably a technical term for a management limit. So "관리한계" is the management limit, so "실력치" might be a typo or specific term. Maybe "실력치" here refers to a technical term, but I'll go with "관리한계" as the main term.

The main points to include: the recalibration of C48 using 50 samples rolling mean ±3σ, center value decreased by 1.0% (1576→1560), trigger type is periodic (no abnormality), fluctuation upper limit not exceeded, moving from v3 to v4 limit. Shadow evaluation shows 12% fewer false ala
```

**qwen3.5:35b-a3b** (1.49s)
```
C48 의 최근 50 표본 rolling mean±3σ 재산정 결과, 관리한계 (센터) 를 기존 1576 에서 1560 으로 -1.0% 조정합니다. 이번 변경은 주기적 점검에 따른 무이상 상태이며, 변동폭 상한 범위 내에서 이루어져 안정적입니다. 이에 따라 한계치 버전을 v3 에서 v4 로 업그레이드하며, 섀도 평가 시 가성알람 발생률이 12% 감소하는 효과가 기대됩니다. 해당 자동 적용 예외 조건은 헌법 1-1 조항에 명시된 기준을 충족하므로 즉시 반영합니다.
```

**qwen3.6:35b-a3b** (1.67s)
```
C48 공정의 최근 50개 표본 데이터를 기반으로 rolling mean±3σ 산출법을 적용하여 실력치를 재설정합니다. 이에 따라 관리 중심값(Center)은 기존 1576에서 1.0% 감소한 1560으로 조정됩니다. 이번 조정은 주기적(trigger_type=periodic) 무이상 상태 하에 수행되었으며, 변동폭 상한 범위 내에 머무릅니다. 또한 관리 한계치(Limit)의 버전을 v3에서 v4로 업그레이드하여 적용합니다. 이러한 변경을 통해 섀도 평가 시 발생하던 가성알람이 12% 감소하는 효과가 기대됩니다. 최종적으로 자동 적용 예외 조건인 헌법 1-1항을 충족함을 확인하였습니다.
```

### [RAG추론] rag_cite

**qwen3:30b-a3b** (0.88s · JSON✓)
```
{"summary": "진공 펌프 과부하/단락 시 process gas 차단 및 인터록 상태 오류 발생, 전원 출력 비활성화 대응이 필요합니다. DC self-bias와 RF 전력 간 강한 음의 상관관계가 확인되었습니다.", "citations": ["MAN-OX100-0137", "MAN-OX100-0065", "PK-SENSOR-C11"]}
```

**qwen3.5:35b-a3b** (1.23s · JSON✓)
```
{"summary": "진공 펌프 과부하 또는 단락으로 인한 인터록 상태 고장 (fault) 발생 시, 프로세스 가스를 즉시 차단하여 안전을 확보해야 합니다. 또한 이 경우 전원 출력이 비활성화되어 비상 정지 및 외부 인터록이 작동하므로 즉각적인 대응이 필요합니다.", "citations": ["MAN-OX100-0137", "MAN-OX100-0065"]}
```

**qwen3.6:35b-a3b** (1.26s · JSON✓)
```
{
"summary": "진공 펌프 과부하 또는 단락 발생 시 프로세스 가스를 즉시 차단하고 인터록 상태를_fault_로 전환해야 합니다. 또한 인터록 개방 회로 시에는 비상 정지 및 전원 차단 등 모든 전력 출력을 비활성화하는 것이 안전 기준입니다.",
"citations": [
"MAN-OX100-0137",
"MAN-OX100-0065"
]
}
```
