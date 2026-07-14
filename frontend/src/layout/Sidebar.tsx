// S0 사이드바 v2 — "기술 문서 목차(Technical Index)" 스타일.
// 아이콘·알약 하이라이트 배제. 모노 화면코드 + 좌측 계기 바로 활성 표시.
import { NavLink } from "react-router-dom";
import { SCREENS } from "../screens";
import { CHAMBERS, useGlobal } from "../state/GlobalContext";

function IndexItem({ id, path, label, end, simGroup }: {
  id: string; path: string; label: string; end?: boolean; simGroup?: boolean;
}) {
  const accent = simGroup ? "var(--sim-accent)" : "var(--accent)";
  return (
    <NavLink to={path} end={end}>
      {({ isActive }) => (
        <span
          className="group flex items-baseline gap-3 py-[7px] pl-3 pr-2 transition-colors"
          style={{
            borderLeft: `2px solid ${isActive ? accent : "transparent"}`,
            background: isActive ? "color-mix(in srgb, " + accent + " 6%, transparent)" : "transparent",
          }}
        >
          <span
            className="mono w-7 shrink-0 text-[10px] font-bold tracking-wide"
            style={{ color: isActive ? accent : "var(--border-strong)" }}
          >
            {id}
          </span>
          <span
            className="text-[13px] transition-colors group-hover:!text-[var(--text)]"
            style={{
              color: isActive ? "var(--text)" : "var(--text-muted)",
              fontWeight: isActive ? 650 : 450,
            }}
          >
            {label}
          </span>
        </span>
      )}
    </NavLink>
  );
}

export default function Sidebar() {
  const { chamber, setChamber } = useGlobal();
  const ops = SCREENS.filter((s) => s.group === "OPERATION");
  const sim = SCREENS.filter((s) => s.group === "SIMULATOR");

  return (
    <aside
      className="flex w-[218px] shrink-0 flex-col border-r"
      style={{ background: "var(--surface)", borderColor: "var(--border)" }}
    >
      {/* 브랜드 블록 */}
      <div className="border-b px-4 py-4" style={{ borderColor: "var(--border)" }}>
        <div className="text-[16px] font-bold tracking-tight" style={{ color: "var(--text)" }}>
          AITCH
        </div>
        <div className="mono mt-0.5 text-[9px] uppercase tracking-[0.18em]" style={{ color: "var(--text-muted)" }}>
          Etch FDC Copilot
        </div>
      </div>

      {/* Chamber 필터 */}
      <div className="border-b px-4 py-3" style={{ borderColor: "var(--border)" }}>
        <label htmlFor="chamber-filter"
          className="mono mb-1.5 block text-[9px] font-bold uppercase tracking-[0.14em]"
          style={{ color: "var(--text-muted)" }}>
          Chamber Filter
        </label>
        <select
          id="chamber-filter"
          value={chamber}
          onChange={(e) => setChamber(e.target.value)}
          className="mono w-full border px-2 py-1.5 text-[11.5px] outline-none"
          style={{ background: "var(--bg)", borderColor: "var(--border)", color: "var(--text)", borderRadius: 2 }}
        >
          {CHAMBERS.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </div>

      {/* 목차 — OPERATIONS */}
      <nav className="flex-1 overflow-y-auto py-2">
        <div className="mono px-4 pb-1 pt-2 text-[9px] font-bold uppercase tracking-[0.18em]"
          style={{ color: "var(--text-muted)" }}>
          Operations
        </div>
        {ops.map((s) => (
          <IndexItem key={s.id} id={s.id} path={s.path} label={s.label} end={s.path === "/"} />
        ))}

        <div className="mx-4 my-3 h-px" style={{ background: "var(--border)" }} />
        <div className="mono px-4 pb-1 text-[9px] font-bold uppercase tracking-[0.18em]"
          style={{ color: "var(--sim-accent)" }}>
          Simulator — 가상 Fab 제어
        </div>
        {sim.map((s) => (
          <IndexItem key={s.id} id={s.id} path={s.path} label={s.label} simGroup />
        ))}
      </nav>

      {/* 푸터 */}
      <div className="mono border-t px-4 py-3 text-[9px] leading-relaxed uppercase tracking-[0.08em]"
        style={{ borderColor: "var(--border)", color: "var(--text-muted)" }}>
        SK hynix · ASAC DE2<br />DOC v4.5 · CONTRACT v4.6
      </div>
    </aside>
  );
}
