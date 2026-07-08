// S0 사이드바 — 네비게이션 + Chamber 필터 (전역) + SIMULATOR 그룹 분리 (화면 정의서 S11 위치·구분)
import { NavLink } from "react-router-dom";
import { SCREENS } from "../screens";
import { CHAMBERS, useGlobal } from "../state/GlobalContext";

export default function Sidebar() {
  const { chamber, setChamber } = useGlobal();
  const ops = SCREENS.filter((s) => s.group === "OPERATION");
  const sim = SCREENS.filter((s) => s.group === "SIMULATOR");

  return (
    <aside className="sidebar">
      <div className="brand">
        AITCH <span className="brand-sub">Etch FDC Copilot</span>
      </div>

      <div className="filter-block">
        <label htmlFor="chamber-filter">Chamber 필터</label>
        <select id="chamber-filter" value={chamber} onChange={(e) => setChamber(e.target.value)}>
          {CHAMBERS.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
      </div>

      <nav>
        {ops.map((s) => (
          <NavLink key={s.id} to={s.path} end className={({ isActive }) => (isActive ? "nav-item active" : "nav-item")}>
            <span className="nav-id">{s.id}</span> {s.label}
          </NavLink>
        ))}
        <div className="nav-group-label">SIMULATOR</div>
        {sim.map((s) => (
          <NavLink key={s.id} to={s.path} className={({ isActive }) => (isActive ? "nav-item sim active" : "nav-item sim")}>
            <span className="nav-id">{s.id}</span> {s.label}
          </NavLink>
        ))}
      </nav>
    </aside>
  );
}
