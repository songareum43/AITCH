import { useEffect, useMemo, useState } from "react";
import { dispositions, varStats } from "../../mock/fdc";

/** S6 Disposition — HOLD wafer 처분 (실행은 승인 게이트 경유 — 헌법 1-1).
 *  P6-2 실배선: fetch /api/dispositions/pending → per_wafer 장별 렌더(계약 §4-B 상태 전이).
 *  pred/conf는 wafer_dispositions 컬럼 부재 → recommendation_basis 텍스트 인용에서 파싱
 *  (계약 §6 각주 — 없으면 "—", 실값 위장 금지). 실패/빈 = 목업 폴백(P5-4 패턴). */

type Row = {
  wafer: string; lot: string; chamber: string; incident: string;
  rec: string; reason: string; pred: number | null; conf: number | null;
  status?: string; decided?: boolean;
};

const chOf = (c: unknown) => String(c ?? "").replace(/^SIM_?CH_?/, "CH");
/** basis 텍스트에서 predicted_c65 숫자 추출 (계약 §6 인용 규약). 없으면 null. */
const parsePred = (basis: string | null): number | null => {
  const m = (basis || "").match(/predicted_c65[^\d-]*([\d,]+(?:\.\d+)?)/i);
  return m ? Number(m[1].replace(/,/g, "")) : null;
};

/** wafer_dispositions row → S6 렌더 형태. */
function adaptDispo(r: Record<string, unknown>): Row {
  const basis = (r.recommendation_basis as string | null) || (r.hold_reason as string | null) || "";
  return {
    wafer: String(r.wafer_id ?? ""), lot: String(r.lot_id ?? "—"),
    chamber: chOf(r.chamber_id), incident: String(r.incident_id ?? ""),
    rec: String(r.system_recommendation ?? r.status ?? "HOLD"),
    reason: basis, pred: parsePred(basis), conf: null,
    status: String(r.status ?? "HOLD"), decided: r.decided_by != null,
  };
}

export default function DispositionScreen({ onApprove }: { onApprove: (incidentId: string) => void }) {
  const [rows, setRows] = useState<Row[]>(dispositions as Row[]);
  const [live, setLive] = useState(false);
  const [sel, setSel] = useState<Set<string>>(new Set());
  const toggle = (w: string) => {
    const s = new Set(sel); s.has(w) ? s.delete(w) : s.add(w); setSel(s);
  };

  // P6-2 실배선 — 처분 목록 5초 폴링. 실패/빈 = 목업 유지 (시연 안전망).
  useEffect(() => {
    let alive = true;
    const pull = async () => {
      try {
        const r = await fetch("/api/dispositions/pending?n=100");
        if (!r.ok) return;
        const raw = (await r.json())?.dispositions ?? [];
        if (alive && raw.length) { setRows(raw.map(adaptDispo)); setLive(true); }
      } catch { /* 목업 유지 */ }
    };
    pull();
    const t = setInterval(pull, 5000);
    return () => { alive = false; clearInterval(t); };
  }, []);

  // 상단 집계는 **잠정(미확정) 행만** 센다 — approval_graph가 같은 행을 UPDATE하므로(행 삭제 없음)
  // 전체를 세면 승인해도 숫자가 줄지 않는다 (C 소비자 리뷰 #60 ⓑ 실측). 목업 모드는 전 행 잠정 취급.
  const isProvisional = (d: Row) => !live || (d.status === "HOLD" && !d.decided);
  const openRows = rows.filter(isProvisional);
  const scrap = openRows.filter((d) => d.rec === "SCRAP").length;
  const decidedN = rows.length - openRows.length;
  const selIncident = useMemo(() => {
    const first = rows.find((d) => sel.has(d.wafer));
    return first?.incident ?? rows[0]?.incident ?? "";
  }, [sel, rows]);

  return (
    <div className="scr">
      <div className="scrh">
        <div>
          <div className="t">
            Disposition
            {live && <span className="lgi" style={{ marginLeft: 8, color: "var(--mint-deep)" }}>● LIVE</span>}
          </div>
          <div className="c num">
            HOLD {openRows.length} · SCRAP 후보 {scrap}
            {decidedN ? ` · 확정 ${decidedN}` : ""}
            {live ? "" : ` · VALUE AT RISK ${varStats.amount}`}
          </div>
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
            {rows.map((d) => {
              // 잠정(미확정) = decided_at IS NULL — 계약 §4-B 표시 규약 (C 소비자 리뷰 확인 2).
              // 잠정 행의 rec은 "STEP 4 후보 마커"지 판정이 아님 → 후보 표기(amber)로 렌더.
              const prov = live && isProvisional(d);
              return (
              <tr key={d.wafer + d.incident} className={sel.has(d.wafer) ? "on" : ""} onClick={() => toggle(d.wafer)}>
                <td><span className={"cb" + (sel.has(d.wafer) ? " on" : "")} /></td>
                <td className="num">{d.wafer}</td>
                <td className="num">{d.lot}</td>
                <td className="num">{d.chamber}</td>
                <td className="num" style={{ fontWeight: 700, color: d.rec === "SCRAP" && !prov ? "var(--pink)" : "var(--text)" }}>
                  {d.pred != null ? d.pred.toLocaleString() : "—"}
                </td>
                <td className="num" style={{ color: d.conf != null && d.conf < 0.8 ? "var(--alarm-deep)" : "var(--label)" }}>
                  {d.conf != null ? d.conf.toFixed(2) : "—"}
                </td>
                <td>
                  <span className={"schip " + (d.rec === "SCRAP" && !prov ? "warn" : "ok")}
                        title={prov ? "B9 자동 격리 후보 — 최종 판정은 승인 시 확정 (계약 §4-B)" : undefined}
                        style={prov ? { background: "var(--amber-soft, #fef3e0)", color: "var(--amber-deep, #b8720f)" }
                                    : d.rec === "SCRAP" ? { background: "var(--pink-soft)", color: "var(--pink-deep)" } : undefined}>
                    {prov ? d.rec + " 후보" : d.rec}
                  </span>
                  {prov &&
                    <span className="schip" style={{ marginLeft: 4, background: "var(--amber-soft, #fef3e0)", color: "var(--amber-deep, #b8720f)", fontSize: 9 }}>잠정</span>}
                </td>
                <td style={{ fontSize: 11.5, color: "var(--label)" }}>{d.reason}</td>
                <td className="num" style={{ fontSize: 10, color: "var(--faint)" }}>{d.incident.replace("INC-2026", "")}</td>
              </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="scrfoot num">권고 = C 통합 Agent (C6-1) · 확정 = wafer_dispositions (승인 후) · 잠정 HOLD = B9 자동 격리(승인 전) · 예측 CONF&lt;0.8 = LOW 플래그 우선 실검사</div>
    </div>
  );
}
