import { useEffect, useMemo, useRef, useState } from "react";
import { briefs, fmtAge, incidentsAll, markerProposal, seedProposal, VERDICT_KO,
         type Brief, type Incident } from "../../mock/fdc";
import { APPROVER, fetchEvidence, fetchPending, modifyGuard, postDecision, requestReanalysis,
         type DecisionPayload, type GateResult, type IncidentEvidence } from "../../live/api";

/** S4 승인 센터 — TypeBot형 가로 선택지 체인 (정의서 v1.6: 쓰기(resume)는 이 체인에서만) */
const VERDICT_COLOR: Record<string, string> = {
  equipment_fault: "var(--pink)", process_shift: "var(--mint)",
  baseline_aging: "var(--blue)", escalate: "var(--alarm)",
};
// VERDICT_KO 는 mock/fdc 로 옮겼다 (2026-08-07) — S3 목록도 같은 낱말을 써야 해서.
// dev 가 여기 지역 상수로 다시 들고 있었으나 **mock 쪽을 단일 소스로 남긴다** (병합 판단).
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

/** CT²(AE) 배포 승인 브리프 (2026-08-09 — 기준 개정 v2 §7).
 *
 *  이 화면은 SPC Incident(4지선다) 전용이라 CT² 배포 건은 `승인 대기 · <번들명>` 한 줄로만
 *  떴다. 승인자가 **무엇을 근거로 배포를 허락하는지** — 어떤 항목이 기본값보다 느슨한 채
 *  PASS 했는지(헌법 3-3 ③ ⓑ), 어떤 판정이 표본 부족으로 '확정'이 아닌지 — 를 볼 수 없었다.
 *
 *  ★문구는 여기서 만들지 않는다. gateway `attach_ct2_brief` 가 평탄화한 `ct2_brief` 는
 *  `validate_bundle.build_approval_brief` 산출 그대로다 — 게이트 항목·임계의 단일 소스가
 *  거기이므로 라벨도 거기서 온다. 여기서 키 이름을 번역하기 시작하면 임계를 바꿀 때
 *  두 곳을 고쳐야 하고, 안 고쳐도 아무 일도 안 일어난다 (헌법 7장). */
const isCt2 = (r: any) => r?.request_type === "ct2_deploy";

function Ct2Brief({ row }: { row: any }) {
  const b = row?.ct2_brief;
  if (!b) {
    return (
      <div className="ev counter" style={{ borderColor: "var(--alarm)" }}>
        <i className="num">주의</i>
        {row?.ct2_brief_missing ?? "게이트 브리프 없음 — 승인 근거 미상 (배포 보류 권고)"}
      </div>
    );
  }
  const risks: string[] = Array.isArray(b.residual_risks) ? b.residual_risks : [];
  return (
    <>
      <div className="verdict">
        <span className="vp" style={{ background: b.verdict === "PASS" ? "var(--mint)" : "var(--alarm)" }} />
        <b>CT²(AE) 번들 배포 — 게이트 {b.verdict}</b>
        <span className="num" style={{ color: "var(--faint)" }}>{row?.ct2_bundle ?? "—"}</span>
      </div>

      {/* 약화 조건 — "임계가 완화된 채 PASS"를 승인자가 보는 자리 (헌법 3-3 ③ ⓑ) */}
      <div className="vreason">
        약화 조건 <b>{b.weakened_count ?? 0}건</b> · 경계 라벨 <b>{b.boundary_count ?? 0}종</b>
      </div>
      {(Array.isArray(b.weakened) ? b.weakened : []).map((w: any, i: number) => (
        <div className="ev counter" key={`w${i}`}>
          <i className="num">약화</i>
          <b>{w.label}</b> — 기본 {String(w.baseline)} → 현재 {String(w.value)} · {w.why}
          {w.guard ? <><br />가드: {w.guard}</> : null}
        </div>
      ))}
      {(Array.isArray(b.boundaries) ? b.boundaries : []).map((x: any, i: number) => (
        <div className="ev" key={`b${i}`}>
          <i className="num">경계</i>
          {x.check} <b>{x.band}</b> — 관측 {((x.rate ?? 0) * 100).toFixed(2)}% ·
          {/* ★옵셔널 체이닝 필수 — 앱에 ErrorBoundary 가 없어 여기서 터지면 S4 가 통째로 백지가
              된다. 리포트 형태가 바뀌거나 손편집된 리포트가 들어와도 화면은 살아 있어야 한다. */}
          {" "}CI[{((x.ci?.[0] ?? 0) * 100).toFixed(2)}, {((x.ci?.[1] ?? 0) * 100).toFixed(2)}]% vs 예산 {(x.budget ?? 0) * 100}%
          {" — 표본이 작아 '예산 이내'가 확정이 아닙니다."}
        </div>
      ))}
      {risks.map((r, i) => (
        <div className="ev counter" key={`r${i}`}><i className="num">잔여</i>{r}</div>
      ))}
      {(row?.ct2_failed_checks ?? []).length > 0 && (
        <div className="ev counter" style={{ borderColor: "var(--alarm)" }}>
          <i className="num">FAIL</i>{(row.ct2_failed_checks as string[]).join(", ")}
        </div>
      )}
    </>
  );
}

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

export default function ApprovalsScreen({
  initialId, focusSeq,
}: {
  initialId: string | null;
  /** 밖에서 **또 지목했다**는 표식 — App 이 부를 때마다 증가한다. 값이 아니라 사건이라
   *  같은 건을 다시 눌러도 이 수가 바뀌어 아래 효과가 다시 돈다 (App 주석 참조). */
  focusSeq?: number;
}) {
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
      // 제목 우선순위: CT² 배포 > 경로③(DB 수합) Brief > original_value 내장 Brief > 폴백.
      // CT² 는 SPC Brief 가 없어 폴백까지 흘러 `승인 대기 · <번들명>` 한 줄이 됐다 —
      // 약화·경계 건수를 제목에 올려 목록에서부터 "그냥 PASS"와 구분되게 한다 (개정 v2 §7).
      // brief_reason 은 fetch_pending 이 agent_reports 최신 SUP 행에서 동봉 (2026-07-31).
      title: (isCt2(r)
        ? `CT²(AE) 배포 — 게이트 ${r.ct2_verdict ?? "?"}`
          + (r.ct2_brief
             ? ` · 약화 ${r.ct2_brief.weakened_count ?? 0}건 · 경계 ${r.ct2_brief.boundary_count ?? 0}종`
             : " · ⚠ 브리프 없음")
        : undefined)
        ?? r.brief_reason ?? sup.reason
        ?? (r.brief_selected ? `${VERDICT_KO[OPT_VERDICT[r.brief_selected] ?? ""] ?? r.brief_selected} — 승인 대기`
        : ov.verdict ? `${VERDICT_KO[ov.verdict] ?? ov.verdict} — 승인 대기`
                     : `승인 대기 · ${r.selected_option ?? "리포트 수합 중"}`),
      // 판정은 **제목 자리**로 간다 (title = 판단 문장 → 상세 줄). 우선순위는 title 과 동일한
      // 경로③ > 내장 Brief > 선택 옵션 관례 매핑. 없으면 null = "판정 대기".
      verdict: r.brief_verdict ?? sup.verdict ?? OPT_VERDICT[r.brief_selected ?? ""] ?? ov.verdict ?? null,
      alarms: 0, ageMin, status: "pending" as const, owner: null,
      // score = Context Score 만. priority_score 폴백 금지 — 정렬용 합성값(100 초과)이라
      // 점수 자리에 나오면 "score 2100" 오독이 난다 (2026-07-31 리허설 실측).
      score: Math.round(ov?.context_score ?? ov?.brief?.context_score ?? r.context_score ?? 0),
      live: true, ov, row: r, cum: cumDrift(r),
    } as LiveInc;
  }), [liveRows]);

  const open = useMemo<LiveInc[]>(
    () => [...liveIncidents,
           // 목업 행의 판정은 briefs 에 있다 — 목록과 체인(02 판정)이 같은 값을 말하게 승계
           ...incidentsAll
             .filter((i) => ["pending", "analyzing", "reopen"].includes(i.status))
             .map((i) => ({ ...i, verdict: i.verdict ?? briefs[i.id]?.verdict ?? null }))],
    [liveIncidents],
  );
  /**
   * 처리 대기 요약 — 체인에 들어가기 **전에** "지금 몇 건이고 뭐가 급한가"를 먼저 답한다.
   * 체인은 한 번에 한 건만 보여주므로 전체 규모가 안 보였다 (01 칼럼 목록은 스크롤 대상).
   *
   * ⚠ 숫자는 전부 `open` 에서 **파생**한다 — 이 화면이 이미 들고 있는 목록이라 표와 아래
   * 체인이 어긋날 수 없다. 없는 값(wafer 처분·Qual 대기)은 지어내지 않고 각 화면으로 넘긴다.
   */
  const QUEUE_ST = [
    { k: "pending", label: "PENDING", note: "승인 대기" },
    { k: "analyzing", label: "ANALYZING", note: "Agent 분석 중" },
    { k: "reopen", label: "REOPEN", note: "반려 후 재분석" },
  ] as const;
  const summary = useMemo(() => {
    const rows = QUEUE_ST.map((s) => {
      const g = open.filter((i) => i.status === s.k);
      return {
        ...s,
        n: g.length,
        crit: g.filter((i) => i.sev === "critical").length,
        age: g.reduce((m, i) => Math.max(m, i.ageMin ?? 0), 0),
      };
    }).filter((r) => r.n > 0);
    return {
      rows,
      total: open.length,
      crit: open.filter((i) => i.sev === "critical").length,
      live: open.filter((i) => i.live).length,
      age: open.reduce((m, i) => Math.max(m, i.ageMin ?? 0), 0),
    };
  }, [open]);

  /** 요약에서 고른 상태 — `01 · INCIDENT` 목록을 이 상태로 좁힌다 (null = 전체) */
  const [qFilter, setQFilter] = useState<string | null>(null);
  const openFiltered = useMemo(
    () => (qFilter ? open.filter((i) => i.status === qFilter) : open),
    [open, qFilter],
  );

  const [selId, setSelId] = useState(initialId ?? open[0]?.id ?? "");
  const inc: LiveInc | undefined = open.find((i) => i.id === selId);

  /**
   * 밖에서 특정 건을 지목해 들어온 경우 — **이미 떠 있는 화면도 그 건으로 옮긴다**.
   * 위 `useState` 초기값은 마운트 때 한 번만 읽히는데, 이 화면은 인트로를 오르내려도
   * 언마운트되지 않아 두 번째 지목부터 무시됐다 (2026-08-08 실측).
   * 필터도 함께 푼다: `pending` 으로 좁혀 둔 상태에서 `reopen` 건을 지목받으면
   * 고른 건이 목록에 없어 "목록과 체인이 다른 걸 말하는" 상태가 된다.
   */
  /** 밖에서 지목받아 아직 그 행을 눈앞에 못 놓은 상태. 사용자가 목록을 직접 누르면 풀린다 */
  const focusPending = useRef(false);
  useEffect(() => {
    if (!initialId) return;
    setSelId(initialId);
    setQFilter(null);
    focusPending.current = true;
  }, [initialId, focusSeq]);

  /**
   * 01 칼럼은 자체 스크롤한다 — 지목받은 행이 접힌 아래에 있으면 안 보인다.
   *
   * ⚠ `scrollIntoView` 를 쓰면 안 된다 (2026-08-08 버그). 그 API 는 **스크롤 가능한 조상을
   * 전부** 움직이는데, 이 앱의 `.stage` 가 그 조상이다 — 인트로/대시보드 두 pane 을 세로로
   * 쌓아 `scrollHeight` 가 뷰포트의 두 배이고, `overflow:hidden` 이어도 **프로그램 스크롤은
   * 먹는다**(hidden 은 사람의 스크롤만 막는다). 실측: 말풍선을 누르면 `.stage.scrollTop`
   * 이 160 이 되어 헤더와 화면 윗부분이 잘려 나갔다.
   * 그래서 목록 자신의 `scrollTop` 만 직접 만진다 — 조상은 건드리지 않는다.
   */
  const listRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!focusPending.current) return;
    const box = listRef.current;
    const row = box?.querySelector<HTMLElement>(".cinc.on");
    if (!box || !row) return;
    // ⚠ `offsetTop` 을 쓰면 안 된다 — 기준이 `offsetParent` 지 이 목록이 아니다.
    //   실측 offsetTop 75251 (목록 scrollHeight 74779 보다도 크다) → 계산이 통째로 어긋난다.
    //   화면 좌표 차이로 재면 조상이 무엇이든 맞는다.
    const b = box.getBoundingClientRect();
    const r = row.getBoundingClientRect();
    if (r.top < b.top) box.scrollTop += r.top - b.top;
    else if (r.bottom > b.bottom) box.scrollTop += r.bottom - b.bottom;
    // ⚠ 목록 길이도 의존성이다 (2026-08-08). 지목 직후엔 목록에 목업 5건뿐이라 그 행이
    //   이미 보이지만, 0.5초 뒤 라이브 1,294건이 **앞에** 꽂히며 선택 행이 맨 아래로 밀린다
    //   (`open = [...liveIncidents, ...mock]`). selId 만 보면 그때 다시 맞출 기회가 없다.
  }, [selId, openFiltered.length]);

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
  // CT²(AE) 배포 건인가 — 02(브리프)·04(결정 2지선다)·확인 문구가 함께 분기한다.
  const ct2Row = isCt2((inc as LiveInc | undefined)?.row) ? (inc as LiveInc).row : null;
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
  const pick = (id: string) => {
    // 사용자가 직접 골랐으면 자동 정렬은 끝 — 라이브 행이 들어올 때마다 화면을 뺏으면 안 된다
    focusPending.current = false;
    setSelId(id); setOpt(null); setDecision(""); setDone(false); setReason(""); setGate(null);
  };

  /**
   * 요약 행 클릭 = 목록 좁히기. 같은 행을 다시 누르면 해제(전체).
   * 좁힌 결과에 지금 보던 건이 없으면 **첫 건으로 옮겨준다** — 안 그러면 목록엔 없는 건이
   * 오른쪽 체인에 남아 "목록과 체인이 다른 걸 말하는" 상태가 된다.
   */
  const applyFilter = (k: string | null) => {
    const next = qFilter === k ? null : k;
    setQFilter(next);
    const list = next ? open.filter((i) => i.status === next) : open;
    if (!list.some((i) => i.id === selId) && list[0]) pick(list[0].id);
  };

  // 뒤 칸들을 선택 행 높이에 맞춰 내리는 동적 정렬은 **넣었다 뺐다** (2026-08-07).
  // 01 목록이 330px 로 잘려 자체 스크롤을 하므로 선택 행과 판정 카드의 거리가 애초에
  // 그 안이다 — 카드를 움직여 얻는 건 적고, 아래쪽 건을 고르면 위에 빈 띠만 생겼다.
  // 목록에 상한을 둔 것이 이미 같은 문제를 풀고 있었다.
  // `isSeed`/"hold" 는 dev 승계 (#124 계열) — 이 브랜치의 구 "revise" 는 그 이전 값이다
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
        {/* ⓪ 처리 대기 — **체인의 첫 칸**. 체인은 한 번에 한 건만 보여줘서 "몇 건 남았나"가
            안 보였다. 여기서 상태를 고르면 01 목록이 좁혀지므로 요약 → 목록 → 상세로
            같은 방향(왼→오른쪽)으로 파고든다. 표가 아니라 버튼 줄인 이유: 누를 수 있어야
            체인의 칸이지, 못 누르면 그냥 옆에 붙은 숫자판이다. */}
        <div className="cnode narrow">
          <div className="cnh num">00 · 처리 대기</div>
          {summary.total === 0 ? (
            <div className="ss num" style={{ color: "var(--faint)", padding: "6px 2px" }}>
              처리할 승인 요청 없음 — 전 Incident 종결
            </div>
          ) : (
            <>
              <button
                className={"cinc sumrow" + (qFilter === null ? " on" : "")}
                onClick={() => applyFilter(null)}
                title="전체 보기 (필터 해제)"
              >
                <span className="tt">전체</span>
                <span className="ss num">
                  {summary.crit > 0 && `CRITICAL ${summary.crit} · `}최장 {fmtAge(summary.age)}
                  {summary.live > 0 && ` · ● LIVE ${summary.live}`}
                </span>
                <b className="sumn num">{summary.total}</b>
              </button>

              {summary.rows.map((r) => (
                <button
                  key={r.k}
                  className={"cinc sumrow" + (qFilter === r.k ? " on" : "")}
                  onClick={() => applyFilter(r.k)}
                  title={`${r.label} — ${r.note} (누르면 01 목록을 이 상태로 좁힘)`}
                >
                  {r.crit > 0 && <span className="qtick crit" />}
                  <span className="tt">{r.label}</span>
                  <span className="ss num">
                    {r.crit > 0 && `CRITICAL ${r.crit} · `}최장 {fmtAge(r.age)}
                  </span>
                  <b className="sumn num">{r.n}</b>
                </button>
              ))}
            </>
          )}
          <div className="cnfoot num">
            wafer 처분 대기 = Disposition · PM 후 재개 판정 = Qual (각 화면이 자기 큐를 가짐)
          </div>
        </div>
        <div className="carrow">→</div>

        {/* ① 인시던트 */}
        <div className="cnode">
          <div className="cnh num">
            01 · INCIDENT{qFilter && <span style={{ color: "var(--ink)" }}> · {qFilter.toUpperCase()}</span>}
          </div>
          {openFiltered.length === 0 && (
            <div className="ss num" style={{ color: "var(--faint)", padding: "6px 2px" }}>
              이 상태의 건이 없습니다
            </div>
          )}
          {/* 목록에만 높이 상한 + 자체 스크롤. 건수는 운영 상황에 따라 늘어나는데, 이 칼럼이
              길어지면 옆 칸들이 위쪽에 몰려 체인이 계단처럼 어긋난다. 아래 SYSTEM 제안은
              스크롤 밖에 둬서 목록이 아무리 길어도 항상 보인다. */}
          <div className="cinclist" ref={listRef}>
          {openFiltered.map((i) => (
            // 읽는 순서: ① 어디(챔버) ② 무슨 판정 ③ 얼마나 급한가. **④ 왜(문장)는 없다** —
            // 바로 옆 `02 · 판정 & 근거` 가 고른 건의 문장을 전문으로 펴 놓기 때문이다.
            // 여기 한 줄 더 넣으면 같은 말을 두 칸이 하면서 이 칼럼만 세 배로 길어진다.
            // (마우스를 올리면 title 로 보인다 — 고르기 전에 확인하고 싶을 때만.)
            <button key={i.id} className={"cinc" + (i.id === selId ? " on" : "")}
                    onClick={() => pick(i.id)} title={i.title}>
              <span className={"qtick " + (i.sev === "critical" ? "crit" : "warn")} />
              {/* 제목 자리 = **판정**. 문장(i.title)은 바로 옆 `02 · 판정 & 근거`가 전문으로
                  펴 놓는다 — 행마다 길이·어휘가 달라 훑을 수가 없고, 판정은 4종뿐이라
                  행끼리 비교된다 (dev 의 `{i.title}` 대신 이 브랜치 배치를 유지). */}
              <span className="tt">
                {i.chamber} · {VERDICT_KO[i.verdict ?? ""] ?? "판정 대기"}
              </span>
              <span className="ss num">
                score {i.score}
                {/* ○ MOCK 라벨은 dev 승계 (2026-08-03 §3-1): else 가지가 비어 있어 목업 카드가
                    무표식이었다. PENDING 0건이면 첫 화면이 목업으로 채워지는데 구분이 안 된다.
                    챔버는 위 제목 줄이 이미 말하므로 여기서는 뺀다. */}
                {(i as LiveInc).live ? " · ● LIVE" : " · ○ MOCK"}{i.regime ? " · REGIME" : ""}
                {/* 누적 표류 배지 (#124, dev) — 두 표식은 서로 독립이라 둘 다 남긴다. */}
                {(i as LiveInc).cum?.warned ? ` · ⚠ 누적 ${(i as LiveInc).cum!.sigma}σ` : ""}
              </span>
            </button>
          ))}
          </div>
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
          {ct2Row ? (
            /* CT²(AE) 배포 — SPC 4지선다가 아니라 게이트 브리프를 보여준다 (개정 v2 §7).
               결정은 04 에서 승인/반려 2지선다로 좁혀진다 (계약 §8-E). */
            <Ct2Brief row={ct2Row} />
          ) : isSeed ? (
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
          {/* ★CT²(AE) 배포는 **2지선다**다 — 번들은 수정 대상이 아니므로 서버가 modify·escalate 를
              400 으로 거부한다 (계약 §8-E · main.py). 버튼을 남겨두면 400 이 목업 폴백으로 흡수돼
              화면엔 큼직하게 `✓ APPROVED (MODIFIED)` 가 뜨는데 approval_records 엔 아무 것도
              없다 — "예외가 안 났으니 성공"(TSR-0002)과 같은 형태의 유령 승인이다. */}
          {(ct2Row ? (["approve", "reject"] as const)
                   : (["approve", "modify", "reject", "escalate"] as const)).map((d) => (
            <button key={d} className={"dbtn " + d + (decision === d ? " on" : "")} onClick={() => { setDecision(d); setDone(false); }}>
              {d === "approve" ? "승인" : d === "modify" ? "수정 승인" : d === "reject" ? "반려" : "에스컬레이션"}
            </button>
          ))}
          <div className="cnfoot num">
            {ct2Row ? "CT² 배포 = 승인/반려 2지선다 (계약 §8-E)" : "reject = 엔지니어 주도 (v1.4)"}
          </div>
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
                  : ct2Row
                  ? <>approval_records 기록 · {decision === "approve"
                      ? "control/ct2/promote_*.json 신호 드롭 → consumer 관리형 리로드 (계약 §8-E) · fdc.correction 미발행"
                      : "번들 미배포 (challenger 보존) · correction 미발행"}</>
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
