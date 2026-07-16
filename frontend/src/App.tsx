// AITCH S1 — 블루프린트 라이트 (라이브 목업)
// 데이터 흐름: mock/fdc(베이스) → live/useLiveFdc(스트림·지터) → UI
import { useMemo, useState } from "react";
import { useLiveFdc } from "./live/useLiveFdc";
import Header from "./ui/Header";
import SideNav from "./ui/SideNav";
import ChamberSheet from "./ui/ChamberSheet";
import SpcFlow from "./ui/SpcFlow";
import VarBar from "./ui/VarBar";
import ActionsCard from "./ui/ActionsCard";
import DecisionQueue from "./ui/DecisionQueue";
import LivePulse from "./ui/LivePulse";
import { CopilotDock, CopilotFab } from "./ui/Copilot";

export default function App() {
  const [selectedId, setSelectedId] = useState("CH3");
  const [dockOpen, setDockOpen] = useState(false);
  const [dark, setDark] = useState(false); // 라이트 우선 (정의서 v1.5) — 다크 = 블루프린트 다크 변주
  const live = useLiveFdc();

  const view = useMemo(
    () => live.views.find((v) => v.ch.id === selectedId) ?? live.views[0],
    [live.views, selectedId],
  );
  const ctxIncident = useMemo(
    () => live.incidents.find((i) => i.chamber === selectedId) ?? live.incidents[0],
    [live.incidents, selectedId],
  );

  return (
    <div className={"app" + (dockOpen ? " open" : "") + (dark ? " dark" : "")}>
      <Header
        views={live.views}
        selectedId={selectedId}
        onSelect={setSelectedId}
        dark={dark}
        onToggleDark={() => setDark((v) => !v)}
      />

      <div className="body">
        <SideNav lag={live.lag} />

        <main className="content">
          <div className="grid">
            <div className="col">
              <ChamberSheet v={view} />
              <SpcFlow v={view} />
            </div>
            <div className="col">
              <VarBar worst={live.worst} />
              <DecisionQueue incidents={live.incidents} onSelect={setSelectedId} />
              <ActionsCard />
            </div>
          </div>
          <LivePulse items={live.pulse} />
        </main>
      </div>

      <CopilotDock
        chamber={view.ch.id}
        incidentId={ctxIncident.id}
        onClose={() => setDockOpen(false)}
      />
      <CopilotFab onToggle={() => setDockOpen((v) => !v)} />
    </div>
  );
}
