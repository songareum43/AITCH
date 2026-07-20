import { useMemo, useState } from "react";
import { incidentsAll, type QueueStatus } from "../../mock/fdc";

/** S3 인시던트 — 전체 목록 + 게이트 3중화(수동 에스컬레이션) */
const FILTERS: { k: string; label: string }[] = [
  { k: "all", label: "ALL" }, { k: "pending", label: "PENDING" }, { k: "analyzing", label: "ANALYZING" },
  { k: "reopen", label: "REOPEN" }, { k: "verifying", label: "VERIFYING" }, { k: "closed", label: "CLOSED" },
];
const ST: Record<QueueStatus, string> = {
  reopen: "↻ REOPEN", analyzing: "ANALYZING", pending: "PENDING", verifying: "VERIFYING", closed: "CLOSED",
};

export default function IncidentsScreen({ onOpen }: { onOpen: (id: string) => void }) {
  const [f, setF] = useState("all");
  const [asked, setAsked] = useState<Set<string>>(new Set());
  const rows = useMemo(
    () => incidentsAll.filter((i) => f === "all" || i.status === f),
    [f],
  );
  return (
    <div className="scr">
      <div className="scrh">
        <div>
          <div className="t">Incidents</div>
          <div className="c num">게이트 3중화 — score≥31 자동 · CRITICAL 즉시 · 엔지니어 수동 요청</div>
        </div>
        <div className="fchips">
          {FILTERS.map((x) => (
            <button key={x.k} className={"fchip" + (f === x.k ? " on" : "")} onClick={() => setF(x.k)}>{x.label}</button>
          ))}
        </div>
      </div>

      <div className="card">
        {rows.map((inc) => {
          const gated = inc.score >= 31 || inc.sev === "critical";
          const openable = ["pending", "analyzing", "reopen"].includes(inc.status);
          return (
            <div className="qrow irow" key={inc.id} onClick={() => openable && onOpen(inc.id)} style={{ cursor: openable ? "pointer" : "default" }}>
              <span className={"qtick " + (inc.sev === "critical" ? "crit" : "warn")} />
              <div className="qbd" style={{ flex: 1 }}>
                <div className="qt">
                  {inc.title}
                  {inc.regime && <span className="rgb num">REGIME</span>}
                </div>
                <div className="qs">{inc.id} · {inc.chamber} · {inc.alarms} ALARM{inc.alarms > 1 ? "S" : ""}</div>
              </div>
              <span className="isc num" title="Context Score (B7 가동 임계 31)">
                <i style={{ width: `${Math.min(100, inc.score)}%`, background: inc.score >= 31 ? "var(--pink)" : "#c3cdd6" }} />
                <b>{inc.score}</b>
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
      <div className="scrfoot num">행 클릭 → Approvals 체인 · 저점수 건의 수동 요청 = "사람이 중요하다 판단한 사례" RAG 태깅</div>
    </div>
  );
}
