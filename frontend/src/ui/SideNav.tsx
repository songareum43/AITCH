import { useState, type ReactNode } from "react";
import { site } from "../mock/fdc";

function Item({
  label, k, active, sim, sub, icon, onNav,
}: {
  label: string; k: string; active: string; sim?: boolean;
  /** 갈래 항목 — 허브(Approvals) 아래로 한 단 들여쓴다 */
  sub?: boolean;
  icon: ReactNode; onNav: (k: string) => void;
}) {
  // 구 `branchOf`(갈래의 머리 — 자기 화면 없이 자식만 있는 줄)는 걷어냈다 (2026-08-08).
  // 그걸 쓰던 곳은 「챔버 상태」 하나였고, 지금은 항목이 아니라 **묶음 제목**이다.
  const on = active === k;
  return (
    <div
      className={"nav-item" + (on ? " active" : "") + (sim ? " sim" : "") + (sub ? " nsub" : "")}
      onClick={() => onNav(k)}
    >
      {/* 현재 위치는 **면(배경색)** 이 말한다 — 구 초록 점(.adot)은 걷어냈다 (2026-08-07).
          점은 '연결됨' 같은 상태 신호로 읽히는데 여기서 말하려는 건 '지금 여기'다. */}
      {icon}
      <span>{label}</span>
    </div>
  );
}

export default function SideNav({
  lag, active, onNav,
  // `lag: string | null` — null = 라이브 미연결(목업). dev 병합으로 승계 (2026-08-03 정직화):
  // 값이 없을 때 "LAG 0s" 처럼 보이면 죽은 배선을 살아있는 것으로 광고하게 된다.
}: { lag: string | null; active: string; onNav: (k: string) => void }) {
  /**
   * 표시 모드 — **고정**(항상 펼침, 기본) / **자동**(레일 56px, 마우스를 올리면 펼침).
   *
   * 기본값이 고정인 이유: 태블릿에는 hover 가 없어 '자동'이면 라벨을 볼 방법이 아예 없고,
   * 폭을 3/4 로 줄여(206 → 155px) 항상 펼쳐 둬도 본문이 좁아지지 않는다.
   * '자동'은 전경 화면처럼 폭을 통째로 쓰고 싶을 때 쓰는 선택지로 남긴다.
   */
  const [pin, setPin] = useState(true);
  return (
    <aside className={"sidebar rail" + (pin ? " pin" : "")}>
      {/* 스위치 — 접혀 있을 땐 현재 모드 아이콘 하나만 보이고, 펼치면 두 칸이 다 보인다 */}
      <div className="navseg" role="group" aria-label="사이드바 표시 모드">
        <button
          className={!pin ? "on" : ""}
          onClick={() => setPin(false)}
          aria-pressed={!pin}
          title="자동 — 평소엔 아이콘만, 마우스를 올리면 펼쳐집니다 (터치 기기에서는 동작하지 않습니다)"
        >
          <span className="i">☰</span><span className="l">자동</span>
        </button>
        <button
          className={pin ? "on" : ""}
          onClick={() => setPin(true)}
          aria-pressed={pin}
          title="고정 — 항상 펼쳐 둡니다"
        >
          <span className="i">📌</span><span className="l">고정</span>
        </button>
      </div>
      {/* ── 진단 — "전체가 지금 어떤가" ─────────────────────────────────────
          장비 전경(어느 장비인가) → 종합 현황(전체가 어떤가). 둘 다 **사이트를 통째로 보는**
          자리라 한 묶음이다. 챔버 하나로 좁혀 들어가는 「챔버 상태」는 성격이 달라 아래에서
          따로 선다 (2026-08-08 재편 — 구 「진단」 한 묶음에 셋이 같이 있었다).

          장비 전경은 화면(screen)이 아니라 **트랙 위쪽 pane** 이라 `k="intro"` 로 App 의
          nav 가 따로 받는다(로고 클릭·휠 위로와 같은 경로). 그동안 로고와 휠로만 갈 수
          있어 "돌아가는 길이 있다"를 알 방법이 없었다.
          Monitoring(S1) 항목 제거 (2026-08-06) — 화면을 해체하고 위젯을 S2·S3·S6 으로
          이사했다. 남겨두면 빈 화면으로 가는 죽은 링크가 된다. 상세는 App.tsx 주석. */}
      <div className="nav-section">
        {/* 이름은 「진단」을 그대로 쓴다 — 팀이 이미 쓰던 말이고, 「현황」으로 바꾸면
            바로 아래 항목 「종합 현황」과 같은 말이 두 줄 연속으로 겹친다 */}
        <div className="nav-title"><span>진단</span></div>
        <Item label="장비 전경" k="intro" active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24">
            <rect x="3" y="4" width="18" height="16" rx="2" />
            <circle cx="8.5" cy="9.5" r="2" /><circle cx="15.5" cy="9.5" r="2" />
            <circle cx="8.5" cy="15.5" r="2" /><circle cx="15.5" cy="15.5" r="2" />
          </svg>
        } />
        <Item label="종합 현황" k="overview" active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24">
            <rect x="3" y="3" width="7.5" height="7.5" rx="1.5" />
            <rect x="13.5" y="3" width="7.5" height="7.5" rx="1.5" />
            <rect x="3" y="13.5" width="7.5" height="7.5" rx="1.5" />
            <rect x="13.5" y="13.5" width="7.5" height="7.5" rx="1.5" />
          </svg>
        } />
      </div>

      {/* ── 챔버 상태 — **묶음 이름으로 승격** (2026-08-08) ──────────────────
          가로축이 다른 두 화면이라 한 화면에 못 붙인다 (SPC 관리도는 wafer 단위가 정본,
          룰 창도 "9점 연속"처럼 점 개수). 2026-08-07 화면 안 탭 → 2026-08-08 갈래 항목
          → 지금은 **묶음**이다. 갈래로 뒀을 때는 「챔버 상태」가 항목이면서 자기 화면은
          없는 어중간한 줄이었고(눌러도 자식과 같은 곳으로 갔다), 들여쓴 두 줄이 위 두
          항목과 같은 층으로도 읽혔다. 묶음 제목이 되면 그 애매함이 사라진다 —
          「진단」 셋 중 이것만 챔버 한 대로 좁혀 들어가는 자리라 분리할 이유도 있었다. */}
      <div className="nav-section">
        <div className="nav-title"><span>챔버 상태</span></div>
        {/* 시간축 — 달력 → 간트 → 세부 그래프. "언제부터 그랬나" */}
        <Item label="시간축" k="spc" active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8" /><path d="M12 7.5V12l3 1.8" /></svg>
        } />
        {/* WAFER 순번축 — 챔버 도면 · SPC 파형 · 관리선 이력 · TTTM. "지금 어떤가" */}
        <Item label="wafer 축" k="spc-wafer" active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8" /><path d="M6.8 17.2L17.2 6.8" /></svg>
        } />
      </div>

      {/* ── 의사결정 — "무엇을 할 것인가" (2026-08-07 재편) ──────────────────
          **Approvals 가 맨 위**다. 셋(Incident·wafer·챔버)이 전부 승인 요청을 만들어
          S4 로 흘러가는 구조라 S4 가 허브인데, 목록 아래에 있으니 순서가 거꾸로였다.
          운영자가 화면을 여는 이유도 "지금 뭘 결정해야 하나"이고, S4 는 이미 첫 칼럼에
          열린 Incident 목록을 들고 있다(`01 · INCIDENT`).

          아래 셋은 **접어서 종속시키지 않는다** — 들여쓰기로 갈래만 보인다.
          대상이 서로 다르고(Incident / wafer / 챔버), 승인할 게 없어도 Disposition
          목록은 봐야 한다. 하위 페이지가 아니라 **입구가 셋**인 것이다. */}
      <div className="nav-section">
        <div className="nav-title"><span>의사결정</span></div>
        <Item label="Approvals" k="approvals" active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24"><path d="M4 12l5 5 11-11" /></svg>
        } />
        <Item label="Incidents" k="incidents" sub active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24"><path d="M12 3l9 16H3z" /><path d="M12 10v4M12 17v.5" /></svg>
        } />
        <Item label="Disposition" k="disposition" sub active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24"><path d="M4 7h10M4 12h16M4 17h7" /></svg>
        } />
        <Item label="Qual" k="qual" sub active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8" /><path d="M9 12l2 2 4-4" /></svg>
        } />
      </div>

      {/* ── 점검 — 지나간 결정과 설정 ─────────────────────────────────────── */}
      <div className="nav-section">
        <div className="nav-title"><span>점검</span></div>
        <Item label="KPI" k="kpi" active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2" /></svg>
        } />
        <Item label="Simulator" k="simulator" active={active} onNav={onNav} sim icon={
          <svg viewBox="0 0 24 24"><path d="M8 5v14l11-7z" /></svg>
        } />
        <Item label="Settings" k="settings" active={active} onNav={onNav} icon={
          <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3.2" /><path d="M12 2.5v3M12 18.5v3M4.5 6l2 1.2M17.5 16.8l2 1.2M4.5 18l2-1.2M17.5 7.2l2-1.2" /></svg>
        } />
      </div>

      {/* 사이트·라이브 상태 — 헤더로 올렸다가 **되돌렸다** (2026-08-07).
          태블릿 가정에서 헤더의 상시 자리는 **챔버 선택**이 가져가는 게 맞다 (손이 닿는 곳에
          조작이 있어야 한다). 상태는 조작이 아니라 참조라 접히는 칸이어도 된다. */}
      <div className="balance">
        <div className="cap">{site.org}</div>
        <div className="amt">{site.fab}</div>
        <div className="chg" style={{ color: "var(--label)", display: "flex", alignItems: "center", gap: 8 }}>
          {/* 라이브 링크 표시 — 속 빈 원 점멸, 전역 시계(--blinkO) 구독 = 센서 점과 위상 동기.
              2026-08-03(dev): 점멸도 lag != null 일 때만 — 목업인데 살아있는 척하지 않는다.
              옆의 "CYCLE 424" 는 산출 근거가 없는 상수여서 제거했다(§3 ①).
              ※ 구 주석의 `nav adot` 은 사라진 표시다 — 사이드바 현재 위치는 2026-08-07 부터
                점이 아니라 **면**이 말한다. */}
          {lag != null && <span className="syncdot" />}
          <span className="num">{lag == null ? "○ MOCK · LAG —" : `● LIVE · LAG ${lag}`}</span>
        </div>
        <div className="chg num" style={{ color: "var(--faint)", marginTop: 2 }}>{site.versions}</div>
      </div>
    </aside>
  );
}
