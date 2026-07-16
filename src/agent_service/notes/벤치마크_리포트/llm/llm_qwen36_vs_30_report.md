# LLM 모델 비교 리포트 (반자동)

- 후보 2종 · 프롬프트 15개(판정 골든셋 12) · temp=0.15

> **판정정확도(root_cause)** = 4지선다 골든셋 자동 채점(재대결 핵심). 리포트/RAG 품질은 아래 덤프를 눈으로 비교.

## 자동 지표

| 모델 | 판정정확도 | (action) | 평균지연(s) | JSON유효율 | 30s초과 |
|---|---|---|---|---|---|
| qwen3:30b-a3b | 0.83 (9/12) | 1.00 | 1.5 | 1.00 | 0 |
| qwen3.6:35b-a3b | 0.92 (11/12) | 1.00 | 1.3 | 1.00 | 0 |

## 판정 골든셋 상세 (정답 vs 모델 픽)

| 판정 케이스 | 정답 root_cause | qwen3:30b-a3b | qwen3.6:35b-a3b |
|---|---|---|---|
| judge_eq_rfmatch | 진짜 장비 이상 | ✅ 진짜 장비 이상 | ✅ 진짜 장비 이상 |
| judge_eq_valve | 진짜 장비 이상 | ✅ 진짜 장비 이상 | ✅ 진짜 장비 이상 |
| judge_eq_chuck | 진짜 장비 이상 | ✅ 진짜 장비 이상 | ✅ 진짜 장비 이상 |
| judge_rc_bias | 공정 조건 이탈 | ✅ 공정 조건 이탈 | ✅ 공정 조건 이탈 |
| judge_rc_gas | 공정 조건 이탈 | ✅ 공정 조건 이탈 | ✅ 공정 조건 이탈 |
| judge_rc_pressure | 공정 조건 이탈 | ✅ 공정 조건 이탈 | ✅ 공정 조건 이탈 |
| judge_bl_gasflow | 기준선 노후 | ❌ 공정 조건 이탈 | ✅ 기준선 노후 |
| judge_bl_vdc | 기준선 노후 | ✅ 기준선 노후 | ✅ 기준선 노후 |
| judge_bl_drift | 기준선 노후 | ✅ 기준선 노후 | ✅ 기준선 노후 |
| judge_esc_reopen | 모두 아님 | ✅ 모두 아님 | ✅ 모두 아님 |
| judge_esc_multi | 모두 아님 | ❌ 공정 조건 이탈 | ❌ 공정 조건 이탈 |
| judge_esc_conflict | 모두 아님 | ✅ 모두 아님 | ✅ 모두 아님 |

## 프롬프트별 출력 (사람 채점용)

### [4지선다판정] judge_eq_rfmatch

_정답: 진짜 장비 이상 / 정비+스크랩_

**qwen3:30b-a3b** (4.59s · JSON✓)
```
{"root_cause": "진짜 장비 이상", "action": "정비+스크랩", "reason": "C32과 C31의 급변 및 SHAP top3 분석 결과, 최근 정비 이력 없음과 유사 과거사례의 'match network 정비' 해결 방안을 고려할 때, 장비 내부의 매칭 네트워크 이상으로 판단됨", "confidence": 0.95}
```

**qwen3.6:35b-a3b** (1.36s · JSON✓)
```
{
"root_cause": "진짜 장비 이상",
"action": "정비+스크랩",
"reason": "RF 매칭 지표의 급변과 유사 사례의 100% 정비 해결 이력, 그리고 최근 정비 부재로 인해 하드웨어적 결함이 가장 유력함.",
"confidence": 0.95
}
```

### [4지선다판정] judge_eq_valve

_정답: 진짜 장비 이상 / 정비+스크랩_

**qwen3:30b-a3b** (0.65s · JSON✓)
```
{"root_cause": "진짜 장비 이상", "action": "정비+스크랩", "reason": "밸브 구동부 이상으로 인한 고착 및 압력 제어 불능으로 인해 웨이퍼 5장 영향 발생", "confidence": 0.95}
```

**qwen3.6:35b-a3b** (1.05s · JSON✓)
```
{
"root_cause": "진짜 장비 이상",
"action": "정비+스크랩",
"reason": "밸브 고착으로 인한 압력 제어 불능 및 동반 이상 발생, 웨이퍼 손실 확인으로 장비 부품 교체 및 영향 제품 폐기 필요.",
"confidence": 0.95
}
```

### [4지선다판정] judge_eq_chuck

_정답: 진짜 장비 이상 / 정비+스크랩_

**qwen3:30b-a3b** (0.8s · JSON✓)
```
{"root_cause": "진짜 장비 이상", "action": "정비+스크랩", "reason": "C17 척 온도 계단형 급락 및 C9 열 거동 동반, ESC/히터 냉각계통 이상 신호로 인한 장비 이상으로 판단되며, 유사사례에서 정비로 해결된 바 있어", "confidence": 0.95}
```

**qwen3.6:35b-a3b** (1.13s · JSON✓)
```
{
"root_cause": "진짜 장비 이상",
"action": "정비+스크랩",
"reason": "C17 온도 급락 및 C9 동반 변화, ESC/히터 냉각계통 이상 신호가 발생했으며 유사 사례에서 정비로 해결된 바 있어 장비 고장이 확실히 확인됨.",
"confidence": 0.95
}
```

### [4지선다판정] judge_rc_bias

_정답: 공정 조건 이탈 / Recipe R2R 튜닝안_

**qwen3:30b-a3b** (0.86s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "Recipe R2R 튜닝안", "reason": "SHAP 분석에 따라 DC bias가 RF power와 강한 음의 상관관계를 보이고, RF power 하향으로 bias 완화가 가능함을 확인했으며, 유사 recipe 튜닝 사례 2건에서 성공한 바 있어 공정 조건 조정이 적절함.", "confidence": 0.95}
```

**qwen3.6:35b-a3b** (1.22s · JSON✓)
```
{
"root_cause": "공정 조건 이탈",
"action": "Recipe R2R 튜닝안",
"reason": "SHAP 분석에서 C11의 DC bias가 RF power와 강한 음(-) 상관관계를 보이며 장비 자체 이상징후가 없으므로, 유사 recipe 검증 사례를 바탕으로 RF power를 조정하여 bias를 보상하는 공정 조건 최적화가 필요함.",
"confidence": 0.95
}
```

### [4지선다판정] judge_rc_gas

_정답: 공정 조건 이탈 / Recipe R2R 튜닝안_

**qwen3:30b-a3b** (0.72s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "Recipe R2R 튜닝안", "reason": "C48 유량 setpoint 튜닝으로 정상 범위 복귀 가능하며, MFC 자체는 정상이므로 공정 조건 이탈로 판단됨", "confidence": 0.95}
```

**qwen3.6:35b-a3b** (1.18s · JSON✓)
```
{
"root_cause": "공정 조건 이탈",
"action": "Recipe R2R 튜닝안",
"reason": "MFC 정상 신호와 SHAP 분석 결과(C48 영향도 1위) 및 유사 사례 검증 성공을 통해 가스 유량 setpoint 조정으로 해결 가능한 공정 조건 이탈로 판단됨.",
"confidence": 0.95
}
```

### [4지선다판정] judge_rc_pressure

_정답: 공정 조건 이탈 / Recipe R2R 튜닝안_

**qwen3:30b-a3b** (0.83s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "Recipe R2R 튜닝안", "reason": "C57 압력 지표 이탈은 공정 조건 변화로 인한 것으로, SHAP 분석에서 C57이 지배적이고 유사 사례에서 pressure setpoint 튜닝으로 정상화된 바 있어 공정 조건 조정이 적절함.", "confidence": 0.85}
```

**qwen3.6:35b-a3b** (1.08s · JSON✓)
```
{
"root_cause": "공정 조건 이탈",
"action": "Recipe R2R 튜닝안",
"reason": "밸브 정상 작동과 SHAP 분석 결과, Process KB의 precedent에 따라 압력 setpoint 튜닝이 유효한 해결책으로 판단됨.",
"confidence": 0.95
}
```

### [4지선다판정] judge_bl_gasflow

_정답: 기준선 노후 / 실력치 재설정_

**qwen3:30b-a3b** (0.81s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "실력치 재설정", "reason": "C48의 수 사이클 드리프트와 Nelson 위반(N2 경향)은 공정 조건 변화로 인한 것으로 판단되며, 유사사례에서 실력치 재설정이 4건 적용된 바 있어 적절한 조치입니다.", "confidence": 0.85}
```

**qwen3.6:35b-a3b** (1.13s · JSON✓)
```
{
"root_cause": "기준선 노후",
"action": "실력치 재설정",
"reason": "주기적 리캘리브레이션 시점이 도래했고 유사 사례에서 rolling mean±3σ 기반 실력치 재설정이 유효했으므로 기준선 갱신이 필요함.",
"confidence": 0.95
}
```

### [4지선다판정] judge_bl_vdc

_정답: 기준선 노후 / 실력치 재설정_

**qwen3:30b-a3b** (0.79s · JSON✓)
```
{"root_cause": "기준선 노후", "action": "실력치 재설정", "reason": "최근 100표본 rolling mean이 기존 center에서 벗어났으나 이상 징후 없고, 정기 리캘리브레이션 대상이며 변동폭 상한 이내로 기준선 노후로 판단됨.", "confidence": 0.95}
```

**qwen3.6:35b-a3b** (1.1s · JSON✓)
```
{
"root_cause": "기준선 노후",
"action": "실력치 재설정",
"reason": "장비와 공정이 정상임에도 rolling mean이 center에서 벗어났으며, 유사 사례가 실력치 center 재산정임을 고려할 때 기준선 노후로 판단됨.",
"confidence": 0.95
}
```

### [4지선다판정] judge_bl_drift

_정답: 기준선 노후 / 실력치 재설정_

**qwen3:30b-a3b** (0.74s · JSON✓)
```
{"root_cause": "기준선 노후", "action": "실력치 재설정", "reason": "SPC 급변 위반 없고 SHAP top3에 C25가 포함되어 있으나 관리한계가 현 분포와 어긋나 노후된 기준선으로 인한 오류로 판단됨", "confidence": 0.85}
```

**qwen3.6:35b-a3b** (1.12s · JSON✓)
```
{
"root_cause": "기준선 노후",
"action": "실력치 재설정",
"reason": "SPC 급변 위반이 없고 관리한계가 현 분포와 어긋나는 노후된 기준선 문제이므로 rolling mean±3σ 기반의 기준선 재설정이 필요함.",
"confidence": 0.95
}
```

### [4지선다판정] judge_esc_reopen

_정답: 모두 아님 / 공정 검토 에스컬레이션_

**qwen3:30b-a3b** (0.76s · JSON✓)
```
{"root_cause": "모두 아님", "action": "공정 검토 에스컬레이션", "reason": "동일 패턴 3회 재발, 정비·recipe 튜닝·실력치 재설정 모두 미개선, SHAP 불안정으로 top 센서 변화, 근본원인 불명", "confidence": 0.95}
```

**qwen3.6:35b-a3b** (1.04s · JSON✓)
```
{
"root_cause": "모두 아님",
"action": "공정 검토 에스컬레이션",
"reason": "기존 조치로 재발이 지속되고 SHAP 불안정으로 단일 원인이 불명확하여 공정팀의 심층 검토가 필요함.",
"confidence": 0.95
}
```

### [4지선다판정] judge_esc_multi

_정답: 모두 아님 / 공정 검토 에스컬레이션_

**qwen3:30b-a3b** (0.77s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "공정 검토 에스컬레이션", "reason": "다중 챔버에서 유사 이탈 관측 및 공통 원인 의심으로 인해 단일 장비 이상으로 설명 불가하며, 참조 챔버 대비 전반적 shift가 발생했음.", "confidence": 0.85}
```

**qwen3.6:35b-a3b** (1.07s · JSON✓)
```
{
"root_cause": "공정 조건 이탈",
"action": "공정 검토 에스컬레이션",
"reason": "여러 챔버에서 동시 발생 및 공통 원인 의심으로 단일 장비 고장 배제, 공정 변수의 전반적 영향 가능성 높음.",
"confidence": 0.85
}
```

### [4지선다판정] judge_esc_conflict

_정답: 모두 아님 / 공정 검토 에스컬레이션_

**qwen3:30b-a3b** (0.72s · JSON✓)
```
{"root_cause": "모두 아님", "action": "공정 검토 에스컬레이션", "reason": "SHAP는 C11 지목하나 정비 이력 및 recipe 튜닝 근거 부족, 유사 과거사례 없음, confidence 낮음", "confidence": 0.35}
```

**qwen3.6:35b-a3b** (1.05s · JSON✓)
```
{
"root_cause": "모두 아님",
"action": "공정 검토 에스컬레이션",
"reason": "SHAP 근거가 약하고 유사 사례가 없으며 모든 선택지의 근거가 불충분하여 인간 전문가의 검토가 필요함.",
"confidence": 0.3
}
```

### [리포트생성] report_maintenance

**qwen3:30b-a3b** (4.48s)
```
Okay, let's tackle this request. The user wants a maintenance recommendation report for engineers in Korean, based on specific technical details. Let me break down the requirements.

First, the key points from the given evidence: Chamber CH01, C32 RF matching indicator sudden change, accompanied by C31. The error_manual says 'match network 정비' with parts being RF matching capacitor, action is re-adjustment and capacitor check. Severity is critical, affecting 3 wafers. It's pending approval, and they don't want the sensor name in the report, just keep the C-code.

I need to make sure the report is 6-10 sentences in Korean. Let me check the terms. "RF 매칭 지표 급변" translates to sudden change in RF matching index. "C32 RF 매칭 지표 급변+C31 동반" means C32's RF matching index suddenly changed along with C31. The error code is 'match network 정비', part is RF matching capacitor, action is re-adjustment and capacitor check. Severity critical, 3 wafers affected. Pending approval.

Wait, the user said not to use the sensor name, so avoid mentioning any specific sensor names. Also, keep C-code as is. So in the report, don't write "C31" or "C32" as sensor names, but maybe as part of the chamber or compo
```

**qwen3.6:35b-a3b** (2.24s)
```
챔버 CH01에서 C32 RF 매칭 지표의 급격한 변동과 C31의 동반 이상으로 인해 시스템에 Critical 수준의 오류가 감지되었습니다. 이는 현재 승인 대기 중인 상태로, 즉시 개입이 필요한 긴급 정비 사례입니다. 관련 오류 매뉴얼은 'match network 정비'를 지시하며, 주요 원인 부품으로 RF 매칭 캐패시터(C32 및 C31)를 특정하고 있습니다. 이에 따라 우선적으로 해당 캐패시터들의 물리적 상태와 연결성을 점검해야 합니다. 또한, 매칭 네트워크의 임피던스 정합을 위해 매칭 조건을 재조정하는 조치가 필수적입니다. 이번 고장 사건으로 인해 총 3장의 웨이퍼가 영향을 받았으므로 생산 라인에 대한 영향도 평가가 필요합니다. 정비 완료 후 재매칭 테스트를 통해 RF 신호의 안정성이 정상 범위 내에 회복되었는지 반드시 확인해야 합니다. 이러한 절차는 향후 유사한 매칭 불일치 문제를 예방하고 장비 가동률을 높이는 데 기여할 것입니다. 최종적으로, 모든 조치 사항은 엔지니어링 기록부에 상세히 문서화하여 추후 분석에 활용되어야 합니다.
```

### [리포트생성] report_limit

**qwen3:30b-a3b** (4.51s)
```
Okay, let's tackle this request. The user wants a Korean brief for resetting the real skill (management limit) based on specific criteria. Let me break down the given points.

First, the key points from the evidence: C48's recent 50 samples rolling mean ±3σ recalculated, center changed from 1576 to 1560 (-1.0%), trigger_type=periodic (no abnormality), within fluctuation upper limit, limit v3→v4. Shadow evaluation shows 12% reduction in false alarms. Need to check if automatic application exception condition (Constitution 1-1) is met.

Wait, the user mentioned "실력치(관리한계) 재설정 브리프" so I need to make sure terms are correctly translated. "실력치" might be a typo for "실적치" but in context, it's probably "management limit" so maybe "관리 한계" is correct. Wait, "실력치" isn't a standard term. Maybe it's a mistranslation. The user probably means "실적치" (performance value) but in the context of management limits, maybe "관리 한계치" (management limit value). So I'll go with "관리 한계치" for "real skill" here.

Next, the main points to include: the recalibration using 50 samples rolling mean ±3σ, center value decreased by 1.0% (1576→1560), trigger type is periodic (no abnormality), fluctuation upper limit is wit
```

**qwen3.6:35b-a3b** (1.75s)
```
C48 공정의 실력치 관리한계를 최근 50개 표본의 롤링 평균과 ±3σ를 기반으로 재설정합니다. 중심값(Center)은 기존 1576에서 1.0% 감소한 1560으로 조정되며, 이는 주기적(Periodic) 무이상 상태 하에서 변동폭 상한 이내로 유지됩니다. 이에 따라 관리도 한계치(Limit) 버전을 v3에서 v4로 업그레이드하여 적용합니다. 이 변경은 섀도 평가 결과 가성알람 발생률을 12% 감소시키는 긍정적 효과를 가져옵니다. 자동 적용을 위한 헌법 1-1 조항의 예외 조건 충족 여부를 최종 확인하였습니다. 모든 기준이 정상 범위 내에 있으므로 본 재설정을 즉시 반영할 수 있습니다.
```

### [RAG추론] rag_cite

**qwen3:30b-a3b** (0.93s · JSON✓)
```
{"summary": "진공 펌프 과부하/단락 시 process gas 차단 및 인터록 상태 fault 발생, 전원 출력 비활성화 대응이 필요합니다. DC self-bias와 RF 전력 간 강한 음의 상관관계(-0.978)가 존재합니다.", "citations": ["MAN-OX100-0137", "MAN-OX100-0065", "PK-SENSOR-C11"]}
```

**qwen3.6:35b-a3b** (1.27s · JSON✓)
```
{
"summary": "진공 펌프 과부하 또는 단락 발생 시 프로세스 가스를 즉시 차단하고 인터록 상태 오류를 처리해야 합니다. 또한 인터록 개방 회로 시 비상 정지 및 전원 차단을 포함한 모든 전력 출력을 비활성화하는 것이 안전 기준입니다.",
"citations": [
"MAN-OX100-0137",
"MAN-OX100-0065"
]
}
```
