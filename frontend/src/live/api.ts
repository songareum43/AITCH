// P5-2 실배선 — Gateway 승인 API (vite 프록시: /api/* → :8000/*)
// 원칙: 실패해도 화면은 죽지 않는다 — 목업 폴백 + 상태 표기 (시연 안전망, P5-4와 동일 패턴)
// 계약: POST /approvals/{incident_id} — validate_decision (src/gateway/approvals.py 단일 소스)
//   필수 action·approver / modify→modified_value / reject→reason(+reanalyze)

export type GateAction = "approve" | "modify" | "reject" | "escalate";

export interface DecisionPayload {
  action: GateAction;
  approver: string;
  approver_role?: string;
  reason?: string;
  modified_value?: string;
  reanalyze?: boolean;
}

export interface GateResult {
  /** true = LangGraph resume 실호출 성공 / false = 오프라인·오류 → 목업 폴백 */
  live: boolean;
  detail: string;
}

/** 데모 페르소나 — 로그인 없음, 감사 추적(approver 필수)용 고정 계정 */
export const APPROVER = { approver: "이수민", approver_role: "Etch PE" };

const TIMEOUT_MS = 2500;

export async function postDecision(incidentId: string, p: DecisionPayload): Promise<GateResult> {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), TIMEOUT_MS);
  try {
    const r = await fetch(`/api/approvals/${encodeURIComponent(incidentId)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(p),
      signal: ctl.signal,
    });
    const body = await r.json().catch(() => ({} as Record<string, unknown>));
    if (!r.ok) {
      return { live: false, detail: `게이트 ${r.status} — ${String((body as any).detail ?? "오류")} · 목업 폴백` };
    }
    return { live: true, detail: "LangGraph resume 실행 — approval_records 기록·lifecycle 전이" };
  } catch {
    return { live: false, detail: "게이트 오프라인 — 목업 폴백 (시연 안전망)" };
  } finally {
    clearTimeout(t);
  }
}

/** S3 승인 큐 실배선용 (후속) — PENDING 목록. 실패 시 null → mock 유지 */
export async function fetchPending(): Promise<unknown[] | null> {
  try {
    const r = await fetch("/api/approvals/pending", { signal: AbortSignal.timeout(TIMEOUT_MS) });
    if (!r.ok) return null;
    const b = await r.json();
    return Array.isArray(b?.pending) ? b.pending : null;
  } catch {
    return null;
  }
}

// ---- S3 Incidents 실배선 (2026-07-30) — GET /incidents/recent ----------------
// 리허설 실측에서 백엔드는 관통(알람→Incident)했는데 S3 만 목업이라 아무것도 안 보였다.
export interface LiveIncident {
  incident_id: string;
  chamber_id: string;
  lifecycle: string;              // open|analyzing|pending|verifying|reopened|closed
  incident_type: string | null;   // null=일반 / crazy_spot / regime_transition
  severity_max: string | null;
  priority_score: number | null;
  reopen_count: number;
  is_escalated: boolean;
  claimed_by: string | null;
  created_at: string;
  updated_at: string;
  alarms: number;
  context_score: number;          // max — 분류용(가장 심각한 알람)
  context_score_avg: number | null;  // avg — 전반 수준
  title: string | null;           // agent_reports 최신 supervisor_reason (Agent 미가동이면 null)
  verdict: string | null;
  age_sec: number | null;
}

export async function fetchIncidents(n = 60): Promise<LiveIncident[] | null> {
  try {
    const r = await fetch(`/api/incidents/recent?n=${n}`, { signal: AbortSignal.timeout(TIMEOUT_MS) });
    if (!r.ok) return null;
    const b = await r.json();
    return Array.isArray(b?.incidents) ? b.incidents : null;
  } catch { return null; }
}

/** 증거층 (2026-07-31 — PR #70 서사층/증거층 분리). 화면이 조회 시점에 읽는 현재 데이터. */
export interface EvidenceViolation {
  alert_id: string; alert_ts: string | null;
  sensor: string | null; rule_id: string | null; severity: string | null;
  description: string | null; current_value: number | null; limit_version: string | null;
  is_new: boolean;                 // Brief 생성 이후 편입분
}
export interface IncidentEvidence {
  incident_id: string;
  alarms: number;
  violations: EvidenceViolation[];
  violations_truncated: boolean;   // 목록만 상한 — 집계(alarms)는 전체다
  sensors: string[];
  since_brief: { alarms: number; new_sensors: string[]; stale: boolean };
  brief_version: number | null;
  needs_reanalysis: boolean;
  brief_created_at: string | null;
}

export async function fetchEvidence(incidentId: string): Promise<IncidentEvidence | null> {
  try {
    const r = await fetch(`/api/incidents/${encodeURIComponent(incidentId)}/evidence`,
                          { signal: AbortSignal.timeout(TIMEOUT_MS) });
    if (!r.ok) return null;
    return await r.json();
  } catch { return null; }        // 게이트 오프라인 — 서사층만 표시 (실값 위장 금지)
}

/** [재분석] — 재생성을 사람이 당긴다 (자동 갱신 금지 — pending 이 몰래 바뀌면 감사가 깨진다) */
export async function requestReanalysis(incidentId: string): Promise<boolean> {
  try {
    const r = await fetch(`/api/incidents/${encodeURIComponent(incidentId)}/reanalyze`,
                          { method: "POST", signal: AbortSignal.timeout(TIMEOUT_MS) });
    return r.ok;
  } catch { return false; }
}

// ---------------------------------------------------------------------------
// P6-3 — S11 시뮬레이터 실배선 (RUN = CLI와 동일 효과, 실패 시 목업 연출 폴백)
// ---------------------------------------------------------------------------
export interface SimScenario {
  id: string;
  scenario_id?: string;
  pattern?: string;
  chambers?: string[];
  description?: string;
  ground_truth_type?: string;
  error?: string;
}
export interface SimStatus {
  running: boolean;
  scenario: string | null;
  started_at?: string | null;
  returncode?: number | null;
  last_line?: string | null;
}

export async function fetchScenarios(): Promise<SimScenario[] | null> {
  try {
    const r = await fetch("/api/simulator/scenarios", { signal: AbortSignal.timeout(TIMEOUT_MS) });
    if (!r.ok) return null;
    const b = await r.json();
    return Array.isArray(b?.scenarios) ? b.scenarios : null;
  } catch { return null; }
}

export async function simStatus(): Promise<SimStatus | null> {
  try {
    const r = await fetch("/api/simulator/status", { signal: AbortSignal.timeout(TIMEOUT_MS) });
    return r.ok ? await r.json() : null;
  } catch { return null; }
}

export async function simLogs(n = 60): Promise<string[] | null> {
  try {
    const r = await fetch(`/api/simulator/logs?n=${n}`, { signal: AbortSignal.timeout(TIMEOUT_MS) });
    if (!r.ok) return null;
    const b = await r.json();
    return Array.isArray(b?.lines) ? b.lines : null;
  } catch { return null; }
}

export async function runScenario(id: string, opts?: { delay?: number; limit?: number }):
  Promise<{ ok: boolean; detail: string }> {
  try {
    const r = await fetch(`/api/simulator/scenarios/${encodeURIComponent(id)}/run`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(opts ?? {}), signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    const b = await r.json().catch(() => ({} as any));
    if (!r.ok) return { ok: false, detail: String(b.detail ?? `HTTP ${r.status}`) };
    return { ok: true, detail: `기동 — pid ${b.pid ?? "?"}` };
  } catch { return { ok: false, detail: "게이트 오프라인 — 목업 연출" }; }
}

export async function stopScenario(): Promise<boolean> {
  try {
    const r = await fetch("/api/simulator/stop", { method: "POST", signal: AbortSignal.timeout(TIMEOUT_MS) });
    return r.ok;
  } catch { return false; }
}

/** 수정 값 소프트 가드 — 최종 검증은 엔진(B)·게이트 몫, 프론트는 경고만 (차단 안 함)
 *  "+3.2%" → D6 ±3% / "+0.6σ" → A2 0.5σ */
export function modifyGuard(v: string): string | null {
  const m = v.trim().match(/^([-+]?\d+(?:\.\d+)?)\s*(%|σ|sigma)$/i);
  if (!m) return null;
  const n = Math.abs(parseFloat(m[1]));
  const unit = m[2] === "%" ? "%" : "σ";
  if (unit === "%" && n > 3) return `D6 상한(±3%) 초과 — 엔진 검증에서 반려될 수 있음`;
  if (unit === "σ" && n > 0.5) return `A2 상한(0.5σ) 초과 — 자동 적용 불가, 승인 재심 대상`;
  return null;
}

// ---- P6-4 백엔드 스택 관리 (S11 스택 패널) — GET /stack/status · POST /stack/start|stop ----
export interface StackService {
  name: string; enabled: boolean; running: boolean;
  pid: number | null; returncode: number | null;
  uptime_sec: number | null; last_line: string | null; new_console: boolean;
}

export async function stackStatus(): Promise<StackService[] | null> {
  try {
    const r = await fetch("/api/stack/status", { signal: AbortSignal.timeout(TIMEOUT_MS) });
    if (!r.ok) return null;
    return (await r.json())?.services ?? null;
  } catch { return null; }
}

export async function stackStart(name?: string): Promise<boolean> {
  try {
    const r = await fetch("/api/stack/start", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(name ? { name } : {}), signal: AbortSignal.timeout(20000),
    });
    return r.ok;
  } catch { return false; }
}

export async function stackStop(name?: string): Promise<boolean> {
  try {
    const r = await fetch("/api/stack/stop", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(name ? { name } : {}), signal: AbortSignal.timeout(15000),
    });
    return r.ok;
  } catch { return false; }
}

// ── RTD 3단: 장비 정지 「제안」 상태 (TopBar 칩 + S1 배너 — 2026-08-04) ─────
// 경로① = reference_suspect 연속 K 롤업 (K 는 서버 params rtd_consecutive_k, 8/3 실측 기반 가안 18).
export interface RtdChamberRun { chamber_id: string; open_run: number; fired: boolean }
export interface RtdStatus {
  proposed: boolean;
  lane1: { k: number; chambers: RtdChamberRun[]; max_open_run: number; fired_chambers: string[] };
  lane2: { status: string; isolated_min: number; note: string };
  basis: string;
  scan_rollups: number;
  ts: string;
}
export async function fetchRtdStatus(): Promise<RtdStatus | null> {
  try {
    const r = await fetch("/api/rtd/status", { signal: AbortSignal.timeout(TIMEOUT_MS) });
    if (!r.ok) return null;
    return (await r.json()) as RtdStatus;
  } catch {
    return null;
  }
}
