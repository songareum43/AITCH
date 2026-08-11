import { useEffect, useRef, useState } from "react";
import type { LiveChamberView, SensorKey } from "../../live/useLiveFdc";
import Timeline from "../Timeline";
import type { GanttScope } from "../AlarmGantt";
import AlarmCalendar from "../AlarmCalendar";
import { RULES, GROUPS, bandsForDay, naRules, TODAY_ISO, worstPickForDay } from "../../mock/alarms";

// sevDot(심각도 색표)은 챔버 칩과 함께 Header 로 돌아갔다 (2026-08-07).

/**
 * 지표 드롭다운 한 줄용 설명 — **경계에서 끊는다**(글자 수로 자르지 않는다).
 *
 * 구현은 첫 문장 끝(`. `) 또는 괄호 시작(` (`) 중 먼저 오는 자리까지다. 구 `slice(0, 22)`는
 * 글자 수로 잘라 "reference_suspect — 다수 챔버…"처럼 단어 중간에서 끊겼다.
 * 마침표 판정에 뒤 공백을 요구하는 이유: `anomaly_score ≥ 0.2` 의 소수점이 문장 끝으로
 * 잡히면 "anomaly_score ≥ 0" 이 된다 — 임계값이 틀린 숫자로 보인다.
 * 잘린 뒷부분은 버리지 않고 option title(마우스 오버)로 남긴다.
 */
const shortDesc = (d: string): string => {
  const ends = [d.search(/\.(\s|$)/), d.indexOf(" (")].filter((i) => i > 0);
  return (ends.length ? d.slice(0, Math.min(...ends)) : d).trim();
};

/**
 * S2-A — **챔버 상태 / 시간축**. 진단 흐름의 3단이다:
 *   인트로("어디가") → 지표별 알람 매트릭스("무엇이") → **여기("언제부터")**
 * 달력(달) → 간트(하루) → 세부 그래프(채널)로 좁혀 들어간다.
 *
 * **wafer 순번축은 형제 화면**이다 (2026-08-08 분리 — 구 축 탭).
 * 원래 한 화면 안에서 탭으로 갈랐는데, 탭은 그 화면 안에서만 보이는 손잡이라
 * 사이드바만 보면 두 축이 있다는 걸 알 방법이 없었다. 사이드바 「챔버 상태」 아래
 * 두 항목으로 올려 **두 축이 목록에서 대등하게 보이도록** 한다.
 * 두 축을 잇는 상태(`focusSensor` — 여기서 고른 행의 판정 센서)는 App 이 든다:
 * 화면이 갈리면 지역 state 는 이동하는 순간 사라진다.
 */
export default function ChamberTimeScreen({
  views, selectedId, onSelect, scope, target, onFocusSensor,
}: {
  views: LiveChamberView[];
  selectedId: string;
  onSelect: (id: string) => void;
  /** 시야 — 헤더의 ALL/챔버 칩이 정한다 (App 이 소유). 이 화면은 읽기만 한다 */
  scope: GanttScope;
  /** 딥링크 — 종합 현황 매트릭스 칸이 (챔버, 채널)을 들고 넘어온다. null = 평소 진입 */
  target?: { chamber: string; rule: string } | null;
  /** 간트에서 고른 행의 판정 센서를 위로 올린다 — **wafer 축 화면의 SpcFlow 가 읽는다**.
   *  화면이 갈리면 지역 state 는 이동하는 순간 사라지므로 App 이 든다. */
  onFocusSensor: (s: SensorKey | null) => void;
}) {
  /** 달력이 고른 날짜 — 간트가 그릴 하루 */
  const [day, setDay] = useState(TODAY_ISO);
  /**
   * 간트·달력의 **시야** — 이 챔버 하나(기본) / 4챔버 총합.
   * 둘이 같은 스코프를 쓰는 게 핵심이다. 달력만 전 챔버를 합치면 "달력은 빨간데 간트는
   * 조용"이 나오고, 화면이 스스로를 반박한다.
   */
  // 장비·챔버 선택기는 **헤더로 올라갔다** (2026-08-07, 태블릿 가정) — 여기 남기면
  // 같은 걸 두 곳에서 고르게 된다. 이 화면에 남는 선택은 「지표」뿐이다.
  const scopeChambers = scope === "all" ? views.map((v) => v.ch.id) : [selectedId];
  /**
   * 간트에서 고른 행 — 세부 그래프 대상.
   * **기본값은 그날 가장 심한 행**이다. 빈 상태로 두면 "행을 누르면 열린다"를 알 방법이 없어,
   * 처음부터 하나를 펴 두고 상호작용을 '발견'이 아니라 '전환'으로 만든다.
   */
  const [pick, setPick] = useState<{ chamber: string; rule: string } | null>(null);

  /**
   * 챔버·날짜가 바뀌면 **그 챔버 그 날**의 가장 심한 행으로 다시 편다.
   * 간트가 한 챔버만 그리게 되면서(2026-08-07) 후보를 전 챔버에서 찾으면 안 된다 —
   * 간트엔 CH3 이 떠 있는데 세부 그래프는 CH2 를 그리는 어긋남이 난다.
   * 그날이 조용한 챔버면 지표만 유지한 채 빈 그래프 대신 **룰 정의**를 편다(ChannelDetail).
   */
  /** 자동 재선택을 이미 끝낸 (챔버|날짜) — 사용자가 직접 고른 행을 덮어쓰지 않기 위한 표식 */
  const autoKey = useRef("");

  /**
   * 딥링크 — 매트릭스 칸에서 넘어오면 **그 채널을 편 상태로** 연다.
   * 아래 '그날 가장 심한 행' 재선택보다 **먼저 선언**해야 한다: 효과는 선언 순서로 돌고,
   * 여기서 `autoKey` 를 선점해야 뒤 효과가 건너뛴다. 순서가 바뀌면 눌러서 온 채널이
   * 도착하자마자 최악 행으로 되감겨, 사용자에겐 "엉뚱한 데가 열렸다"로 보인다.
   */
  useEffect(() => {
    if (!target) return;
    autoKey.current = `${target.chamber}|${day}`;
    setPick({ chamber: target.chamber, rule: target.rule });
    onFocusSensor(bandsForDay(target.chamber, day)[target.rule]?.find((b) => b.sensor)?.sensor ?? null);
  }, [target, day]);
  useEffect(() => {
    const key = `${selectedId}|${day}`;
    if (autoKey.current === key) return;   // 행 클릭이 챔버를 옮긴 경우 — 그 선택을 존중
    autoKey.current = key;
    const w = worstPickForDay([selectedId], day);
    setPick((prev) => ({ chamber: selectedId, rule: w?.rule ?? prev?.rule ?? RULES[0].id }));
    onFocusSensor(w?.sensor ?? null);
  }, [selectedId, day]);

  /**
   * 전체 시야에서 다른 챔버 행을 누르면 선택 챔버도 따라간다 — 세부 그래프가 위에서 고른
   * 것과 다른 챔버를 그리면 한 화면이 두 챔버를 말하게 된다.
   * onSelect 가 위 effect 를 깨우므로 **미리 표식을 찍어** 방금 고른 행이 그 챔버의
   * '가장 심한 행'으로 되감기지 않게 한다.
   */
  const pickRow = (p: { chamber: string; rule: string; sensor?: SensorKey }) => {
    autoKey.current = `${p.chamber}|${day}`;
    setPick({ chamber: p.chamber, rule: p.rule });
    onFocusSensor(p.sensor ?? null);   // Nelson 이면 그 센서로 (계약: 판정 센서 = C코드)
    if (p.chamber !== selectedId) onSelect(p.chamber);
  };

  // ── 지표 선택기 — 구 Timeline 카드 안에서 **화면 레벨로** 올렸다.
  // 간트·세부 그래프가 그릴 채널이라 이 화면에서만 뜻이 있다 (wafer 축에는 없다).
  const cur = pick ?? { chamber: selectedId, rule: RULES[0].id };
  /** 그 채널의 판정 센서 — 세부 그래프를 이 센서로 돌린다 */
  const sensorFor = (rule: string): SensorKey | undefined =>
    bandsForDay(cur.chamber, day)[rule]?.find((b) => b.sensor)?.sensor;
  /** 그날 발동이 있었던 채널엔 ● · 판정 유예 채널엔 ▨ (간트와 같은 말) */
  const firedSet = new Set(Object.keys(bandsForDay(cur.chamber, day)));
  const naSet = naRules(views.find((v) => v.ch.id === cur.chamber)?.ch.sev ?? "normal");
  const mark = (id: string) => (naSet.has(id) ? "▨ " : firedSet.has(id) ? "● " : "　");

  return (
    <div className="scr">
      {/* 화면 머리(제목 + 부제)는 걷어냈다 (2026-08-07) — 사이드바의 「챔버 상태 › 시간축」이
          같은 말을 이미 한다. 가한계(PROV)는 챔버 칩의 ◐ 와 wafer 축 화면 「관리선 이력」
          카드의 '가한계' 행이 이어받는다. */}

      {/* ── 이 화면의 선택 ──────────────────────────────────────────────────
          장비·챔버·시야(ALL)는 **헤더**가 가진다 (태블릿 — 조작은 손이 닿는 상단에).
          여기 남는 건 지표뿐이다: 간트·세부 그래프가 그릴 채널이라 이 화면에서만 뜻이 있다. */}
      <div className="sel2">
        <div className="tlrow">
          <span className="tlk">지표</span>
          <div className="tlchips">
            <select
              value={cur.rule}
              onChange={(e) => pickRow({ chamber: cur.chamber, rule: e.target.value, sensor: sensorFor(e.target.value) })}
            >
              {GROUPS.map((g) => (
                <optgroup key={g.id} label={g.label}>
                  {RULES.filter((r) => r.group === g.id).map((r) => (
                    <option key={r.id} value={r.id} title={r.desc}>
                      {mark(r.id)}{r.id} — {shortDesc(r.desc)}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
            <span className="tlhint num">{cur.chamber} 기준 · ● = 이 날 발동 · ▨ = 판정 유예</span>
          </div>
        </div>
      </div>

      {/* ── 패널 ────────────────────────────────────────────────────────────
          구 축 탭(.axtabs)이 사이드바로 올라가면서 껍데기만 남았다 (2026-08-08).
          카드들을 한 면 위에 묶는 역할은 그대로다 — 세로 스크롤도 여기가 맡는다. */}
      <div className="axwrap">
      <div className="axpanel">
      {/* 3단의 첫 답 — "언제부터". 달력(달) → 간트(하루) 로 좁혀 들어간다.
          매트릭스와 축(채널)이 같아 눈이 다시 적응할 필요가 없다.
          달력도 **선택 챔버 하나**를 센다 — 간트가 한 챔버를 그리는데 달력만 전 챔버를
          합치면 "달력은 빨간데 간트는 조용"이 나온다. 세 칸이 같은 챔버를 말해야
          챔버 → 달 → 하루 → 채널이 한 줄기로 읽힌다. 챔버간 비교는 매트릭스가 본체. */}
      <div className="gntrow">
        <AlarmCalendar chamberIds={scopeChambers} selected={day} onSelect={setDay} />

        {/* 간트 + 세부 그래프가 **한 카드**. 폭과 좌측 여백(113px)을 공유해야
            두 x축(00:00~24:00)이 픽셀 단위로 맞고, 음영이 위 막대 바로 아래 선다 */}
        <Timeline
          views={views} selectedId={selectedId} dayIso={day}
          scope={scope} pick={pick} onPick={pickRow}
        />
      </div>

      {/* 이벤트 스트림(LivePulse)은 **「종합 현황」으로 옮겼다** (2026-08-07).
          여기 두면 스코프가 어긋난다: 이 화면은 헤더 칩으로 **한 챔버**를 좁혀 놓은
          자리인데 스트림은 전 챔버 wafer 를 흘려보낸다(칸마다 CH1·CH3…).
          사이트 전체 라이브 지표는 전체를 훑는 화면이 진다. */}
      </div>
      </div>
    </div>
  );
}
