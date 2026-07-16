import type { Incident, QueueStatus } from "../mock/fdc";
import { kpis } from "../mock/fdc";

type LiveIncident = Incident & { age: string; ageM: number };

/** critical SLA — 30분 초과 시 에이징 강조 */
const SLA_CRIT_MIN = 30;

const statusLabel: Record<QueueStatus, string> = {
  reopen: "↻ REOPEN",
  analyzing: "ANALYZING",
  pending: "PENDING",
};

function Row({ inc, idx, onSelect }: { inc: LiveIncident; idx: number; onSelect: (ch: string) => void }) {
  const crit = inc.sev === "critical";
  return (
    <div className="qrow" onClick={() => onSelect(inc.chamber)}>
      <span className="qidx">{`// ${String(idx).padStart(2, "0")}`}</span>
      <span className={"qtick " + (crit ? "crit" : "warn")} />
      <span className="qava" style={{ background: inc.owner?.color ?? "#9db9c9" }}>
        {inc.owner?.name ?? "?"}
      </span>
      <div className="qbd">
        <div className="qt">{inc.title}</div>
        <div className="qs">{inc.id} · {inc.chamber} · {inc.alarms} ALARM{inc.alarms > 1 ? "S" : ""}</div>
      </div>
      <span className="qlead" />
      <span className={"qage num" + (crit ? " crit" : "") + (crit && inc.ageM > SLA_CRIT_MIN ? " over" : "")}>
        {inc.age}
      </span>
      <span className={"qst " + inc.status}>{statusLabel[inc.status]}</span>
    </div>
  );
}

export default function DecisionQueue({
  incidents, onSelect,
}: { incidents: LiveIncident[]; onSelect: (ch: string) => void }) {
  const crit = incidents.filter((i) => i.sev === "critical");
  const warn = incidents.filter((i) => i.sev === "warning");
  let n = 0;

  return (
    <div className="card" style={{ flex: "0 1 auto", display: "flex", flexDirection: "column" }}>
      <div className="chead">
        <span className="t">Decision Queue</span>
        <span className="cap num">{incidents.length} PENDING · PRIORITY</span>
        <button className="ex" aria-label="확장">
          <svg className="ic" viewBox="0 0 24 24" style={{ width: 14, height: 14 }}>
            <path d="M15 4h5v5M9 20H4v-5M20 4l-6 6M4 20l6-6" />
          </svg>
        </button>
      </div>

      <div className="qscroll">
        <div className="qgroup">CRITICAL</div>
        {crit.map((inc) => <Row key={inc.id} inc={inc} idx={++n} onSelect={onSelect} />)}

        <div className="qgroup">WARNING</div>
        {warn.map((inc) => <Row key={inc.id} inc={inc} idx={++n} onSelect={onSelect} />)}
      </div>
      <div className="qfoot">
        <span className="num">TODAY {kpis.today} · AVG RESP {kpis.avgResp}</span>
        <a href="#">ALL INCIDENTS →</a>
      </div>
    </div>
  );
}
