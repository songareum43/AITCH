import { useMemo } from "react";
import type { LiveChamberView } from "../live/useLiveFdc";
import { RULES, GROUPS, bandsForDay, naRules, DAY_MIN, NOW_MIN, TODAY_ISO, type Band } from "../mock/alarms";

/**
 * 지표별 발동 이력 (간트) — **매트릭스의 짝**.
 *
 * 매트릭스가 "지금 어느 칸이 빨간가"라면 이쪽은 그 칸을 **가로로 늘여** "언제부터 언제까지
 * 빨갰나"를 답한다. 축(채널)이 같아서 두 화면을 오갈 때 눈이 다시 적응할 필요가 없고,
 * 데이터도 같은 소스(bandsForDay·naRules)에서 나와 구조적으로 어긋나지 않는다.
 *
 * 가로축은 **하루(00:00~24:00)**. 어느 날을 볼지는 왼쪽 달력이 고른다.
 *
 * ── 스코프 두 갈래 (2026-08-07) ─────────────────────────────────────────────
 * 격자의 내용은 같고 **세로에 무엇을 쌓느냐**만 다르다.
 *
 *   `chamber` (기본) — 선택 챔버 하나 · 세로 = **채널 14종 전부**.
 *       묶음(NELSON·TTTM·예측·AE·RTD)이 왼쪽 칸을 쓰고, 매트릭스 세로판과 행이 1:1로 붙는다.
 *       14줄이면 다 들어가므로 **접지 않는다** — 조용한 채널도 회색 바탕선으로 남아
 *       "보고 있는데 조용하다"가 눈에 걸린다.
 *
 *   `all` — 4챔버 전부 · 세로 = 챔버 × (발동 있는 채널).
 *       4 × 14 = 56줄이라 여기서는 **발동 없는 줄을 접는다**. 접은 수는 바닥에 적는다
 *       (조용한 축소 금지). "오늘 어느 챔버가 튀었나"를 한 판으로 보는 총합 시점.
 *
 * 챔버 선택기는 여기 두지 않는다 — 상단 헤더 칩이 정본이다. 이 토글은 챔버를 고르는 게
 * 아니라 **시야를 넓히는** 스위치라 성격이 다르다.
 *
 * 색 문법은 매트릭스와 동일하다: **회색 바탕선 = 무이상 · 앰버 = 주의 · 레드 = 심각**,
 * **채움 = 진행 중 · 테두리 = 종료(이력 유지)**, **빗금 = 판정 유예**.
 */

/** 자정부터의 분 → "HH:MM" */
const hhmm = (m: number): string =>
  `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;

const TICKS = [0, 360, 720, 1080, 1440];
const pct = (m: number) => (m / DAY_MIN) * 100;

export type GanttScope = "chamber" | "all";

interface Row {
  chamber: string;
  rule: string;
  desc: string;
  bands: Band[];
  /** 이 챔버에서 판정이 유예된 채널 (PM·가한계) — 무이상과 구분해 빗금 */
  na: boolean;
}

/** 왼쪽 52px 칸이 이름표를 다는 묶음 하나 — chamber 스코프는 채널 묶음, all 스코프는 챔버 */
interface Block {
  key: string;
  label: string;
  note: string;
  rows: Row[];
}

export default function AlarmGantt({
  views, chamberId, scope, dayIso, pick, onPick,
}: {
  views: LiveChamberView[];
  /** chamber 스코프에서 그릴 챔버 — 상단 칩이 고른 선택 챔버 */
  chamberId: string;
  scope: GanttScope;
  /** 그릴 날짜 (YYYY-MM-DD) — 달력이 고른다 */
  dayIso: string;
  /** 세부 보기가 열려 있는 행 */
  pick: { chamber: string; rule: string } | null;
  /** 행 클릭 — 탭 대신 이 행이 선택기다 (같은 목록을 두 번 나열하지 않는다) */
  onPick: (p: { chamber: string; rule: string; sensor?: "C4" | "C11" | "C17" }) => void;
}) {
  const isToday = dayIso === TODAY_ISO;

  const { blocks, foot } = useMemo(() => {
    const rowFor = (chamber: string, ruleId: string, na: Set<string>): Row => {
      const r = RULES.find((x) => x.id === ruleId)!;
      const isNa = na.has(ruleId);
      return {
        chamber,
        rule: ruleId,
        desc: r.desc,
        bands: isNa ? [] : (bandsForDay(chamber, dayIso)[ruleId] ?? []),
        na: isNa,
      };
    };

    // ── 한 챔버 · 채널 14종 전부 ────────────────────────────────────────────
    if (scope === "chamber") {
      const v = views.find((x) => x.ch.id === chamberId);
      const na = naRules(v?.ch.sev ?? "normal");
      let fired = 0;
      let naCount = 0;

      const blocks = GROUPS.map<Block>((g) => ({
        key: g.id,
        label: g.label,
        note: g.note,
        rows: RULES.filter((r) => r.group === g.id).map((r) => {
          const row = rowFor(chamberId, r.id, na);
          if (row.na) naCount += 1;
          else if (row.bands.length > 0) fired += 1;
          return row;
        }),
      }));

      const foot = `${chamberId} 채널 ${RULES.length}종 전부 표시 · 이 날 발동 ${fired}종`
        + (naCount > 0 ? ` · 판정 유예 ${naCount}종(빗금)` : "");
      return { blocks, foot };
    }

    // ── 4챔버 전부 · 발동 있는 줄만 (56줄을 다 그리면 신호가 묻힌다) ──────────
    let hiddenRows = 0;
    let quietChambers = 0;
    const blocks: Block[] = [];

    for (const v of views) {
      const na = naRules(v.ch.sev);
      const rows = RULES
        .map((r) => rowFor(v.ch.id, r.id, na))
        .filter((row) => row.bands.length > 0);
      hiddenRows += RULES.length - rows.length;
      if (rows.length === 0) { quietChambers += 1; continue; }
      blocks.push({ key: v.ch.id, label: v.ch.id, note: `${v.ch.id} — 이 날 발동한 채널만`, rows });
    }

    const foot = `전 챔버 · 발동 있는 줄만 · 무이상 ${hiddenRows}줄 접음`
      + (quietChambers > 0 ? ` · 발동 없는 챔버 ${quietChambers}대 제외` : "");
    return { blocks, foot };
  }, [views, chamberId, scope, dayIso]);

  const fire = (row: Row) =>
    onPick({ chamber: row.chamber, rule: row.rule, sensor: row.bands.find((b) => b.sensor)?.sensor });

  // 카드 껍데기와 머리글은 Timeline 이 갖는다 — 간트·선택기·세부 그래프가 한 카드 안에서
  // 같은 x축을 공유해야 "이 그래프가 저 막대를 설명한다"가 읽힌다.
  return (
    <>
      <div className="gnt">
        {/* 시간 눈금 — 트랙과 같은 좌측 여백을 써야 눈금선과 라벨이 어긋나지 않는다 */}
        <div className="gntr gntaxis">
          <span />
          <div className="gnttick">
            {TICKS.map((t) => (
              <span key={t} className="num" style={{ left: `${pct(t)}%` }}>{hhmm(t % DAY_MIN)}</span>
            ))}
            {isToday && (
              <b className="gntnow" style={{ left: `${pct(NOW_MIN)}%` }} title={`지금 ${hhmm(NOW_MIN)}`}>지금</b>
            )}
          </div>
        </div>

        {blocks.length === 0 ? (
          <div className="scrfoot num" style={{ padding: "10px 0 6px" }}>
            이 날짜에는 발동 이력이 없습니다 — 전 챔버 무이상
          </div>
        ) : blocks.map((blk) => (
          <div className={"gntgrp" + (scope === "all" && blk.key === chamberId ? " on" : "")} key={blk.key}>
            <span className={"gntglb" + (scope === "all" ? " ch" : "")} title={blk.note}>{blk.label}</span>
            <div className="gntrows">
              {blk.rows.map((row) => (
                <div
                  className={"gntr gntpick"
                    + (row.na ? " na" : "")
                    + (pick?.chamber === row.chamber && pick.rule === row.rule ? " on" : "")}
                  key={`${row.chamber}-${row.rule}`}
                  role="button"
                  tabIndex={0}
                  onClick={() => fire(row)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fire(row); }
                  }}
                >
                  <span className="gntlb num" title={`${row.rule} — ${row.desc}`}>{row.rule}</span>
                  <div
                    className={"gnttrack" + (row.na ? " na" : "")}
                    title={row.na ? `${row.chamber} · ${row.rule} — 판정 유예` : undefined}
                  >
                    {/* 오늘은 '지금' 이후가 아직 안 온 시간 — 시각적으로 죽여 둔다 */}
                    {isToday && !row.na && <span className="gntfuture" style={{ left: `${pct(NOW_MIN)}%` }} />}
                    {row.bands.map((b) => {
                      const open = isToday && b.to >= NOW_MIN;
                      return (
                        <span
                          key={`${b.from}-${b.to}`}
                          className={`gntbar ${b.state}${open ? " open" : ""}`}
                          style={{ left: `${pct(b.from)}%`, width: `${Math.max(0.5, pct(b.to - b.from))}%` }}
                          title={`${row.chamber} · ${row.rule}\n${b.note}\n${hhmm(b.from)} → ${open ? "진행 중" : hhmm(b.to)}`}
                        />
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>

      <div className="scrfoot num" style={{ padding: "2px 16px 6px" }}>
        {foot} · 행을 누르면 아래 그래프가 그 채널로 · 채움 = 진행 중 · 테두리 = 종료(이력 유지)
      </div>
    </>
  );
}
