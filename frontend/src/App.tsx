// S0 공통 레이아웃 + 라우팅 (화면 정의서 v1.1) — 테마 토큰 기반 셸
import { Routes, Route } from "react-router-dom";
import { TriangleAlert } from "lucide-react";
import { GlobalProvider, useGlobal } from "./state/GlobalContext";
import Sidebar from "./layout/Sidebar";
import TopBar from "./layout/TopBar";
import Placeholder from "./pages/Placeholder";
import MonitoringPage from "./pages/MonitoringPage";

function HeartbeatBanner() {
  // S0 엣지: heartbeat 끊김 시 전 화면 상단 경고 배너
  const { heartbeatOk } = useGlobal();
  if (heartbeatOk) return null;
  return (
    <div
      className="flex items-center justify-center gap-2 py-2 text-[13px] font-semibold"
      style={{ background: "var(--status-critical-fg)", color: "#fff" }}
    >
      <TriangleAlert size={15} />
      감시 시스템 이상 — 데이터 신뢰 불가 (Gateway 연결 끊김)
    </div>
  );
}

function Shell() {
  return (
    <div className="flex min-h-screen" style={{ background: "var(--bg)" }}>
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar />
        <HeartbeatBanner />
        <main className="flex-1 p-6">
          <Routes>
            {/* 라우트 ← 화면 정의서 ID (헌법 6-4) */}
            <Route path="/" element={<MonitoringPage />} />
            <Route path="/spc" element={<Placeholder screenId="S2" title="SPC / TTTM 차트 뷰" plannedTask="P4-2" />} />
            <Route path="/incidents" element={<Placeholder screenId="S3" title="승인 큐 (Pending Incidents)" plannedTask="P5-2" />} />
            <Route path="/incidents/:id" element={<Placeholder screenId="S4" title="Incident 상세 — Approval Brief" plannedTask="P5-2" />} />
            <Route path="/dispositions" element={<Placeholder screenId="S6" title="Wafer Disposition" plannedTask="P6-2" />} />
            <Route path="/qual" element={<Placeholder screenId="S7" title="Qual 검증 (RECOVERY_VERIFY)" plannedTask="P6-2" />} />
            <Route path="/approvals" element={<Placeholder screenId="S8" title="승인 이력 + Agent KPI" plannedTask="P7-2 (여유 시)" />} />
            <Route path="/query" element={<Placeholder screenId="S9" title="자연어 질의" plannedTask="P7-2 (여유 시)" />} />
            <Route path="/models" element={<Placeholder screenId="S10" title="모델 / CT 상태" plannedTask="Could" />} />
            <Route path="/simulator" element={<Placeholder screenId="S11" title="시나리오 시뮬레이터 (가상 Fab 제어)" plannedTask="P6-3" />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <GlobalProvider>
      <Shell />
    </GlobalProvider>
  );
}
