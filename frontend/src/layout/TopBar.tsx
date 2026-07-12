// S0 상단 관제 스트립 — fleet 세그먼트 + heartbeat + 시계 + Pending + 테마 토글
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Bell, Moon, Sun } from "lucide-react";
import { useGlobal } from "../state/GlobalContext";
import { CHAMBER_SUMMARIES } from "../mock/monitoring";

const SEG_FG: Record<string, string> = {
  NORMAL: "var(--status-normal-bg)",
  WARNING: "var(--status-warning-fg)",
  CRITICAL: "var(--status-critical-fg)",
  INHIBIT: "var(--status-inhibit-fg)",
  PM_QUAL: "var(--status-pm-fg)",
};

export default function TopBar() {
  const { pendingCount, heartbeatOk, lastDataAt, theme, toggleTheme, setChamber } = useGlobal();
  const nav = useNavigate();
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);

  return (
    <header
      className="flex h-12 items-center gap-5 border-b px-4"
      style={{ background: "var(--surface)", borderColor: "var(--border)" }}
    >
      {/* Fleet 세그먼트 (관제벽) — 이상 챔버만 유채색 */}
      <div className="flex items-center gap-1" title="Fleet 상태 — 클릭 시 해당 챔버 필터">
        {CHAMBER_SUMMARIES.map((c) => {
          const abnormal = c.status !== "NORMAL";
          return (
            <button
              key={c.chamberId}
              onClick={() => { setChamber(c.chamberId); nav("/"); }}
              className="mono flex h-6 w-9 items-center justify-center text-[9px] font-bold transition-opacity hover:opacity-75"
              style={{
                background: abnormal ? SEG_FG[c.status] : "var(--surface-2)",
                color: abnormal ? "var(--surface)" : "var(--text-muted)",
                border: "1px solid var(--border)",
              }}
            >
              {c.chamberId.replace("SIM_CH_", "CH")}
            </button>
          );
        })}
      </div>

      <div className="mono text-[10.5px] uppercase tracking-[0.1em]"
        style={{ color: heartbeatOk ? "var(--status-pm-fg)" : "var(--status-critical-fg)" }}>
        <span className="live-dot mr-1.5" style={{ background: "currentcolor" }} />
        {heartbeatOk ? "PIPELINE LIVE" : "LINK LOST"}
      </div>

      <div className="flex-1" />

      <span className="mono text-[11px] tabular-nums" style={{ color: "var(--text-muted)" }}>
        RX {lastDataAt ? new Date(lastDataAt).toLocaleTimeString("ko-KR", { hour12: false }) : "--:--:--"}
      </span>
      <span className="mono text-[13px] font-bold tabular-nums" style={{ color: "var(--text)" }}>
        {now.toLocaleTimeString("ko-KR", { hour12: false })}
      </span>

      <Link
        to="/incidents"
        title="승인 큐 (S3)"
        className="mono flex items-center gap-1.5 border px-2.5 py-1 text-[11px] font-bold transition-colors hover:bg-[var(--surface-2)]"
        style={{
          borderColor: pendingCount > 0 ? "var(--status-warning-fg)" : "var(--border)",
          color: pendingCount > 0 ? "var(--status-warning-fg)" : "var(--text-muted)",
          borderRadius: 2,
        }}
      >
        <Bell size={12} strokeWidth={2.4} />
        PENDING {pendingCount}
      </Link>

      <button
        onClick={toggleTheme}
        title={theme === "dark" ? "라이트 모드" : "다크 모드"}
        className="flex h-7 w-7 items-center justify-center border transition-colors hover:bg-[var(--surface-2)]"
        style={{ borderColor: "var(--border)", color: "var(--text-muted)", borderRadius: 2 }}
      >
        {theme === "dark" ? <Sun size={13} /> : <Moon size={13} />}
      </button>
    </header>
  );
}
