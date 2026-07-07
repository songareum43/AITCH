# -*- coding: utf-8 -*-
"""
Historical Case DB seed generator  (Etch FDC RAG · Pipeline E Cold-Start Seeding)
================================================================================
목적 : 기획서 v4.4 §5-1 Cold Start 시딩용 Historical Case 문서를 합성 생성한다.
근거 : train_data.csv 전수(123,614행) 실측 통계에 앵커.
       - anchor_constants.json(원본 추출)이 있으면 센서 base/sd·물리바운드·C65·PM델타를 실측으로 override.
       - 없으면 데이터 사전 v3 요약값으로 fallback.
정직성:
       - 증상/조건/센서값/PM 이동 = 실데이터 앵커 (data_basis="train_data_anchored")
       - 다중 챔버 TTTM 케이스 = 실데이터 근거 없음 → data_basis="simulator"
       - 조치→결과(outcome) = Ground Truth 부재 → 전부 source="synthetic_seed"로 라벨,
         운영 중 실제 approval_records로 점진 대체되는 것을 전제(기획서 §5-1).
사용 : python generate_historical_cases.py  ->  historical_cases_seed.jsonl (+ sample + stats)
"""
import json, random, argparse, datetime as dt, os

RNG = random.Random(20260706)  # 재현성

# ── 앵커 상수 (fallback = 데이터 사전 v3 요약; anchor_constants.json 있으면 실측 override) ──
SENSORS = {
    # key: (표준센서명, 한글, 정상 운전점 base, 정상 σ, 단위, recipe_param, 관련 부품)
    "C11": ("RF_Vdc",        "DC Self-Bias 전압", -258.0, 20.6, "V",   ["rf_bias_power","source_rf_power"], ["rf_generator","match_network"]),
    "C31": ("RF_Forward",    "RF 출력 실측",       187.0, 15.0, "-",   ["source_rf_power"],                 ["rf_generator"]),
    "C32": ("RF_Reflected",  "RF 반사 전력",         1.0,  0.3, "-",   ["match_network_tuning"],            ["match_network"]),
    "C62": ("RF_Vpp",        "RF 전극 전압(Vpp)",  1814.0, 19.3, "V",  ["source_rf_power"],                 ["rf_generator","match_network"]),
    "C18": ("RF_Match_Err",  "RF 매칭 과도 편차",    0.0,  0.3, "-",  ["match_network_tuning"],            ["match_network"]),
    "C17": ("Chuck_Temp",    "히터/척 온도",        251.0,  8.9, "C",  ["esc_temperature_setpoint"],        ["esc","heater"]),
    "C9":  ("Thermal_Pair",  "열 거동 보조",         63.9,  0.8, "C",  ["esc_temperature_setpoint"],        ["esc","chamber_wall"]),
    "C48": ("Main_GasFlow",  "메인 가스 유량 설정", 1588.0,127.0, "sccm",["gas_flow_ratio","main_gas_setpoint"],["mfc","gas_line"]),
    "C15": ("GasFlow_A",     "가스 유량 A 실측",      23.0,  1.8, "sccm",["gas_flow_ratio"],                 ["mfc"]),
    "C57": ("Throttle_Pos",  "Throttle Valve 개도",  11.0,  0.8, "%",  ["pressure_setpoint"],               ["throttle_valve","pump"]),
    "C58": ("He_Backside",   "He Backside 압력",     12.0,  0.12,"Torr",["he_backside_pressure"],            ["esc","he_line"]),
    "C25": ("Baseline_Drift","장기 드리프트 지표",   -0.057,0.007,"-",  [],                                  ["chamber_aging"]),
    "C50": ("Endpoint_Evt",  "Endpoint 이벤트 카운트",0.0, 0.3, "-",   ["over_etch_time","endpoint_threshold"],["endpoint_window","chamber_wall"]),
}
C65_MIN, C65_MAX, C65_MED = 503, 1678, 1012    # 실측: Target 범위·중앙값
PM_MAX = 74                                     # C33 PM 경과 카운터 최대
RECIPES = ["C6_0", "C6_1"]                      # 2종 (C6_1은 2019-01-01부터)
CHAMBERS = [f"E14_{i}" for i in range(1, 5)]    # 단일 설비 4개 챔버 (train은 1대, 멘토 확인: 단일 장비 4~5 챔버)
EQUIP = "EQ_01"
BAYS = ["Bay_A", "Bay_B"]

NELSON = {
    "N1": "1점 ±3σ 초과 (급변)", "N2": "9점 연속 동일 방향", "N3": "6점 연속 증감(추세)",
    "N4": "14점 연속 증감 반복(진동)", "N5": "3점 중 2점 ±2σ 초과", "N6": "5점 중 4점 ±1σ 초과",
    "N7": "15점 ±1σ 이내", "N8": "8점 ±1σ 밖(두 population)",
}

# 물리 바운드 (fallback; anchor_constants.json 있으면 실 p01~p99 기반으로 override)
PHYS = {
    "C11": (-402, -18), "C31": (0, 366), "C32": (0, 4.2), "C62": (1745, 1921),
    "C18": (0.0, 6.3), "C17": (228, 411), "C9": (61.6, 71.9), "C48": (0, 1588),
    "C15": (0, 249), "C57": (11, 19), "C58": (11.4, 12.6), "C25": (-0.08, -0.03),
    "C50": (0, 3.2),
}
POS_ONLY = {"C32", "C18", "C50", "C57"}  # 이상 = 상승만 물리적 (반사파·매칭오차·EP이벤트·밸브개도)

# ── 실데이터 앵커 로드: anchor_constants.json 있으면 사전 fallback을 실측으로 교체 ──
REAL_PM_SHIFT = {}
DATA_ANCHOR = "데이터 사전 v3 (전수 통계 요약)"
if os.path.exists("anchor_constants.json"):
    _d = json.load(open("anchor_constants.json", encoding="utf-8"))
    for _c, _s in _d["sensors"].items():
        if _c in SENSORS:
            n, k, _b, _sd, u, p, cm = SENSORS[_c]
            SENSORS[_c] = (n, k, _s["base"], _s["sd"], u, p, cm)
        PHYS[_c] = (_s["lo"], _s["hi"])
    C65_MIN, C65_MAX, C65_MED = _d["c65_min"], _d["c65_max"], _d["c65_median"]
    REAL_PM_SHIFT = _d.get("pm_shift_pct", {})
    DATA_ANCHOR = "train_data.csv 실측 추출 (Step4 정착·플라즈마ON)"

# ── 아키타입 12종: 실데이터 앵커 센서 + 물리적으로 타당한 원인/조치 ──
ARCHETYPES = [
    dict(id="A1", sensor="C11", rules=["N3","N2"], severity="Warning", pm=True,  action="limit_correction",
         cause=["PM 후 챔버 상태 이동","기준선 노후"], weight=90, basis="train_data_anchored",
         module="Plasma Etch", check="PM 후 정상 이동 판정 시 실력치(mean±3σ) 재산정"),
    dict(id="A2", sensor="C32", rules=["N1","N5"], severity="Critical", pm=False, action="maintenance",
         cause=["Match Network 튜닝 불량","Plasma Coupling 이상"], weight=55, basis="train_data_anchored",
         module="Plasma Etch", check="Match Network 점검 및 RF 반사파 원인 조치"),
    dict(id="A3", sensor="C18", rules=["N4","N3"], severity="Warning", pm=False, action="maintenance",
         cause=["Matching Network 불안정","온도 제어기 Hunting"], weight=40, basis="train_data_anchored",
         module="Plasma Etch", check="Match Network Tune/Load 축 점검"),
    dict(id="A4", sensor="C17", rules=["N2","N3"], severity="Warning", pm=False, action="maintenance",
         cause=["ESC 냉각 효율 저하","He Backside Cooling 이상"], weight=45, basis="train_data_anchored",
         module="Thermal", check="He Pressure·Chuck 온도 제어 조건 점검"),
    dict(id="A5", sensor="C62", rules=["N5","N8"], severity="Warning", pm=True,  action="maintenance",
         cause=["Plasma Stability 저하","Seasoning 불충분"], weight=40, basis="train_data_anchored",
         module="Plasma Etch", check="RF Generator·Seasoning 상태 점검"),
    dict(id="A6", sensor="C48", rules=["N2","N6"], severity="Warning", pm=False, action="limit_correction",
         cause=["MFC 응답 지연","Gas Line 공급 이상"], weight=40, basis="train_data_anchored",
         module="Gas Delivery", check="MFC Calibration·가스 유량 실력치 재산정"),
    dict(id="A7", sensor="C57", rules=["N1","N3"], severity="Warning", pm=False, action="maintenance",
         cause=["Throttle Valve 동작 이상","Vacuum Leak 의심"], weight=30, basis="train_data_anchored",
         module="Vacuum", check="Valve Calibration·Leak Check"),
    dict(id="A8", sensor="C11", rules=["N2","N3"], severity="Critical", pm=True,  action="ct_trigger",
         cause=["PM 후 다중 센서 동시 Drift","모델 성능 열화"], weight=45, basis="train_data_anchored",
         module="FDC MLOps", check="Autoencoder 재학습(CT) + 실력치 재산정 공통 트리거"),
    dict(id="A9", sensor="C25", rules=["N6","N2"], severity="Info", pm=False, action="monitor",
         cause=["Chamber Aging 초기","Showerhead/ESC 열화 초기"], weight=25, basis="train_data_anchored",
         module="Plasma Etch", check="모니터링 유지 — 조치 불요(Info 기록)"),
    dict(id="A10", sensor="C11", rules=["N5"], severity="Warning", pm=True, action="limit_correction",
         cause=["Seasoning 불충분","PM 직후 기준선 노후"], weight=35, basis="train_data_anchored",
         module="Plasma Etch", check="추가 Seasoning 또는 PM 이후 구간 실력치 재산정"),
    dict(id="A11", sensor="C11", rules=["N7","N8"], severity="Warning", pm=False, action="maintenance",
         cause=["Tool-to-Tool Matching 불량","Chamber Mismatch"], weight=35, basis="simulator",
         module="TTTM", check="Chamber Matching 점검·조정 (TTTM scale gap 분석 근거)"),
    dict(id="A12", sensor="C50", rules=["N3","N6"], severity="Warning", pm=True, action="maintenance",
         cause=["Chamber Wall Condition 변화","Endpoint Window Contamination"], weight=20, basis="train_data_anchored",
         module="Endpoint", check="Endpoint Calibration·Chamber Clean·Over-Etch Time 보정"),
]

# 아키타입별 감지 신호(trigger) — 기획서 §7 fdc.alert 이벤트 스키마 정합
#   SPCViolationDetected(Nelson) / OutlierDetected(AE Anomaly) / DriftScoreUpdated(Drift) / TTTM
TRIGGERS = {
    "A1": ["DriftScoreUpdated", "SPCViolationDetected"],
    "A2": ["SPCViolationDetected", "OutlierDetected"],
    "A3": ["SPCViolationDetected"],
    "A4": ["DriftScoreUpdated", "SPCViolationDetected"],
    "A5": ["OutlierDetected", "SPCViolationDetected"],
    "A6": ["SPCViolationDetected", "DriftScoreUpdated"],
    "A7": ["SPCViolationDetected"],
    "A8": ["OutlierDetected", "DriftScoreUpdated"],
    "A9": ["DriftScoreUpdated", "SPCViolationDetected"],
    "A10": ["DriftScoreUpdated", "SPCViolationDetected"],
    "A11": ["TTTM"],
    "A12": ["SPCViolationDetected"],
}

SYN = {  # 도메인 동의어 (embedding_text 확장, domain_knowledge_embedding.md §4)
    "RF_Vdc": ["RF Vdc","DC Self Bias","Vdc","RF bias voltage"],
    "RF_Reflected": ["Reflected Power","RF 반사파","reflected"],
    "RF_Vpp": ["Vpp","peak to peak voltage","전극 전압"],
    "RF_Match_Err": ["match error","matching deviation","매칭 편차"],
    "Chuck_Temp": ["ESC Temp","chuck temperature","히터 온도"],
    "Main_GasFlow": ["gas flow","MFC flow","가스 유량"],
    "Throttle_Pos": ["throttle valve","APC valve","배기 밸브"],
    "He_Backside": ["He backside pressure","백사이드 압력"],
}

def clamp(scode, v):
    lo, hi = PHYS.get(scode, (-1e9, 1e9))
    return round(min(max(v, lo), hi), 2)

def make_case(idx, arch):
    scode = arch["sensor"]
    sname, kname, base, sd, unit, rparams, comps = SENSORS[scode]
    rule = RNG.choice(arch["rules"])
    chamber = RNG.choice(CHAMBERS)
    ref_chamber = RNG.choice([c for c in CHAMBERS if c != chamber])
    bay = RNG.choice(BAYS)
    recipe = RNG.choice(RECIPES)
    pm_related = arch["pm"] and RNG.random() < 0.85
    pm_days = RNG.randint(0, 12) if pm_related else RNG.randint(20, PM_MAX)
    # ── 정직한 3계층 출처 라벨 ──
    if arch["id"] == "A11":
        basis = "simulator"
        prov = "다중 챔버 TTTM 비교 — 단일 챔버 데이터엔 원천적으로 없음(시뮬레이터 생성)"
    elif arch["id"] in {"A1", "A8", "A10"} and pm_related:
        basis = "pm_anchored"
        prov = "실제 PM 리셋 이벤트 1건(train_data.csv wafer~3692)의 실측 패턴(+4.38%)에 앵커한 합성 케이스 — 관측 자체가 아니라 그 1건을 앵커로 변주"
    else:
        basis = "domain_case"
        prov = "Etch 공정 도메인 지식 사례 — 우리 로그엔 미기록('예전에 이런 일이 있었다'류). 센서값은 실측 범위 앵커"
    direction = 1 if (scode in POS_ONLY or RNG.random() < 0.5) else -1
    dev_sigma = round(RNG.uniform(2.2, 5.5), 1)
    cur_val = clamp(scode, base + direction * dev_sigma * sd)   # 물리 바운드 클램프
    scale_gap = round(RNG.uniform(2.0, 6.5), 1)
    c65_now = RNG.randint(C65_MED, C65_MAX) if arch["action"] != "monitor" else RNG.randint(max(C65_MIN,C65_MED-150), C65_MED+150)
    # 결과(합성): 성공 다수 + 부분성공/미탐 섞어 reranker hard-negative 확보
    roll = RNG.random()
    if arch["action"] == "monitor":
        success, fa_red, c65_red, missed = None, None, None, False
    elif roll < 0.72:
        success, missed = True, False
        fa_red = round(RNG.uniform(45, 78), 1); c65_red = round(RNG.uniform(10, 22), 1)
    elif roll < 0.88:
        success, missed = False, False
        fa_red = round(RNG.uniform(5, 20), 1);  c65_red = round(RNG.uniform(-2, 6), 1)
    else:
        success, missed = False, True
        fa_red = round(RNG.uniform(30, 55), 1); c65_red = round(RNG.uniform(-8, 2), 1)

    # 실력치 재산정 폭: PM 관련 + 실측 PM shift 있으면 그 값에 앵커 (예: C11 +4.4%)
    delta_pct = None
    if arch["action"] == "limit_correction":
        _rs = REAL_PM_SHIFT.get(scode)
        if pm_related and _rs is not None and abs(_rs) > 0.2:
            delta_pct = round(_rs + RNG.uniform(-0.6, 0.6), 1)
        else:
            delta_pct = round(direction * RNG.uniform(2.5, 5.0), 1)
    date = dt.date(2025, RNG.randint(1, 12), RNG.randint(1, 28))

    cause = arch["cause"]
    # ── 감지 신호(trigger) — 기획서 §7 fdc.alert 정합 ──
    trigger = RNG.choice(TRIGGERS[arch["id"]])
    severity = arch["severity"]
    if trigger == "SPCViolationDetected":
        spc_rule = [f"Nelson_{rule}"]; signal = {"nelson_rule": rule, "sensor": sname}
        sig_txt = f"Nelson Rule {rule}({NELSON[rule]})"
    elif trigger == "OutlierDetected":
        spc_rule = []; _a = round(RNG.uniform(0.25, 0.9), 2)
        signal = {"anomaly_score": _a}; sig_txt = f"Autoencoder Anomaly Score {_a} 임계 초과"
    elif trigger == "DriftScoreUpdated":
        spc_rule = []; _d = round(RNG.uniform(0.2, 0.6), 2)
        signal = {"is_pm_drift_detected": pm_related, "drift_score": _d, "days_since_last_pm": pm_days}
        sig_txt = f"Drift Score {_d} 임계 초과(분포 이동)"
    else:  # TTTM
        spc_rule = []; _t = round(RNG.uniform(2.1, 4.2), 1)
        severity = "Critical" if _t > 3.0 else "Warning"
        signal = {"tttm_score": _t, "tttm_reference": ref_chamber}
        sig_txt = f"TTTM Score {_t} (기준 {ref_chamber} 대비, >3=Critical)"
    symptom = (f"{chamber} Chamber에서 {sname}({kname})에서 {sig_txt} 감지. "
               f"현재값 {cur_val}{unit}, 정상 기준선 대비 {dev_sigma}σ 이탈.")
    context = (f"Recipe {recipe}, Step 4(메인 플라즈마). "
               + (f"PM(C33 리셋) 이후 {pm_days} wafer 경과 구간. " if pm_related else "PM 무관 구간(장기 운전). ")
               + f"C65 예측 {c65_now} (정상 중앙값 {C65_MED} 대비 상승).")
    analysis = (f"기준 Chamber {ref_chamber} 대비 {sname} scale +{scale_gap}%. "
                f"원인 후보: {', '.join(cause)}. TTTM/Drift 근거로 가설 평가.")
    if arch["action"] == "limit_correction":
        action = f"{sname} 실력치(관리 기준선)를 rolling mean±3σ 기준 {delta_pct:+}% 재산정 (엔지니어 승인 후 섀도 평가). {arch['check']}."
    elif arch["action"] == "maintenance":
        action = f"정비 조치: {arch['check']} (관련 부품: {', '.join(comps)})."
    elif arch["action"] == "ct_trigger":
        action = f"{arch['check']}. PM 후 Qual Wafer 검증 통과 후 재학습 승인."
    elif arch["action"] == "tttm_analysis":
        action = f"{arch['check']}. (다중 챔버 비교 — 시뮬레이터 생성 근거)"
    else:
        action = f"{arch['check']}."
    if success is None:
        outcome = "Info 등급 — 조치 없이 모니터링 유지. 이후 구간 추가 악화 없음."
    elif success:
        outcome = f"조치 후 20 wafer 구간에서 가성알람 {fa_red}% 감소, C65 예측 평균 {c65_red}% 감소, 추가 SPC 위반 없음. 미탐 없음."
    elif missed:
        outcome = f"통과 판정했으나 이후 구간에서 동일 패턴 재발(미탐). 가성알람은 {fa_red}% 감소했으나 C65 개선 {c65_red}%로 부족 → Incident Reopen."
    else:
        outcome = f"개선 제한적(가성알람 {fa_red}% 감소, C65 {c65_red}%) → 조치 무효 판정, 공정 검토 에스컬레이션 검토."

    aliases = SYN.get(sname, [])
    embedding_text = (f"Process: Etch. Module: {arch['module']}. Sensor: {sname} {kname} "
                      f"{' '.join(aliases)}. Signal: {trigger} {sig_txt}. Recipe: {recipe} {' '.join(rparams)}. "
                      f"Defect: C65. Action: {arch['action']}. "
                      f"{'post PM ' if pm_related else ''}chamber {chamber} ref {ref_chamber} "
                      f"scale gap {scale_gap}% {'success' if success else 'fail' if success is False else 'monitor'}.")

    return {
        "doc_id": f"CASE-SEED-{idx:04d}",
        "doc_type": "historical_case",
        "title": f"{sname} {rule} 이상 및 {arch['action']} 사례 ({chamber})",
        "content": {"symptom": symptom, "context": context, "analysis": analysis,
                    "action": action, "outcome": outcome},
        "metadata": {
            "process": "Etch", "module": arch["module"],
            "equipment_id": EQUIP, "chamber_id": chamber, "reference_chamber": ref_chamber, "bay": bay,
            "recipe": recipe, "step": 4,
            "sensor": [sname], "sensor_code": scode,
            "recipe_param": rparams, "related_component": comps,
            "spc_rule": spc_rule, "trigger_signal": trigger, "signal_detail": signal,
            "severity": severity,
            "defect_metric": ["C65"], "c65_value": c65_now,
            "scale_difference_pct": scale_gap, "current_value": cur_val,
            "action_type": arch["action"],
            "pm_related": pm_related, "pm_days_after": pm_days,
            "limit_delta_pct": delta_pct,
            "outcome_success": success, "false_alarm_reduction_pct": fa_red,
            "missed_detection": missed,
            "archetype": arch["id"],
            "data_basis": basis,                  # observed_event | domain_case | simulator
            "provenance": prov,                   # 사람이 읽는 출처 설명 (정직성)
            "anchor_source": DATA_ANCHOR,         # 센서 수치 앵커 출처
            "source": "synthetic_seed",           # 실사례 아님 — 운영 중 approval_records로 대체
            "created_at": date.isoformat(),
        },
        "embedding_text": embedding_text,
    }

def build(n):
    weights = [a["weight"] for a in ARCHETYPES]
    total = sum(weights)
    counts = [max(1, round(n * w / total)) for w in weights]
    while sum(counts) > n: counts[counts.index(max(counts))] -= 1
    while sum(counts) < n: counts[counts.index(min(counts))] += 1
    cases, idx = [], 1
    for arch, c in zip(ARCHETYPES, counts):
        for _ in range(c):
            cases.append(make_case(idx, arch)); idx += 1
    RNG.shuffle(cases)
    for i, c in enumerate(cases, 1):
        c["doc_id"] = f"CASE-SEED-{i:04d}"
    return cases

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=500)
    ap.add_argument("-o", default="historical_cases_seed.jsonl")
    args = ap.parse_args()
    cases = build(args.n)
    with open(args.o, "w", encoding="utf-8") as f:
        for c in cases:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    with open("historical_cases_sample.json", "w", encoding="utf-8") as f:
        json.dump(cases[:5], f, ensure_ascii=False, indent=2)
    from collections import Counter
    stats = {
        "total": len(cases),
        "anchor_source": DATA_ANCHOR,
        "by_action": dict(Counter(c["metadata"]["action_type"] for c in cases)),
        "by_trigger": dict(Counter(c["metadata"]["trigger_signal"] for c in cases)),
        "by_data_basis": dict(Counter(c["metadata"]["data_basis"] for c in cases)),
        "by_archetype": dict(Counter(c["metadata"]["archetype"] for c in cases)),
        "by_severity": dict(Counter(c["metadata"]["severity"] for c in cases)),
        "outcome_success": dict(Counter(str(c["metadata"]["outcome_success"]) for c in cases)),
        "unique_titles": len(set(c["title"] for c in cases)),
    }
    with open("historical_cases_stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
