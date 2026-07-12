// 챔버 계측 타일 — 평면도 도식 + RF 위상 아크 + 모노 수치 (계측기 미학 v2)
import { useNavigate } from "react-router-dom";
import Sparkline from "./Sparkline";
import ChamberSchematic from "./ChamberSchematic";
import { ChamberSummary, UCL } from "../mock/monitoring";
import { useGlobal } from "../state/GlobalContext";

const STATUS_META: Record<ChamberSummary["status"], { label: string; cls: string; fg: string }> = {
  NORMAL:   { label: "NORMAL",   cls: "status-normal",   fg: "var(--status-normal-fg)" },
  WARNING:  { label: "WARNING",  cls: "status-warning",  fg: "var(--status-warning-fg)" },
  CRITICAL: { label: "CRITICAL", cls: "status-critical", fg: "var(--status-critical-fg)" },
  INHIBIT:  { label: "INHIBIT",  cls: "status-inhibit",  fg: "var(--status-inhibit-fg)" },
  PM_QUAL:  { label: "PM·QUAL",  cls: "status-pm",       fg: "var(--status-pm-fg)" },
};

export default function ChamberCard({ ch }: { ch: ChamberSummary }) {
  const nav = useNavigate();
  const { chamber, setChamber } = useGlobal();
  const meta = STATUS_META[ch.status];
  const abnormal = ch.status === "WARNING" || ch.status === "CRITICAL" || ch.status === "INHIBIT";
  const dimmed = chamber !== "ALL" && chamber !== ch.chamberId;
  const last = ch.c65Series[ch.c65Series.length - 1];

  return (
    <button
      onClick={() => { setChamber(ch.chamberId); nav("/spc"); }}
      title="클릭 → 해당 챔버 SPC 차트(S2)"
      className={`panel ${abnormal ? "panel-alert" : ""} flex flex-col gap-2 p-3 text-left transition-colors hover:bg-[var(--surface-2)]`}
      style={{ opacity: dimmed ? 0.4 : 1 }}
    >
      {/* 헤더: ID + 상태 */}
      <div className="flex items-center justify-between">
        <span className="mono text-[12px] font-bold" style={{ color: "var(--text)" }}>
          {ch.chamberId.replace("SIM_", "")}
        </span>
        <span className={`status-chip ${meta.cls}`}>{meta.label}</span>
      </div>

      {/* 도식 + 수치 */}
      <div className="flex items-center gap-3">
        <ChamberSchematic status={ch.status} rfProgress={ch.rfProgress} />
        <div className="min-w-0 flex-1">
          <div className="mono text-[9.5px] uppercase tracking-[0.12em]" style={{ color: "var(--text-muted)" }}>
            C65 PRED
          </div>
          <div className="mono text-[22px] font-bold leading-tight tabular-nums"
            style={{ color: abnormal ? meta.fg : "var(--text)" }}>
            {last.toLocaleString()}
          </div>
          <div className="mono text-[9.5px] tabular-nums" style={{ color: "var(--text-muted)" }}>
            RF {(ch.rfProgress * 100).toFixed(0)}% · DRIFT{" "}
            <span style={{ color: ch.driftScore > 0.7 ? "var(--status-warning-fg)" : "inherit" }}>
              {ch.driftScore.toFixed(2)}
            </span>
          </div>
        </div>
      </div>

      {/* 추이 스트립 */}
      <Sparkline
        data={ch.c65Series}
        width={168}
        height={26}
        stroke={abnormal ? meta.fg : "var(--text-muted)"}
        limit={ch.status === "WARNING" ? UCL : undefined}
      />

      <div className="mono truncate text-[10px]" style={{ color: abnormal ? meta.fg : "var(--text-muted)" }}>
        {ch.statusNote}{ch.holdCount > 0 && ` · HOLD ${ch.holdCount}`}
      </div>
    </button>
  );
}
