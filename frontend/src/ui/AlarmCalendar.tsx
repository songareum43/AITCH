import { useMemo, useState } from "react";
import { dayStat, TODAY_ISO, type DayStat } from "../mock/alarms";
import GoBtn from "./GoBtn";

/**
 * 알람 달력 — 간트의 **창 선택기**.
 *
 * 진단 3단 줌의 가장 거친 단계다: **달(여기) → 하루(간트) → 이벤트**.
 * 옆에 그냥 놓인 장식이 아니라, 칸을 누르면 간트가 그 하루로 바뀐다.
 *
 * 색은 **밀도 램프가 아니라 상태 3단**(무이상/주의/심각)이다. 이 화면이 답하는 질문은
 * "며칠에 몇 건이냐"가 아니라 "**언제부터 문제가 있었나**"이고, 매트릭스·간트와 색 언어를
 * 하나로 유지해야 세 화면을 오갈 때 눈이 다시 적응하지 않는다.
 * 건수는 색이 아니라 툴팁 숫자로 준다 (2중 인코딩 금지).
 *
 * 접근성: 칸마다 **날짜 숫자**가 있고 범례에 이름이 붙어 색만으로 구분하지 않는다
 * (앰버는 밝은 배경 대비 3:1 미만 — 라벨로 보완).
 */

const DOW = ["일", "월", "화", "수", "목", "금", "토"];

const iso = (y: number, m: number, d: number) =>
  `${y}-${String(m + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;

export default function AlarmCalendar({
  chamberIds, selected, onSelect, onGo, goTo, goHint,
}: {
  chamberIds: string[];
  /** 선택된 날짜 (YYYY-MM-DD) */
  selected: string;
  onSelect: (iso: string) => void;
  /**
   * 카드 바닥의 **이동 버튼** — 주면 뜬다 (2026-08-08).
   * 「종합 현황」처럼 이 달력이 **요약으로 놓인 자리**에서만 준다. 본체 화면
   * (챔버 상태 › 시간축)에서는 이미 도착해 있어 같은 버튼이 제자리걸음이 된다.
   */
  onGo?: () => void;
  /** 이동 버튼에 적을 도착 화면 이름 — 「챔버 상태」가 두 화면으로 갈려서(2026-08-08)
   *  부르는 쪽이 어느 축인지 정한다. 여기서 정하면 컴포넌트가 화면 구조를 알게 된다. */
  goTo?: string;
  goHint?: string;
}) {
  const [y0, m0] = TODAY_ISO.split("-").map(Number);
  const [cursor, setCursor] = useState({ y: y0, m: m0 - 1 });

  const { cells, stats } = useMemo(() => {
    const first = new Date(cursor.y, cursor.m, 1);
    const days = new Date(cursor.y, cursor.m + 1, 0).getDate();
    const lead = first.getDay();

    const cells: ({ d: number; iso: string; stat: DayStat } | null)[] = [];
    for (let i = 0; i < lead; i++) cells.push(null);
    for (let d = 1; d <= days; d++) {
      const key = iso(cursor.y, cursor.m, d);
      cells.push({ d, iso: key, stat: dayStat(key, chamberIds) });
    }

    // 요약 3종 — 이 달을 한 줄로. 건수보다 **일수**가 "언제부터"에 맞는 단위다
    let critDays = 0, warnDays = 0, run = 0, longest = 0;
    for (const c of cells) {
      if (!c) continue;
      if (c.stat.worst === "crit") critDays++;
      else if (c.stat.worst === "warn") warnDays++;
      if (c.stat.total > 0) { run++; longest = Math.max(longest, run); } else run = 0;
    }
    return { cells, stats: { critDays, warnDays, longest } };
  }, [cursor, chamberIds]);

  const label = `${cursor.y}. ${String(cursor.m + 1).padStart(2, "0")}`;
  /** 무엇을 세고 있는가 — 한 챔버면 그 이름, 여럿이면 "전 챔버" */
  const scope = chamberIds.length === 1 ? chamberIds[0] : "전 챔버";
  const shift = (n: number) => setCursor((c) => {
    const t = new Date(c.y, c.m + n, 1);
    return { y: t.getFullYear(), m: t.getMonth() };
  });

  return (
    <div className="card calcard">
      <div className="chead">
        <span className="t" title={`알람 달력 — ${scope} 기준`}>알람 달력</span>
        {/* 무엇을 세고 있는지 적는다 — 간트와 같은 스코프라는 게 보여야
            "달력은 빨간데 간트는 조용"으로 읽히지 않는다.
            ⚠ **이동 버튼이 있는 배치(종합 현황)에서는 접는다** (2026-08-08): 그 화면의 달력
            칸은 190px 이라 제목 + 스코프 + 버튼이 한 줄에 안 들어가 제목이 두 줄로 접혔다.
            거기서는 옆에 간트가 없어 스코프가 어긋날 상대도 없다 — 어긋남을 경계해야 하는
            건 간트와 나란히 서는 시간축 화면이고, 거기는 버튼이 없어 그대로 뜬다.
            접히는 쪽도 제목 툴팁에는 남긴다. */}
        {!onGo && <span className="cap num">{scope}</span>}
        {/* 이동 버튼은 **머리줄**에 앉힌다 (2026-08-08). 바닥에 한 줄을 두었더니 카드가
            41px 높아져 종합 현황의 달력 자리(286px)를 넘겼다 — 머리줄 오른쪽은 원래
            비어 있어 세로를 쓰지 않는다. */}
        {onGo && <GoBtn inHead to={goTo ?? "시간축"} hint={goHint ?? "챔버 상태 › 시간축"} onGo={onGo} />}
      </div>

      <div className="cal">
        <div className="calnav">
          <button onClick={() => shift(-1)} aria-label="이전 달">‹</button>
          <span className="num">{label}</span>
          <button onClick={() => shift(1)} aria-label="다음 달">›</button>
        </div>

        <div className="calgrid">
          {DOW.map((d) => <span key={d} className="caldow">{d}</span>)}
          {cells.map((c, i) =>
            c == null ? <span key={`e${i}`} /> : (
              <button
                key={c.iso}
                className={`calday ${c.stat.worst}`
                  + (c.iso > TODAY_ISO ? " future" : "")
                  + (c.iso === selected ? " sel" : "")
                  + (c.iso === TODAY_ISO ? " today" : "")}
                onClick={() => onSelect(c.iso)}
                title={
                  `${c.iso}${c.iso === TODAY_ISO ? " (오늘)" : ""}\n`
                  + (c.iso > TODAY_ISO
                    ? "아직 지나지 않은 날"
                    : c.stat.total === 0
                      ? "무이상"
                      : `심각 ${c.stat.crit} · 주의 ${c.stat.warn} · INFO ${c.stat.info}`)
                  + "\n클릭 → 간트를 이 날짜로"
                }
              >
                {c.d}
              </button>
            ),
          )}
        </div>

        <div className="callegend">
          <span className="lgi"><i className="crit" />심각</span>
          <span className="lgi"><i className="warn" />주의</span>
          <span className="lgi"><i className="info" />INFO</span>
          <span className="lgi"><i className="off" />무이상</span>
        </div>

        {/* 이 달 요약 — **달력 카드 안, 맨 아래** (2026-08-08 요청으로 복귀).
            칸이 아니라 **일수**를 센다 — "언제부터"에 맞는 단위가 건수가 아니라 날이다.
            자리는 세 번 옮겨 다녔다: 격자 아래 가로 한 줄(작아서 잘림) → 격자 오른쪽 레일
            (더 작아서 안 읽힘) → 독립 카드(크기는 좋았으나 줄이 한 칸 늘어 매트릭스를 밀어냄)
            → **다시 아래, 단 독립 카드에서 키운 크기 그대로**(라벨 10px · 숫자 22px · 등급색).
            처음 잘렸던 원인은 자리가 아니라 **글자가 작고 칸이 좁았던 것**이라,
            달력 폭을 190 → 212 로 늘려 한 칸이 "최장 연속"을 담게 했다. */}
        <div className="calstat">
          <div title="이 달 최고 등급이 '심각'이었던 날의 수">
            <span className="k">심각</span><span className="v num crit">{stats.critDays}<i>일</i></span>
          </div>
          <div title="이 달 최고 등급이 '주의'였던 날의 수">
            <span className="k">주의</span><span className="v num warn">{stats.warnDays}<i>일</i></span>
          </div>
          <div title="발동이 있는 날이 끊기지 않고 이어진 최대 일수 — 만성인지 일회성인지를 가른다">
            <span className="k">최장 연속</span><span className="v num">{stats.longest}<i>일</i></span>
          </div>
        </div>
      </div>
    </div>
  );
}
