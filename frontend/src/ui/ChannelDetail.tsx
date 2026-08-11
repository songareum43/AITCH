import { useMemo } from "react";
import {
  RULES, SCORE_META, scoreSeries, bandsForDay, DAY_MIN, NOW_MIN, TODAY_ISO,
} from "../mock/alarms";

/**
 * 채널 세부 보기 — 간트에서 고른 행이 **실제로 어떻게 움직였나**.
 *
 * 진단 흐름의 마지막 칸이다: 어디가(인트로) → 무엇이(매트릭스) → 언제부터(간트) → **얼마나(여기)**.
 *
 * ⚠ **간트와 x축을 픽셀 단위로 맞춘다.** 둘 다 가로축이 같은 하루(00:00~24:00)라,
 * 왼쪽 여백(113px)과 트랙 폭을 간트와 동일하게 잡으면 발동 구간 음영이 위 간트 막대
 * **바로 아래**에 선다. "이 그래프가 저 막대를 설명한다"가 글자 없이 읽히는 유일한 방법이고,
 * 클릭-표시 방식의 약한 발견성을 이 정렬이 메운다.
 * 그래서 SVG 는 preserveAspectRatio="none" 으로 늘리고 **글자는 전부 HTML 오버레이**다
 * (늘어난 좌표계 안의 text 는 가로로 찌그러진다).
 *
 * 채널마다 답이 다른 종류라 화면도 다르다:
 *   · 점수형(ANOM·DRIFT·GAP) — 하루치 점수 시계열 + **config 임계선**
 *   · Nelson(N1~N8)          — 아래 SPC 차트가 본체라 여기선 룰 정의와 구간만 (센서로 연결)
 *   · 사실형(B9·SUSP·RTD)    — 시계열이 아니라 근거 묶음
 *
 * 탭을 두지 않은 이유: 간트의 행이 이미 선택기다. 탭을 만들면 같은 목록을 두 번 나열하게 된다.
 */

const VB_H = 100;
const TICKS = [0, 360, 720, 1080, 1440];

const hhmm = (m: number) =>
  `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
const pct = (m: number) => (m / DAY_MIN) * 100;

export interface Pick { chamber: string; rule: string }

export default function ChannelDetail({ pick, dayIso }: { pick: Pick; dayIso: string }) {
  const spec = RULES.find((r) => r.id === pick.rule);
  const bands = bandsForDay(pick.chamber, dayIso)[pick.rule] ?? [];
  const meta = SCORE_META[pick.rule];
  const series = useMemo(
    () => (meta ? scoreSeries(pick.chamber, dayIso, pick.rule) : []),
    [meta, pick.chamber, pick.rule, dayIso],
  );

  // 한 카드로 합치면서 제목줄은 뺐다 — 위 선택기 바(Timeline)가 이미 "무엇을 보고 있나"를
  // 말한다. 카드 안에 헤더가 둘이면 어느 쪽이 이 그래프의 이름인지 헷갈린다.
  const head = null;

  // ── 점수형 — 하루치 시계열 + 임계선 ────────────────────────────────────
  if (meta && series.length > 1) {
    // viewBox 는 x = 분(0~1440), y = 0~100. 가로는 늘어나므로 글자는 넣지 않는다.
    const y = (v: number) => VB_H - 4 - (v / meta.max) * (VB_H - 12);
    const yPct = (v: number) => (y(v) / VB_H) * 100;
    const line = series.map((p, i) => `${i === 0 ? "M" : "L"}${p.t},${y(p.v).toFixed(2)}`).join(" ");
    const last = series[series.length - 1];
    const area = `${line} L${last.t},${y(0)} L0,${y(0)} Z`;
    const peak = series.reduce((a, b) => (b.v > a.v ? b : a));

    return (
      <>
        {head}
        <div className="cdmeta num">
          <span><b>{meta.field}</b></span>
          <span>임계 {meta.warn}{meta.crit != null && ` · critical ${meta.crit}`}</span>
          <span>최고 {peak.v.toFixed(meta.dec)} @ {hhmm(peak.t)}</span>
        </div>

        <div className="gnt">
          <div className="gntr cdrow">
            <span className="cdunit num">{meta.max}</span>
            <div className="cdplot">
              <svg viewBox={`0 0 ${DAY_MIN} ${VB_H}`} preserveAspectRatio="none">
                {/* 발동 구간 음영 — 위 간트 막대와 **같은 x**. 정렬이 곧 설명이다 */}
                {bands.map((b) => (
                  <rect key={b.from} x={b.from} y={0} width={Math.max(2, b.to - b.from)} height={VB_H}
                        className={`cdband ${b.state}`} />
                ))}
                {TICKS.map((t) => (
                  <line key={t} x1={t} y1={0} x2={t} y2={VB_H} className="cdgrid" />
                ))}
                <line x1={0} y1={y(meta.warn)} x2={DAY_MIN} y2={y(meta.warn)} className="cdthr warn" />
                {meta.crit != null && (
                  <line x1={0} y1={y(meta.crit)} x2={DAY_MIN} y2={y(meta.crit)} className="cdthr crit" />
                )}
                <path d={area} className="cdarea" />
                <path d={line} className="cdline" />
                {dayIso === TODAY_ISO && (
                  <line x1={NOW_MIN} y1={0} x2={NOW_MIN} y2={VB_H} className="cdnow" />
                )}
                {/* 표본별 히트 영역 — 네이티브 툴팁으로 값 읽기 */}
                {series.map((p) => (
                  <rect key={p.t} x={p.t - 7} y={0} width={14} height={VB_H} fill="transparent">
                    <title>{`${hhmm(p.t)} · ${meta.field} ${p.v.toFixed(meta.dec)}`}</title>
                  </rect>
                ))}
              </svg>
              {/* 글자는 전부 HTML — 늘어난 SVG 좌표계 안에서는 찌그러진다 */}
              <b className="cdthrlab warn" style={{ top: `${yPct(meta.warn)}%` }}>{meta.warn}</b>
              {meta.crit != null && (
                <b className="cdthrlab crit" style={{ top: `${yPct(meta.crit)}%` }}>{meta.crit}</b>
              )}
            </div>
          </div>

          <div className="gntr cdrow">
            <span />
            <div className="gnttick cdtickrow">
              {TICKS.map((t) => (
                <span key={t} className="num" style={{ left: `${pct(t)}%` }}>{hhmm(t % DAY_MIN)}</span>
              ))}
            </div>
          </div>
        </div>

        <div className="scrfoot num" style={{ padding: "0 16px 12px" }}>
          음영 = 위 간트의 발동 구간 (x축 동일) · 임계는 params.yaml 값
          (TTTM spc.tttm_* · AE 계약 §2 0.2)
        </div>
      </>
    );
  }

  // ── Nelson — 아래 SPC 차트가 본체. 여기선 룰 정의와 구간만 ────────────────
  if (spec?.group === "nelson") {
    return (
      <>
        {head}
        <div className="krow"><b>판정</b><span>{spec.desc}{spec.window && ` · 창 ${spec.window}점`} · 최고등급 {spec.severity}</span></div>
        {bands.map((b) => (
          <div className="krow" key={b.from}>
            <b className="num">{hhmm(b.from)}–{dayIso === TODAY_ISO && b.to >= NOW_MIN ? "진행 중" : hhmm(b.to)}</b>
            <span>{b.note}{b.sensor && ` · ${b.sensor}`}</span>
          </div>
        ))}
        <div className="scrfoot num" style={{ padding: "6px 16px 12px" }}>
          σ 파형·관리선은 아래 SPC 차트가 본체 — 선택한 센서로 맞춰집니다
        </div>
      </>
    );
  }

  // ── 사실형 — 시계열이 아니라 근거 묶음 ──────────────────────────────────
  return (
    <>
      {head}
      <div className="krow"><b>판정</b><span>{spec?.desc}</span></div>
      {bands.map((b) => (
        <div className="krow" key={b.from}>
          <b className="num">{hhmm(b.from)}–{dayIso === TODAY_ISO && b.to >= NOW_MIN ? "진행 중" : hhmm(b.to)}</b>
          <span>{b.note}</span>
        </div>
      ))}
      <div className="scrfoot num" style={{ padding: "6px 16px 12px" }}>
        {pick.rule === "B9" && "격리 wafer 목록·predicted_c65 는 S6 Wafer Disposition 에서"}
        {pick.rule === "SUSP" && "공통이동 센서 목록 = fdc.alert tttm.suspect_sensors (계약 §3)"}
        {pick.rule === "RTD" && "연속 K 롤업 상세 = /api/rtd/status lane1"}
      </div>
    </>
  );
}
