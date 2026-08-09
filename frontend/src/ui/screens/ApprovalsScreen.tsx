import { useEffect, useMemo, useState } from "react";
import { briefs, incidentsAll, markerProposal, seedProposal, type Brief, type Incident } from "../../mock/fdc";
import { APPROVER, fetchEvidence, fetchPending, modifyGuard, postDecision, requestReanalysis,
         type DecisionPayload, type GateResult, type IncidentEvidence } from "../../live/api";

/** S4 승인 센터 — TypeBot형 가로 선택지 체인 (정의서 v1.6: 쓰기(resume)는 이 체인에서만) */
const VERDICT_COLOR: Record<string, string> = {
  equipment_fault: "var(--pink)", process_shift: "var(--mint)",
  baseline_aging: "var(--blue)", escalate: "var(--alarm)",
};
const VERDICT_KO: Record<string, string> = {
  equipment_fault: "진짜 장비 이상", process_shift: "공정 조건 이탈",
  baseline_aging: "기준선 노후", escalate: "에스컬레이션",
};
/** A-warn 누적 표류 (2026-08-07) — gateway `fetch_pending` 이 동봉한 필드를 읽는다.
 *
 *  왜 필요한가: 엔진의 누적 가드(A3)는 reset_ref 기준이라 **승인할 때마다 기준이 갱신**돼
 *  누적이 리셋된다. 그래서 "매번 상한 안이었는데 총합으로는 크게 밀린" 상태를 아무도 못 본다
 *  (B 실측: C11 11회 승인 → 3.7σ). 이 배지가 그 총합을 승인 화면에 올린다.
 *
 *  **비차단**(헌법 1-1): 승인 버튼을 막지 않고 판단 재료만 준다. 값이 없으면(신규 그룹·σ 퇴화)
 *  배지도 없다 — 근거 없는 경고는 경고를 무디게 만든다. */
function cumDrift(row: any): { sigma: number; sensor: string | null; warned: boolean; thr: number | null } | null {
  const s = row?.cum_from_initial_sigma;
  if (typeof s !== "number") return null;
  return { sigma: s, sensor: row?.cum_worst_sensor ?? null,
           warned: !!row?.is_cum_warned, thr: row?.cum_warn_sigma ?? null };
}

/** 실 PENDING 행 + Brief 원문(original_value) — 목업 카드 앞에 병합 (P5-2b, 2026-07-24) */
type LiveInc = Incident & { live?: boolean; ov?: any; row?: any; cum?: ReturnType<typeof cumDrift> };

/** 경로③ 죽은 구간(게이트웨이 pool 빌드, ~2026-07-31)의 PENDING 은 original_value 가 {} —
 *  fetch_pending 이 동봉한 agent_reports SUP 행(brief_*)으로 Brief 원문 형태를 재조립한다.
 *  (orchestrator fetch_bundle 과 대칭 — verdict 관례 매핑 포함) */
const OPT_VERDICT: Record<string, string> = {
  limit_option: "baseline_aging", recipe_option: "process_shift",
  manual_option: "equipment_fault", escalate: "escalate",
};
/** C 실 리포트의 evidence_cards[{evidence:[{source_type,snippet}]}] → 근거 문자열 배열 */
const cardLines = (o: any): string[] =>
  (o?.evidence_cards ?? []).flatMap((c: any) =>
    (c?.evidence ?? []).map((e: any) => `[${e.source_type}] ${e.snippet}`));
const briefFromRow = (r: any) => {
  if (!r || (r.brief_selected == null && r.brief_reason == null)) return undefined;
  const po = {
    recipe_option: r.brief_recipe_option ?? {},
    limit_option: r.brief_limit_option ?? {},
    manual_option: r.brief_manual_option ?? {},
  };
  const sel = (po as any)[String(r.brief_selected ?? "")] ?? {};
  return {
    parallel_options: po,
    supervisor_recommendation: {
      selected: r.brief_selected,
      // 정본 = supervisor_verdict/evidence/counter 컬럼 (2026-07-31 적재 신설). 구 행은 폴백.
      verdict: r.brief_verdict ?? sel.verdict ?? OPT_VERDICT[r.brief_selected ?? ""] ?? "escalate",
      reason: r.brief_reason,
      confidence: r.brief_confidence,
      evidence: (Array.isArray(r.brief_evidence) && r.brief_evidence.length
                 ? r.brief_evidence : cardLines(sel)),
      counter_evidence: r.brief_counter ?? sel?.evidence_cards?.[0]?.counter_evidence,
    },
  };
};

export default function ApprovalsScreen({ initialId }: { initialId: string | null }) {
  // P5-2b — 진짜 PENDING 병합: 5초 폴링, 실카드는 목업 앞에 (목업 유지 = 시연 안전망)
  const [liveRows, setLiveRows] = useState<any[]>([]);
  const refreshPending = async () => {
    const rows = await fetchPending();
    if (rows) setLiveRows(rows as any[]);
  };
  useEffect(() => {
    refreshPending();
    const t = setInterval(refreshPending, 5000);
    return () => clearInterval(t);
  }, []);

  const liveIncidents = useMemo<LiveInc[]>(() => liveRows.map((r) => {
    const ov = r.original_value ?? {};
    const sup = ov?.brief?.supervisor_recommendation ?? {};
    const ageMin = r.requested_at
      ? Math.max(0, Math.round((Date.now() - new Date(r.requested_at).getTime()) / 60000)) : 0;
    return {
      id: r.incident_id,
      chamber: String(r.chamber_id ?? "").replace(/^SIM_?CH_?/, "CH") || "—",
      sev: String(r.severity_max ?? "").toUpperCase() === "CRITICAL" ? "critical" : "warning",
      // 제목 우선순위: 경로③(DB 수합) Brief > original_value 내장 Brief > 폴백.
      // brief_reason 은 fetch_pending 이 agent_reports 최신 SUP 행에서 동봉 (2026-07-31).
      title: r.brief_reason ?? sup.reason
        ?? (r.brief_selected ? `${VERDICT_KO[OPT_VERDICT[r.brief_selected] ?? ""] ?? r.brief_selected} — 승인 대기`
        : ov.verdict ? `${VERDICT_KO[ov.verdict] ?? ov.verdict} — 승인 대기`
                     : `승인 대기 · ${r.selected_option ?? "리포트 수합 중"}`),
      alarms: 0, ageMin, status: "pending" as const, owner: null,
      // score = Context Score 만. priority_score 폴백 금지 — 정렬용 합성값(100 초과)이라
      // 점수 자리에 나오면 "score 2100" 오독이 난다 (2026-07-31 리허설 실측).
      score: Math.round(ov?.context_score ?? ov?.brief?.context_score ?? r.context_score ?? 0),
      live: true, ov, row: r, cum: cumDrift(r),
    } as LiveInc;
  }), [liveRows]);

  const open = useMemo<LiveInc[]>(
    () => [...liveIncidents,
           ...incidentsAll.filter((i) => ["pending", "analyzing", "reopen"].includes(i.status))],
    [liveIncidents],
  );
  const [selId, setSelId] = useState(initialId ?? open[0]?.id ?? "");
  const inc: LiveInc | undefined = open.find((i) => i.id === selId);

  // 증거층 (2026-07-31 — PR #70). 서사(Brief)는 얼려두고 증거만 조회 시점에 다시 읽는다.
  // 5초 폴링이라 Brief 재생성 없이도 "지금 몇 건인지"가 계속 맞는다.
  const [evid, setEvid] = useState<IncidentEvidence | null>(null);
  const [reBusy, setReBusy] = useState(false);
  useEffect(() => {
    setEvid(null);
    if (!inc?.live) return;                       // 목업 카드는 증거층 없음 (실값 위장 금지)
    let stop = false;
    const pull = async () => {
      const e = await fetchEvidence(selId);
      if (!stop && e) setEvid(e);
    };
    pull();
    const t = setInterval(pull, 5000);
    return () => { stop = true; clearInterval(t); };
  }, [selId, inc?.live]);
  const pullReanalysis = async () => {
    if (reBusy || !evid) return;
    setReBusy(true);
    const ok = await requestReanalysis(selId);
    if (ok) setEvid({ ...evid, needs_reanalysis: true });
    setReBusy(false);
  };

  // 실 Brief — original_value의 Brief 원문에서 변환 (없으면 목업 briefs 폴백)
  const liveBrief: Brief | undefined = useMemo(() => {
    const raw = inc?.ov?.brief ?? briefFromRow(inc?.row);   // 경로③ 죽은 구간 행 구제 (2026-07-31)
    const ov = inc?.ov;
    if (!raw?.supervisor_recommendation) return undefined;
    const sup = raw.supervisor_recommendation ?? {};
    const po = raw.parallel_options ?? {};
    const pick = (k: string) => po[`${k}_option`] ?? {};
    const selKeyRaw = String(sup.selected ?? ov?.selected_option ?? "").replace("_option", "");
    // none_executable(4지선다 ④)·미상 = 추천 없음 — 구 "limit" 강제 폴백이 가짜 '추천 1위'
    // 배지를 붙였다 (2026-07-31). undefined 면 배지·하이라이트 없이 전 옵션 기각 사유만 노출.
    const selKey = (["recipe", "limit", "manual"].includes(selKeyRaw) ? selKeyRaw : undefined) as Brief["recommended"];
    const selOpt = selKey ? pick(selKey) : {};
    const T: Record<string, string> = { limit: "실력치 재설정", recipe: "Recipe 튜닝", manual: "정비" };
    const v = String(ov?.verdict ?? sup.verdict ?? "baseline_aging");
    return {
      verdict: v as Brief["verdict"],
      verdictKo: VERDICT_KO[v] ?? v,
      reason: sup.reason ?? "—",
      confidence: Number(sup.confidence ?? 0),
      evidence: (selOpt.evidence ?? sup.evidence ?? cardLines(selOpt)).slice(0, 3),
      counter: selOpt.counter_evidence ?? sup.counter_evidence
        ?? selOpt?.evidence_cards?.[0]?.counter_evidence ?? "—",
      recommended: selKey,
      options: (["limit", "recipe", "manual"] as const).map((k) => ({
        key: k, title: T[k], action: pick(k).action ?? pick(k).rationale ?? "-",
        feasibility: pick(k).confidence != null ? `conf ${Number(pick(k).confidence).toFixed(2)}` : "—",
        confidence: Number(pick(k).confidence ?? 0),
        // 기각(흐림)은 **비선택 옵션의** rejected_because 만 (§4: 그 칸은 비선택 전용).
        // 선택된 옵션에 실려오면 LLM 이 유보 caveat 를 오배치한 것 — 기각으로 표시하면
        // "추천인데 기각" 모순 (실측 SUP-20260730-SIMCH4-0006 '가한계 Phase 대기').
        // escalate_reason 은 항상 유보성 비고(note) (2026-07-31).
        rejected: k === selKey ? undefined : pick(k).rejected_because,
        note: k === selKey ? (pick(k).rejected_because ?? pick(k).escalate_reason)
                           : pick(k).escalate_reason,
      })),
      dispo: { held: 0, rec: "RELEASE", reason: "—" },
    };
  }, [inc]);
  const brief = liveBrief ?? briefs[selId];
  // SYSTEM 제안 트랙 ①② (프라이어 — 모델 갱신 원칙 4호 준용, 승인 경유. 값 = 8/9 실측)
  const isProposal = selId === markerProposal.id;
  const P = markerProposal;
  const isSeed = selId === seedProposal.id;      // R9 시드 — 승인 시 POST /prior/seed 경로
  const S = seedProposal;
  const [opt, setOpt] = useState<string | null>(null);
  const [decision, setDecision] = useState<"" | "approve" | "modify" | "reject" | "escalate">("");
  const [reason, setReason] = useState("");
  const [reanalyze, setReanalyze] = useState(true);
  const [modVal, setModVal] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const [gate, setGate] = useState<GateResult | null>(null);
  const pick = (id: string) => { setSelId(id); setOpt(null); setDecision(""); setDone(false); setReason(""); setGate(null); };
  const chosen = opt ?? (isSeed ? "seed" : isProposal ? "hold" : brief?.recommended ?? null);
  const canConfirm =
    decision === "approve" || decision === "escalate" ||
    (decision === "modify" && modVal.trim() !== "") ||
    (decision === "reject" && reason.trim() !== "");
  const guard = decision === "modify" ? modifyGuard(modVal) : null;

  // P5-2 실배선 — 확정 = 게이트 resume 실호출 (실패 시 목업 폴백, 화면은 동일 흐름 유지)
  const confirm = async () => {
    if (!canConfirm || busy || done) return;
    setBusy(true);
    const payload: DecisionPayload = { action: decision as DecisionPayload["action"], ...APPROVER };
    if (decision === "modify") payload.modified_value = modVal.trim();
    if (decision === "reject") { payload.reason = reason.trim(); payload.reanalyze = reanalyze; }
    const g = await postDecision(selId, payload);
    setGate(g);
    setDone(true);
    setBusy(false);
    if (g.live) refreshPending();   // 실승인 성공 → PENDING 해소분 즉시 반영 (카드 소멸)
  };

  return (
    <div className="scr">
      <div className="scrh">
        <div>
          <div className="t">Approvals</div>
          <div className="c num">LANGGRAPH RESUME · INCIDENT당 동시 PENDING 1건 (헌법 1-4)</div>
        </div>
      </div>

      <div className="chain">
        {/* ① 인시던트 */}
        <div className="cnode">
          <div className="cnh num">01 · INCIDENT</div>
          {open.map((i) => (
            <button key={i.id} className={"cinc" + (i.id === selId ? " on" : "")} onClick={() => pick(i.id)}>
              <span className={"qtick " + (i.sev === "critical" ? "crit" : "warn")} />
              <span className="tt">{i.title}</span>
              <span className="ss num">{i.chamber} · score {i.score}
                {/* 2026-08-03 §3-1: else 가지가 비어 있어 목업 카드가 무표식이었다.
                    PENDING 0건이면 첫 화면이 CASE-0912 목업으로 채워지는데 청중은 구분할 수 없다. */}
                {(i as LiveInc).live ? " · ● LIVE" : " · ○ MOCK"}{i.regime ? " · REGIME" : ""}
                {/* 누적 표류 배지 (#124, dev) — 두 표식은 서로 독립이라 둘 다 남긴다. */}
                {(i as LiveInc).cum?.warned ? ` · ⚠ 누적 ${(i as LiveInc).cum!.sigma}σ` : ""}</span>
            </button>
          ))}
          {/* SYSTEM 제안 — 자동 경로 없음, 승인 경유 (원칙 4호). 값 = 8/9 원장·게이트웨이 실측 */}
          <div className="cnh num" style={{ marginTop: 10 }}>SYSTEM · 자기 개선 제안</div>
          <button className={"cinc" + (isSeed ? " on" : "")} onClick={() => pick(S.id)}>
            <span className="qtick" style={{ background: "var(--mint)" }} />
            <span className="tt">{S.title}</span>
            <span className="ss num">{S.transitionId} · 원장 {S.ledger.n}건 · '추정' · SEED</span>
          </button>
          <button className={"cinc" + (isProposal ? " on" : "")} onClick={() => pick(P.id)}>
            <span className="qtick" style={{ background: "var(--faint)" }} />
            <span className="tt">{P.title}</span>
            <span className="ss num">원장 {P.ledgerN}건 · 자 일치 {P.ledgerMatched}/3 · 보류</span>
          </button>
        </div>
        <div className="carrow">→</div>

        {/* ② 상황·근거 */}
        <div className="cnode wide">
          <div className="cnh num">02 · 판정 & 근거</div>

          {/* A-warn 누적 표류 (2026-08-07) — Brief 유무와 무관하게 항상 먼저 보인다.
              엔지니어가 승인 버튼을 누르기 전에 봐야 하는 값이라 판정문 위에 둔다. */}
          {(inc as LiveInc | undefined)?.cum?.warned && (
            <div className="ev counter" style={{ borderColor: "var(--alarm)" }}>
              <i className="num">누적</i>
              최초 기준선(v1) 대비 <b>{(inc as LiveInc).cum!.sigma}σ</b> 이동
              {(inc as LiveInc).cum!.sensor ? ` · ${(inc as LiveInc).cum!.sensor}` : ""}
              {(inc as LiveInc).cum!.thr != null ? ` (경고 임계 ${(inc as LiveInc).cum!.thr}σ)` : ""}
              {" — 개별 승인은 매번 상한 안이었어도 누적은 이만큼입니다."}
            </div>
          )}
          {isSeed ? (
            <>
              <div className="verdict">
                <span className="vp" style={{ background: "var(--mint)" }} />
                <b>프라이어 시드 — 요란 전이 D+0 기준선 (R9 신규 수립)</b>
                <span className="num" style={{ color: "var(--faint)" }}>원장 {S.ledger.n}건 · 주입 {S.ledger.injected}</span>
              </div>
              <div className="vreason">
                Δ {S.delta} ({S.deltaBasis}) × {S.marker} → 시드 <b>+{S.seedBias}</b> — 점근 상수 · '추정'.
                라벨 D+60 도착 전 2달의 다리 — rolling(r2r)이 인수하면 소멸.
              </div>
              <div className="ev"><i className="num">E1</i>
                bias_{S.chamberRef}.json — #152 계약 동형 · status=SEED · ct_id=승인 기록 · <b>mode=off</b> (active 는 P2 Scorecard 게이트 뒤)
              </div>
              <div className="ev"><i className="num">E2</i>
                감쇠 템플릿 τ {S.template.tauDays}일 · A {S.template.amplitude} — {S.template.note}
              </div>
              <div className="ev"><i className="num">E3</i>
                직전 유사 전이 실측 점근 +{S.refActual} 대조 — 시드와의 간극이 자 불일치(scenario_def × 실자 마커)의 크기다 (숨기지 않고 노출)
              </div>
              <div className="ev counter"><i className="num">반증</i>{S.basisNote} — {S.guard}</div>
            </>
          ) : isProposal ? (
            <>
              <div className="verdict">
                <span className="vp" style={{ background: "var(--mint)" }} />
                <b>프라이어 자기 개선 — 마커 개정 트랙</b>
                <span className="num" style={{ color: "var(--faint)" }}>원장 {P.ledgerN}건 · 자 일치 {P.ledgerMatched}</span>
              </div>
              <div className="vreason">{P.current} → {P.proposed}</div>
              {P.candidates.map((c, i) => (
                <div className="ev" key={i}>
                  <i className="num">E{i + 1}</i>
                  {c.marker} — 프라이어 오차 <b>{c.errPct}%</b>{c.note ? ` (${c.note})` : ""}
                </div>
              ))}
              {P.errTrend.length > 0 && (
                <div style={{ padding: "6px 2px 2px" }}>
                  <div className="num" style={{ fontSize: 9.5, color: "var(--faint)", marginBottom: 8 }}>
                    프라이어 오차 추이 (%) — 전이 회차별 · 수렴 곡선
                  </div>
                  {/* 셀 = [바(위로 성장) + 라벨] 세로 스택, 고정 높이 제거 — 겹침 방지 (2026-07-20) */}
                  <div style={{ display: "flex", gap: 5, alignItems: "flex-end" }}>
                    {P.errTrend.map((v, i) => (
                      <span key={i} className="num" style={{ display: "grid", justifyItems: "center", gap: 3 }}>
                        <span style={{ width: 14, height: Math.max(3, Math.round(v * 0.7)), background: "var(--mint)", opacity: .8, borderRadius: 2 }} />
                        <span style={{ fontSize: 8, color: "var(--faint)" }}>{v}</span>
                      </span>
                    ))}
                  </div>
                </div>
              )}
              <div className="ev counter"><i className="num">반증</i>{P.counter}</div>
            </>
          ) : brief ? (
            <>
              <div className="verdict">
                <span className="vp" style={{ background: VERDICT_COLOR[brief.verdict] }} />
                <b>{brief.verdictKo}</b>
                <span className="num" style={{ color: "var(--faint)" }}>conf {brief.confidence.toFixed(2)}</span>
              </div>
              <div className="vreason">{brief.reason}</div>
              {brief.evidence.map((e, i) => (
                <div className="ev" key={i}><i className="num">E{i + 1}</i>{e}</div>
              ))}
              <div className="ev counter"><i className="num">반증</i>{brief.counter}</div>
            </>
          ) : (
            <div className="vreason" style={{ color: "var(--faint)" }}>
              리포트 수합 중 (ANALYZING) — Supervisor Brief 대기.{inc && inc.score < 31 ? " score<31 — 수동 분석 요청 건." : ""}
            </div>
          )}

          {/* 증거층 — 판단(위)은 생성 시점에 얼렸고, 아래는 **지금** 값이다.
              낡았으면 감추지 않고 배지로 드러내고, 갱신은 사람이 [재분석] 으로 당긴다. */}
          {evid && (
            <div className="evl">
              <div className="evh">
                <span>증거 · 알람 {evid.alarms}건 · 센서 {evid.sensors.length}종</span>
                {evid.brief_version != null && <span>· Brief v{evid.brief_version}</span>}
                {evid.since_brief.stale && (
                  <span className="stale">
                    생성 이후 +{evid.since_brief.alarms}건
                    {evid.since_brief.new_sensors.length > 0 &&
                      ` · 신규 센서 ${evid.since_brief.new_sensors.join(", ")}`}
                  </span>
                )}
                {evid.needs_reanalysis
                  ? <span className="rebtn" style={{ cursor: "default" }}>재분석 요청됨</span>
                  : <button className="rebtn" onClick={pullReanalysis} disabled={reBusy}>
                      {reBusy ? "요청 중…" : "재분석"}
                    </button>}
              </div>
              {evid.violations.slice(0, 6).map((v, i) => (
                <div key={`${v.alert_id}-${i}`}
                     className={"evrow" + (String(v.severity).toUpperCase() === "CRITICAL" ? " crit" : "")
                                + (v.is_new ? " fresh" : "")}>
                  <span className="sid">{v.sensor ?? "—"}</span>
                  <span className="rid num">{v.rule_id ?? "—"}</span>
                  <span style={{ flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {/* description 이 "N1: ..." 로 시작하면 접두를 뗀다 — 왼쪽 rid 배지와 중복 */}
                    {(v.description ?? "—").replace(new RegExp(`^${v.rule_id ?? ""}:\\s*`), "")}
                  </span>
                  {v.current_value != null &&
                    <span className="num" style={{ color: "var(--faint)" }}>{Number(v.current_value).toFixed(1)}</span>}
                </div>
              ))}
              {(evid.violations.length > 6 || evid.violations_truncated) && (
                <div className="evrow" style={{ color: "var(--faint)" }}>
                  … 외 {Math.max(0, evid.violations.length - 6)}건
                  {evid.violations_truncated && " +"} (S3 에서 전체 확인)
                </div>
              )}
            </div>
          )}
        </div>
        <div className="carrow">→</div>

        {/* ③ 옵션 3종 */}
        <div className="cnode wide">
          <div className="cnh num">03 · {isSeed ? "옵션 (시드 결정)" : isProposal ? "옵션 (마커 결정)" : "옵션 (병렬 리포트 3종)"}</div>
          {isSeed ? ([
            { k: "seed", t: "시드 쓰기 — bias 파일 (mode=off)", d: "approval_records 기록 → bias_" + S.chamberRef + ".json 원자 쓰기 · active 는 P2 게이트 실증 뒤", rec: true },
            { k: "keep", t: "미적용 — 가한계 폭만 사용", d: "시드 없이 표시·가한계 유지 — D+60 rolling 인수 대기 (2달 무보정)", rec: false },
            { k: "hold", t: "보류 — 전이 재검증", d: "Qual 판독 재확인 후 재제안 (원장 행은 유지)", rec: false },
          ] as const).map((o) => (
            <button key={o.k} className={"opt" + (chosen === o.k ? " on" : "")} onClick={() => setOpt(o.k)}>
              <div className="oh">
                <span className="atype lim">PRI</span>
                <b>{o.t}</b>
                {o.rec && <span className="rec num">추천 1위</span>}
              </div>
              <div className="oa">{o.d}</div>
            </button>
          )) : isProposal ? ([
            { k: "hold", t: "보류 — 자 일치 원장 축적", d: "자 일치 " + P.ledgerMatched + "/3건 — 개정 불가 · scenario_def 5건은 메커니즘 검증 전용 (v1 재캘리 사용 금지)", rec: true },
            { k: "keep", t: "유지 — v1 (C17 단독)", d: "실측 전이 1건 앵커 · Qual 읽기 자(qual5-seg1→last1000) 캘리브레이션", rec: false },
          ] as const).map((o) => (
            <button key={o.k} className={"opt" + (chosen === o.k ? " on" : "")} onClick={() => setOpt(o.k)}>
              <div className="oh">
                <span className="atype lim">PRI</span>
                <b>{o.t}</b>
                {o.rec && <span className="rec num">추천 1위</span>}
              </div>
              <div className="oa">{o.d}</div>
            </button>
          )) : brief ? brief.options.map((o) => (
            <button
              key={o.key}
              className={"opt" + (chosen === o.key ? " on" : "") + (o.rejected ? " rej" : "")}
              onClick={() => setOpt(o.key)}
            >
              <div className="oh">
                <span className={"atype " + (o.key === "limit" ? "lim" : o.key === "recipe" ? "rcp" : "mnt")}>
                  {o.key === "limit" ? "LIM" : o.key === "recipe" ? "RCP" : "MNT"}
                </span>
                <b>{o.title}</b>
                {brief.recommended === o.key && <span className="rec num">추천 1위</span>}
                <span className="num" style={{ marginLeft: "auto", color: "var(--faint)" }}>{o.confidence.toFixed(2)}</span>
              </div>
              <div className="oa">{o.action} · {o.feasibility}</div>
              {o.rejected ? <div className="orj">기각 사유 — {o.rejected}</div>
                : o.note ? <div className="orj">유보 — {o.note}</div> : null}
            </button>
          )) : <div className="vreason" style={{ color: "var(--faint)" }}>—</div>}
        </div>
        <div className="carrow">→</div>

        {/* ④ 결정 */}
        <div className="cnode">
          <div className="cnh num">04 · 결정</div>
          {(["approve", "modify", "reject", "escalate"] as const).map((d) => (
            <button key={d} className={"dbtn " + d + (decision === d ? " on" : "")} onClick={() => { setDecision(d); setDone(false); }}>
              {d === "approve" ? "승인" : d === "modify" ? "수정 승인" : d === "reject" ? "반려" : "에스컬레이션"}
            </button>
          ))}
          <div className="cnfoot num">reject = 엔지니어 주도 (v1.4)</div>
        </div>

        {/* ⑤ 조건 노드 */}
        {(decision === "reject" || decision === "modify") && (
          <>
            <div className="carrow">→</div>
            <div className="cnode">
              <div className="cnh num">05 · {decision === "reject" ? "반려 상세" : "수정 값"}</div>
              {decision === "reject" ? (
                <>
                  <textarea className="cinput" placeholder="반려 사유 (필수)" value={reason} onChange={(e) => setReason(e.target.value)} />
                  <div className="tgl">
                    <button className={"fchip" + (reanalyze ? " on" : "")} onClick={() => setReanalyze(true)}>
                      <span>재분석</span><span className="sub num">(analyzing)</span>
                    </button>
                    <button className={"fchip" + (!reanalyze ? " on" : "")} onClick={() => setReanalyze(false)}>
                      <span>종료</span><span className="sub num">(closed)</span>
                    </button>
                  </div>
                </>
              ) : (
                <>
                  <input className="cinput" placeholder="수정 값 (예: +3.2% / +0.4σ)" value={modVal} onChange={(e) => setModVal(e.target.value)} />
                  {guard && (
                    <div className="num" style={{ color: "var(--alarm)", fontSize: 10, marginTop: 4 }}>⚠ {guard}</div>
                  )}
                </>
              )}
            </div>
          </>
        )}

        <div className="carrow">→</div>
        {/* ⑥ 확정 */}
        <div className="cnode">
          <div className="cnh num">확정</div>
          <button className="gopill" disabled={!canConfirm || done || busy} style={{ opacity: canConfirm && !done && !busy ? 1 : .45 }} onClick={confirm}>
            {busy ? "게이트 호출 중…" : "Command(resume) 실행"}
          </button>
          {done && (
            <div className="cdone">
              <div className="num" style={{ color: "var(--mint-deep)", fontWeight: 700 }}>✓ {decision === "approve" ? "APPROVED" : decision === "modify" ? "APPROVED (MODIFIED)" : decision === "reject" ? (reanalyze ? "REJECTED → 재분석" : "REJECTED → 종료") : "ESCALATED"}</div>
              <div className="num" style={{ color: "var(--faint)", fontSize: 10 }}>
                {isSeed
                  ? (decision === "approve" || decision === "modify"
                    ? "approval_records 기록(APR-PRS) → bias 파일 원자 쓰기 (SEED · mode=off) — active 는 P2 게이트 뒤"
                    : "approval_records 기록 · 시드 미쓰기 (가한계 폭만 유지)")
                  : isProposal
                  ? (decision === "approve" || decision === "modify"
                    ? "개정 요건 미충족 — 자 일치 원장 3건 축적 후 재평가 (마커 v1 유지 · 기록만 남음)"
                    : "approval_records 기록 · 마커 v1 유지")
                  : <>approval_records 기록 · {decision === "approve" || decision === "modify" ? `fdc.correction 발행 (${chosen ?? "—"})` : "correction 미발행"}</>}
              </div>
              {gate && (
                <div className="num" style={{ fontSize: 10, marginTop: 3, color: gate.live ? "var(--mint-deep)" : "var(--alarm)" }}>
                  {gate.live ? "● LIVE — " : "○ MOCK — "}{gate.detail}
                </div>
              )}
            </div>
          )}
          <div className="cnfoot num">Incident당 pending 1건 · 감사 추적 보존</div>
        </div>
      </div>
    </div>
  );
}
