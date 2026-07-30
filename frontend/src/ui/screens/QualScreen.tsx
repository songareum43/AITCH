import { useEffect, useState } from "react";
import { qualData } from "../../mock/fdc";

/** S7 Qual 판정 — PM 후 5장 고정 표준 조건 (R7) → 4지표 → 조용/요란 분기.
 *  P6-2 실배선: fetch /api/quals/recent → 어댑터 → 렌더. 실패/빈(A5-3 적재 전) = 목업 폴백. */

type QualView = typeof qualData & { live?: boolean; confirmed?: string | null; qualId?: string };

const fmt = (v: unknown, d = 3) =>
  typeof v === "number" ? v.toFixed(d).replace(/\.?0+$/, "") : "…";
const chOf = (c: unknown) => String(c ?? "").replace(/^SIM_?CH_?/, "CH");

/** quals row(계약 §8) → QualScreen 렌더 형태. wafer별 c65는 quals에 없어 "…"(실값 위장 금지). */
function adaptQual(row: Record<string, unknown>): QualView {
  const t = (row.thresholds as Record<string, unknown>) || {};
  const ae = row.ae_anomaly_mean as number | null;
  const tttm = row.tttm_gap_pct as number | null;
  const nel = (row.nelson_violations as number | null) ?? 0;
  const c65ok = !!row.c65_within_normal;
  const aeLim = Number(t.ae ?? 0.2), tttmLim = Number(t.tttm_pct ?? 1.0);
  const wafers = ((row.wafer_ids as string[]) || []).map((id) => ({
    id, c65: null as number | null, done: true,
  }));
  const verdict = row.proposed_verdict === "PASS" ? "조용"
    : row.proposed_verdict === "FAIL" ? "요란" : "진행중";
  return {
    chamber: chOf(row.chamber_id),
    pm: "PM 후 Qual", openedAt: row.created_at
      ? new Date(String(row.created_at)).toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit" })
      : "—",
    phase: row.confirmed_verdict ? 2 : 1,
    wafers: wafers.length ? wafers : qualData.wafers.map((w) => ({ ...w, c65: null })),
    metrics: [
      { k: "AE 재구성 오차", v: fmt(ae), limit: `< ${aeLim}`, pass: ae != null && ae <= aeLim },
      { k: "σ-갭 (스냅샷 대비)", v: tttm != null ? `${fmt(tttm, 2)}%` : "…", limit: `< ${tttmLim}%`, pass: tttm != null && tttm <= tttmLim },
      { k: "Nelson 위반", v: `${nel}건`, limit: "0건", pass: nel === 0 },
      { k: "C65 정상범주", v: c65ok ? "정상" : "이탈", limit: String(t.c65 ?? "P95"), pass: c65ok },
    ],
    verdict: verdict as QualView["verdict"],
    live: true,
    confirmed: (row.confirmed_verdict as string | null) ?? null,
    qualId: String(row.qual_id ?? ""),
  };
}

export default function QualScreen({ onR9 }: { onR9: () => void }) {
  const [q, setQ] = useState<QualView>(qualData);
  const [branch, setBranch] = useState<"" | "return" | "requal" | "remaint">("");

  // P6-2 실배선 — 최신 Qual 조회. 실패/빈 = 목업 유지 (시연 안전망, P5-4 패턴). 5초 폴링.
  useEffect(() => {
    let alive = true;
    const pull = async () => {
      try {
        const r = await fetch("/api/quals/recent?n=1");
        if (!r.ok) return;
        const rows = (await r.json())?.quals ?? [];
        if (alive && rows.length) setQ(adaptQual(rows[0]));
      } catch { /* 목업 유지 */ }
    };
    pull();
    const t = setInterval(pull, 5000);
    return () => { alive = false; clearInterval(t); };
  }, []);

  const failed = q.metrics.filter((m) => !m.pass).length;
  const decided = !!q.confirmed;

  return (
    <div className="scr">
      <div className="scrh">
        <div>
          <div className="t">
            Qual
            {q.live && <span className="lgi" style={{ marginLeft: 8, color: "var(--mint-deep)" }}>● LIVE</span>}
          </div>
          <div className="c num">{q.chamber} · {q.pm} · 개방 {q.openedAt} — 모든 개방 후 Qual 5장 (고정 표준 조건 R7)</div>
        </div>
        <div className="phasebar num">
          {["Phase 0", "Phase 1", "Phase 2"].map((p, i) => (
            <span key={p} className={"ph" + (i === q.phase ? " on" : i < q.phase ? " done" : "")}>{p}</span>
          ))}
        </div>
      </div>

      <div className="grid" style={{ gridTemplateColumns: "1fr 1fr" }}>
        <div className="col">
          <div className="card">
            <div className="chead"><span className="t">Qual Wafer 진행</span><span className="cap num">{q.wafers.filter(w => w.done).length}/5 계측</span></div>
            <div className="qwrow">
              {q.wafers.map((w) => (
                <div key={w.id} className={"qwaf" + (w.done ? " done" : "")}>
                  <div className="num" style={{ fontSize: 9, color: "var(--faint)" }}>{w.id}</div>
                  <div className="num" style={{ fontWeight: 700, fontSize: 14, color: w.done ? "var(--navy)" : "var(--faint)" }}>
                    {w.c65 != null ? w.c65.toLocaleString() : "…"}
                  </div>
                </div>
              ))}
            </div>
            <div className="scrfoot num" style={{ padding: "0 16px 12px" }}>Qual wafer는 fdc.actual 미발행 (계약 v4.6) · 알람 억제 = Phase 0</div>
          </div>

          <div className="card">
            <div className="chead"><span className="t">4지표 판정</span><span className="cap num">A5-3 취합 · {failed}건 FAIL</span></div>
            {q.metrics.map((m) => (
              <div className="krow" key={m.k}>
                <b style={{ width: 150 }}>{m.k}</b>
                <span className="num" style={{ fontWeight: 700, color: m.pass ? "var(--mint-deep)" : "var(--pink)" }}>{m.v}</span>
                <span className="num" style={{ color: "var(--faint)", fontSize: 10.5 }}>기준 {m.limit}</span>
                <span className={"schip " + (m.pass ? "ok" : "warn")} style={{ marginLeft: "auto", ...(m.pass ? {} : { background: "var(--pink-soft)", color: "var(--pink-deep)" }) }}>
                  {m.pass ? "PASS" : "FAIL"}
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className="col">
          <div className="card">
            <div className="chead">
              <span className="t">판정 — {q.verdict === "요란" ? "요란 (레짐 전환)" : q.verdict}</span>
              <span className="cap num">
                {decided ? `확정: ${q.confirmed} (R9 완료)`
                  : q.verdict === "요란" ? "REGIME TRANSITION INCIDENT 개설 (신규 결정 10)" : ""}
              </span>
            </div>
            <div className="vreason" style={{ padding: "0 16px" }}>
              4지표 중 {failed}건 FAIL → <b>{q.verdict} 판정</b>. 가한계 Phase 진입, A는 is_post_loud_pm 리셋·'추정' bias(프라이어), 정착 1,000장 후 Phase 2 재산정.
            </div>
            <div className="branch3">
              {([
                ["return", "복귀", "조용 수준 회복 시 — bias·라벨 연속"],
                ["requal", "추가 Qual", "판정 불확실 — 5장 재계측"],
                ["remaint", "재정비", "지표 심각 이탈 — 정비 재개방"],
              ] as const).map(([k, t, d]) => (
                <button key={k} className={"bopt" + (branch === k ? " on" : "")}
                        disabled={decided} onClick={() => setBranch(k)}>
                  <b>{t}</b><span>{d}</span>
                </button>
              ))}
            </div>
            <div style={{ padding: "4px 16px 14px" }}>
              <button className="gopill" style={{ opacity: branch && !decided ? 1 : .45 }}
                      disabled={!branch || decided} onClick={onR9}>
                {decided ? "R9 확정 완료"
                  : branch === "return" ? "복귀 승인 요청" : branch === "requal" ? "추가 Qual 실행"
                  : branch === "remaint" ? "재정비 요청" : "분기 선택"} → Approvals
              </button>
            </div>
            <div className="scrfoot num" style={{ padding: "0 16px 12px" }}>
              순차 승인 체인 (헌법 1-4 P3): 분기 승인 → R9 신규 기준선 수립(A2·A3 상한 미적용) → CT②(AE) 재학습 승인
            </div>
          </div>

          <div className="card">
            <div className="chead"><span className="t">레짐 전환 진행 (F8)</span></div>
            {[
              ["① 분기 승인", branch ? "선택됨" : "대기", !!branch],
              ["② R9 신규 기준선 수립", decided ? "완료" : "대기", decided],
              ["③ CT② AE 재학습", "대기 (Phase 2 예약 — R6)", false],
            ].map(([t, s, on]) => (
              <div className="krow" key={t as string}>
                <b>{t}</b>
                <span className="num" style={{ marginLeft: "auto", color: on ? "var(--mint-deep)" : "var(--faint)" }}>{s}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
