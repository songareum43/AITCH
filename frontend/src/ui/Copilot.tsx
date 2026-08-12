import { copilot, kpis } from "../mock/fdc";
import { useKpi } from "../live/useKpi";
import LiveBadge from "./LiveBadge";

export function CopilotDock({
  chamber, incidentId, onClose,
}: { chamber: string; incidentId: string; onClose: () => void }) {
  // S8·S1 과 같은 모듈 캐시 — 독은 **전 화면에 상시** 떠 있어서 혼자 다른 값이면 안 된다.
  //   배지까지 받는 이유도 같다: 표시가 없으면 얼어붙은 값이 측정값처럼 읽힌다.
  const { data: kpiLive, stale: kpiStale, lastOkAt: kpiOkAt } = useKpi();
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
        <div className="cstats" style={{ position: "relative" }}>
          <span style={{ position: "absolute", top: -2, right: 4 }}>
            <LiveBadge live={!!kpiLive} stale={kpiStale} lastOkAt={kpiOkAt} />
          </span>
          {/* 독은 **전 화면에 상시** 떠 있다 — 혼자 목업이면 KPI 화면이 라이브 3 을 보이는
              동안 같은 화면 구석에 12 가 뜬다. 같은 모듈 캐시를 봐야 한 값이 된다.
              구 3번째 칸은 `MISS 0%` 하드코딩이었다 — **미탐은 조회로 못 만드는 지표**라
              S8 에서 뺐는데(정본은 Scorecard M2·M8), 여기 남겨두면 라이브 값 둘 사이에서
              측정값처럼 읽힌다(헌법 7장 실값 위장 금지). 같은 스캔에서 나오는 채택률로 바꾼다. */}
          <div className="cstat"><div className="v num">{kpiLive ? kpiLive.today : kpis.today}</div><div className="k">TODAY</div></div>
          <div className="cstat"><div className="v num">{kpiLive
            ? (kpiLive.avg_resp_min != null ? `${kpiLive.avg_resp_min}m` : "—")
            : kpis.avgResp}</div><div className="k">AVG RESP</div></div>
          <div className="cstat"><div className="v num">{kpiLive && kpiLive.today > 0
            ? `${Math.round((kpiLive.decisions.approved / kpiLive.today) * 100)}%`
            : "—"}</div><div className="k">채택률</div></div>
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
