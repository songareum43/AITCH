import { useMemo, useState } from "react";
import { dispositions, varStats } from "../../mock/fdc";

/** S6 Disposition — HOLD wafer 처분 (실행은 승인 게이트 경유 — 헌법 1-1) */
export default function DispositionScreen({ onApprove }: { onApprove: (incidentId: string) => void }) {
  const [sel, setSel] = useState<Set<string>>(new Set());
  const toggle = (w: string) => {
    const s = new Set(sel); s.has(w) ? s.delete(w) : s.add(w); setSel(s);
  };
  const scrap = dispositions.filter((d) => d.rec === "SCRAP").length;
  const selIncident = useMemo(() => {
    const first = dispositions.find((d) => sel.has(d.wafer));
    return first?.incident ?? dispositions[0].incident;
  }, [sel]);

  return (
    <div className="scr">
      <div className="scrh">
        <div>
          <div className="t">Disposition</div>
          <div className="c num">HOLD {dispositions.length} · SCRAP 권고 {scrap} · VALUE AT RISK {varStats.amount}</div>
        </div>
        <button
          className="gopill"
          style={{ opacity: sel.size ? 1 : .45 }}
          disabled={!sel.size}
          onClick={() => onApprove(selIncident)}
          title="처분 실행은 승인 게이트(S4) 경유 — 여기서 직접 실행되지 않음"
        >
          선택 {sel.size}건 처분 승인 요청 →
        </button>
      </div>

      <div className="card">
        <table className="tbl">
          <thead>
            <tr>
              <th style={{ width: 34 }} />
              <th>WAFER</th><th>LOT</th><th>CH</th>
              <th className="num">C65 예측</th><th className="num">CONF</th>
              <th>권고</th><th>근거</th><th>INCIDENT</th>
            </tr>
          </thead>
          <tbody>
            {dispositions.map((d) => (
              <tr key={d.wafer} className={sel.has(d.wafer) ? "on" : ""} onClick={() => toggle(d.wafer)}>
                <td><span className={"cb" + (sel.has(d.wafer) ? " on" : "")} /></td>
                <td className="num">{d.wafer}</td>
                <td className="num">{d.lot}</td>
                <td className="num">{d.chamber}</td>
                <td className="num" style={{ fontWeight: 700, color: d.rec === "SCRAP" ? "var(--pink)" : "var(--text)" }}>{d.pred.toLocaleString()}</td>
                <td className="num" style={{ color: d.conf < 0.8 ? "var(--alarm-deep)" : "var(--label)" }}>{d.conf.toFixed(2)}</td>
                <td><span className={"schip " + (d.rec === "SCRAP" ? "warn" : "ok")} style={d.rec === "SCRAP" ? { background: "var(--pink-soft)", color: "var(--pink-deep)" } : undefined}>{d.rec}</span></td>
                <td style={{ fontSize: 11.5, color: "var(--label)" }}>{d.reason}</td>
                <td className="num" style={{ fontSize: 10, color: "var(--faint)" }}>{d.incident.replace("INC-2026", "")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="scrfoot num">권고 = C 통합 Agent (C6-1) · 확정 = wafer_dispositions (승인 후) · 예측 CONF&lt;0.8 = LOW 플래그 우선 실검사</div>
    </div>
  );
}
