import type { ReactNode } from "react";
import { site } from "../mock/fdc";

function Item({
  label, k, active, sim, icon, onNav,
}: { label: string; k: string; active: string; sim?: boolean; icon: ReactNode; onNav: (k: string) => void }) {
  const on = active === k;
  return (
    <div className={"nav-item" + (on ? " active" : "") + (sim ? " sim" : "")} onClick={() => onNav(k)}>
      {on && <span className="adot" />}
      {icon}
      <span>{label}</span>
    </div>
  );
}

export default function SideNav({
  lag, active, onNav,
}: { lag: string; active: string; onNav: (k: string) => void }) {
  return (
    <aside className="sidebar">
      <div className="nav-section">
        <div className="nav-title">OPERATIONS</div>
        <Item label="Monitoring" k="monitoring" active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="12" rx="2" /><path d="M8 21h8M12 17v4" /></svg>
        } />
        <Item label="SPC Charts" k="spc" active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24"><path d="M3 12h4l2.5-6 4 12 2.5-6H21" /></svg>
        } />
        <Item label="Incidents" k="incidents" active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24"><path d="M12 3l9 16H3z" /><path d="M12 10v4M12 17v.5" /></svg>
        } />
      </div>

      <div className="nav-section">
        <div className="nav-title">ACTIONS</div>
        <Item label="Approvals" k="approvals" active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24"><path d="M4 12l5 5 11-11" /></svg>
        } />
        <Item label="Disposition" k="disposition" active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24"><path d="M4 7h10M4 12h16M4 17h7" /></svg>
        } />
        <Item label="Qual" k="qual" active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8" /><path d="M9 12l2 2 4-4" /></svg>
        } />
      </div>

      <div className="nav-section">
        <div className="nav-title">SYSTEM</div>
        <Item label="KPI" k="kpi" active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2" /></svg>
        } />
        <Item label="Simulator" k="simulator" active={active} onNav={onNav} sim icon={
          <svg viewBox="0 0 24 24"><path d="M8 5v14l11-7z" /></svg>
        } />
        <Item label="Settings" k="settings" active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3.2" /><path d="M12 2.5v3M12 18.5v3M4.5 6l2 1.2M17.5 16.8l2 1.2M4.5 18l2-1.2M17.5 7.2l2-1.2" /></svg>
        } />
      </div>

      <div className="balance">
        <div className="cap">{site.org}</div>
        <div className="amt">{site.fab}</div>
        <div className="chg" style={{ color: "var(--label)", display: "flex", alignItems: "center", gap: 6 }}>
          <span style={{
            width: 20, height: 20, background: "#e2f6ee", borderRadius: 6,
            display: "inline-grid", placeItems: "center", color: "#22c9a0", flex: "none",
          }}>
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round">
              <path d="M12 2l8 4.5v9L12 20l-8-4.5v-9z" /><path d="M12 2v18M4 6.5l8 4.5 8-4.5" />
            </svg>
          </span>
          <span className="num">{site.cycle} · LAG {lag}</span>
        </div>
        <div className="chg num" style={{ color: "var(--faint)", marginTop: 2 }}>{site.versions}</div>
      </div>
    </aside>
  );
}
