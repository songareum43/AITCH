import { useEffect, useRef, useState } from "react";
import { scenarios as mockScenarios } from "../../mock/fdc";
import {
  fetchScenarios, runScenario, simLogs, simStatus, stackStart, stackStatus,
  stackStop, stopScenario,
  type SimScenario, type SimStatus, type StackService,
} from "../../live/api";

/** S11 시뮬레이터 — 시나리오 실행 (가상 Fab 제어) + 주입 로그 (P6-3 실배선)
 *  게이트웨이 살아 있으면 RUN = 실제 kafka_producer 기동 (CLI와 동일 효과, 동시 1개 가드),
 *  오프라인이면 기존 목업 연출 폴백 — 시연 안전망. */

/** yaml stem → 데모 태그 (시나리오 번호는 일정 v5 확정 매핑) */
const TAG: Record<string, string> = {
  drift_c11: "시나리오 1", qual_loud_ch4: "시나리오 2",
  alarm_storm_ch2: "엣지", hard_fault_spike_c31: "엣지",
  multi_chamber_common_c17: "엣지", oscillation_c62: "엣지", dryrun_drift_c11: "검증용",
};
const POLL_MS = 1500;

export default function SimulatorScreen() {
  // ---- 라이브 상태 ----
  const [live, setLive] = useState<boolean | null>(null);   // null=탐지 중
  const [scList, setScList] = useState<SimScenario[]>([]);
  const [st, setSt] = useState<SimStatus | null>(null);
  const [lines, setLines] = useState<string[]>([]);
  const [note, setNote] = useState<string>("");
  const pollRef = useRef<number | null>(null);

  // ---- P6-4 백엔드 스택 (게이트웨이 StackRunner) ----
  const [svcs, setSvcs] = useState<StackService[] | null>(null);
  const [stackBusy, setStackBusy] = useState(false);
  // stackStatus 가 StackSnapshot({services, containers})으로 바뀌었다 — 이 화면은 services 만 쓴다.
  //   (containers 패널 확장은 야간 WIP 후속. 여기서는 dev 타입 정합만 최소 복구 — 2026-08-11)
  const refreshStack = async () => setSvcs((await stackStatus())?.services ?? null);
  useEffect(() => {
    refreshStack();
    const t = window.setInterval(refreshStack, 3000);
    return () => window.clearInterval(t);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const allUp = !!svcs && svcs.filter((x) => x.enabled).every((x) => x.running);

  // ---- 목업 폴백 상태 (기존 연출 보존) ----
  const [mockLog, setMockLog] = useState<{ t: string; id: string; name: string }[]>([]);
  const [mockRunning, setMockRunning] = useState<Set<string>>(new Set());

  const refresh = async () => {
    const [s, l] = await Promise.all([simStatus(), simLogs(60)]);
    if (s) setSt(s);
    if (l) setLines(l);
    return s;
  };

  useEffect(() => {
    (async () => {
      const sc = await fetchScenarios();
      if (sc) { setLive(true); setScList(sc); await refresh(); }
      else setLive(false);
    })();
    return () => { if (pollRef.current) window.clearInterval(pollRef.current); };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // 실행 중일 때만 폴링
  useEffect(() => {
    if (!live) return;
    if (st?.running && pollRef.current == null) {
      pollRef.current = window.setInterval(async () => {
        const s = await refresh();
        if (s && !s.running && pollRef.current != null) {
          window.clearInterval(pollRef.current); pollRef.current = null;
        }
      }, POLL_MS);
    }
  }, [live, st?.running]); // eslint-disable-line react-hooks/exhaustive-deps

  const runLive = async (id: string) => {
    const r = await runScenario(id);
    setNote(r.detail);
    await refresh();
  };

  const runMock = (id: string, name: string) => {
    if (mockRunning.has(id)) return;
    const t = new Date(); const ts = `${String(t.getHours()).padStart(2, "0")}:${String(t.getMinutes()).padStart(2, "0")}`;
    setMockLog((l) => [{ t: ts, id, name }, ...l].slice(0, 8));
    setMockRunning((r) => new Set(r).add(id));
  };

  const runningId = st?.running ? st.scenario : null;

  return (
    <div className="scr">
      <div className="scrh">
        <div>
          <div className="t">Simulator</div>
          <div className="c num">
            시나리오 주입 → 알람 → 승인 → 효과 검증 · GATE:{" "}
            <b style={{ color: live ? "var(--mint-deep)" : "var(--alarm)" }}>
              {live == null ? "…" : live ? "● LIVE (RUN = 실주입)" : "○ OFFLINE — 목업 연출"}
            </b>
            {note && <span style={{ marginLeft: 10, color: "var(--faint)" }}>{note}</span>}
          </div>
        </div>
        {live && st?.running && (
          <button className="gopill" onClick={async () => { await stopScenario(); await refresh(); }}>
            ■ STOP — 상시 세계 종료 (마지막 주입: {st.scenario})
          </button>
        )}
      </div>

      <div className="grid" style={{ gridTemplateColumns: "1.3fr .7fr" }}>
        <div className="card">
          <div className="chead"><span className="t">시나리오 라이브러리</span><span className="cap num">src/simulator/scenarios · YAML{live ? " · 실시간" : ""}</span></div>

          {live ? scList.map((s) => {
            const isRun = runningId === s.id;
            const tag = TAG[s.id] ?? s.pattern ?? "—";
            return (
              <div className="srow" key={s.id}>
                <span className={"stag num" + (tag.startsWith("시나리오") ? " main" : "")}>{tag}</span>
                <div className="qbd" style={{ flex: 1 }}>
                  <div className="qt">{s.scenario_id ?? s.id}</div>
                  <div className="qs">{s.id} · 대상 {(s.chambers ?? []).join("·") || "—"} · {s.error ?? s.description}</div>
                </div>
                <button
                  className={"runbtn num" + (isRun ? " live" : "")}
                  title={st?.running ? "실행 중 세계에 주입 — 앞 컷 효과는 잔류 (M3 ② 원복 금지)"
                                     : "상시 세계 기동 + 주입 (최초 RUN)"}
                  onClick={() => runLive(s.id)}
                >
                  {isRun ? "● 주입됨" : st?.running ? "주입 ▶" : "RUN ▶"}
                </button>
              </div>
            );
          }) : mockScenarios.map((s) => (
            <div className="srow" key={s.id}>
              <span className={"stag num" + (s.tag.startsWith("시나리오") ? " main" : "")}>{s.tag}</span>
              <div className="qbd" style={{ flex: 1 }}>
                <div className="qt">{s.name}</div>
                <div className="qs">{s.id} · 대상 {s.target} · {s.desc}</div>
              </div>
              <button className={"runbtn num" + (mockRunning.has(s.id) ? " live" : "")} onClick={() => runMock(s.id, s.name)}>
                {mockRunning.has(s.id) ? "● LIVE" : "RUN ▶"}
              </button>
            </div>
          ))}
          <div className="scrfoot num">주입 지침(M3): 정착 구간 기본 — 가한계 구간 주입은 별도 채점 · 동시 실행 1개 가드</div>
        </div>

        <div className="col">
          <div className="card">
            <div className="chead">
              <span className="t">주입 로그</span>
              <span className="cap num">{live ? "producer stdout · tail" : "sim_events (답안지 — 채점 전용)"}</span>
            </div>
            {live ? (
              lines.length === 0
                ? <div className="krow num" style={{ color: "var(--faint)" }}>실행 대기 — RUN을 누르면 여기로 스트림</div>
                : lines.slice(-14).map((l, i) => (
                  <div className="krow num" key={i} style={{ fontSize: 10, padding: "3px 16px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {l}
                  </div>
                ))
            ) : mockLog.map((l, i) => (
              <div className="krow" key={i}>
                <b className="num" style={{ width: 44, color: "var(--faint)" }}>{l.t}</b>
                <span>{l.name}</span>
                <span className="num" style={{ marginLeft: "auto", color: "var(--label)", fontSize: 10 }}>{l.id}</span>
              </div>
            ))}
          </div>
          <div className="card">
            <div className="chead">
              <span className="t">백엔드 스택</span>
              <span className="cap num">gateway StackRunner · run_stack 대체</span>
            </div>
            {svcs == null ? (
              <div className="krow num" style={{ color: "var(--faint)" }}>게이트웨이 미접속 — uvicorn 기동 필요</div>
            ) : (
              <>
                {svcs.map((v) => (
                  <div className="krow" key={v.name}>
                    <span className="dot" style={{ width: 6, height: 6,
                      background: v.running ? "var(--mint)" : v.enabled ? "var(--alarm)" : "#c3cdd6" }} />
                    <b className="num">{v.name}</b>
                    <span className="num" style={{ marginLeft: 6, fontSize: 10, color: "var(--faint)" }}>
                      {v.running ? `pid ${v.pid} · ${Math.floor((v.uptime_sec ?? 0) / 60)}m` : v.enabled ? "정지" : "비활성"}
                    </span>
                    <span className="num" title={v.last_line ?? undefined}
                      style={{ marginLeft: "auto", color: "var(--label)", fontSize: 10,
                               maxWidth: 150, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {v.last_line ?? ""}
                    </span>
                    {v.enabled && (
                      <button className="runbtn num" style={{ marginLeft: 6, fontSize: 10, padding: "2px 8px" }}
                        disabled={stackBusy}
                        onClick={async () => {
                          setStackBusy(true);
                          await (v.running ? stackStop(v.name) : stackStart(v.name));
                          await refreshStack(); setStackBusy(false);
                        }}>
                        {v.running ? "■" : "▶"}
                      </button>
                    )}
                  </div>
                ))}
                <div className="krow" style={{ justifyContent: "flex-end", gap: 6 }}>
                  <button className="gopill num" style={{ fontSize: 11 }} disabled={stackBusy || allUp}
                    onClick={async () => { setStackBusy(true); await stackStart(); await refreshStack(); setStackBusy(false); }}>
                    {allUp ? "● 전체 가동 중" : "서비스 모두 시작 ▶"}
                  </button>
                  <button className="runbtn num" style={{ fontSize: 11 }} disabled={stackBusy}
                    onClick={async () => { setStackBusy(true); await stackStop(); await refreshStack(); setStackBusy(false); }}>
                    모두 정지
                  </button>
                </div>
              </>
            )}
          </div>
          <div className="card">
            <div className="chead"><span className="t">발행 채널 상태</span></div>
            {[
              ["fdc.raw", "4 챔버 · ETCH-01 · 라운드로빈", true],
              ["fdc.prediction", "A 파이프라인 (A4-1 연동 중)", true],
              ["fdc.alert", "B4-1 LIVE — mock 오프", true],
              ["fdc.actual", "label_delay 2개월 · Qual 미발행", true],
              ["QUAL 모드", "P5-3 ✅ — 개방 후 5장 · pm_reset 연동", true],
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
