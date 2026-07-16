// AITCH S1 목업 데이터 (베이스) — 계약/DB 문법(INC-ID·C코드·lifecycle) 준수.
// 라이브 흐름은 src/live/useLiveFdc.ts 가 이 베이스 위에 노이즈/스트림을 얹는다.
// 실배선 시: useLiveFdc 내부를 WebSocket/API 구독으로 교체.

export type Severity = "normal" | "warning" | "critical" | "provisional" | "pm";
export type QueueStatus = "reopen" | "analyzing" | "pending";

export interface ShapItem {
  name: string;   // 표시명 (sensor_map)
  code: string;   // C코드 (헌법 6-4)
  val: number;
  pct: number;
}

export interface Chamber {
  id: string;
  bay: string;
  sev: Severity;
  recipe: string;
  rev: number;
  alarmText: string | null;
  /** 수치 베이스 (PM 챔버는 null) */
  sensors: { c11: number; c32: number; c17: number; c4: number } | null;
  c4Alarm: boolean;
  drift: number | null;
  c65: number | null;
  shap: ShapItem[];
  nelson: string | null;
  /** UCL(+3σ) y좌표 — 곡선·초기 이력은 라이브 레이어가 σ 레벨(drift)에서 합성 */
  ucl: number;
  /** LIVE 헤드 툴팁 표시 (critical 챔버) — Nelson 밴드는 라이브에서 UCL 위반 연속 구간으로 자동 산출 */
  liveMarker?: boolean;
  /** 장비 가동 상태 (표시용) */
  runState: "RUN" | "IDLE" | "PM";
  /** SPC 차트의 관리 대상 — Chamber×Recipe×Step 관리 단위 명시 (센서 · 스텝 · 윈도우) */
  spcLabel: string;
  /** 현행 관리선 버전 · 최근 재설정일 */
  limitVer: string;
  /** C65 예측 신뢰도 (0~1, PM은 null) */
  predConf: number | null;
  deltaLabel: string;
  /** 칩 보조표기 강제 (PROV/PM 등 비수치) */
  tagOverride?: string;
}

export interface Incident {
  id: string;
  chamber: string;
  sev: "critical" | "warning";
  title: string;
  alarms: number;
  ageMin: number;           // 경과(분) — 라이브에서 +1/분
  status: QueueStatus;
  owner: { name: string; color: string } | null;
}

export const chambers: Chamber[] = [
  {
    id: "CH1", bay: "BAY 3", sev: "normal", recipe: "OX-ETCH-114", rev: 4, alarmText: null,
    sensors: { c11: -63.8, c32: 2, c17: 60.9, c4: 421.0 }, c4Alarm: false,
    drift: 0.41, c65: 2451,
    shap: [
      { name: "DC bias", code: "C11", val: 0.18, pct: 36 },
      { name: "Gas flow", code: "C4", val: 0.12, pct: 24 },
    ],
    nelson: null,
    ucl: 58, deltaLabel: "-0.1σ TODAY · C11 DC BIAS",
    runState: "RUN", spcLabel: "C11 · STEP 4 · SETTLED", limitVer: "v2 · 07/01", predConf: 0.92,
  },
  {
    id: "CH2", bay: "BAY 3", sev: "normal", recipe: "OX-ETCH-114", rev: 4, alarmText: null,
    sensors: { c11: -64.2, c32: 3, c17: 61.7, c4: 419.4 }, c4Alarm: false,
    drift: 0.72, c65: 2438,
    shap: [
      { name: "Chamber temp", code: "C17", val: 0.21, pct: 42 },
      { name: "DC bias", code: "C11", val: 0.14, pct: 28 },
    ],
    nelson: null,
    ucl: 58, deltaLabel: "+0.1σ TODAY · C17 TEMP",
    runState: "RUN", spcLabel: "C17 · STEP 2 · SETTLED", limitVer: "v2 · 07/01", predConf: 0.9,
  },
  {
    id: "CH3", bay: "BAY 3", sev: "critical", recipe: "OX-ETCH-114", rev: 4,
    alarmText: "⚠ ALARM · C4 GAS FLOW",
    sensors: { c11: -64.9, c32: 8, c17: 61.4, c4: 418.2 }, c4Alarm: true,
    drift: 3.42, c65: 1284,
    shap: [
      { name: "Gas flow", code: "C4", val: 0.41, pct: 82 },
      { name: "DC bias", code: "C11", val: 0.27, pct: 54 },
    ],
    nelson: "N2 · 9점 연속 편향 · C4",
    ucl: 58, liveMarker: true,
    deltaLabel: "+0.4σ TODAY · C4 GAS FLOW",
    runState: "RUN", spcLabel: "C4 · STEP 4 · SETTLED", limitVer: "v3 · 07/12", predConf: 0.78,
  },
  {
    id: "CH4", bay: "BAY 3", sev: "warning", recipe: "OX-ETCH-114", rev: 4, alarmText: null,
    sensors: { c11: -65.6, c32: 4, c17: 62.8, c4: 417.1 }, c4Alarm: false,
    drift: 2.13, c65: 2395,
    shap: [
      { name: "DC bias", code: "C11", val: 0.31, pct: 62 },
      { name: "RF reflect", code: "C32", val: 0.19, pct: 38 },
    ],
    nelson: null,
    ucl: 58, deltaLabel: "+0.3σ TODAY · C11 DC BIAS",
    runState: "RUN", spcLabel: "C11 · STEP 4 · SETTLED", limitVer: "v2 · 07/05", predConf: 0.86,
  },
  {
    id: "CH5", bay: "BAY 3", sev: "provisional", recipe: "OX-ETCH-114", rev: 4, alarmText: null,
    sensors: { c11: -64.4, c32: 3, c17: 61.2, c4: 420.3 }, c4Alarm: false,
    drift: 1.8, c65: 2406,
    shap: [
      { name: "Gas flow", code: "C4", val: 0.16, pct: 32 },
      { name: "Chamber temp", code: "C17", val: 0.11, pct: 22 },
    ],
    nelson: null,
    ucl: 58, deltaLabel: "가한계 Phase 1 · 광폭 관리선",
    tagOverride: "PROV",
    runState: "RUN", spcLabel: "C4 · STEP 3 · SETTLED", limitVer: "PROV P1", predConf: 0.81,
  },
  {
    id: "CH6", bay: "BAY 3", sev: "pm", recipe: "OX-ETCH-114", rev: 4, alarmText: null,
    sensors: null, c4Alarm: false,
    drift: null, c65: null,
    shap: [], nelson: null,
    ucl: 58, deltaLabel: "PM 진행 중 · 데이터 없음",
    tagOverride: "PM",
    runState: "PM", spcLabel: "C11 · STEP 4 · —", limitVer: "v1", predConf: null,
  },
];

export const incidents: Incident[] = [
  {
    id: "INC-20260713-CH3-001", chamber: "CH3", sev: "critical",
    title: "실력치 재설정 권고 — C11 기준선 노후", alarms: 4, ageMin: 23,
    status: "reopen", owner: { name: "박", color: "#33739c" },
  },
  {
    id: "INC-20260714-CH3-002", chamber: "CH3", sev: "critical",
    title: "RF 반사파 급등 — 매칭 네트워크 열화 의심", alarms: 2, ageMin: 8,
    status: "analyzing", owner: null,
  },
  {
    id: "INC-20260714-CH4-001", chamber: "CH4", sev: "warning",
    title: "드리프트 2.1σ — 다음 로트 전 시뮬 권고", alarms: 1, ageMin: 41,
    status: "pending", owner: { name: "이", color: "#2fc9a7" },
  },
  {
    id: "INC-20260714-CH5-001", chamber: "CH5", sev: "warning",
    title: "가한계 운영 중 — Phase 2 재산정 대기", alarms: 3, ageMin: 72,
    status: "pending", owner: null,
  },
  {
    id: "INC-20260713-CH1-004", chamber: "CH1", sev: "warning",
    title: "C32 센서 노이즈 증가 — 케이블 점검", alarms: 1, ageMin: 125,
    status: "pending", owner: { name: "김", color: "#e8b25c" },
  },
];

export const varStats = {
  amount: "$214,000", hold: 12, scrap: 3, verify: 9,
  basis: "HOLD 12 wafer × 평균 wafer 가치 ≈ $17.8K (C65 예측 손실 환산)",
};

/** 조치 & 효과 — 승인 게이트 통과 후 적용된 조치와 검증 상태 (closed loop의 '검증' 단계) */
export interface ActionItem {
  id: string;
  type: "LIM" | "RCP" | "MNT";
  title: string;
  chamber: string;
  at: string;
  status: "applied" | "verifying" | "confirmed";
  /** 핵심 효과 지표 (검증 결과) */
  metric: string;
  /** 섀도/검증 진행 wafer (done, total) — 없으면 바 미표시 */
  progress?: [number, number];
}
export const actions: ActionItem[] = [
  {
    id: "LIM-20260714-CH3-002", type: "LIM", title: "C11 실력치 +4.1% 재설정",
    chamber: "CH3", at: "10:24", status: "verifying",
    metric: "가성알람 -62% · 미탐 0", progress: [23, 30],
  },
  {
    id: "RCP-20260713-CH2-001", type: "RCP", title: "C1 RF Power -1.3% 튜닝",
    chamber: "CH2", at: "어제 16:02", status: "confirmed",
    metric: "C65 예측 -9%", progress: [30, 30],
  },
  {
    id: "MNT-20260712-CH6-001", type: "MNT", title: "Focus Ring 교체 + PM",
    chamber: "CH6", at: "어제 09:40", status: "applied",
    metric: "Qual 5장 대기 · 판정 후 복귀",
  },
];

/** 플릿 전체 웨이퍼 스트림 1건 — ch = 해당 wafer를 처리한 챔버 (시뮬레이터 라운드로빈), lot = 소속 LOT */
export interface PulseItem { wafer: string; c65: number; warn: boolean; ch: string; lot: string }
export const initialPulse: PulseItem[] = [
  { wafer: "W26-0714-1201", c65: 2447, warn: false, ch: "CH2", lot: "L231" },
  { wafer: "W26-0714-1200", c65: 2431, warn: false, ch: "CH1", lot: "L231" },
  { wafer: "W26-0714-1199", c65: 2388, warn: true, ch: "CH3", lot: "L230" },
  { wafer: "W26-0714-1198", c65: 2455, warn: false, ch: "CH5", lot: "L230" },
  { wafer: "W26-0714-1197", c65: 2442, warn: false, ch: "CH4", lot: "L230" },
];
export const pulseNextNo = 1202;

export const kpis = { today: 12, avgResp: "18m", miss: "0%" };

export const copilot = {
  verdictTitle: "Supervisor 판정",
  verdict: "CH3 RF 반사파 급등 — 기준선 노후 1위 (0.78), 공정 이탈 2위. 실력치 재설정안 준비됨.",
  src: "fdc.alert × 4 · SHAP C11 +0.42",
  cases: [
    { k: "CASE-0912", v: "sim 0.91 · 83%" },
    { k: "EM-114 §4.2", v: "MATCH NET" },
  ],
};

export const site = {
  fab: "FAB A", org: "SK HYNIX", cycle: "CYCLE 424", bay: "BAY 3",
  versions: "LGBM v1 · AE v1",
};

export const fmtAge = (m: number): string =>
  m < 60 ? `${m}m` : `${Math.floor(m / 60)}h${String(m % 60).padStart(2, "0")}`;
