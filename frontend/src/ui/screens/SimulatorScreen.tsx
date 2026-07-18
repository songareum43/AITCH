import { useState } from "react";
import { scenarios } from "../../mock/fdc";

/** S11 시뮬레이터 — 시나리오 실행 (가상 Fab 제어) + 주입 로그 (BL6 F4) */
export default function SimulatorScreen() {
  const [log, setLog] = useState<{ t: string; id: string; name: string }[]>([
    { t: "10:24", id: "drift_c11", name: "Drift — C11 계단 이동" },
  ]);
  const [running, setRunning] = useState<Set<string>>(new Set(["drift_c11"]));
  const run = (id: string, name: string) => {
    if (running.has(id)) return; // 실행 중 재클릭 무시 — 로그 중복 방지
    const t = new Date(); const ts = `${String(t.getHours()).padStart(2, "0")}:${String(t.getMinutes()).padStart(2, "0")}`;
    setLog((l) => [{ t: ts, id, name }, ...l].slice(0, 8));
    setRunning((r) => new Set(r).add(id));
  };
  return (
    <div className="scr">
      <div className="scrh">
        <div>
          <div className="t">Simulator</div>
          <div className="c num">시나리오 주입 → 알람 → 승인 → 효과 검증 · MOCK ALERT: <b style={{ color: "var(--mint-deep)" }}>OFF</b> (B4-1 LIVE)</div>
        </div>
      </div>

      <div className="grid" style={{ gridTemplateColumns: "1.3fr .7fr" }}>
        <div className="card">
          <div className="chead"><span className="t">시나리오 라이브러리</span><span className="cap num">src/simulator/scenarios · YAML</span></div>
          {scenarios.map((s) => (
            <div className="srow" key={s.id}>
              <span className={"stag num" + (s.tag.startsWith("시나리오") ? " main" : "")}>{s.tag}</span>
              <div className="qbd" style={{ flex: 1 }}>
                <div className="qt">{s.name}</div>
                <div className="qs">{s.id} · 대상 {s.target} · {s.desc}</div>
              </div>
              <button
                className={"runbtn num" + (running.has(s.id) ? " live" : "")}
                onClick={() => run(s.id, s.name)}
              >
                {running.has(s.id) ? "● LIVE" : "RUN ▶"}
              </button>
            </div>
          ))}
          <div className="scrfoot num">주입 지침(M3): 정착 구간 기본 — 가한계 구간 주입은 별도 채점</div>
        </div>

        <div className="col">
          <div className="card">
            <div className="chead"><span className="t">주입 로그</span><span className="cap num">sim_events (답안지 — 채점 전용)</span></div>
            {log.map((l, i) => (
              <div className="krow" key={i}>
                <b className="num" style={{ width: 44, color: "var(--faint)" }}>{l.t}</b>
                <span>{l.name}</span>
                <span className="num" style={{ marginLeft: "auto", color: "var(--label)", fontSize: 10 }}>{l.id}</span>
              </div>
            ))}
          </div>
          <div className="card">
            <div className="chead"><span className="t">발행 채널 상태</span></div>
            {[
              ["fdc.raw", "6 챔버 · 라운드로빈", true],
              ["fdc.prediction", "A 파이프라인 (M1 연동 중)", true],
              ["fdc.alert", "B4-1 LIVE — mock 오프", true],
              ["fdc.actual", "label_delay 2개월 · Qual 미발행", true],
              ["QUAL 모드", "P5-3 — 개방 후 5장 고정 조건", false],
            ].map(([k, d, on]) => (
              <div className="krow" key={k as string}>
                <span className="dot" style={{ width: 6, height: 6, background: on ? "var(--mint)" : "#c3cdd6" }} />
                <b className="num">{k}</b>
                <span className="num" style={{ marginLeft: "auto", color: "var(--faint)", fontSize: 10.5 }}>{d}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
