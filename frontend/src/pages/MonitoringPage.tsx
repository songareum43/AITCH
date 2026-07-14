// S1 실시간 모니터링 대시보드 — 화면 정의서 v1.1 스펙 (목업 데이터, W4에 API 교체)
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { PackageOpen } from "lucide-react";
import ChamberCard from "../components/ChamberCard";
import TrendChart from "../components/TrendChart";
import { CHAMBER_SUMMARIES, INITIAL_STREAM, nextWaferRow, WaferRow } from "../mock/monitoring";
import { useGlobal } from "../state/GlobalContext";

const RISK_CLS = { low: "status-normal", mid: "status-warning", high: "status-critical" } as const;

function SectionTitle({ children, sub }: { children: React.ReactNode; sub?: string }) {
  return (
    <div className="sec-label mb-3">
      <span style={{ color: "var(--text)" }}>{children}</span>
      {sub && (
        <span className="mono text-[10px] normal-case tracking-normal" style={{ color: "var(--text-muted)" }}>
          {sub}
        </span>
      )}
    </div>
  );
}

export default function MonitoringPage() {
  const { chamber } = useGlobal();
  const [stream, setStream] = useState<WaferRow[]>(INITIAL_STREAM);

  // 라이브 목업 스트림 — W4에서 SSE/폴링(E5)으로 교체
  useEffect(() => {
    const t = setInterval(() => {
      setStream((prev) => [nextWaferRow(), ...prev].slice(0, 9));
    }, 2500);
    return () => clearInterval(t);
  }, []);

  const focus = CHAMBER_SUMMARIES.find((c) => c.chamberId === chamber) ?? CHAMBER_SUMMARIES[2];
  const focusAbnormal = focus.status === "WARNING" || focus.status === "CRITICAL";
  const holdTotal = CHAMBER_SUMMARIES.reduce((a, c) => a + c.holdCount, 0);
  const latest = stream[0];

  return (
    <div className="flex flex-col gap-5">
      {/* 챔버 상태 카드 6 */}
      <section>
        <SectionTitle sub="카드 클릭 → 챔버 필터 적용된 S2">Chamber Fleet</SectionTitle>
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6">
          {CHAMBER_SUMMARIES.map((ch) => <ChamberCard key={ch.chamberId} ch={ch} />)}
        </div>
      </section>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-3">
        {/* C65 추이 차트 */}
        <section className="panel p-4 xl:col-span-2">
          <SectionTitle sub={`${focus.chamberId} · 최근 60 wafer · UCL 초과점 마커`}>
            C65 예측 추이
          </SectionTitle>
          <TrendChart
            data={focus.c65Series}
            accent={focusAbnormal ? "var(--status-warning-fg)" : "var(--accent)"}
          />
        </section>

        {/* 우측 레일: SHAP ∥ SPC Flag (독립 채널 병렬 — 헌법 3-3) + HOLD */}
        <section className="flex flex-col gap-5">
          <div className="panel flex-1 p-4">
            <SectionTitle sub={latest?.waferId}>모델 근거 ∥ 통계 근거</SectionTitle>
            <div className="mb-1 text-[10.5px] font-semibold uppercase" style={{ color: "var(--text-muted)" }}>
              SHAP Top-3 (모델 원본 순위)
            </div>
            {latest?.shapTop3.map((s) => (
              <div key={s.sensor} className="mb-1.5 flex items-center gap-2">
                <span className="w-9 text-[11.5px] font-bold tabular-nums" style={{ color: "var(--text)" }}>
                  {s.sensor}
                </span>
                <div className="h-2 flex-1 overflow-hidden rounded-full" style={{ background: "var(--surface-2)" }}>
                  <div className="h-full rounded-full transition-all duration-500"
                    style={{ width: `${s.contribution * 100}%`, background: "var(--accent)" }} />
                </div>
                <span className="w-10 text-right text-[11px] tabular-nums" style={{ color: "var(--text-muted)" }}>
                  {(s.contribution * 100).toFixed(0)}%
                </span>
              </div>
            ))}
            <div className="mt-3 mb-1 text-[10.5px] font-semibold uppercase" style={{ color: "var(--text-muted)" }}>
              SPC Flags (Nelson — 별도 채널)
            </div>
            <div className="flex flex-wrap gap-1.5">
              {latest?.spcFlags.length
                ? latest.spcFlags.map((f) => (
                    <span key={f.sensor + f.rule} className="status-chip status-warning">
                      {f.sensor} · {f.rule}
                    </span>
                  ))
                : <span className="text-[12px]" style={{ color: "var(--text-muted)" }}>위반 없음</span>}
            </div>
          </div>

          <Link to="/dispositions" className="panel flex items-center gap-3 p-4 transition-all hover:-translate-y-0.5">
            <PackageOpen size={20} style={{ color: holdTotal ? "var(--status-warning-fg)" : "var(--text-muted)" }} />
            <div className="flex-1">
              <div className="text-[12px] font-semibold" style={{ color: "var(--text)" }}>HOLD 중 wafer</div>
              <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>클릭 → Disposition (S6)</div>
            </div>
            <span className="text-xl font-bold tabular-nums"
              style={{ color: holdTotal ? "var(--status-warning-fg)" : "var(--text)" }}>
              {holdTotal}
            </span>
          </Link>
        </section>
      </div>

      {/* wafer 처리 스트림 */}
      <section className="panel p-4">
        <SectionTitle sub="fdc.prediction 실시간 (목업 2.5초 간격)">Wafer 처리 스트림</SectionTitle>
        <table className="w-full border-collapse text-[12.5px]">
          <thead>
            <tr style={{ color: "var(--text-muted)" }}>
              {["wafer_id", "chamber", "C65 예측", "risk", "SHAP #1", "수신 시각"].map((h) => (
                <th key={h} className="border-b pb-1.5 text-left text-[11px] font-semibold uppercase tracking-wide"
                  style={{ borderColor: "var(--border)" }}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {stream.map((w, i) => (
              <tr key={w.waferId} className={i === 0 ? "stream-new" : ""}
                style={{ color: "var(--text)", opacity: chamber !== "ALL" && chamber !== w.chamberId ? 0.35 : 1 }}>
                <td className="border-b py-1.5 font-medium tabular-nums" style={{ borderColor: "var(--border)" }}>
                  {i === 0 && <span className="live-dot" style={{ background: "var(--accent)" }} />} {w.waferId}
                </td>
                <td className="border-b py-1.5" style={{ borderColor: "var(--border)" }}>{w.chamberId.replace("SIM_", "")}</td>
                <td className="border-b py-1.5 font-bold tabular-nums" style={{ borderColor: "var(--border)" }}>
                  {w.predictedC65.toLocaleString()}
                </td>
                <td className="border-b py-1.5" style={{ borderColor: "var(--border)" }}>
                  <span className={`status-chip ${RISK_CLS[w.risk]}`}>{w.risk}</span>
                </td>
                <td className="border-b py-1.5 tabular-nums" style={{ borderColor: "var(--border)", color: "var(--text-muted)" }}>
                  {w.shapTop3[0].sensor} {(w.shapTop3[0].contribution * 100).toFixed(0)}%
                </td>
                <td className="border-b py-1.5 tabular-nums" style={{ borderColor: "var(--border)", color: "var(--text-muted)" }}>
                  {new Date(w.ts).toLocaleTimeString("ko-KR")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
