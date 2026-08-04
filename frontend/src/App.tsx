// AITCH — 블루프린트 라이트/다크 (라이브 목업)
// 데이터 흐름: mock/fdc(베이스) → live/useLiveFdc(스트림·지터) → UI
// 라우팅: 로컬 상태 (S1 모니터링 / S2 SPC / S3 인시던트 / S4 승인 / S6 처분 / S7 Qual / S8 KPI / S11 시뮬 / 설정)
import { useEffect, useMemo, useState } from "react";
import { useLiveFdc } from "./live/useLiveFdc";
import type { ThemeMode } from "./ui/ThemeSeg";
import Header from "./ui/Header";
import SideNav from "./ui/SideNav";
import ChamberSheet from "./ui/ChamberSheet";
import SpcFlow from "./ui/SpcFlow";
import VarBar from "./ui/VarBar";
import ActionsCard from "./ui/ActionsCard";
import DecisionQueue from "./ui/DecisionQueue";
import LivePulse from "./ui/LivePulse";
import { CopilotDock, CopilotFab } from "./ui/Copilot";
import SpcScreen from "./ui/screens/SpcScreen";
import IncidentsScreen from "./ui/screens/IncidentsScreen";
import ApprovalsScreen from "./ui/screens/ApprovalsScreen";
import DispositionScreen from "./ui/screens/DispositionScreen";
import QualScreen from "./ui/screens/QualScreen";
import KpiScreen from "./ui/screens/KpiScreen";
import SimulatorScreen from "./ui/screens/SimulatorScreen";
import SettingsScreen from "./ui/screens/SettingsScreen";
import RtdBanner from "./components/RtdBanner";

export default function App() {
  const [screen, setScreen] = useState("monitoring");
  const [selectedId, setSelectedId] = useState("CH3");
  const [apprTarget, setApprTarget] = useState<string | null>(null);
  const [dockOpen, setDockOpen] = useState(false);
  // 테마 3단 (2026-07-20): system(OS 추종, 기본) / light / dark — Claude 스타일 세그먼트
  const [theme, setTheme] = useState<ThemeMode>("system");
  const [osDark, setOsDark] = useState(
    () => typeof window !== "undefined" && !!window.matchMedia?.("(prefers-color-scheme: dark)").matches,
  );
  useEffect(() => {
    const mq = window.matchMedia?.("(prefers-color-scheme: dark)");
    if (!mq) return;
    const h = (e: MediaQueryListEvent) => setOsDark(e.matches);
    mq.addEventListener("change", h);
    return () => mq.removeEventListener("change", h);
  }, []);
  const dark = theme === "dark" || (theme === "system" && osDark);
  const live = useLiveFdc();

  const view = useMemo(
    () => live.views.find((v) => v.ch.id === selectedId) ?? live.views[0],
    [live.views, selectedId],
  );
  const ctxIncident = useMemo(
    () => live.incidents.find((i) => i.chamber === selectedId) ?? live.incidents[0],
    [live.incidents, selectedId],
  );
  const openApprovals = (id: string | null) => { setApprTarget(id); setScreen("approvals"); };

  return (
    <div className={"app" + (dockOpen ? " open" : "") + (dark ? " dark" : "")}>
      <Header
        views={live.views}
        selectedId={selectedId}
        onSelect={setSelectedId}
        dark={dark}
        onToggleDark={() => setTheme(dark ? "light" : "dark")}
        onNav={setScreen}
        onOpenIncident={openApprovals}
      />

      <div className="body">
        <SideNav lag={live.lag} active={screen} onNav={setScreen} />

        <main className="content">
          {screen === "monitoring" && (
            <>
              {/* RTD 3단 장비 정지 「제안」 — 발동 시에만 전폭 배너 (2026-08-04) */}
              <RtdBanner />
              <div className="grid">
                <div className="col">
                  <ChamberSheet v={view} onQual={() => setScreen("qual")} />
                  <SpcFlow v={view} onExpand={() => setScreen("spc")} />
                </div>
                <div className="col">
                  <VarBar worst={live.worst} onGo={() => setScreen("disposition")} />
                  <DecisionQueue
                    incidents={live.incidents}
                    onOpen={openApprovals}
                    onExpand={() => setScreen("incidents")}
                    onKpi={() => setScreen("kpi")}
                  />
                  <ActionsCard onExpand={() => openApprovals(null)} onQual={() => setScreen("qual")} />
                </div>
              </div>
              <LivePulse items={live.pulse} />
            </>
          )}
          {screen === "spc" && (
            <SpcScreen views={live.views} selectedId={selectedId} onSelect={setSelectedId} />
          )}
          {screen === "incidents" && <IncidentsScreen onOpen={openApprovals} />}
          {screen === "approvals" && <ApprovalsScreen initialId={apprTarget} />}
          {screen === "disposition" && <DispositionScreen onApprove={openApprovals} />}
          {screen === "qual" && <QualScreen onR9={() => openApprovals(null)} />}
          {screen === "kpi" && <KpiScreen />}
          {screen === "simulator" && <SimulatorScreen />}
          {screen === "settings" && (
            <SettingsScreen theme={theme} onTheme={setTheme} dark={dark} />
          )}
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
