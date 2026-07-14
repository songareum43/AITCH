// Fab Floor 히어로 — 이송 라인 + 도킹된 챔버 6기 (S1의 지배 비주얼)
// 카드 그리드가 아니라 "설비 평면"의 은유: wafer가 라인을 타고 흘러 챔버로 들어간다.
import { useNavigate } from "react-router-dom";
import ChamberSchematic from "./ChamberSchematic";
import { CHAMBER_SUMMARIES } from "../mock/monitoring";
import { useGlobal } from "../state/GlobalContext";

const STATUS_FG: Record<string, string> = {
  NORMAL: "var(--status-normal-fg)",
  WARNING: "var(--status-warning-fg)",
  CRITICAL: "var(--status-critical-fg)",
  INHIBIT: "var(--status-inhibit-fg)",
  PM_QUAL: "var(--status-pm-fg)",
};
const STATUS_CLS: Record<string, string> = {
  NORMAL: "status-normal", WARNING: "status-warning", CRITICAL: "status-critical",
  INHIBIT: "status-inhibit", PM_QUAL: "status-pm",
};

export default function FabFloor() {
  const nav = useNavigate();
  const { chamber, setChamber } = useGlobal();

  return (
    <section className="relative border-b px-8 pb-0 pt-5" style={{ borderColor: "var(--border)" }}>
      <div className="sec-label mb-6">
        <span style={{ color: "var(--text)" }}>Fab Floor — Etch Bay</span>
        <span className="mono text-[10px] normal-case tracking-normal" style={{ color: "var(--text-muted)" }}>
          EQUIPMENT_01 · 6 CHAMBERS · 챔버 클릭 → S2
        </span>
      </div>

      {/* 챔버 열 */}
      <div className="flex items-end justify-between gap-2">
        {CHAMBER_SUMMARIES.map((ch) => {
          const abnormal = ch.status === "WARNING" || ch.status === "CRITICAL" || ch.status === "INHIBIT";
          const fg = STATUS_FG[ch.status];
          const dimmed = chamber !== "ALL" && chamber !== ch.chamberId;
          const last = ch.c65Series[ch.c65Series.length - 1];
          return (
            <button
              key={ch.chamberId}
              onClick={() => { setChamber(ch.chamberId); nav("/spc"); }}
              className="group flex flex-1 flex-col items-center gap-1.5 pb-5 transition-opacity"
              style={{ opacity: dimmed ? 0.32 : 1 }}
            >
              {/* 상태 라벨 */}
              <span className={`status-chip ${STATUS_CLS[ch.status]}`}>
                {ch.status === "PM_QUAL" ? "PM·QUAL" : ch.status}
              </span>

              {/* 챔버 본체 */}
              <div className="relative">
                <ChamberSchematic status={ch.status as any} rfProgress={ch.rfProgress} size={88} />
                {abnormal && (
                  <span className="absolute inset-0 rounded-full"
                    style={{ boxShadow: `0 0 0 1px ${fg}`, animation: "ring-pulse 2s ease-in-out infinite" }} />
                )}
              </div>

              {/* 대형 수치 */}
              <div className="mono text-[11px] font-bold tracking-wide" style={{ color: "var(--text-muted)" }}>
                {ch.chamberId.replace("SIM_", "")}
              </div>
              <div className="mono text-[30px] font-bold leading-none tabular-nums"
                style={{ color: abnormal ? fg : "var(--text)" }}>
                {last.toLocaleString()}
              </div>
              <div className="mono text-[9px] uppercase tracking-[0.14em]" style={{ color: "var(--text-muted)" }}>
                C65 PRED · RF {(ch.rfProgress * 100).toFixed(0)}%
              </div>

              {/* 도킹 스템 (챔버 → 이송 라인) */}
              <div className="h-4 w-px" style={{ background: abnormal ? fg : "var(--border-strong)" }} />
            </button>
          );
        })}
      </div>

      {/* 이송 라인 + 흐르는 wafer */}
      <div className="relative mx-1 mb-6 h-px" style={{ background: "var(--border-strong)" }}>
        {[0, 1, 2, 3].map((i) => (
          <span key={i} className="wafer-dot" style={{ animationDelay: `${i * 2.8}s` }} />
        ))}
        <span className="mono absolute -top-4 right-0 text-[9px] uppercase tracking-[0.16em]"
          style={{ color: "var(--text-muted)" }}>
          Transfer Line → fdc.raw
        </span>
      </div>
    </section>
  );
}
