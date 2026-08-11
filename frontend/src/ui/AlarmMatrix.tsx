import { useMemo } from "react";
import type { LiveChamberView } from "../live/useLiveFdc";
import { RULES, GROUPS, MOCK_CTX, CTX_GATE, cellsForChamber, type Cell } from "../mock/alarms";
import GoBtn from "./GoBtn";

/**
 * 알람 매트릭스 — 챔버축 × 알람종류축을 한 판으로 본다.
 *
 * 방향이 둘이다. 격자의 내용은 같고 **어느 축을 세로로 두느냐**만 다르다.
 *   `card`  — 챔버=행 · 채널=열. 가로가 넉넉한 대시보드 칼럼용.
 *   `panel` — **채널=행 · 챔버=열**. 인트로 오른쪽에 세우는 좁고 긴 판.
 *             채널이 14개, 챔버가 4개라 세로로 세울 때 자연스러운 쪽은 채널이다.
 *             폭을 아끼면 선화(.introart)가 세로를 다 쓸 수 있다 — SVG 가 meet 이라
 *             지금은 가로 여백을 놀리고 있어서, 폭을 좁혀도 그림은 오히려 커진다.
 *
 * 색은 3단만 쓴다: **회색=무이상 · 앰버=주의 · 레드=심각**.
 * INFO(N6·N7)는 알람 색을 주지 않고 진한 회색 — 기록은 남되 조치 대상이 아니다.
 * 빗금 칸(na)은 그 챔버에서 그 채널이 **애초에 안 도는** 자리다 — 무이상과 구분해야
 * "조용한 것"과 "안 보고 있는 것"을 혼동하지 않는다.
 */

// 칸 파생(`cellsForChamber`)은 **mock/alarms 로 올라갔다** (2026-08-08) — 종합 현황 타일이
// 같은 수를 세야 해서다. 따로 세면 매트릭스와 타일이 서로를 반박한다. 상세는 그쪽 주석.

const ruleTitle = (id: string) => {
  const r = RULES.find((x) => x.id === id)!;
  return `${r.id} — ${r.desc}${r.window ? ` (창 ${r.window}점)` : ""} · 최고등급 ${r.severity}`;
};

/** 범례 — **심각도 내림차순**. 좌상단 집계표(.introroll)의 정렬과 같은 방향이라
 *  두 곳을 번갈아 봐도 순서가 어긋나지 않는다. 판정 유예는 등급이 아니라 상태라 맨 끝. */
const Legend = () => (
  <div className="amxleg">
    <span className="lgi"><i className="crit" />심각</span>
    <span className="lgi"><i className="warn" />주의</span>
    <span className="lgi"><i className="info" />INFO</span>
    <span className="lgi"><i className="off" />무이상</span>
    <span className="lgi"><i className="na" />판정 유예</span>
  </div>
);

export default function AlarmMatrix({
  views, selectedId, onSelect, onCell, onExpand, expandTo, expandHint, variant = "card",
}: {
  views: LiveChamberView[];
  selectedId: string;
  onSelect: (id: string) => void;
  /** 칸 클릭 — 챔버뿐 아니라 **어느 채널인지**까지 넘긴다. 없으면 onSelect 로 떨어진다.
   *  칸은 (챔버, 채널) 교차점이라 그 정보를 버리면 받는 쪽이 다시 추측해야 한다. */
  onCell?: (chamberId: string, ruleId: string) => void;
  /** 카드 바닥의 **이동 버튼** — 주면 뜬다. 구 확대 아이콘(⤢)을 대체한다 (2026-08-08):
   *  아이콘만으로는 "확대인가 이동인가"가 안 읽혔다. 이름을 적는다. */
  onExpand?: () => void;
  /** 이동 버튼에 적을 도착 화면 이름 — 「챔버 상태」가 두 화면으로 갈려서(2026-08-08)
   *  부르는 쪽이 어느 축인지 정한다 */
  expandTo?: string;
  expandHint?: string;
  /** card = 챔버가 행 (대시보드) / panel = 채널이 행 (인트로 우측 세로 판) */
  variant?: "card" | "panel";
}) {
  const rows = useMemo(
    () => views.map((v) => ({ id: v.ch.id, sev: v.ch.sev, cells: cellsForChamber(v.ch.id, v.ch.sev) })),
    [views],
  );

  // 진행 중 칸 수 요약(심각 N · 주의 N)은 뺐다 — 좌상단 집계표가 이미 챔버 단위로 세고 있고,
  // 격자 자체가 개수를 보여준다. 같은 숫자를 세 곳에서 말할 이유가 없다.

  /** 칸 하나 — 두 방향이 공유한다 */
  const cell = (chId: string, ruleId: string, c: Cell) => (
    <button
      key={`${chId}-${ruleId}`}
      className={`amxcell ${c.state}${c.open ? " open" : ""}`}
      onClick={() => (onCell ? onCell(chId, ruleId) : onSelect(chId))}
      aria-label={`${chId} ${ruleId} ${c.note}`}
      title={`${chId} · ${ruleTitle(ruleId)}\n${c.note}`}
    />
  );

  // ── 세로판 (인트로 우측) — 채널이 행, 챔버가 열 ──────────────────────────
  if (variant === "panel") {
    return (
      <div className="amxpanel">
        <div className="amxptitle">
          <span className="t">지표별 알람 매트릭스</span>
          <span className="s num">챔버 × 판정 채널 14종</span>
        </div>

        <div className="amxv">
          <div className="amxvhead">
            <span />
            <span />
            {rows.map((row) => (
              // 선택 챔버 강조는 두지 않는다 — 이 판이 답하는 질문은 "어느 지표가 튀는가"이고,
              // 어느 챔버를 보고 있는지는 콜아웃·헤더가 이미 말한다. 클릭 이동만 남긴다.
              <button
                key={row.id}
                className="amxvch num"
                onClick={() => onSelect(row.id)}
                title={`${row.id} — 대시보드로 이동`}
              >
                {row.id}
              </button>
            ))}
          </div>

          {/* 묶음 이름은 **세로로 세워 맨 왼쪽**에 둔다. 행 위에 가로로 얹으면
              "NELSON (SPC)" 한 줄이 판 전체의 최소 폭을 결정해 버린다. */}
          {GROUPS.map((g) => (
            <div className="amxvgrp" key={g.id}>
              <span className="amxvgl" title={`${g.label} — ${g.note}`}>{g.label}</span>
              <div className="amxvgrows">
                {RULES.filter((r) => r.group === g.id).map((r) => (
                  <div className="amxvr" key={r.id}>
                    <span className="amxvlb" title={ruleTitle(r.id)}>{r.id}</span>
                    {rows.map((row) => cell(row.id, r.id, row.cells[r.id]))}
                  </div>
                ))}
              </div>
            </div>
          ))}

          {/* Context Score — 칸이 아니라 숫자. 룰이 아니라 알람 1건의 요약 스칼라라서 */}
          <div className="amxvctxr">
            <span />
            <span className="amxvlb" title={`Context Score 0~100 — Agent 가동 게이트 (≥${CTX_GATE} 자동)`}>
              CTX
            </span>
            {rows.map((row) => {
              const ctx = MOCK_CTX[row.id];
              return (
                <span
                  key={row.id}
                  className={"amxctx num" + (ctx >= CTX_GATE ? " on" : "")}
                  title={`${row.id} context_score ${ctx} — ${ctx >= CTX_GATE ? "Agent 자동 가동" : `게이트 ${CTX_GATE} 미만 · 미가동`}`}
                >
                  {ctx}
                </span>
              );
            })}
          </div>
        </div>

        <Legend />
      </div>
    );
  }

  // ── 카드 (대시보드) — 챔버가 행, 채널이 열 ────────────────────────────────
  return (
    <div className="card amxcard">
      <div className="chead">
        <span className="t">지표별 알람 매트릭스</span>
        <span className="cap num">CHAMBER × CHANNEL</span>
        {/* 머리줄 오른쪽 — 옆 달력 카드와 같은 자리에 서야 두 카드가 한 줄로 읽힌다.
            구 확대 아이콘(⤢)이 있던 자리이기도 하다 (2026-08-08 이름 붙인 버튼으로 교체) */}
        {onExpand && (
          <GoBtn inHead to={expandTo ?? "시간축"} hint={expandHint ?? "챔버 상태 › 시간축"} onGo={onExpand} />
        )}
      </div>

      <div className="amx">
        <div className="amxr amxgrp">
          <span />
          {GROUPS.map((g) => (
            <span
              key={g.id}
              className={"amxgh g-" + g.id}
              style={{ gridColumn: `span ${RULES.filter((r) => r.group === g.id).length}` }}
              title={`${g.label} — ${g.note}`}
            >
              {g.label}
            </span>
          ))}
          <span />
        </div>

        <div className="amxr amxhead">
          <span />
          {RULES.map((r) => (
            <span key={r.id} className={"amxch sev-" + r.severity.toLowerCase()} title={ruleTitle(r.id)}>
              {r.id}
            </span>
          ))}
          <span className="amxch amxctxh" title={`Context Score 0~100 — Agent 가동 게이트 (≥${CTX_GATE} 자동)`}>
            CTX
          </span>
        </div>

        {rows.map((row) => {
          const ctx = MOCK_CTX[row.id];
          return (
            <div key={row.id} className={"amxr" + (row.id === selectedId ? " on" : "")}>
              <button className="amxlb num" onClick={() => onSelect(row.id)} title={`${row.id} — 이 챔버 선택`}>
                {row.id}
              </button>
              {RULES.map((r) => cell(row.id, r.id, row.cells[r.id]))}
              <span
                className={"amxctx num" + (ctx >= CTX_GATE ? " on" : "")}
                title={`${row.id} context_score ${ctx} — ${ctx >= CTX_GATE ? "Agent 자동 가동" : `게이트 ${CTX_GATE} 미만 · 미가동`}`}
              >
                {ctx}
              </span>
            </div>
          );
        })}
      </div>

      <Legend />
    </div>
  );
}
