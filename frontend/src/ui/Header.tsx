import type { Severity } from "../mock/fdc";
import type { LiveChamberView } from "../live/useLiveFdc";
import { site } from "../mock/fdc";

// ISA-101: 정상 = 무채색 (색은 신호에만 — 주의·심각·상태만 유채색)
const sevDot: Record<Severity, string> = {
  normal: "#c3cdd6",
  warning: "var(--alarm)",
  critical: "var(--pink)",
  provisional: "var(--blue)",
  pm: "var(--faint)",
};

export default function Header({
  views, selectedId, onSelect, dark, onToggleDark,
}: {
  views: LiveChamberView[];
  selectedId: string;
  onSelect: (id: string) => void;
  dark: boolean;
  onToggleDark: () => void;
}) {
  return (
    <header className="header">
      <div className="h-left">
        <span className="logo">
          <span className="o">
            <svg className="aA" viewBox="0 0 52 56">
              <path d="M6 52 L26 4 L46 52" />
              <circle cx="26" cy="37" r="5" />
            </svg>
            I
          </span>
          TCH
        </span>
        <span className="pill-ok">
          <span className="dot" style={{ width: 6, height: 6, background: "var(--mint)" }} />
          Online
        </span>
        <button className="bpill" style={{ marginLeft: 10 }}>
          {site.bay} <i>▾</i>
        </button>
        {views.map((v) => (
          <button
            key={v.ch.id}
            className={"chch" + (v.ch.id === selectedId ? " sel" : "")}
            onClick={() => onSelect(v.ch.id)}
          >
            <span
              className={"dot" + (v.ch.sev === "critical" ? " crit" : "")}
              style={{ width: 6, height: 6, background: sevDot[v.ch.sev] }}
            />
            {v.ch.id} <span className="sig num">{v.sigChip}</span>
          </button>
        ))}
      </div>

      <div style={{ flex: 1 }} />

      <div className="h-right">
        <div className="search">
          <svg className="ic" viewBox="0 0 24 24" style={{ width: 14, height: 14 }}>
            <circle cx="11" cy="11" r="7" /><path d="M21 21l-4-4" />
          </svg>
          <input placeholder="INC · Wafer · Chamber 검색" />
          <span className="kbd">⌘K</span>
        </div>
        <button className="icon-btn" aria-label="테마 전환" title={dark ? "라이트 모드" : "다크 모드"} onClick={onToggleDark}>
          {dark ? (
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round">
              <circle cx="12" cy="12" r="4.2" />
              <path d="M12 2.5v2.4M12 19.1v2.4M2.5 12h2.4M19.1 12h2.4M4.9 4.9l1.7 1.7M17.4 17.4l1.7 1.7M4.9 19.1l1.7-1.7M17.4 6.6l1.7-1.7" />
            </svg>
          ) : (
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
              <path d="M20.5 14.5A8.5 8.5 0 0 1 9.5 3.5a8.5 8.5 0 1 0 11 11z" />
            </svg>
          )}
        </button>
        <button className="icon-btn" aria-label="알림">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
            <path d="M6 9a6 6 0 0 1 12 0c0 6 2.5 7 2.5 7h-17S6 15 6 9" />
            <path d="M10.5 20a2 2 0 0 0 3 0" />
          </svg>
          <span className="badge" />
        </button>
        <div className="avatar" />
      </div>
    </header>
  );
}
