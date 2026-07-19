import { kpiExt, kpis } from "../../mock/fdc";

/** S8 KPI — 알람 위생·응답·Scorecard (알람 파레토 = 리뷰 확정 KPI 탭 배치) */
export default function KpiScreen() {
  const maxP = Math.max(...kpiExt.pareto.map((p) => p.n));
  const maxC = Math.max(...kpiExt.chambers.map((c) => c.n), 1);
  const maxT = Math.max(...kpiExt.trend);
  return (
    <div className="scr">
      <div className="scrh">
        <div>
          <div className="t">KPI</div>
          <div className="c num">알람 위생 · 응답 · SCORECARD (Tier 1)</div>
        </div>
      </div>

      <div className="grid" style={{ gridTemplateColumns: "repeat(4, 1fr)" }}>
        {[
          ["오늘 처리", String(kpis.today), "건"],
          ["평균 응답", kpis.avgResp, "MTTA"],
          ["미탐", kpis.miss, "M2 가드"],
          ["가성알람", "−62%", "재설정 후"],
        ].map(([k, v, s]) => (
          <div className="card statc" key={k as string}>
            <div className="cap num">{k}</div>
            <div className="big num">{v}</div>
            <div className="sub num">{s}</div>
          </div>
        ))}
      </div>

      <div className="grid" style={{ gridTemplateColumns: "1fr 1fr 1fr" }}>
        <div className="card">
          <div className="chead"><span className="t">알람 파레토 — 센서</span><span className="cap num">TOP OFFENDER</span></div>
          {kpiExt.pareto.map((p) => (
            <div className="brow" key={p.k}>
              <span className="num bl">{p.k}</span>
              <span className="bbar"><i style={{ width: `${(p.n / maxP) * 100}%`, background: "var(--pink)" }} /></span>
              <span className="num bv">{p.n}</span>
            </div>
          ))}
          <div className="scrfoot num" style={{ padding: "4px 16px 12px" }}>주간 오탐 관리 재료 — 상위 센서 관리선 점검 우선</div>
        </div>

        <div className="card">
          <div className="chead"><span className="t">챔버별 인시던트</span><span className="cap num">7일</span></div>
          {kpiExt.chambers.map((c) => (
            <div className="brow" key={c.id}>
              <span className="num bl">{c.id}</span>
              <span className="bbar"><i style={{ width: `${(c.n / maxC) * 100}%`, background: c.n >= 8 ? "var(--pink)" : c.n >= 3 ? "var(--alarm)" : "#c3cdd6" }} /></span>
              <span className="num bv">{c.n}</span>
            </div>
          ))}
          <div className="brow" style={{ paddingTop: 8 }}>
            <span className="num bl" style={{ width: "auto" }}>일별 처리 추이</span>
            <span className="spark">
              {kpiExt.trend.map((t, i) => (
                <i key={i} style={{ height: `${(t / maxT) * 100}%` }} />
              ))}
            </span>
          </div>
        </div>

        <div className="card">
          <div className="chead"><span className="t">Scorecard</span><span className="cap num">sim_events 자동 채점</span></div>
          {kpiExt.score.map((s) => (
            <div className="krow" key={s.id}>
              <b className="num" style={{ width: 36, color: "var(--faint)" }}>{s.id}</b>
              <span>{s.label}</span>
              <span className="num" style={{ marginLeft: "auto", fontWeight: 700 }}>{s.v}</span>
              <span className={"schip " + (s.pass ? "ok" : "warn")}>{s.pass ? "PASS" : "WIP"}</span>
            </div>
          ))}
          <div className="scrfoot num" style={{ padding: "4px 16px 12px" }}>정답지 = sim_events (채점 전용 — 파이프라인 조회 금지)</div>
        </div>
      </div>
    </div>
  );
}
