// 이벤트 콘솔 — 우측 도킹 터미널식 라이브 로그 (스트림 테이블 대체)
import { WaferRow } from "../mock/monitoring";

interface Props { stream: WaferRow[] }

function fmt(ts: string) {
  return new Date(ts).toLocaleTimeString("ko-KR", { hour12: false });
}

export default function EventConsole({ stream }: Props) {
  return (
    <div className="flex h-full min-h-0 flex-col" style={{ background: "var(--surface)" }}>
      <div className="flex items-center justify-between border-b px-4 py-2.5" style={{ borderColor: "var(--border)" }}>
        <span className="mono text-[10.5px] font-bold uppercase tracking-[0.16em]" style={{ color: "var(--text)" }}>
          Event Log
        </span>
        <span className="mono text-[9.5px] uppercase" style={{ color: "var(--text-muted)" }}>
          fdc.prediction · live
        </span>
      </div>

      <div className="mono flex-1 space-y-0 overflow-y-auto px-4 py-2 text-[11px] leading-[1.9]">
        {stream.map((w, i) => {
          const risky = w.risk === "high";
          const flagged = w.spcFlags.length > 0;
          return (
            <div key={w.waferId} className={i === 0 ? "stream-new" : ""}>
              {/* 예측 라인 */}
              <div className="flex gap-2 whitespace-nowrap">
                <span style={{ color: "var(--text-muted)" }}>{fmt(w.ts)}</span>
                <span style={{ color: "var(--text-muted)" }}>{w.chamberId.replace("SIM_CH_", "CH")}</span>
                <span className="font-medium" style={{ color: "var(--text)" }}>{w.waferId}</span>
                <span className="tabular-nums font-bold"
                  style={{ color: risky ? "var(--status-critical-fg)" : "var(--text)" }}>
                  {w.predictedC65}
                </span>
                <span style={{ color: "var(--text-muted)" }}>
                  {w.shapTop3[0].sensor} {(w.shapTop3[0].contribution * 100).toFixed(0)}%
                </span>
              </div>
              {/* 위반 라인 — 이상만 유채색 */}
              {flagged && (
                <div className="flex gap-2 whitespace-nowrap" style={{ color: "var(--status-warning-fg)" }}>
                  <span>{fmt(w.ts)}</span>
                  <span className="font-bold">⚠ ALERT</span>
                  <span>{w.spcFlags.map((f) => `${f.sensor}·${f.rule}`).join(" ")}</span>
                  <span>→ fdc.alert</span>
                </div>
              )}
            </div>
          );
        })}
      </div>

      <div className="mono border-t px-4 py-2 text-[9.5px] uppercase tracking-[0.1em]"
        style={{ borderColor: "var(--border)", color: "var(--text-muted)" }}>
        ▌ Consumer: agent-service · incident-backend
      </div>
    </div>
  );
}
