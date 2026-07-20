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
