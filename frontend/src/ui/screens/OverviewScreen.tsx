import { useMemo, type CSSProperties } from "react";
import type { Incident, Severity } from "../../mock/fdc";
import { dispositions, kpiExt, kpis, qualData } from "../../mock/fdc";
import { TODAY_ISO, cellsForChamber, countCells } from "../../mock/alarms";
import type { LiveChamberView, LiveState } from "../../live/useLiveFdc";
import AlarmMatrix from "../AlarmMatrix";
import AlarmCalendar from "../AlarmCalendar";
import LivePulse from "../LivePulse";
import GoBtn from "../GoBtn";
import RtdBanner from "../../components/RtdBanner";

/**
 * 종합 현황 — **한 화면으로 사이트 전체를 훑는 자리**.
 *
 * 사이드바 「진단」의 가운데에 선다: 장비 전경(어느 장비인가) → **종합 현황(지금 전체가 어떤가)**
 * → 챔버 상태(이 챔버가 왜 그런가). 밖에서 안으로 좁혀 들어가는 순서다.
 *
 * 구성은 사이드바 3분류를 그대로 세로로 편다 — 화면을 처음 여는 사람이 "무슨 일이 →
 * 뭘 해야 하나 → 얼마나 잘 하고 있나" 순으로 읽게 된다:
 *   ① 진단      챔버 4대 상태 + 지표별 알람 매트릭스
 *   ② 의사결정  승인 대기 / wafer 처분 / Qual — 각 칸이 그 화면으로 가는 문
 *   ③ 점검      오늘의 KPI + 이벤트 스트림
 *
 * ⚠ 여기서 **새로 계산하는 숫자는 없다.** 전부 각 화면이 이미 쓰는 소스에서 파생한다
 * (`views` / `incidents` / `dispositions` / `qualData` / `kpis`). 요약 화면이 자기만의
 * 집계를 갖기 시작하면 상세 화면과 어긋나고, 어느 쪽이 맞는지 아무도 모르게 된다.
 */

// ISA-101: 정상 = 무채색 (색은 신호에만)
const sevDot: Record<Severity, string> = {
  normal: "var(--neutral)",
  warning: "var(--alarm)",
  critical: "var(--pink)",
  provisional: "var(--blue)",
  pm: "var(--faint)",
};
const SEV_KO: Record<Severity, string> = {
  normal: "정상", warning: "주의", critical: "심각", provisional: "가한계", pm: "PM 중",
};

/*
 * 챔버 요약이 지나온 길 (2026-08-08, 한 턴에 세 번 바뀌었다 — 남겨 둔다):
 *   ① `⚠ ALARM · C4 GAS FLOW` — 알람 **한 건의 이름**. 두 건 이상 떠도 한 건만 보였다.
 *   ② `심각 4 · 주의 5` 글자 한 줄 — 건수는 다 보이는데 이 화면의 다른 내역(결정 카드·달력)이
 *      전부 블록이라 같은 종류의 값이 다른 물건처럼 읽혔다.
 *   ③ 타일 안 블록 — 문법은 맞았지만 **0 인 등급을 빼서 자리가 챔버마다 달랐다**
 *      (CH1 첫 칸 INFO / CH3 첫 칸 심각). 세로로 훑는 비교가 안 됐다.
 *   ④ **표** (현재) — 열을 고정하니 0 도 자리를 지키고(`·`) 한 열을 따라 내려가면 된다.
 * 세는 자리는 처음부터 매트릭스와 같다 (`cellsForChamber`) — 격자와 표가 어긋날 수 없다.
 */

/** 결정 카드의 **하위 분류 한 칸** — 이름 + 건수 */
interface Seg { k: string; n: number; hint: string; hot?: boolean }

/**
 * 결정 대기 칸 하나 — 총계 숫자 + **하위 분류 블록** + 그 화면으로 가는 버튼.
 *
 * 하위 분류를 글자 한 줄("pending 3 · analyzing 1 · reopen 1")로 적다가 **블록으로**
 * 바꿨다 (2026-08-08 요청). 한 줄로 흘려 쓰면 셋이 같은 종류의 값이라는 게 안 보이고,
 * 눈이 가운뎃점을 세면서 읽어야 한다. 칸을 나누면 숫자 셋이 같은 자리에 서서
 * 서로 비교되고, 카드마다 칸 수가 달라도(2개·3개) 문법이 같아 한눈에 읽힌다.
 * 0 인 칸도 남긴다 — 자리가 고정돼야 어제와 오늘을 눈으로 비교할 수 있다.
 */
function GateCard({
  title, n, unit, segs, empty, cta, ctaHint, tone, onGo,
}: {
  title: string; n: number; unit: string;
  /** 하위 분류 — 총계 n 을 나눈 것이어야 한다 (합이 안 맞으면 카드가 스스로를 반박한다) */
  segs: Seg[];
  /** 총계가 0 일 때 블록 대신 적을 한 줄 */
  empty: string;
  /** 도착 화면 이름 — 사이드바 항목과 같은 말 */
  cta: string;
  /** 마우스 오버 — 그 화면의 어느 상태로 열리는가 */
  ctaHint: string;
  tone?: "hot" | "calm"; onGo: () => void;
}) {
  return (
    <div className="card ovgate" role="button" tabIndex={0} onClick={onGo}
         onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onGo(); } }}>
      {/* 이동 버튼은 **머리줄 오른쪽** (2026-08-08 요청) — 바닥에 두면 하위 분류 블록과
          세로로 겹쳐 카드가 길어지고, 세 카드의 버튼 줄이 블록 높이 차이만큼 어긋난다.
          머리줄은 원래 오른쪽이 비어 있어 자리를 새로 쓰지 않는다. */}
      {/* 이름과 총계는 **한 줄** (2026-08-08 요청) — "승인 대기"와 "5건"은 한 문장이라
          세로로 끊을 이유가 없었고, 끊는 만큼 카드가 길어졌다. 이동 버튼은 그 줄 오른쪽 끝. */}
      <div className="chead">
        <span className="t">{title}</span>
        <span className="ovnum">
          <b className={"num" + (tone === "hot" && n > 0 ? " hot" : "")}>{n}</b>
          <span className="num u">{unit}</span>
        </span>
        <GoBtn inHead to={cta} hint={ctaHint} onGo={onGo} />
      </div>
      {/* 칸 수를 CSS 로 넘긴다 — 칸 폭은 고정(80px)이고 **개수만 카드마다 다르다**.
          그래야 카드가 좁아져도 칸 크기는 어디서나 같다 (2026-08-08). */}
      {n > 0 ? (
        <div className="ovsegs" style={{ "--segn": segs.length } as CSSProperties}>
          {segs.map((s) => (
            <div className="ovseg" key={s.k} title={s.hint}>
              <span className="k">{s.k}</span>
              <b className={"v num" + (s.hot && s.n > 0 ? " hot" : "")}>{s.n}</b>
            </div>
          ))}
        </div>
      ) : (
        <div className="ovnote">{empty}</div>
      )}
    </div>
  );
}

export default function OverviewScreen({
  views, incidents, pulse, selectedId, onNav, onOpenIncident, onOpenChamber, onOpenChamberWafer,
}: {
  views: LiveChamberView[];
  incidents: (Incident & { age: string })[];
  pulse: LiveState["pulse"];
  selectedId: string;
  /** 챔버 이동은 전부 `onOpenChamber` 한 경로로 모았다 — 고르기만 하고 화면이 안 바뀌면
   *  "눌러도 반응이 없다"가 된다 (2026-08-07 실측). selectedId 는 강조 표시에만 쓴다. */
  onNav: (screen: string) => void;
  onOpenIncident: (id: string | null) => void;
  /**
   * 「챔버 상태 › **시간축**」으로 — 채널까지 주면 도착해서 그 채널이 펴진 상태로 열린다.
   * 달력·매트릭스가 쓴다 ("언제부터 / 어느 채널이"를 묻는 카드들).
   */
  onOpenChamber: (chamber: string, rule?: string) => void;
  /**
   * 「챔버 상태 › **wafer 축**」으로 — 챔버 타일이 쓴다 (2026-08-08 축 매칭).
   * 타일은 "지금 이 챔버가 어떤가"를 말하는 칸이라 그 질문을 이어받는 화면이 wafer 축이다.
   */
  onOpenChamberWafer: (chamber: string) => void;
}) {
  /** 달력이 세는 대상 = 전 챔버. 이 화면의 질문이 "사이트 전체"라 스코프도 전체다 */
  const chamberIds = useMemo(() => views.map((v) => v.ch.id), [views]);
  /** 열린 Incident = 승인 체인이 기다리는 것 (S3·S4 와 같은 상태 집합) */
  const open = useMemo(
    () => incidents.filter((i) => ["pending", "analyzing", "reopen"].includes(i.status)),
    [incidents],
  );
  /**
   * 승인 대기 카드의 한 줄 — **lifecycle 상태별 내역** (2026-08-08 요청).
   *
   * 구: 가장 급한 한 건("CH3 · 판정 대기 · score 72 · CRITICAL 2"). 한 건만 말하니
   * 나머지 4건이 어떤 상태인지는 카드를 열어야 알 수 있었다.
   * 신: 열린 것 전부를 상태로 나눈다 — **아직 손 안 댄 것(pending) / Agent 가 도는 중
   * (analyzing) / 되돌아온 것(reopen)** 은 사람이 할 일이 서로 다르다.
   * 0 인 상태도 적는다: 자리가 고정돼야 어제와 오늘을 눈으로 비교할 수 있다.
   */
  const byStatus = useMemo(() => {
    const c = { pending: 0, analyzing: 0, reopen: 0 } as Record<string, number>;
    for (const i of open) if (i.status in c) c[i.status] += 1;
    return c;
  }, [open]);
  /** wafer 처분의 하위 분류 = 권고(rec) 2종. 합이 dispositions.length 와 같다 */
  const scrap = dispositions.filter((d) => d.rec === "SCRAP").length;
  const release = dispositions.length - scrap;
  /** Qual 의 하위 분류 = 지표별 판정 2종. 합이 metrics 수와 같다 */
  const qualFail = qualData.metrics.filter((m) => !m.pass).length;
  const qualPass = qualData.metrics.length - qualFail;

  return (
    <div className="scr">
      {/* 화면 제목("종합 현황")은 걷어냈다 (2026-08-08) — 사이드바에서 「종합 현황」을 눌러
          들어온 자리라 같은 말을 두 번 하는 셈이고, 세로 44px 을 먹었다. 다른 진단 화면
          (시간축·wafer 축)도 같은 이유로 이미 제목이 없다 — 이제 셋이 같은 규칙이다. */}

      {/* ── 본문 ────────────────────────────────────────────────────────────
          왼쪽 세로 2단(챔버 상태 → 의사결정) + 오른쪽 세로 한 칸(점검) + 바닥 Live Wafer.
          왼쪽은 "지금 무슨 일이 → 무엇을 결정해야"라 위아래로 이어 읽히고,
          점검은 그 흐름에 끼는 값이 아니라 **옆에서 계속 보이는 계기판**이라 오른쪽에 세운다. */}
      <div className="ovmain">
        <div className="ovcol">
      <section className="ovgroup ovleft">
          {/* 구 묶음 머리 안내("타일 · 달력 · 매트릭스 → 챔버 상태")는 걷어냈다 (2026-08-08).
              칸마다 이동 버튼이 이름을 달고 서 있으므로, 묶음 머리에 한 번 더 적으면
              같은 말을 두 곳에서 하게 된다. 게다가 그 안내는 어느 칸이 눌리는지까지는
              말해주지 못했다 — "매트릭스"가 카드 전체인지 칸 하나인지 알 수 없었다. */}
          <div className="ovgh">챔버 상태</div>
          <div className="ovlrow">
            {/*
             * 챔버 × 경고 종류 **표** (2026-08-08 — 구 2×2 타일 카드).
             *
             * 옆 매트릭스와 겹치는가? **행(챔버)은 같고 열이 다르다.** 매트릭스는 채널 14종을
             * 열로 펴 "무엇이 튀었나"를 답하고, 이 표는 그 행을 등급으로 접어 "어디가 얼마나"를
             * 답한다 — 표의 숫자는 매트릭스 한 행의 색을 센 값이다(같은 소스, `cellsForChamber`).
             * 겹치는 건 표로 바꿔서가 아니라 **요약을 보여주기로 한 순간부터**였고, 카드였을
             * 때도 같았다. 형태만 바꾼 것이다.
             *
             * 왜 바꿨나: 카드일 때는 0 인 등급을 빼서 **블록 자리가 챔버마다 달랐다**
             * (CH1 은 첫 칸이 INFO, CH3 은 심각). 그래서 "어느 챔버가 심각이 제일 많나"를
             * 세로로 훑을 수가 없었다 — 요약표의 존재 이유가 바로 그 비교인데.
             * 열을 고정하면 0 도 자리를 지키므로(`·`) 눈이 한 열을 따라 내려가면 된다.
             */}
            <div className="card ovctab">
              <div className="chead">
                <span className="t">챔버</span>
                {/* 카드 이름 옆 설명은 빼둔다 — 232px 에서 열 머리줄과 겹쳐 붙는다.
                    "무엇을 세는가"는 바로 아래 열 이름(심각·주의·INFO·유예)이 이미 말한다 */}
                <span className="cap num">14 채널</span>
              </div>
              {/* 열은 **심각·주의 둘뿐** (2026-08-08). 넷을 다 세웠더니 한 칸이 25px 이라
                  숫자가 작아지고, 대부분 `·` 인 열 둘이 눈을 흩뜨려 "안 들어온다"가 됐다.
                  뺀 둘은 이유가 있다:
                    INFO — 기록만 남는 등급(N6·N7)이라 **조치 대상이 아니다**. 요약표가
                           답할 질문("어디부터 볼까")에 들어올 값이 아니다.
                    유예 — 안 보고 있는 채널 수인데, **그 이유는 옆 σ 칸이 이미 말한다**
                           (`PROV`·`PM`). 숫자 자체는 툴팁에 남긴다. */}
              <div className="ovctr ovcth">
                <span />
                <span className="num">σ</span>
                <span className="num">심각</span>
                <span className="num">주의</span>
                <span />
              </div>
              {views.map((v) => {
                const c = countCells(cellsForChamber(v.ch.id, v.ch.sev));
                // 0 은 숫자로 적지 않고 가운뎃점 — 자리는 지키되(열 비교) 눈을 끌지 않는다
                const cell = (n: number, tone?: string) => (
                  <span className={"num n" + (n ? " on" + (tone ? " " + tone : "") : "")}>{n || "·"}</span>
                );
                return (
                  <div
                    key={v.ch.id}
                    className={"ovctr" + (v.ch.id === selectedId ? " on" : "") + (v.ch.sev === "critical" ? " crit" : "")}
                    role="button" tabIndex={0}
                    onClick={() => onOpenChamberWafer(v.ch.id)}
                    onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onOpenChamberWafer(v.ch.id); } }}
                    title={`${v.ch.id} · ${SEV_KO[v.ch.sev]} · ${v.ch.recipe} rev${v.ch.rev} · 관리선 ${v.ch.limitVer}`
                      + `
발동 심각 ${c.crit} · 주의 ${c.warn}`
                      // 표에서 뺀 둘은 여기 남긴다 — 화면에서 지웠다고 값까지 없앨 이유는 없다
                      + ` · INFO ${c.info} · 판정 유예 ${c.na}`
                      + (v.ch.alarmText ? `
${v.ch.alarmText}` : "")
                      + `
클릭 → 챔버 상태 › wafer 축`}
                  >
                    <span className="chn">
                      <i className="dot" style={{ background: v.ch.sev === "critical" ? "#fff" : sevDot[v.ch.sev] }} />
                      <b className="num">{v.ch.id}</b>
                    </span>
                    {/* σ 칸은 등급도 겸한다 — 가한계·PM 은 σ 대신 `PROV`·`PM` 이 온다
                        (`sigChip = tagOverride ?? "3.1σ"`). 그래서 등급 라벨 열을 따로 두지 않는다 */}
                    <span className="num sig">{v.sigChip}</span>
                    {cell(c.crit, "crit")}
                    {cell(c.warn, "warn")}
                    {/* 행 전체가 눌리지만 갈 곳을 적어 둔다 — 이 화면의 "버튼이 있으면 갈 곳이
                        있다" 규칙(GoBtn)을 표 행에서도 지킨다. 폭이 없어 화살표만 쓰고
                        이름은 툴팁으로 (열 넷을 넣고 나면 라벨 자리가 안 남는다) */}
                    <span className="go" aria-hidden="true">→</span>
                  </div>
                );
              })}
            </div>

            {/* 달력(언제부터) · 매트릭스(무엇이) — 둘 다 **시간축**이 본체다. 옆 타일이
                wafer 축으로 가는 것과 갈린다: 세 카드가 묻는 질문이 서로 다르기 때문이다
                (지금 어떤가 / 언제부터 / 어느 채널이).
                `onGo` = 이동 버튼 (이 화면에서만 뜬다 — 시간축 화면 안에서는 이미 도착해
                있어 같은 버튼이 제자리걸음이 된다). */}
            <AlarmCalendar
              chamberIds={chamberIds} selected={TODAY_ISO}
              onSelect={() => onNav("spc")}
              onGo={() => onNav("spc")}
              goTo="시간축"
              goHint="챔버 상태 › 시간축 — 선택 챔버의 하루치 간트를 엽니다 (날짜 칸을 눌러도 같은 곳)"
            />
            {/* 칸을 누르면 **그 챔버의 그 채널**이 펴진 채로 시간축이 열린다.
                행 머리(챔버 이름)는 채널이 없으니 챔버까지만 넘긴다. */}
            <AlarmMatrix
              views={views} selectedId={selectedId}
              onSelect={(id) => onOpenChamber(id)}
              onCell={(ch, rule) => onOpenChamber(ch, rule)}
              onExpand={() => onNav("spc")}
              expandTo="시간축"
              expandHint="챔버 상태 › 시간축 — 칸을 누르면 그 챔버·그 채널이 펴진 채로 열립니다"
            />
          </div>
        </section>

      <section className="ovgroup">
        {/* 구 "카드마다 이동처 표기" 안내 삭제 (2026-08-08) — 이제 전 칸이 그렇다.
            예외를 알리는 문구가 규칙이 되면 아무 정보도 주지 않는다.
            부제("— 무엇을 결정해야")도 뺐다: 카드 셋이 「승인 대기 / Wafer 처분 / Qual 판정」
            이라 무엇을 결정하는 자리인지 이미 말하고 있다 */}
        <div className="ovgh">의사결정</div>
            <div className="ovgates">
              {/* RTD 3단 장비 정지 「제안」 — 발동 시에만, 이 묶음의 맨 위.
                  여기가 "사람이 판단할 것"을 모으는 자리이고 RTD 도 자동 정지가 아니라
                  엔지니어 판단 대상이라 성격이 같다. 다만 단위가 장비이고 승인 게이트를
                  타지 않아(아무도 대신 큐에 올려주지 않는다) 색만 예외로 남긴다. */}
              <RtdBanner />
              {/* 세 카드 모두 **총계 → 하위 분류** 같은 문법이다. 분류는 그 총계를 남김없이
                  나눈 것이라(합 = 총계) 카드가 스스로를 반박하지 않는다. */}
              <GateCard
                title="승인 대기" n={open.length} unit="건" tone="hot"
                segs={[
                  { k: "pending", n: byStatus.pending, hint: "아직 아무도 손대지 않은 것 — 먼저 볼 것" },
                  { k: "analyzing", n: byStatus.analyzing, hint: "Agent 분석이 도는 중 — 결과를 기다린다" },
                  { k: "reopen", n: byStatus.reopen, hint: "닫혔다 되돌아온 것 — 재발이라 우선순위가 높다", hot: true },
                ]}
                empty="열린 Incident 없음"
                cta="Approvals"
                ctaHint="Approvals — 열린 Incident 목록에서 시작하는 승인 체인 (첫 칼럼에 Incident 목록)"
                onGo={() => onOpenIncident(null)}
              />
              <GateCard
                title="Wafer 처분" n={dispositions.length} unit="장" tone={scrap > 0 ? "hot" : "calm"}
                segs={[
                  { k: "SCRAP", n: scrap, hint: "폐기 후보 — 되돌릴 수 없는 판정이라 먼저 본다", hot: true },
                  { k: "RELEASE", n: release, hint: "해제 후보 — 예측 정상 범위" },
                ]}
                empty="처분 대기 없음"
                cta="Disposition"
                ctaHint="Disposition — HOLD wafer 처분 목록 (SCRAP/RELEASE 판정)"
                onGo={() => onNav("disposition")}
              />
              {/* 총계를 **지표 수**로 바꿨다 (구 "4 FAIL") — 위 두 카드와 같은 문법
                  (총계 → 분류)이 되려면 머리 숫자가 분류의 합이어야 한다.
                  경보는 사라지지 않고 FAIL 칸이 진다(빨강) — "4 FAIL"이 "FAIL 4"가 됐을 뿐. */}
              <GateCard
                title="Qual 판정" n={qualData.metrics.length} unit="지표" tone="calm"
                segs={[
                  { k: "PASS", n: qualPass, hint: "기준 충족" },
                  { k: "FAIL", n: qualFail, hint: `기준 미달 — ${qualData.chamber} 판정 ${qualData.verdict}`, hot: true },
                ]}
                empty="검증 대기 없음"
                cta="Qual"
                ctaHint="Qual — 복귀 검증(RECOVERY_VERIFY) 지표별 PASS/FAIL 과 R9 요청"
                onGo={() => onNav("qual")}
              />
        </div>
      </section>

        </div>

        {/* ── 점검 — 오른쪽 세로 한 칸 ────────────────────────────────────
            세로가 길어 숫자 세 줄만 두면 텅 빈다. KPI 화면이 이미 쓰는 `kpiExt` 를 그대로
            셋으로 나눠 채운다 — **여기서 새로 계산하는 값은 없다**(요약이 자기 집계를
            가지면 상세와 어긋난다):
              오늘   3지표 + 일별 처리 추이 스파크라인
              알람 위생  센서 파레토 상위 — 어느 센서가 알람을 만드는가
              Scorecard  자동 채점 통과 수 (미탐 가드가 헌법 1-1 예외 2의 회귀 조건) */}
        <section className="ovgroup ovcheck">
          {/* 구 "→ KPI" 안내 삭제 (2026-08-08) — 세 카드가 각자 버튼을 달았다.
              부제("— 얼마나 잘 하고 있나")도 뺐다 — 세 묶음 제목이 전부 한 단어로 서면
              사이드바 3분류(진단·의사결정·점검)와 같은 리듬이 된다 */}
          <div className="ovgh">점검</div>

          <div className="card ovkpi" role="button" tabIndex={0}
               onClick={() => onNav("kpi")}
               onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onNav("kpi"); } }}>
            {/* 이 카드만 **이름이 없었다** — 숫자 두 줄로 시작해서 무슨 카드인지 옆 두 장과
                달랐다. 이동 버튼을 머리줄에 앉히면서 머리줄이 생겼고, 그 김에 이름을 준다. */}
            <div className="ovsh num">
              오늘
              <GoBtn inHead to="KPI" hint="KPI — 처리 건수·MTTA 추이와 산출 근거" onGo={() => onNav("kpi")} />
            </div>
            {/* 「오늘」은 **처리 속도**만 진다. 미탐(M2)은 아래 Scorecard 가 정본이다 —
                여기 한 줄 더 두면 같은 지표가 한 칸에 세 번 나오고(M2·M8·이 줄), 게다가
                단위까지 갈렸다(0% vs 0건). 같은 값인지 다른 값인지 읽는 사람이 알 수 없다.
                역할을 갈랐다: 오늘 = 얼마나 빨리 / Scorecard = 제대로 하고 있나(PASS·WIP). */}
            {([
              ["오늘 처리", String(kpis.today), "건"],
              ["평균 응답", kpis.avgResp, "MTTA"],
            ] as const).map(([k, v, u]) => (
              <div className="ovkrow" key={k}>
                <span className="k">{k}</span>
                <b className="num v">{v}</b>
                <span className="num u">{u}</span>
              </div>
            ))}
            <div className="ovtrend">
              <span className="num l">일별 처리 추이</span>
              <span className="spark">
                {kpiExt.trend.map((t, i) => (
                  <i key={i} style={{ height: `${(t / Math.max(...kpiExt.trend)) * 100}%` }} />
                ))}
              </span>
            </div>
          </div>

          {/* 알람 파레토 — 여기만 **아무 데도 안 갔다**. 옆 두 카드는 눌리는데 이것만
              안 눌리니 "왜 여기는 반응이 없지"가 된다. 파레토의 본체도 KPI 화면이라
              갈 곳이 없던 게 아니라 문을 안 달았던 것이다 (2026-08-08). */}
          <div className="card ovpar" role="button" tabIndex={0}
               onClick={() => onNav("kpi")}
               onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onNav("kpi"); } }}>
            <div className="ovsh num">
              알람 파레토 — 센서
              <GoBtn inHead to="KPI" hint="KPI — 센서별 알람 파레토 전체 순위" onGo={() => onNav("kpi")} />
            </div>
            {kpiExt.pareto.map((p) => (
              <div className="brow" key={p.k}>
                <span className="num bl">{p.k}</span>
                <span className="bbar">
                  <i style={{ width: `${(p.n / kpiExt.pareto[0].n) * 100}%`, background: "var(--pink)" }} />
                </span>
                <span className="num bv">{p.n}</span>
              </div>
            ))}
          </div>

          <div className="card ovsc" role="button" tabIndex={0}
               onClick={() => onNav("kpi")}
               onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onNav("kpi"); } }}>
            <div className="ovsh num">
              Scorecard
              <b className="n num">{kpiExt.score.filter((x) => x.pass).length}/{kpiExt.score.length}</b>
              <GoBtn inHead to="KPI" hint="KPI — Scorecard 전 항목과 미탐 가드 판정 근거" onGo={() => onNav("kpi")} />
            </div>
            <div className="ovscrows">
              {kpiExt.score.map((x) => (
                <div className="ovscr" key={x.id} title={`${x.id} — ${x.label} · ${x.v}`}>
                  <b className="num id">{x.id}</b>
                  <span className="l">{x.label}</span>
                  <span className={"schip " + (x.pass ? "ok" : "warn")}>{x.pass ? "PASS" : "WIP"}</span>
                </div>
              ))}
            </div>
          </div>
        </section>
      </div>

      {/* 이벤트 스트림 — 바닥 전폭. 가장 미세한 시간 칸이자 화면이 살아 있다는 증거 */}
      <LivePulse items={pulse} />

    </div>
  );
}
