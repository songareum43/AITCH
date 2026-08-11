import { useEffect, useMemo, useState } from "react";
import type { LiveChamberView, SensorKey } from "../../live/useLiveFdc";
import { sigOf } from "../../live/useLiveFdc";
import SpcFlow from "../SpcFlow";
import ChamberSheet from "../ChamberSheet";

/**
 * S2-B — **챔버 상태 / WAFER 순번축**. 시간축 화면이 "언제부터 그랬나"를 답하면
 * 여기는 "지금 이 챔버가 어떤가"를 답한다.
 *
 * 두 축을 **한 화면에 이어붙일 수 없다**: SPC 관리도는 wafer 단위가 정본이고 룰 창도
 * "9점 연속"처럼 점 개수라, 시간축(00:00~24:00) 그래프와 세로로 붙으면 눈이 같은 x 로
 * 읽는다. 원래 탭으로 끊었고(2026-08-07), 2026-08-08 부터는 **사이드바의 형제 화면**이다 —
 * 탭은 그 화면에 들어와야만 보이는 손잡이라 목록에서 두 축의 존재가 드러나지 않았다.
 *
 * 여기엔 지표 선택기가 없다. 지표는 간트·세부 그래프에 걸리는 값이라 시간축의 것이다
 * (구 탭 UI 에서는 비활성 상태로 남겨 뒀는데, 화면이 갈린 지금은 남길 자리가 없다).
 * 시야(ALL)도 성립하지 않는다 — 챔버 한 대의 파형이라 App 이 진입 시 '이 챔버'로 되돌린다.
 */

// ⚠️ 아래 LIMIT_HIST 는 **목업 예시다 — 실 이력이 아니다** (2026-08-03, dev 병합 승계).
// control_limits 실측은 v13 까지 올라가 있는데 여기는 v1~v3 로 고정돼 있었고, 카드에 아무
// 표식이 없어 실이력처럼 보였다. limit_corrections 조회 API 가 아직 없어 배선은 못 하므로,
// 배선 전까지는 카드 머리에 ○ MOCK 을 달아 정직하게 둔다.
const LIMIT_HIST = [
  { v: "v1", at: "06/30", by: "B2-1 시딩", note: "초기 실력치 (정착 세그먼트)" },
  { v: "v2", at: "07/01·05", by: "정기 리캘리 (자동)", note: "0.5σ 이내 · trigger=periodic" },
  { v: "v3", at: "07/12", by: "승인 재설정", note: "C11 +4.1% · INC-CH3-001 · 소급 채점 통과" },
];

export default function ChamberWaferScreen({
  views, selectedId, focusSensor, onQual,
}: {
  views: LiveChamberView[];
  selectedId: string;
  /** 시간축 화면의 간트에서 고른 행의 판정 센서 — 없으면 SpcFlow 가 주시 센서를 잡는다.
   *  화면이 갈려도 이 값이 살아 있어야 "간트에서 고른 채널의 파형"이라는 연결이 유지된다. */
  focusSensor: SensorKey | null;
  onQual: () => void;
}) {
  const view = views.find((v) => v.ch.id === selectedId) ?? views[0];

  // P6-2 S2 — 가한계 Phase 조회: control_limits.trigger_type='provisional'인 챔버는
  // 광폭 관리선 + 예측 '추정'(R9 프라이어 bias). /api/limits/active 5초 폴링, 실패=무표시(안전망).
  const [provCh, setProvCh] = useState<Set<string>>(new Set());
  useEffect(() => {
    let alive = true;
    const chOf = (c: unknown) => String(c ?? "").replace(/^SIM_?CH_?/, "CH");
    const pull = async () => {
      try {
        const r = await fetch("/api/limits/active", { signal: AbortSignal.timeout(2500) });
        if (!r.ok) return;
        const lim = (await r.json())?.limits ?? [];
        if (!alive) return;
        const s = new Set<string>();
        for (const l of lim) if (l?.trigger_type === "provisional") s.add(chOf(l.chamber_id));
        setProvCh(s);
      } catch { /* 무표시 (안전망) */ }
    };
    pull();
    const t = setInterval(pull, 5000);
    return () => { alive = false; clearInterval(t); };
  }, []);
  const provisional = provCh.has(selectedId);

  // TTTM 박스플롯 — 각 챔버 주시 센서 곡선의 σ 분포 (라이브)
  const boxes = useMemo(() => views.map((v) => {
    const w = v.charts.find((c) => c.isWatch) ?? v.charts[0];
    const sigs = w.points.map(([, y]) => sigOf(y)).sort((a, b) => a - b);
    const q = (p: number) => sigs[Math.floor(p * (sigs.length - 1))];
    return { id: v.ch.id, sev: v.ch.sev, min: q(0.02), q1: q(0.25), med: q(0.5), q3: q(0.75), max: q(0.98), pm: v.ch.drift == null };
  }), [views]);
  const fleetMed = useMemo(() => {
    const m = boxes.filter((b) => !b.pm).map((b) => b.med).sort((a, b) => a - b);
    return m[Math.floor(m.length / 2)];
  }, [boxes]);
  const X = (sig: number) => 40 + ((sig + 0.5) / 4) * 300; // -0.5σ~3.5σ → 40~340

  return (
    <div className="scr">
      <div className="axwrap">
      <div className="axpanel">
      <div className="grid" style={{ gridTemplateColumns: "1.25fr .75fr" }}>
        <div className="col">
          {/* 구 S1 의 챔버 도면 — 선택한 챔버의 **현재 상태**(센서 실측·Drift·C65·SHAP·Nelson).
              시간축 화면이 "언제"를 답하면 이건 "지금 어떤가"를 답한다. SHAP 도 여기 있다. */}
          <ChamberSheet v={view} onQual={onQual} />
          <SpcFlow v={view} focusSensor={focusSensor} />
        </div>

        <div className="col">
          {/* 관리선 이력은 **오른쪽 열로 옮겼다** (2026-08-08). 왼쪽에 카드 셋(도면·파형·이력)을
              쌓으니 906px 이 필요했는데 자리는 616px 이라 파형과 이력이 스크롤 아래로 숨었고,
              그동안 오른쪽 열은 아래 550px 이 비어 있었다. 내용상으로도 이쪽이 맞다 —
              관리선(σ 기준선)과 TTTM(fleet median 기준선)은 **둘 다 "기준선" 이야기**다. */}
          <div className="card">
            <div className="chead"><span className="t">관리선 이력</span><span className="cap num">{view.ch.id} · LIMIT {view.ch.limitVer} · 이력 ○ MOCK</span></div>
            {provisional && (
              <div className="lhrow" style={{ background: "var(--amber-soft, #fef3e0)" }}>
                <span className="lv num cur" style={{ color: "var(--amber-deep, #b8720f)" }}>가한계</span>
                <span className="num" style={{ color: "var(--faint)", width: 52 }}>진행중</span>
                <span style={{ fontWeight: 500 }}>provisional (B6-3)</span>
                <span className="num" style={{ marginLeft: "auto", color: "var(--label)", fontSize: 10.5 }}>광폭 관리선 · 정착 1,000장 후 Phase 2 재산정</span>
              </div>
            )}
            {LIMIT_HIST.map((h) => (
              <div className="lhrow" key={h.v}>
                <span className={"lv num" + (view.ch.limitVer.startsWith(h.v) ? " cur" : "")}>{h.v}</span>
                <span className="num" style={{ color: "var(--faint)", width: 52 }}>{h.at}</span>
                <span style={{ fontWeight: 500 }}>{h.by}</span>
                <span className="num" style={{ marginLeft: "auto", color: "var(--label)", fontSize: 10.5 }}>{h.note}</span>
              </div>
            ))}
            <div className="scrfoot num" style={{ padding: "6px 16px 12px" }}>재설정 이력 = limit_corrections (delta_sigma 원장 · A2 0.5σ / A3 1.0σ)</div>
          </div>

          <div className="card">
            <div className="chead"><span className="t">TTTM — 챔버간 비교</span><span className="cap num">FLEET MEDIAN 기준 · BOX PLOT</span></div>
            <svg viewBox="0 0 380 210" style={{ width: "100%", display: "block", padding: "4px 8px 10px" }}>
              {[0, 1, 2, 3].map((s) => (
                <g key={s}>
                  <line x1={X(s)} y1="8" x2={X(s)} y2="188" stroke="var(--bpgrid)" strokeWidth="1" />
                  <text x={X(s)} y="200" textAnchor="middle" fontSize="9" fill="var(--faint)" fontFamily="monospace">{s}σ</text>
                </g>
              ))}
              <line x1={X(fleetMed)} y1="8" x2={X(fleetMed)} y2="188" stroke="var(--mint)" strokeWidth="1.6" strokeDasharray="5 4" />
              <text x={X(fleetMed)} y="16" textAnchor="middle" fontSize="8.5" fill="var(--mint-deep)" fontFamily="monospace">FLEET MED</text>
              {boxes.map((b, i) => {
                const y = 30 + i * 26;
                const col = b.pm ? "var(--faint)" : b.sev === "critical" ? "var(--pink)" : b.sev === "warning" ? "var(--alarm)" : "#9db4c4";
                return (
                  <g key={b.id} opacity={b.pm ? 0.35 : 1}>
                    <text x="8" y={y + 4} fontSize="10" fontWeight="600" fill="var(--ink-strong)" fontFamily="monospace">{b.id}</text>
                    <line x1={X(b.min)} y1={y} x2={X(b.max)} y2={y} stroke={col} strokeWidth="1.2" />
                    <rect x={X(b.q1)} y={y - 6} width={Math.max(2, X(b.q3) - X(b.q1))} height="12" fill={col} opacity=".18" stroke={col} strokeWidth="1.2" rx="2" />
                    <line x1={X(b.med)} y1={y - 6} x2={X(b.med)} y2={y + 6} stroke={col} strokeWidth="2.2" />
                  </g>
                );
              })}
            </svg>
            <div className="scrfoot num" style={{ padding: "0 16px 12px" }}>가한계 챔버 = median 제외·판정 유예 (B6-3) · 역방향 룰 ≥3/4 (B3)</div>
          </div>

          {/* 그래프가 아니라 **용어집**이라 접어 둔다 — 정적 텍스트가 카드 한 장을
              상시 차지할 이유가 없다. 필요할 때만 편다(details = JS 없이 동작). */}
          <details className="card gloss">
            <summary className="chead"><span className="t">윈도우·구간 규칙</span><span className="cap num">용어</span></summary>
            <div className="krow"><b>SETTLED</b><span>판정 기본 윈도우 — C42 기반 2윈도우 분리</span></div>
            <div className="krow"><b>TRANSIENT</b><span>과도 구간 — 판정 제외 (A8·F12)</span></div>
            <div className="krow"><b>KEEP*</b><span>분위수 관리선 6그룹 (헌법 1-1 예외 2) — σ-존 룰 제외</span></div>
            <div className="krow"><b>PROV</b><span>가한계 Phase 1 — 광폭 4~5σ · 추세 룰만 (CH4)</span></div>
          </details>
        </div>
      </div>
      </div>
      </div>
    </div>
  );
}
