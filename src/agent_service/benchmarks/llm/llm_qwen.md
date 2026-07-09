# LLM 모델 비교 리포트 (반자동)

- 후보 1종 · 프롬프트 6개 · temp=0.15

> 자동지표(지연·JSON유효율)는 참고, **리포트/추론 품질은 아래 출력 덤프를 눈으로 비교**.

## 자동 지표

| 모델 | 평균지연(s) | JSON유효율 | 30s초과 |
|---|---|---|---|
| qwen3:30b-a3b | 34.8 | 1.00 | 1 |

## 프롬프트별 출력 (사람 채점용)

### [4지선다판정] judge_equipment

**qwen3:30b-a3b** (193.55s · JSON✓)
```
{"root_cause": "진짜 장비 이상", "action": "정비+스크랩", "reason": "C32와 C31의 급변 및 SHAP top3 분석 결과, 최근 정비 이력 없음과 유사 과거사례 3건의 'match network 정비' 성공 사례를 고려할 때 장비 이상이 가장 가능성이 높음", "confidence": 0.95}
```

### [4지선다판정] judge_baseline

**qwen3:30b-a3b** (1.23s · JSON✓)
```
{"root_cause": "기준선 노후", "action": "실력치 재설정", "reason": "C48(Main Gas Flow 실측)이 수 사이클에 걸쳐 완만히 드리프트하고 Nelson 위반은 N2(경향)만으로, 유사사례에서 rolling mean±3σ 실력치 재설정이 4건 적용된 바 있어 기준선 노후로 판단됨", "confidence": 0.85}
```

### [4지선다판정] judge_recipe

**qwen3:30b-a3b** (1.05s · JSON✓)
```
{"root_cause": "공정 조건 이탈", "action": "Recipe R2R 튜닝안", "reason": "SHAP 분석에서 C11의 기여도가 높고, DC bias와 RF power의 강한 음의 상관관계로 인해 공정 조건이 이탈한 것으로 판단됨.", "confidence": 0.95}
```

### [리포트생성] report_maintenance

**qwen3:30b-a3b** (5.9s)
```
Okay, let's tackle this request. The user wants a maintenance recommendation report for engineers in Korean, based on specific technical details. Let me break down the given information.

First, the key points from the input: Chamber CH01, C32 RF matching indicator sudden change, C31 affected simultaneously. The error_manual says 'match network 정비' with parts being RF matching capacitor, action is re-adjustment and capacitor check. Severity is critical, affecting 3 wafers. It's pending approval, and they don't want sensor names in the report, just keep the C-code.

I need to make sure the report is 6-10 sentences in Korean. Let me check the requirements again. No sensor names, use C-code. So instead of saying "C32", maybe they want "C32" as part of the code, but the user says "C코드 유지" which probably means keep the C-code as is, like C32, C31.

Wait, the user says "발표용 센서명 쓰지 말고 C코드 유지." So don't write sensor names for presentation, keep the C-code. So in the report, use C32, C31 as codes, not sensor names.

Severity is critical, so the report should stress urgency. Need to mention the 3 wafers affected. The action is re-adjusting the matching network and checking the capacitor. The
```

### [리포트생성] report_limit

**qwen3:30b-a3b** (5.94s)
```
Okay, let's tackle this request. The user wants a brief in Korean about resetting the skill level (management limit) based on specific criteria. Let me break down the given points.

First, the main points from the provided basis: C48's recent 50 samples rolling mean ±3σ recalculated, center changed from 1576 to 1560 (-1.0%), trigger_type=periodic (no abnormality), within fluctuation upper limit, limit v3→v4. Shadow evaluation shows a 12% reduction in false alarms. Need to check if the exception condition (Constitution 1-1) is met.

Wait, the user mentioned "헌법 1-1" which translates to Constitution Article 1-1. I need to confirm if that's a typo or a specific reference. Maybe it's a typo for "헌법 1-1" but in Korean legal terms, maybe it's referring to a specific clause. However, since it's a technical document, maybe it's a code or a specific condition in their system. The user says to state whether the exception condition (Constitution 1-1) is met.

So, the key points to include in the brief:

- Recalculated C48's 50-sample rolling mean ±3σ, center adjusted from 1576 to 1560 (1% decrease)
- Trigger type is periodic (no abnormality), fluctuation within upper limit
- Limit version upg
```

### [RAG추론] rag_cite

**qwen3:30b-a3b** (1.38s · JSON✓)
```
{"summary": "진공 펌프 과부하/단락 시 process gas 차단 및 인터록 상태 fault 발생, 전원 출력 비활성화 조치가 필요합니다. DC self-bias와 RF 전력 간 강한 음의 상관관계(-0.978)가 존재하여 시스템 안정성에 영향을 미칠 수 있습니다.", "citations": ["MAN-OX100-0137", "MAN-OX100-0065", "PK-SENSOR-C11"]}
```
