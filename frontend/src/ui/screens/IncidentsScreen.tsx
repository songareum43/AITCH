import { useEffect, useMemo, useState } from "react";
import { briefs, incidentsAll, kpis, VERDICT_KO, type Incident, type QueueStatus } from "../../mock/fdc";
import { fetchIncidents, type LiveIncident } from "../../live/api";

/** S3 인시던트 — 전체 목록 + 게이트 3중화(수동 에스컬레이션)
 *  P6-2 후속 실배선(2026-07-30): GET /incidents/recent 5초 폴링. 실패/빈 = 목업 유지
 *  (P5-4 시연 안전망 패턴 — DispositionScreen 과 동일). */
const FILTERS: { k: string; label: string }[] = [
  { k: "all", label: "ALL" }, { k: "pending", label: "PENDING" }, { k: "analyzing", label: "ANALYZING" },
  { k: "reopen", label: "REOPEN" }, { k: "verifying", label: "VERIFYING" }, { k: "closed", label: "CLOSED" },
];
const ST: Record<QueueStatus, string> = {
  reopen: "↻ REOPEN", analyzing: "ANALYZING", pending: "PENDING", verifying: "VERIFYING", closed: "CLOSED",
};

/** DB lifecycle → 화면 상태. 'open'(그루퍼 초기값)·미지값은 pending 으로 접는다. */
const LIFECYCLE_TO_STATUS: Record<string, QueueStatus> = {
  open: "pending", pending: "pending", analyzing: "analyzing",
  reopened: "reopen", reopen: "reopen", verifying: "verifying", closed: "closed",
};

/** Agent 미가동 구간에는 supervisor_reason 이 없다 — 실값을 지어내지 않고(계약 §6 각주)
 *  incident_type·severity 로 사실만 적는다. */
function fallbackTitle(r: LiveIncident): string {
  if (r.incident_type === "crazy_spot") return "B9 crazy wafer 자동 격리 — 처분 대기";
  if (r.incident_type === "regime_transition") return "요란 PM 레짐 전환 — Qual 경로";
  const sev = String(r.severity_max ?? "").toUpperCase() === "CRITICAL" ? "CRITICAL" : "WARNING";
  return `${sev} 알람 ${r.alarms}건 수합 — Agent 분석 대기`;
}

function adaptIncident(r: LiveIncident): Incident & { live?: boolean } {
  return {
    id: r.incident_id,
    chamber: String(r.chamber_id ?? "").replace(/^SIM_?CH_?/, "CH") || "—",
    sev: String(r.severity_max ?? "").toUpperCase() === "CRITICAL" ? "critical" : "warning",
    title: r.title || fallbackTitle(r),
    alarms: r.alarms ?? 0,
    ageMin: Math.max(0, Math.round((r.age_sec ?? 0) / 60)),
    // 판정은 **제목 자리**로 (title = 판단 문장 → 상세 줄). null = Agent 미가동 = "판정 대기"
    verdict: r.verdict,
    status: LIFECYCLE_TO_STATUS[String(r.lifecycle ?? "").toLowerCase()] ?? "pending",
    owner: r.claimed_by ? { name: r.claimed_by.slice(0, 1), color: "#33739c" } : null,
    score: Math.round(r.context_score ?? 0),          // max — 게이트 판정 축
    scoreAvg: r.context_score_avg == null ? null : Math.round(r.context_score_avg),
    regime: r.incident_type === "regime_transition",
    live: true,
  } as Incident & { live?: boolean; scoreAvg?: number | null };
}

export default function IncidentsScreen({ onOpen, onKpi, actions }: {
  onOpen: (id: string) => void;
  /** 구 S1 Decision Queue 하단에 있던 KPI 요약·링크 — 큐를 접으며 여기로 옮겼다 */
  onKpi?: () => void;
  /** 구 S1 의 Actions & Effect — 조치 화면인 여기가 제 집이다 (S1 해체 2026-08-06) */
  actions?: React.ReactNode;
}) {
  const [f, setF] = useState("all");
  const [asked, setAsked] = useState<Set<string>>(new Set());
  // 목업 행의 판정은 briefs 에 있다 — 목록·체인(S4 02 판정)이 같은 값을 말하게 승계
  const [rowsAll, setRowsAll] = useState<(Incident & { live?: boolean; scoreAvg?: number | null })[]>(
    () => incidentsAll.map((i) => ({ ...i, verdict: i.verdict ?? briefs[i.id]?.verdict ?? null })),
  );
  const [live, setLive] = useState(false);

  useEffect(() => {
    let alive = true;
    const pull = async () => {
      const raw = await fetchIncidents(60);
      if (!alive || !raw || !raw.length) return;      // 실패/빈 = 목업 유지
      setRowsAll(raw.map(adaptIncident));
      setLive(true);
    };
    pull();
    const t = setInterval(pull, 5000);
    return () => { alive = false; clearInterval(t); };
  }, []);

  const rows = useMemo(
    () => rowsAll.filter((i) => f === "all" || i.status === f),
    [f, rowsAll],
  );
  return (
    <div className="scr">
      <div className="scrh">
        <div>
          <div className="t">
            Incidents
            {live && <span className="lgi" style={{ marginLeft: 8, color: "var(--mint-deep)" }}>● LIVE</span>}
          </div>
          <div className="c num">
            게이트 3중화 — score≥31 자동 · CRITICAL 즉시 · 엔지니어 수동 요청
            {live && ` · ${rowsAll.length}건`}
          </div>
        </div>
        <div className="fchips">
          {FILTERS.map((x) => (
            <button key={x.k} className={"fchip" + (f === x.k ? " on" : "")} onClick={() => setF(x.k)}>{x.label}</button>
          ))}
        </div>
      </div>

      {/* ⚠ `inclist` = flex:none. `.scr` 은 min-height:0 인 flex column 이고 카드 기본값이
          flex:0 1 auto 라, 목록이 길어지면 이 카드가 눌리고 `.card{overflow:hidden}` 때문에
          **잘린 채 페이지도 안 늘어난다** — 아래 각주까지 스크롤이 안 되던 원인.
          (같은 함정을 `.card.gntcard` 가 먼저 겪었다 — styles.css 주석 참조) */}
      <div className="card inclist">
        {rows.length === 0 && (
          <div className="qrow" style={{ opacity: .6, justifyContent: "center", padding: "18px 0" }}>
            <span className="num">해당 상태의 Incident 없음</span>
          </div>
        )}
        {rows.map((inc) => {
          const gated = inc.score >= 31 || inc.sev === "critical";
          const openable = ["pending", "analyzing", "reopen"].includes(inc.status);
          return (
            <div className="qrow irow" key={inc.id} onClick={() => openable && onOpen(inc.id)} style={{ cursor: openable ? "pointer" : "default" }}>
              <span className={"qtick " + (inc.sev === "critical" ? "crit" : "warn")} />
              {/* 읽는 순서: ① 어디(챔버) ② 무슨 판정 ③ 얼마나 급한가(오른쪽 score·상태)
                  ④ 왜(문장). ④는 한 건을 고른 뒤 읽는 것이라 흐린 한 줄로 내린다 —
                  문장은 행마다 길이·어휘가 달라 훑을 수가 없고, 판정은 4종뿐이라 비교된다. */}
              <div className="qbd" style={{ flex: 1 }}>
                <div className="qt">
                  <b className="qch num">{inc.chamber}</b>
                  {VERDICT_KO[inc.verdict ?? ""] ?? "판정 대기"}
                  {inc.regime && <span className="rgb num">REGIME</span>}
                </div>
                <div className="qs">{inc.id} · {inc.alarms} ALARM{inc.alarms > 1 ? "S" : ""}</div>
                <div className="qdet">{inc.title}</div>
              </div>
              {/* 막대·굵은 수 = max(가장 심각한 알람 = 게이트 판정 축) · 옆 작은 수 = avg(전반).
                  max 만 보이면 알람 수백 건 중 1건만 높아도 Incident 가 만점으로 보여 DB 평균과
                  어긋나 읽힌다 (2026-07-30 실사용 혼선). */}
              <span className="isc num"
                    title={`Context Score — max ${inc.score}${inc.scoreAvg != null ? ` · 평균 ${inc.scoreAvg}` : ""} (B7 가동 임계 31)`}>
                <i style={{ width: `${Math.min(100, inc.score)}%`, background: inc.score >= 31 ? "var(--pink)" : "#c3cdd6" }} />
                <b>{inc.score}</b>
                {inc.scoreAvg != null && inc.scoreAvg !== inc.score &&
                  <em style={{ fontStyle: "normal", fontSize: 9.5, color: "var(--faint)", marginLeft: 3 }}>
                    ~{inc.scoreAvg}
                  </em>}
              </span>
              {!gated && openable && (
                <button
                  className={"askai num" + (asked.has(inc.id) ? " done" : "")}
                  onClick={(e) => { e.stopPropagation(); setAsked(new Set(asked).add(inc.id)); }}
                  title="POST /incidents/{id}/analyze · trigger_type='manual' — RAG 학습 자산 태깅"
                >
                  {asked.has(inc.id) ? "분석 요청됨 ✓" : "AI 분석 요청"}
                </button>
              )}
              <span className={"qst " + inc.status}>{ST[inc.status]}</span>
            </div>
          );
        })}
      </div>
      {/* 구 Decision Queue 하단 요약 — 큐 카드를 접으면서 유일하게 대체가 없던 조각 */}
      <div className="qfoot">
        <span className="num">TODAY {kpis.today} · AVG RESP {kpis.avgResp} · MISS {kpis.miss}</span>
        {onKpi && <a href="#" onClick={(e) => { e.preventDefault(); onKpi(); }}>KPI →</a>}
      </div>

      <div className="scrfoot num">
        행 클릭 → Approvals 체인 · 저점수 건의 수동 요청 = "사람이 중요하다 판단한 사례" RAG 태깅
        {live && " · 점수 = max(굵게) / ~평균 · 제목 없는 행 = Agent 미가동 구간(알람 수합만)"}
      </div>
      {actions}
    </div>
  );
}
