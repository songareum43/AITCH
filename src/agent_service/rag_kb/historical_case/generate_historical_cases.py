# -*- coding: utf-8 -*-
"""
Historical Case DB seed generator  (Etch FDC RAG · Pipeline E Cold-Start Seeding)
================================================================================
목적 : Cold Start 시딩용 Historical Case 문서를 합성 생성한다.
스키마: config/kb_schema.yaml (KB 5컬렉션 스키마 레퍼런스 v1) 준수 — 평면(flat) payload.
        · 공통 payload 14필드 + historical_case 전용 payload
        · sensor 는 C코드(C11 등)로 기록 (CLAUDE.md 6-4 — 발표용 이름은 표시 계층에서만 변환)
        · action_type 은 Supervisor 4지선다 정렬 (기획서 v4.5 line 629):
            recipe_r2r(공정 조건 이탈) / limit_correction(기준선 노후) /
            maintenance(진짜 장비 이상) / escalation(모두 아님) / monitor
          ※ ct_trigger 제거 — CT 재학습은 조치 옵션이 아니라 별도 다운스트림 루프(v4.5 line 178·637)
        · wafer_disposition(scrap/release/hold/none) 은 action_type과 별개 축(동시 발생)
        · incident_id 로 사건형↔로그형(limit_change_log·recipe_r2r_log)을 연결(형제 관계)

근거 : train_data.csv 전수(123,614행) 실측 통계에 앵커.
        - anchor_constants.json(원본 추출)이 있으면 센서 base/sd·물리바운드·C65·PM델타를 실측으로 override.
        - 없으면 데이터 사전 v3 요약값으로 fallback.
정직성:
        - 증상/조건/센서값/PM 이동 = 실데이터 앵커 → provenance = pm_anchored | domain_case
        - 다중 챔버 TTTM 케이스 = 실데이터 근거 없음 → provenance = simulator
        - 조치→결과(outcome) = Ground Truth 부재 → data_basis 에 '합성' 명시,
          운영 중 실제 approval_records로 점진 대체되는 것을 전제.
사용 : python generate_historical_cases.py  ->  historical_cases_seed.jsonl (+ sample + stats)
"""
import json, random, argparse, datetime as dt, os

RNG = random.Random(20260706)  # 재현성

# ── enum (config/kb_schema.yaml 미러 — 단일 소스는 yaml, 여기선 self-check용) ──
KB_TYPE = "historical_case"
ACTION_TYPES = {"recipe_r2r", "limit_correction", "maintenance", "monitor", "escalation"}
WAFER_DISPOSITIONS = {"scrap", "release", "hold", "none"}
PROVENANCE = {"manual", "pm_anchored", "domain_case", "simulator", "synthetic_seed"}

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
# 센서(측정) → 튜닝 대상 recipe setpoint C코드 매핑.
#   출처: 데이터 사전(피처 판정 시트) — 확정 setpoint: C1=RF Power설정, C4/C5=가스 Setpoint A/B,
#   C48=Main Gas Flow 설정, C57=밸브/유량 제어 축, C54/C56=RF Match Load/Tune 축.
#   ※ "바꾼 것"(recipe R2R parameter_id)은 반드시 C코드로 기록 (CLAUDE.md 6-4). 발표용 이름 금지.
RECIPE_SETPOINT = {
    "C11": ["C1"],        # DC Self-Bias ← RF Power 설정
    "C31": ["C1"],        # RF Forward  ← RF Power 설정
    "C62": ["C1"],        # Vpp         ← RF Power 설정
    "C48": ["C4", "C5"],  # Main Gas Flow ← 가스 Setpoint A/B
    "C15": ["C4"],        # Gas Flow A 실측 ← 가스 Setpoint A
    "C57": ["C57"],       # 밸브/유량 제어 축(설정값 자체)
    "C58": ["C57"],       # He Backside ← 제어 축 C57
    "C32": ["C54", "C56"],# Reflected ← RF Match 축
    "C18": ["C54", "C56"],# Match Err ← RF Match 축
    "C17": [], "C9": [], "C25": [], "C50": [],  # 온도·드리프트·EP: 확정 setpoint 코드 없음
}
C65_MIN, C65_MAX, C65_MED = 503, 1678, 1012    # 실측: Target 범위·중앙값
PM_MAX = 74                                     # C33 PM 경과 카운터 최대
RECIPES = ["C6_0", "C6_1"]                      # 2종 (C6_1은 2019-01-01부터)
CHAMBERS = [f"E14_{i}" for i in range(1, 5)]    # 단일 설비 4개 챔버 (멘토 확인: 단일 장비 4~5 챔버)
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

# ── 아키타입: 실데이터 앵커 센서 + 물리적으로 타당한 원인/조치 (action_type = 4지선다 정렬) ──
ARCHETYPES = [
    # ③ 기준선 노후 → limit_correction
    dict(id="A1", sensor="C11", rules=["N3","N2"], severity="Warning", pm=True,  action="limit_correction",
         cause=["PM 후 챔버 상태 이동","기준선 노후"], weight=90, module="Plasma Etch",
         check="PM 후 정상 이동 판정 시 실력치(rolling mean±3σ) 재산정"),
    dict(id="A6", sensor="C48", rules=["N2","N6"], severity="Warning", pm=False, action="limit_correction",
         cause=["MFC 응답 지연","Gas Line 공급 이상"], weight=40, module="Gas Delivery",
         check="MFC Calibration·가스 유량 실력치 재산정"),
    dict(id="A8", sensor="C11", rules=["N2","N3"], severity="Warning", pm=True,  action="limit_correction",
         cause=["PM 후 다중 센서 동시 Drift","기준선 노후"], weight=45, module="Plasma Etch",
         check="PM 후 분포 이동 확인 → 실력치 재산정 (CT 재학습은 별도 PM Cycle 트리거로 자동)"),
    dict(id="A10", sensor="C11", rules=["N5"], severity="Warning", pm=True, action="limit_correction",
         cause=["Seasoning 불충분","PM 직후 기준선 노후"], weight=35, module="Plasma Etch",
         check="추가 Seasoning 또는 PM 이후 구간 실력치 재산정"),
    # ① 진짜 장비 이상 → maintenance (+ 스크랩 동반)
    dict(id="A2", sensor="C32", rules=["N1","N5"], severity="Critical", pm=False, action="maintenance",
         cause=["Match Network 튜닝 불량","Plasma Coupling 이상"], weight=55, module="Plasma Etch",
         check="Match Network 점검 및 RF 반사파 원인 조치"),
    dict(id="A3", sensor="C18", rules=["N4","N3"], severity="Warning", pm=False, action="maintenance",
         cause=["Matching Network 불안정","온도 제어기 Hunting"], weight=40, module="Plasma Etch",
         check="Match Network Tune/Load 축 점검"),
    dict(id="A4", sensor="C17", rules=["N2","N3"], severity="Warning", pm=False, action="maintenance",
         cause=["ESC 냉각 효율 저하","He Backside Cooling 이상"], weight=45, module="Thermal",
         check="He Pressure·Chuck 온도 제어 조건 점검"),
    dict(id="A5", sensor="C62", rules=["N5","N8"], severity="Warning", pm=True,  action="maintenance",
         cause=["Plasma Stability 저하","Seasoning 불충분"], weight=40, module="Plasma Etch",
         check="RF Generator·Seasoning 상태 점검"),
    dict(id="A7", sensor="C57", rules=["N1","N3"], severity="Warning", pm=False, action="maintenance",
         cause=["Throttle Valve 동작 이상","Vacuum Leak 의심"], weight=30, module="Vacuum",
         check="Valve Calibration·Leak Check"),
    dict(id="A11", sensor="C11", rules=["N7","N8"], severity="Warning", pm=False, action="maintenance",
         cause=["Tool-to-Tool Matching 불량","Chamber Mismatch"], weight=35, module="TTTM", tttm=True,
         check="Chamber Matching 점검·조정 (TTTM scale gap 분석 근거)"),
    dict(id="A12", sensor="C50", rules=["N3","N6"], severity="Warning", pm=True, action="maintenance",
         cause=["Chamber Wall Condition 변화","Endpoint Window Contamination"], weight=20, module="Endpoint",
         check="Endpoint Calibration·Chamber Clean·Over-Etch Time 보정"),
    # ② 공정 조건 이탈 → recipe_r2r (SHAP+Process KB 기반 setpoint 튜닝안 · v4.5 옵션①)
    dict(id="R1", sensor="C48", rules=["N2","N6"], severity="Warning", pm=False, action="recipe_r2r",
         cause=["공정 조건 이탈 — 가스 유량 setpoint 편이","레시피 최적점 이동"], weight=40, module="Gas Delivery",
         check="SHAP 기여 상위 가스 유량 파라미터 setpoint 튜닝안 (Process KB 근거) → 승인 후 시뮬레이터 반영·효과 검증"),
    dict(id="R2", sensor="C11", rules=["N2","N3"], severity="Warning", pm=False, action="recipe_r2r",
         cause=["RF Bias 조건 이탈","Bias power setpoint 편이"], weight=35, module="Plasma Etch",
         check="RF Bias power setpoint 튜닝안 (SHAP 기반) → 승인 후 시뮬레이터 반영·효과 검증"),
    dict(id="R3", sensor="C57", rules=["N3","N5"], severity="Warning", pm=False, action="recipe_r2r",
         cause=["압력 조건 이탈","Throttle/APC setpoint 편이"], weight=20, module="Vacuum",
         check="Pressure setpoint 튜닝안 (SHAP+Process KB) → 승인 후 시뮬레이터 반영·효과 검증"),
    # ④ 모두 아님 → escalation (반복 재발/다중 Chamber 동시 열화)
    dict(id="X1", sensor="C11", rules=["N2","N8"], severity="Critical", pm=False, action="escalation",
         cause=["반복 조치에도 재발","다중 Chamber 동시 열화 의심"], weight=18, module="Process Review",
         check="판정 불가 — 근거 패키지(사건 이력·시도된 조치·Evidence Card) 정리해 공정팀 에스컬레이션"),
    # 모니터링 (조치 불요)
    dict(id="A9", sensor="C25", rules=["N6","N2"], severity="Info", pm=False, action="monitor",
         cause=["Chamber Aging 초기","Showerhead/ESC 열화 초기"], weight=25, module="Plasma Etch",
         check="모니터링 유지 — 조치 불요(Info 기록)"),
]

# 아키타입별 감지 신호(trigger) — fdc.alert 이벤트 스키마 정합
#   SPCViolationDetected(Nelson) / OutlierDetected(AE Anomaly) / DriftScoreUpdated(Drift) / TTTM
TRIGGERS = {
    "A1": ["DriftScoreUpdated", "SPCViolationDetected"], "A2": ["SPCViolationDetected", "OutlierDetected"],
    "A3": ["SPCViolationDetected"], "A4": ["DriftScoreUpdated", "SPCViolationDetected"],
    "A5": ["OutlierDetected", "SPCViolationDetected"], "A6": ["SPCViolationDetected", "DriftScoreUpdated"],
    "A7": ["SPCViolationDetected"], "A8": ["OutlierDetected", "DriftScoreUpdated"],
    "A9": ["DriftScoreUpdated", "SPCViolationDetected"], "A10": ["DriftScoreUpdated", "SPCViolationDetected"],
    "A11": ["TTTM"], "A12": ["SPCViolationDetected"],
    "R1": ["DriftScoreUpdated", "SPCViolationDetected"], "R2": ["SPCViolationDetected", "DriftScoreUpdated"],
    "R3": ["SPCViolationDetected"], "X1": ["OutlierDetected", "SPCViolationDetected"],
}

SYN = {  # 도메인 동의어 (text 확장 — 검색 recall)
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
    """센서 물리 바운드(PHYS) 내로 값을 클램프한다."""
    lo, hi = PHYS.get(scode, (-1e9, 1e9))
    return round(min(max(v, lo), hi), 2)


def pick_disposition(action, severity):
    """action_type·severity에 따른 웨이퍼 처분(요약)을 반환한다 — action_type과 별개 축.

    v4.5 라우팅: 진짜 장비 이상 = 정비+스크랩 / 실력치 재설정 = wafer 정상(release) /
    escalation = 판정 보류(hold) / monitor = 처분 없음(none).
    """
    if action == "maintenance":
        return "scrap" if (severity == "Critical" or RNG.random() < 0.4) else "release"
    if action == "recipe_r2r":
        return "scrap" if RNG.random() < 0.3 else "release"   # 기 처리분 평가 후 대부분 release
    if action == "limit_correction":
        return "release" if RNG.random() < 0.6 else "none"    # 기준선만 갱신, wafer 정상
    if action == "escalation":
        return "hold"
    return "none"  # monitor


def make_case(arch):
    """아키타입 1건으로부터 Doc v1(kb_schema.yaml) 평면 스키마의 Historical Case 레코드를 합성한다."""
    scode = arch["sensor"]
    sname, kname, base, sd, unit, _rp, comps = SENSORS[scode]
    rparams = RECIPE_SETPOINT.get(scode, [])   # 튜닝 대상 setpoint = C코드 (6-4)
    action = arch["action"]
    assert action in ACTION_TYPES, f"unknown action_type: {action}"
    rule = RNG.choice(arch["rules"])
    chamber = RNG.choice(CHAMBERS)
    ref_chamber = RNG.choice([c for c in CHAMBERS if c != chamber])
    recipe = RNG.choice(RECIPES)
    pm_related = arch["pm"] and RNG.random() < 0.85
    pm_days = RNG.randint(0, 12) if pm_related else RNG.randint(20, PM_MAX)

    # ── provenance(enum) + data_basis(정직성 서술) ──
    if arch.get("tttm"):
        provenance = "simulator"
        prov_txt = "다중 챔버 TTTM 비교 — 단일 챔버 데이터엔 원천적으로 없음(시뮬레이터 생성)"
    elif arch["id"] in {"A1", "A8", "A10"} and pm_related:
        provenance = "pm_anchored"
        prov_txt = "실제 PM 리셋 이벤트 1건(train_data.csv wafer~3692)의 실측 패턴(+4.38%)에 앵커한 합성 케이스"
    else:
        provenance = "domain_case"
        prov_txt = "Etch 공정 도메인 지식 사례 — 우리 로그엔 미기록. 센서값은 실측 범위 앵커"

    direction = 1 if (scode in POS_ONLY or RNG.random() < 0.5) else -1
    dev_sigma = round(RNG.uniform(2.2, 5.5), 1)
    cur_val = clamp(scode, base + direction * dev_sigma * sd)
    scale_gap = round(RNG.uniform(2.0, 6.5), 1)
    c65_now = (RNG.randint(C65_MED, C65_MAX) if action not in {"monitor"}
               else RNG.randint(max(C65_MIN, C65_MED - 150), C65_MED + 150))

    # ── 결과(합성): 성공 다수 + 부분성공/미탐 섞어 reranker hard-negative 확보 ──
    if action in {"monitor", "escalation"}:
        is_success, fa_red, c65_red, missed_txt = None, None, None, None
    else:
        roll = RNG.random()
        if roll < 0.72:
            is_success, missed_txt = True, None
            fa_red = round(RNG.uniform(45, 78), 1); c65_red = round(RNG.uniform(10, 22), 1)
        elif roll < 0.88:
            is_success, missed_txt = False, None
            fa_red = round(RNG.uniform(5, 20), 1);  c65_red = round(RNG.uniform(-2, 6), 1)
        else:
            is_success, missed_txt = False, "통과 판정했으나 이후 구간에서 동일 패턴 재발(미탐) → Incident Reopen"
            fa_red = round(RNG.uniform(30, 55), 1); c65_red = round(RNG.uniform(-8, 2), 1)

    # ── delta_pct: limit_correction=실력치 재산정폭 / recipe_r2r=setpoint 튜닝폭 ──
    delta_pct = None
    if action == "limit_correction":
        _rs = REAL_PM_SHIFT.get(scode)
        if pm_related and _rs is not None and abs(_rs) > 0.2:
            delta_pct = round(_rs + RNG.uniform(-0.6, 0.6), 1)
        else:
            delta_pct = round(direction * RNG.uniform(2.5, 5.0), 1)
    elif action == "recipe_r2r":
        # params.yaml D6 recipe_delta_max_pct=3.0 상한 (초과 = 에스컬레이션) — 튜닝폭 ±3% 이내
        delta_pct = round(-direction * RNG.uniform(1.0, 3.0), 1)  # 편이 반대 방향 보정 튜닝

    date = dt.date(2025, RNG.randint(1, 12), RNG.randint(1, 28))
    root_cause = arch["cause"][0]

    # ── 감지 신호(trigger) ──
    trigger = RNG.choice(TRIGGERS[arch["id"]])
    severity = arch["severity"]
    nelson_rule = None
    if trigger == "SPCViolationDetected":
        nelson_rule = rule
        sig_txt = f"Nelson Rule {rule}({NELSON[rule]})"
    elif trigger == "OutlierDetected":
        _a = round(RNG.uniform(0.25, 0.9), 2)
        sig_txt = f"Autoencoder Anomaly Score {_a} 임계 초과"
    elif trigger == "DriftScoreUpdated":
        _d = round(RNG.uniform(0.2, 0.6), 2)
        sig_txt = f"Drift Score {_d} 임계 초과(분포 이동)"
    else:  # TTTM
        _t = round(RNG.uniform(2.1, 4.2), 1)
        severity = "Critical" if _t > 3.0 else "Warning"
        sig_txt = f"TTTM Score {_t} (기준 {ref_chamber} 대비, >3=Critical)"

    # ── 조치 서술(action_taken) ──
    if action == "limit_correction":
        action_taken = (f"{scode}({sname}) 실력치(관리 기준선)를 rolling mean±3σ 기준 {delta_pct:+}% 재산정 "
                        f"(엔지니어 승인 후 섀도 평가). {arch['check']}.")
    elif action == "recipe_r2r":
        action_taken = (f"{arch['check']}. 대상 파라미터: {', '.join(rparams)}, 튜닝폭 {delta_pct:+}%.")
    elif action == "maintenance":
        action_taken = f"정비 조치: {arch['check']} (관련 부품: {', '.join(comps)})."
    elif action == "escalation":
        action_taken = f"{arch['check']}."
    else:  # monitor
        action_taken = f"{arch['check']}."

    # ── 결과 서술 ──
    if action == "monitor":
        outcome = "Info 등급 — 조치 없이 모니터링 유지. 이후 구간 추가 악화 없음."
    elif action == "escalation":
        outcome = "시스템 조치 범위 밖 — 공정팀 이관. 근거 패키지 전달."
    elif is_success:
        outcome = f"조치 후 20 wafer 구간에서 가성알람 {fa_red}% 감소, C65 예측 평균 {c65_red}% 감소, 추가 SPC 위반 없음."
    elif missed_txt:
        outcome = f"{missed_txt}. 가성알람 {fa_red}% 감소했으나 C65 개선 {c65_red}%로 부족."
    else:
        outcome = f"개선 제한적(가성알람 {fa_red}% 감소, C65 {c65_red}%) → 조치 무효 판정, 공정 검토 에스컬레이션 검토."

    # ── text: 임베딩 대상 서사 (증상+조건+분석+조치+결과 + 동의어 확장) ──
    aliases = SYN.get(sname, [])
    symptom = (f"{chamber} Chamber {scode}({sname}, {kname})에서 {sig_txt} 감지. "
               f"현재값 {cur_val}{unit}, 정상 기준선 대비 {dev_sigma}σ 이탈.")
    context = (f"Recipe {recipe}, Step 4(메인 플라즈마). "
               + (f"PM(C33 리셋) 이후 {pm_days} wafer 경과 구간. " if pm_related else "PM 무관 구간(장기 운전). ")
               + f"C65 예측 {c65_now}(정상 중앙값 {C65_MED} 대비).")
    analysis = (f"기준 Chamber {ref_chamber} 대비 {sname} scale +{scale_gap}%. "
                f"원인 후보: {', '.join(arch['cause'])}. TTTM/Drift 근거로 가설 평가 → {action}.")
    text = (f"{symptom} {context} {analysis} 조치: {action_taken} 결과: {outcome} "
            f"[{sname} {' '.join(aliases)} {arch['module']} {' '.join(rparams)}]")

    return {
        # ── 공통 payload (kb_schema.yaml common_payload 14필드) ──
        "doc_id": None,          # build()에서 최종 부여 (CASE-SEED-####)
        "chunk_id": None,        # build()에서 부여
        "kb_type": KB_TYPE,
        "text": text,
        "title": f"{scode}({sname}) {trigger} {action} 사례 ({chamber})",
        "source": "historical_cases_seed (generator)",
        "section_page": "-",     # 합성 → 원문 위치 없음
        "equipment": EQUIP,
        "chamber": chamber,
        "sensor": scode,         # C코드 (CLAUDE.md 6-4)
        "rule_id": nelson_rule,  # Nelson (SPC 트리거일 때만, 아니면 null)
        "pm_proximity": pm_days if pm_related else None,
        "provenance": provenance,
        "created_at": date.isoformat(),
        # ── historical_case 전용 payload ──
        "incident_id": None,     # build()에서 부여 (INC-YYYYMMDD-CHAMBER-####)
        "case_id": None,         # build()에서 부여 (CASE-YYYYMMDD-CHAMBER-####)
        "nelson_rule": nelson_rule,
        "trigger_signal": trigger,
        "root_cause": root_cause,
        "action_type": action,
        "action_taken": action_taken,
        "wafer_disposition": pick_disposition(action, severity),
        "delta_pct": delta_pct,
        "outcome_false_alarm_reduction_pct": fa_red,
        "outcome_missed_detection": missed_txt,
        "is_success": is_success,
        "data_basis": f"{prov_txt}. 센서 앵커: {DATA_ANCHOR}. 조치·결과는 합성(synthetic_seed) — 운영 중 approval_records로 대체.",
        # ── 부가 메타(계약 외 · 분석/필터 편의) ──
        "severity": severity,
        "archetype": arch["id"],
        "scale_difference_pct": scale_gap,
        "current_value": cur_val,
        "c65_value": c65_now,
        "recipe": recipe,
        "recipe_param": rparams,
    }


def build(n):
    """가중치 비례로 아키타입을 배분해 n건을 생성하고, 셔플 후 id(doc/chunk/incident/case)를 부여한다."""
    weights = [a["weight"] for a in ARCHETYPES]
    total = sum(weights)
    counts = [max(1, round(n * w / total)) for w in weights]
    while sum(counts) > n: counts[counts.index(max(counts))] -= 1
    while sum(counts) < n: counts[counts.index(min(counts))] += 1
    cases = []
    for arch, c in zip(ARCHETYPES, counts):
        for _ in range(c):
            cases.append(make_case(arch))
    RNG.shuffle(cases)
    for i, rec in enumerate(cases, 1):
        d8 = rec["created_at"].replace("-", "")
        ch = rec["chamber"]
        rec["doc_id"] = f"CASE-SEED-{i:04d}"
        rec["chunk_id"] = f"CASE-SEED-{i:04d}-c0"
        rec["incident_id"] = f"INC-{d8}-{ch}-{i:04d}"   # 로그형(limit/recipe)과 연결할 앵커
        rec["case_id"] = f"CASE-{d8}-{ch}-{i:04d}"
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
        "schema": "kb_schema.yaml v1 (flat, historical_case)",
        "anchor_source": DATA_ANCHOR,
        "by_action_type": dict(Counter(c["action_type"] for c in cases)),
        "by_wafer_disposition": dict(Counter(c["wafer_disposition"] for c in cases)),
        "by_trigger": dict(Counter(c["trigger_signal"] for c in cases)),
        "by_provenance": dict(Counter(c["provenance"] for c in cases)),
        "by_archetype": dict(Counter(c["archetype"] for c in cases)),
        "by_severity": dict(Counter(c["severity"] for c in cases)),
        "is_success": dict(Counter(str(c["is_success"]) for c in cases)),
        "unique_titles": len(set(c["title"] for c in cases)),
    }
    with open("historical_cases_stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
