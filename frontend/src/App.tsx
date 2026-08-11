// AITCH — 블루프린트 라이트/다크 (라이브 목업)
// 데이터 흐름: mock/fdc(베이스) → live/useLiveFdc(스트림·지터) → UI
// 라우팅: 로컬 상태 (S1 모니터링 / S2 SPC / S3 인시던트 / S4 승인 / S6 처분 / S7 Qual / S8 KPI / S11 시뮬 / 설정)
import { useEffect, useMemo, useRef, useState } from "react";
import { useLiveFdc } from "./live/useLiveFdc";
import type { SensorKey } from "./live/useLiveFdc";
import type { ThemeMode } from "./ui/ThemeSeg";
import Header from "./ui/Header";
import SideNav from "./ui/SideNav";
import ToolIntro from "./ui/ToolIntro";
import VarBar from "./ui/VarBar";
import ActionsCard from "./ui/ActionsCard";
import { CopilotDock, CopilotFab } from "./ui/Copilot";
import OverviewScreen from "./ui/screens/OverviewScreen";
import ChamberTimeScreen from "./ui/screens/ChamberTimeScreen";
import ChamberWaferScreen from "./ui/screens/ChamberWaferScreen";
import type { GanttScope } from "./ui/AlarmGantt";
import IncidentsScreen from "./ui/screens/IncidentsScreen";
import ApprovalsScreen from "./ui/screens/ApprovalsScreen";
import DispositionScreen from "./ui/screens/DispositionScreen";
import QualScreen from "./ui/screens/QualScreen";
import KpiScreen from "./ui/screens/KpiScreen";
import SimulatorScreen from "./ui/screens/SimulatorScreen";
import SettingsScreen from "./ui/screens/SettingsScreen";

export default function App() {
  /**
   * 인트로에서 내려오면 만나는 첫 화면 = **종합 현황** (2026-08-07).
   * 전경(어느 장비인가) 다음은 "지금 전체가 어떤가"이지 특정 챔버의 상세가 아니다 —
   * 사이드바 「진단」 순서(장비 전경 → 종합 현황 → 챔버 상태)와도 맞는다.
   * 단, 인트로에서 **챔버를 직접 고르면**(`enter`) 그건 "이 챔버를 보겠다"는 지시라
   * 종합을 건너뛰고 「챔버 상태」로 간다. 되돌아올 땐 보던 화면이 유지된다.
   */
  const [screen, setScreen] = useState("overview");
  const [selectedId, setSelectedId] = useState("CH3");
  /**
   * 시야 — 한 챔버 / 전 챔버(ALL). 챔버 선택과 **같은 줄에서 고르는 것**이라 헤더가 함께 든다
   * (2026-08-07). S2 안에 따로 두면 "몇 대를 볼까"를 두 곳에서 정하게 된다.
   */
  const [scope, setScope] = useState<GanttScope>("chamber");
  /** 챔버 칩 = 그 챔버 하나로. ALL 칩 = 전 챔버. 둘은 같은 상태의 두 값이다 */
  const pickChamber = (id: string) => { setSelectedId(id); setScope("chamber"); };
  /**
   * 「챔버 상태」로 **깊게** 들어가기 — 종합 현황의 타일·매트릭스 칸이 쓴다.
   * 매트릭스 칸은 (챔버, 채널) 교차점이라 채널까지 함께 넘긴다: 화면만 바꾸고 채널을
   * 버리면 도착해서 다시 찾아야 하고, 그게 "눌러도 반응이 없다"로 읽힌다.
   */
  const [spcTarget, setSpcTarget] = useState<{ chamber: string; rule: string } | null>(null);
  /**
   * 시간축 간트에서 고른 행의 **판정 센서** — wafer 축 화면의 SpcFlow 가 읽는다.
   * 두 축이 한 화면의 탭이던 때는 SpcScreen 지역 state 였다 (2026-08-08 화면 분리).
   * 화면이 갈리면 지역 state 는 이동하는 순간 사라지므로, 두 화면을 잇는 이 값만 App 이 든다
   * — 안 그러면 "간트에서 C11 행을 고르고 wafer 축으로 넘어가면 파형이 딴 센서"가 된다.
   */
  const [focusSensor, setFocusSensor] = useState<SensorKey | null>(null);
  const openChamber = (chamber: string, rule?: string) => {
    pickChamber(chamber);
    setSpcTarget(rule ? { chamber, rule } : null);
    nav("spc");
  };
  /**
   * 「챔버 상태 › wafer 축」으로 — 종합 현황의 **챔버 타일**이 쓴다 (2026-08-08).
   *
   * 왜 타일만 축이 다른가: 타일이 말하는 건 "CH3 심각 · C4 GAS FLOW" 즉 **지금 상태**이고,
   * 그 다음 질문은 "지금 이 챔버가 어떤가"(챔버 도면·파형·SHAP) — wafer 축이 답하는 것이다.
   * 반면 달력·매트릭스는 "언제부터/어느 채널이"라 시간축이 본체다.
   * 같은 「챔버 상태」로 보내면서 축을 안 가르면, 도착 화면이 방금 누른 카드의 질문과
   * 어긋난다 — 타일을 눌렀는데 하루치 간트가 열리는 식.
   *
   * 채널(rule)은 넘기지 않는다: wafer 축에는 지표 선택기가 없다(시간축의 것).
   * 다만 시간축에서 고른 `focusSensor` 는 살아 있어 파형은 그 센서를 그린다.
   */
  const openChamberWafer = (chamber: string) => {
    pickChamber(chamber);
    setSpcTarget(null);
    nav("spc-wafer");
  };
  // 인트로(장비 전경)가 첫 화면. 챔버를 고르면 헤더 아래 트랙이 아래로 슬라이딩되며
  // 대시보드가 드러난다. 헤더는 트랙 밖에 있어 양쪽에서 살아 있고, 인트로에서만 하단으로 내려간다.
  const [intro, setIntro] = useState(true);
  // 선화 로드 실패 상태를 App 이 들고 있는 이유: 인트로가 슬라이딩으로 언마운트되지 않아
  // 상태가 유지돼야 하고, 이미지 교체 시 다시 로드되면 자동으로 해제되어야 한다.
  const [artErr, setArtErr] = useState(false);
  /**
   * 승인 화면으로 지목해 보낼 Incident.
   *
   * `seq` 가 왜 필요한가 (2026-08-08 버그): `screen` 은 인트로를 오르내려도 안 바뀐다
   * (`nav("intro")` 는 `setIntro` 만 건드린다). 그래서 ApprovalsScreen 이 **언마운트되지
   * 않고 계속 떠 있고**, 그 화면은 `useState(initialId …)` 로 첫 선택을 잡는다 —
   * 초기값은 **마운트 때 한 번만** 읽히므로 두 번째 지목부터 무시됐다.
   * 실측: 인트로 CH1 말풍선 → CH1 ✓ / 되돌아가 CH3 말풍선 → **여전히 CH1**.
   * 값이 아니라 **"또 지목했다"는 사실**을 전해야 해서 매번 증가하는 표식을 함께 보낸다
   * (같은 건을 다시 눌러도 화면이 그 건으로 돌아온다).
   */
  const [apprTarget, setApprTarget] = useState<{ id: string | null; seq: number }>({ id: null, seq: 0 });
  const [dockOpen, setDockOpen] = useState(false);
  // 테마 3단 (2026-07-20): system(OS 추종, 기본) / light / dark — Claude 스타일 세그먼트
  const [theme, setTheme] = useState<ThemeMode>("system");
  const [osDark, setOsDark] = useState(
    () => typeof window !== "undefined" && !!window.matchMedia?.("(prefers-color-scheme: dark)").matches,
  );
  useEffect(() => {
    const mq = window.matchMedia?.("(prefers-color-scheme: dark)");
    if (!mq) return;
    const h = (e: MediaQueryListEvent) => setOsDark(e.matches);
    mq.addEventListener("change", h);
    return () => mq.removeEventListener("change", h);
  }, []);
  const dark = theme === "dark" || (theme === "system" && osDark);
  const live = useLiveFdc();

  const view = useMemo(
    () => live.views.find((v) => v.ch.id === selectedId) ?? live.views[0],
    [live.views, selectedId],
  );
  const ctxIncident = useMemo(
    () => live.incidents.find((i) => i.chamber === selectedId) ?? live.incidents[0],
    [live.incidents, selectedId],
  );
  /**
   * 화면 이동 = 인트로에서 나온다. 검색 결과도 이 경로를 타므로 한 곳에서 처리.
   * `"intro"` 는 화면이 아니라 **트랙 위쪽 pane** 이다 — 사이드바 「장비 전경」·로고·휠 위로가
   * 모두 이 한 줄로 모인다. screen 은 그대로 두어 인트로에서 되돌아올 때 보던 화면이 남는다.
   */
  const nav = (s: string) => {
    if (s === "intro") { setIntro(true); return; }
    // WAFER 순번축은 챔버 한 대의 파형이라 ALL 이 성립하지 않는다 — 헤더 칩이 거짓말을
    // 하지 않도록 이 화면으로 넘어갈 때 시야를 '이 챔버'로 되돌린다.
    // (구 축 탭의 onClick 에 있던 규칙. 탭이 사이드바로 올라가면서 진입 경로가 여러 곳이
    //  됐으므로 탭 자리가 아니라 **이동 한 곳**에서 지킨다.)
    if (s === "spc-wafer") setScope("chamber");
    setScreen(s);
    setIntro(false);
  };

  /**
   * 휠로 인트로↔대시보드 이동 — 트랙이 세로로 붙어 있으니 스크롤이 자연스러운 조작이다.
   *   인트로에서 아래로  → **보던 화면으로 복귀** (screen 을 건드리지 않는다)
   *   대시보드 맨 위에서 위로 → 인트로  (내용이 남아 있으면 평소처럼 스크롤된다)
   *
   * ⚠ 구현은 `setIntro(false)` 지 `nav("spc")` 가 아니다 (2026-08-07 수정).
   * 전에는 아래로 내릴 때마다 무조건 「챔버 상태」로 갔다 — Approvals 를 보다가 잠깐 전경을
   * 올려다보고 내려오면 엉뚱한 화면이 나왔고, 되돌아가려면 사이드바를 다시 눌러야 했다.
   * 인트로는 화면 교체가 아니라 **트랙 위로 올라갔다 오는 것**이므로 제자리가 맞다.
   * (인트로에서 챔버를 클릭하는 건 다르다 — 그건 "이 챔버를 보겠다"는 지시라 `enter` 가
   *  「챔버 상태」로 데려간다.)
   *
   * 쿨다운을 두는 이유: 관성 스크롤은 한 번의 손짓이 수십 개 이벤트로 오므로
   * 없으면 전환 직후 되돌아오거나 두 번 넘어간다.
   */
  const wheelGate = useRef(0);
  const contentRef = useRef<HTMLElement>(null);
  const onStageWheel = (e: React.WheelEvent) => {
    const t = performance.now();
    if (t - wheelGate.current < 900) return;
    if (intro) {
      if (e.deltaY > 20) { wheelGate.current = t; setIntro(false); }
    } else if (e.deltaY < -20 && (contentRef.current?.scrollTop ?? 0) <= 0) {
      wheelGate.current = t;
      setIntro(true);
    }
  };
  const openApprovals = (id: string | null) => {
    setApprTarget((t) => ({ id, seq: t.seq + 1 }));
    nav("approvals");
  };
  /** 인트로에서 챔버 확정 → 그 챔버의 모니터링으로 슬라이딩 */
  const enter = (id: string) => { setSelectedId(id); nav("spc"); };

  return (
    <div className={"app" + (dockOpen ? " open" : "") + (dark ? " dark" : "") + (intro ? " atintro" : "")}>
      <Header
        views={live.views}
        selectedId={selectedId}
        onSelect={pickChamber}
        scope={scope}
        onScope={setScope}
        dark={dark}
        onToggleDark={() => setTheme(dark ? "light" : "dark")}
        onNav={nav}
        onHome={() => setIntro(true)}
        onOpenIncident={openApprovals}
      />

      {/* 세로 트랙 — 인트로와 대시보드가 위아래로 붙어 있고 transform 으로 이동한다.
          화면 교체가 아니라 이동이라 인트로 상태(선화 로드·hover)가 유지되고,
          모션이 "페이지가 아래로 내려간다"로 읽힌다. 높이는 % 로만 잡아 헤더 높이에 안 묶인다. */}
      <div className="stage" onWheel={onStageWheel}>
        <div className="track">
          <section className="pane" aria-hidden={!intro}>
            <ToolIntro
              views={live.views}
              incidents={live.incidents}
              selectedId={selectedId}
              onEnter={enter}
              onOpenIncident={openApprovals}
              artErr={artErr}
              onArtErr={setArtErr}
            />
          </section>

          <section className="pane" aria-hidden={intro}>
            <div className="body">
              <SideNav lag={live.lag} active={screen} onNav={nav} />

              <main className="content" ref={contentRef}>
                {/* RTD 3단 장비 정지 「제안」 — **전폭 배너는 「종합 현황」에만** (2026-08-07).
                    "어느 화면에서도 놓치면 안 되는 신호"라는 요구는 헤더 칩이 이미 채운다
                    (발동 시에만 나타나고 연속 K 카운트까지 적는다). 본문 배너까지 두면 같은
                    말을 두 번 하면서 모든 화면의 세로를 한 줄씩 먹는다 — 무스크롤 배치와 충돌.
                    상세(롤업 수·기준 K)는 전체를 훑는 자리인 종합 현황이 진다. */}
                {/* S1 Monitoring 해체 (2026-08-06) — 진단(시간별 이력)과 조치(승인 큐)로
                    성격이 갈리는 위젯이 한 화면에 섞여 있었고, SPC 파형·Decision Queue 는
                    각각 S2·S3 와 중복이었다. 이사 내역:
                      ChamberSheet → S2 「선택 상세」 (선택 챔버의 현재 상태·SHAP)
                      LivePulse    → S2 하단 → **종합 현황**(2026-08-07 재이동 — 전 챔버
                                     스트림이라 한 챔버로 좁힌 S2 와 스코프가 어긋났다)
                      SpcFlow      → 제거           (S2 가 본체)
                      DecisionQueue→ 제거           (S3 가 본체)
                      ActionsCard  → S3 Incidents
                      VarBar       → S6 Disposition (처분 물량의 금액이라 그쪽이 집) */}
                {screen === "overview" && (
                  <OverviewScreen
                    views={live.views} incidents={live.incidents} pulse={live.pulse}
                    selectedId={selectedId}
                    onNav={nav} onOpenIncident={openApprovals}
                    onOpenChamber={openChamber} onOpenChamberWafer={openChamberWafer}
                  />
                )}
                {/* 「챔버 상태」는 **두 화면**이다 (2026-08-08 분리 — 구 SpcScreen 축 탭).
                    가로축이 서로 다른 두 묶음이라 한 화면에 이어붙일 수 없는데, 탭은 그
                    화면에 들어와야만 보여 사이드바만 봐선 두 축의 존재를 알 수 없었다.
                    둘을 잇는 값(focusSensor)만 App 이 들고 나머지는 각 화면이 가진다. */}
                {screen === "spc" && (
                  <ChamberTimeScreen
                    views={live.views} selectedId={selectedId} onSelect={pickChamber}
                    scope={scope} target={spcTarget}
                    onFocusSensor={setFocusSensor}
                  />
                )}
                {screen === "spc-wafer" && (
                  <ChamberWaferScreen
                    views={live.views} selectedId={selectedId}
                    focusSensor={focusSensor}
                    onQual={() => nav("qual")}
                  />
                )}
                {screen === "incidents" && (
                  <IncidentsScreen
                    onOpen={openApprovals}
                    onKpi={() => nav("kpi")}
                    actions={<ActionsCard onExpand={() => openApprovals(null)} onQual={() => nav("qual")} />}
                  />
                )}
                {screen === "approvals" && (
                  <ApprovalsScreen initialId={apprTarget.id} focusSeq={apprTarget.seq} />
                )}
                {screen === "disposition" && (
                  <DispositionScreen
                    onApprove={openApprovals}
                    varBar={<VarBar worst={live.worst} onGo={() => nav("disposition")} />}
                  />
                )}
                {screen === "qual" && <QualScreen onR9={() => openApprovals(null)} />}
                {screen === "kpi" && <KpiScreen />}
                {screen === "simulator" && <SimulatorScreen />}
                {screen === "settings" && (
                  <SettingsScreen theme={theme} onTheme={setTheme} dark={dark} />
                )}
              </main>
            </div>
          </section>
        </div>
      </div>

      <CopilotDock
        chamber={view.ch.id}
        incidentId={ctxIncident.id}
        onClose={() => setDockOpen(false)}
      />
      <CopilotFab onToggle={() => setDockOpen((v) => !v)} />
    </div>
  );
}
