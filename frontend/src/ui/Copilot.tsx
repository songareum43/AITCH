import { copilot, kpis } from "../mock/fdc";

export function CopilotDock({
  chamber, incidentId, onClose,
}: { chamber: string; incidentId: string; onClose: () => void }) {
  return (
    <aside className="dock">
      <div className="dockin">
        <div className="dockh">
          {/* ONLINE = LLM 세션 연결 상태 (6-3 fallback 시 OFFLINE 전환 예정) — 점은 전역 점멸 문법(syncdot) 통일 */}
          <span className="t">Agent Copilot</span>
          <span className="on" style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <span className="syncdot" style={{ width: 7, height: 7, borderWidth: 2 }} />
            ONLINE
          </span>
          <span className="x" onClick={onClose}>
            <svg className="ic" viewBox="0 0 24 24" style={{ width: 13, height: 13 }}><path d="M6 6l12 12M18 6L6 18" /></svg>
          </span>
        </div>
        <div className="ctx">
          <span className="cchip">{chamber}</span>
          <span className="cchip">{incidentId}</span>
        </div>
        <div className="cpanel">
          <div className="h"><i />{copilot.verdictTitle}</div>
          <p>{copilot.verdict}</p>
          <div className="src">{copilot.src}</div>
        </div>
        <div className="csrcs">
          {copilot.cases.map((c) => (
            <div className="csrc" key={c.k}>
              <div className="k">{c.k}</div><div className="v">{c.v}</div>
            </div>
          ))}
        </div>
        <div className="cstats">
          <div className="cstat"><div className="v num">{kpis.today}</div><div className="k">TODAY</div></div>
          <div className="cstat"><div className="v num">{kpis.avgResp}</div><div className="k">AVG RESP</div></div>
          <div className="cstat"><div className="v num">{kpis.miss}</div><div className="k">MISS</div></div>
        </div>
        <div className="ask">
          Ask about this chamber…
          <span className="snd">
            <svg className="ic" viewBox="0 0 24 24" style={{ width: 12, height: 12 }}><path d="M12 19V5M6 11l6-6 6 6" /></svg>
          </span>
        </div>
      </div>
    </aside>
  );
}

export function CopilotFab({ onToggle }: { onToggle: () => void }) {
  return (
    <button className="fab" onClick={onToggle} aria-label="Agent Copilot 열기">
      <span className="mintdot" />
      <svg className="bub" viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <path d="M21 12a8 8 0 0 1-8 8H5l-2 2V12a8 8 0 0 1 8-8h2a8 8 0 0 1 8 8z" />
        <path d="M9 11h.01M13 11h.01M17 11h.01" strokeWidth="2.4" />
      </svg>
      <svg className="chv" viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M6 10l6 6 6-6" />
      </svg>
    </button>
  );
}
