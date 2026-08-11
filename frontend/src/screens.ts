// 화면 정의서 v1.3의 화면 목록 총괄 — 라우트 단일 소스 (헌법 6-4: 화면 ID 주석 병기)
export interface ScreenDef {
  id: string; // 화면 정의서 ID (S0~S11)
  path: string;
  label: string;
  group: "OPERATION" | "SIMULATOR";
  priority: "Must" | "Should" | "Could";
}

export const SCREENS: ScreenDef[] = [
  // S1(실시간 모니터링) **해체** (2026-08-06) — 진단과 조치가 한 화면에 섞여 있었고
  // SPC 파형·Decision Queue 는 각각 S2·S3 와 중복이었다. 위젯은 S2·S3·S6 으로 이사.
  // S2 가 첫 화면이 된다. **화면 정의서 갱신 필요 — 헌법 4-3 (같은 PR에서).**
  // 이름 변경 (2026-08-07): 「시간별 이력」 → **「챔버 상태」**. 화면이 시간축·wafer 순번축
  // 두 탭으로 갈리면서 "시간별"이 절반만 맞게 됐다 — 두 축이 공통으로 답하는 건 "이 챔버가 어떤가".
  // 종합 현황 (2026-08-07 신설) — 화면 정의서에 없던 화면. 「진단」 그룹에서 장비 전경과
  // 챔버 상태 사이에 선다. 각 화면의 숫자를 모아 보여줄 뿐 자기 집계는 갖지 않는다.
  { id: "S0", path: "/overview", label: "종합 현황", group: "OPERATION", priority: "Must" },
  // S2 **두 화면으로 분리** (2026-08-08 — 구 탭). 가로축이 서로 다른 두 묶음이라 한 화면에
  // 이어붙이면 같은 x 로 읽힌다(SPC 관리도는 wafer 단위가 정본, 룰 창도 "9점 연속"처럼
  // 점 개수). 2026-08-07 에는 화면 안 탭이었는데, 탭은 그 화면에 들어와야만 보이는
  // 손잡이라 사이드바만 봐선 두 축의 존재를 알 방법이 없었다 → 목록으로 올려 대등하게 세운다.
  // 「챔버 상태」는 이제 화면이 아니라 **갈래 이름**이고, 그 줄을 누르면 시간축으로 간다.
  // **화면 정의서 갱신 필요 — 헌법 4-3 (같은 PR에서).**
  { id: "S2-A", path: "/chamber/time", label: "챔버 상태 · 시간축 (SPC)", group: "OPERATION", priority: "Must" },
  { id: "S2-B", path: "/chamber/wafer", label: "챔버 상태 · wafer 축 (SPC / TTTM)", group: "OPERATION", priority: "Must" },
  { id: "S3", path: "/incidents", label: "승인 큐", group: "OPERATION", priority: "Must" },
  // S4(Incident 상세)·S5(수정 승인 모달)는 S3에서 진입하는 하위 라우트/모달
  { id: "S6", path: "/dispositions", label: "Wafer Disposition", group: "OPERATION", priority: "Must" },
  { id: "S7", path: "/qual", label: "Qual 검증", group: "OPERATION", priority: "Must" },
  { id: "S8", path: "/approvals", label: "승인 이력 · KPI", group: "OPERATION", priority: "Should" },
  // S9는 상시 독(CopilotDock)으로 승격 (v1.3) — 전체화면 라우트는 보조
  { id: "S9", path: "/query", label: "Agent Copilot", group: "OPERATION", priority: "Must" },
  { id: "S10", path: "/models", label: "모델 / CT 상태", group: "OPERATION", priority: "Could" },
  { id: "S11", path: "/simulator", label: "시나리오 시뮬레이터", group: "SIMULATOR", priority: "Must" },
];
