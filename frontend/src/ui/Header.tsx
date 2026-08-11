import { useEffect, useMemo, useRef, useState } from "react";
import type { NotifItem, Severity } from "../mock/fdc";
import type { LiveChamberView } from "../live/useLiveFdc";
import { site, incidentsAll, dispositions, notifications } from "../mock/fdc";
import { useRtd } from "../live/useRtd";
import { useChamberStatus, chamberStatusOf } from "../live/useChamberStatus";

const NOTIF_DOT: Record<NotifItem["kind"], string> = {
  incident: "var(--pink)", reopen: "var(--pink-deep)", sla: "var(--pink-deep)",
  verifying: "var(--alarm)", qual: "var(--blue)", system: "var(--mint)",
};

// ISA-101: 정상 = 무채색 (색은 신호에만 — 주의·심각·상태만 유채색)
const sevDot: Record<Severity, string> = {
  normal: "var(--neutral)",
  warning: "var(--alarm)",
  critical: "var(--pink)",
  provisional: "var(--blue)",
  pm: "var(--faint)",
};

type SearchHit =
  | { kind: "CH"; id: string; label: string; sub: string }
  | { kind: "INC"; id: string; label: string; sub: string }
  | { kind: "WF"; id: string; label: string; sub: string };

export default function Header({
  views, selectedId, onSelect, scope, onScope, dark, onToggleDark, onNav, onHome, onOpenIncident,
}: {
  views: LiveChamberView[];
  selectedId: string;
  onSelect: (id: string) => void;
  /** 시야 — ALL 칩과 챔버 칩은 **같은 상태의 두 값**이라 한 줄에 있다 */
  scope: "chamber" | "all";
  onScope: (s: "chamber" | "all") => void;
  dark: boolean;
  onToggleDark: () => void;
  onNav: (screen: string) => void;
  /** 로고 클릭 → 인트로(장비 전경)로 복귀 */
  onHome: () => void;
  onOpenIncident: (id: string) => void;
}) {
  const [q, setQ] = useState("");
  const [nOpen, setNOpen] = useState(false);
  const [nSeen, setNSeen] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const rtd = useRtd();
  const chamberStatus = useChamberStatus();   // #75 — 전 챔버 uptime 상시 표시 (멘토 제안)
  const isMac = typeof navigator !== "undefined" && navigator.userAgent.toUpperCase().includes("MAC");

  // Ctrl/⌘+K → 검색 포커스 (실제 단축키)
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault(); inputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, []);

  const hits = useMemo<SearchHit[]>(() => {
    const t = q.trim().toUpperCase();
    if (!t) return [];
    const out: SearchHit[] = [];
    views.forEach((v) => {
      if (v.ch.id.includes(t)) out.push({ kind: "CH", id: v.ch.id, label: `${v.ch.id} · ${v.ch.tool}`, sub: v.sigChip });
    });
    incidentsAll.forEach((i) => {
      if (i.id.toUpperCase().includes(t) || i.title.toUpperCase().includes(t))
        out.push({ kind: "INC", id: i.id, label: i.title, sub: `${i.id} · ${i.status.toUpperCase()}` });
    });
    dispositions.forEach((d) => {
      if (d.wafer.toUpperCase().includes(t))
        out.push({ kind: "WF", id: d.wafer, label: `${d.wafer} · ${d.chamber}`, sub: `${d.rec} 권고 · HOLD` });
    });
    return out.slice(0, 8);
  }, [q, views]);

  const pick = (h: SearchHit) => {
    if (h.kind === "CH") { onSelect(h.id); onNav("spc"); }
    else if (h.kind === "INC") onOpenIncident(h.id);
    else onNav("disposition");
    setQ("");
  };

  const goNotif = (n: NotifItem) => {
    setNOpen(false);
    if (n.ref) onOpenIncident(n.ref);
    else if (n.kind === "qual") onNav("qual");
    else onNav("approvals");
  };

  return (
    <header className="header">
      {/* 로고 박스 = 사이드바 폭 정렬. 사이드바를 3/4(206 → 155px)로 줄이면서 함께 조정:
          155 + 20(콘텐츠 좌 패딩) − 20(헤더 좌 패딩) − 14(gap) = 141
          → 다음 그룹(챔버 칩)이 콘텐츠 좌측 라인(175px)에서 시작한다 */}
      <div className="h-left" style={{ flex: "0 0 141px" }}>
        {/* 로고 = 인트로(장비 전경) 복귀. 웹 관례(로고=홈)를 그대로 쓴다 */}
        <span className="logo" role="button" tabIndex={0} title="장비 전경으로"
              onClick={onHome}
              onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") onHome(); }}>
          <span className="o">
            <svg className="aA" viewBox="0 0 52 56">
              <path d="M6 52 L26 4 L46 52" />
              <circle cx="26" cy="37" r="5" />
            </svg>
            I
          </span>
          TCH
        </span>
      </div>

      {/* 장비·챔버 선택 — S2 안으로 내렸다가 **되돌렸다** (2026-08-07, 태블릿 가정).
          현장 작업자가 태블릿으로 본다면 가장 자주 하는 조작(어느 챔버를 볼까)이 손이 닿는
          상단에 상주해야 한다. 사이트·LAG 는 조작이 아니라 참조라 사이드바로 돌려보냈다.

          모양은 **평범한 버튼**이다 (2026-08-08). 한때는 탭처럼 굴어서, 고른 칩이 아래
          페이지와 같은 면색을 입고 그 사이 여백까지 메워 화면과 한 면으로 이어졌다.
          그걸 걷은 이유는 아래 ⚠ 와 같다 — **칩을 눌러도 화면이 안 바뀌는데** 화면과
          이어져 있다고 말하는 모양이었다. 이제 선택은 면 + 윤곽으로만 말한다
          (종합 현황 표의 선택 행과 같은 표시).

          ⚠ 칩을 눌러도 화면은 안 바꾼다 — 보던 화면에 머문다 (구 `onNav("spc")` 강제 이동
          제거). 인트로 왕복이 화면을 보존하는 것과 같은 원칙. */}
      <div className="hchips">
        <button className="bpill" title="장비 — 목업은 1대(ETCH-01)">
          {site.tool} <i>▾</i>
        </button>
        {/* ALL = 챔버가 아니라 **시야**(전 챔버 한 판). 같은 줄에 두는 이유: 사용자가 고르는
            건 "무엇을 볼까" 하나이고, 그 답이 '전부'냐 'CH3'냐로 갈릴 뿐이다.
            점선 테두리로 낱개가 아닌 묶음임을 형태로 구분한다. */}
        <button
          className={"chch all" + (scope === "all" ? " sel" : "")}
          onClick={() => onScope("all")}
          title="전 챔버 — 한 판에 쌓아 본다 (「챔버 상태」 시간축에서 유효)"
        >
          ALL
        </button>
        {views.map((v) => {
          // #75 uptime 상시 표시 + RTD inhibit 마커 (단일 소스 = /chambers/status) — dev 승계
          const st = chamberStatusOf(chamberStatus, v.ch.id);
          const inh = st?.inhibited === true;
          return (
            <button
              key={v.ch.id}
              className={"chch" + (scope === "chamber" && v.ch.id === selectedId ? " sel" : "")}
              title={`${v.ch.id} · ${v.ch.tool}`
                + (st ? ` · uptime 24h ${st.uptime_pct.toFixed(1)}%` : "")
                + (inh ? " · RTD 정지 중 (해제는 Requal 승인 후)" : "")}
              // ⚠ dev 의 `onNav("monitoring")` 은 **버린다**. S1(모니터링)은 2026-08-06 해체돼
              //   없는 화면이고, 칩은 화면을 바꾸지 않는 게 이 브랜치의 규칙이다 (위 ⚠ 참조).
              onClick={() => onSelect(v.ch.id)}
              style={inh ? { background: "var(--pink-soft)", color: "var(--pink-deep)" } : undefined}
            >
              <span
                className={"dot" + (v.ch.sev === "critical" ? " crit" : "")}
                style={{ width: 6, height: 6,
                         background: inh ? "var(--pink-deep)" : sevDot[v.ch.sev],
                         borderRadius: inh ? 1 : undefined }}
              />
              {v.ch.id} <span className="sig num">{v.sigChip}</span>
              {st && (
                <span className="sig num" style={{ opacity: 0.75, marginLeft: 4,
                        color: inh ? "var(--pink-deep)" : st.uptime_pct < 99 ? "var(--alarm)" : undefined }}>
                  {/* 정수 % — 소수 한 자리(`100.0%`)면 칩 넷이 오른쪽 RTD 버튼을 45px 밀어냈다
                      (병합 실측: 칩4 right=990 / RTD left=945). `floor` 인 이유는 99.7 을
                      "100%" 로 올려 **다 돌았다고 거짓말하지 않기** 위해서다. 정밀값은 툴팁에. */}
                  {inh ? "■" : `${Math.floor(st.uptime_pct)}%`}
                </span>
              )}
            </button>
          );
        })}
      </div>
      <div style={{ flex: 1 }} />

      <div className="h-right">
        {/* RTD 3단 — 장비 정지 「제안」 (경로① suspect 연속 K · 발동 시에만 표시 · 2026-08-04) */}
        {rtd?.proposed && (
          <button
            className="chch"
            title="RTD 3단 장비 정지 제안 — 참조 오염 연속 K 도달. 자동 정지 아님, 엔지니어 판단 대상."
            /* 챔버 칩이 탭 모양(위만 둥금)으로 바뀌었으나 이건 탭이 아니라 알림 버튼이라
               예전 모양(사방 둥금·테두리 없음)을 유지한다 */
            style={{ background: "var(--pink-soft)", color: "var(--pink-deep)",
                     border: 0, borderRadius: 9 }}
            onClick={() => onNav("spc")}
          >
            <span className="dot" style={{ width: 6, height: 6, background: "var(--pink)" }} />
            RTD 정지 제안{" "}
            <span className="sig num" style={{ color: "var(--pink-deep)" }}>
              {rtd.lane1.max_open_run}/{rtd.lane1.k}
            </span>
          </button>
        )}

        <div className="searchwrap">
          <div className="search">
            <svg className="ic" viewBox="0 0 24 24" style={{ width: 14, height: 14 }}>
              <circle cx="11" cy="11" r="7" /><path d="M21 21l-4-4" />
            </svg>
            <input
              ref={inputRef}
              placeholder="INC · Wafer · Chamber 검색"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && hits.length) pick(hits[0]);
                if (e.key === "Escape") { setQ(""); inputRef.current?.blur(); }
              }}
            />
            <span className="kbd">{isMac ? "⌘K" : "Ctrl K"}</span>
          </div>
          {q.trim() !== "" && (
            <div className="sdrop">
              {hits.length === 0 && <div className="snull num">결과 없음 — "{q}"</div>}
              {hits.map((h) => (
                <div className="sitem" key={h.kind + h.id} onMouseDown={() => pick(h)}>
                  <span className="k">{h.kind}</span>
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{h.label}</span>
                  <span className="s">{h.sub}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        <button className="icon-btn" aria-label="테마 전환" title={dark ? "라이트 모드" : "다크 모드"} onClick={onToggleDark}>
          {dark ? (
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round">
              <circle cx="12" cy="12" r="4.2" />
              <path d="M12 2.5v2.4M12 19.1v2.4M2.5 12h2.4M19.1 12h2.4M4.9 4.9l1.7 1.7M17.4 17.4l1.7 1.7M4.9 19.1l1.7-1.7M17.4 6.6l1.7-1.7" />
            </svg>
          ) : (
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
              <path d="M20.5 14.5A8.5 8.5 0 0 1 9.5 3.5a8.5 8.5 0 1 0 11 11z" />
            </svg>
          )}
        </button>

        <div className="bellwrap">
          <button className="icon-btn" aria-label="알림" onClick={() => { setNOpen((v) => !v); setNSeen(true); }}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
              <path d="M6 9a6 6 0 0 1 12 0c0 6 2.5 7 2.5 7h-17S6 15 6 9" />
              <path d="M10.5 20a2 2 0 0 0 3 0" />
            </svg>
            {!nSeen && <span className="badge" />}
          </button>
          {nOpen && (
            <>
              <div className="ddback" onClick={() => setNOpen(false)} />
              <div className="ndrop">
                <div className="ndh num">이벤트 피드 — 상태 전이 (결정 대기 목록은 Queue)</div>
                {notifications.map((n, i) => (
                  <div className="sitem nitem" key={i} onClick={() => goNotif(n)}>
                    <span className="dot" style={{ width: 7, height: 7, background: NOTIF_DOT[n.kind], marginTop: 4 }} />
                    <span style={{ flex: 1, minWidth: 0 }}>
                      <span style={{ display: "block", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontWeight: 500 }}>{n.text}</span>
                      <span className="num" style={{ display: "block", fontSize: 9.5, color: "var(--faint)", marginTop: 1 }}>{n.sub}</span>
                    </span>
                    <span className="s">{n.at}</span>
                  </div>
                ))}
                <div className="ndf num" onClick={() => { setNOpen(false); onNav("incidents"); }}>ALL INCIDENTS →</div>
              </div>
            </>
          )}
        </div>
        <div className="avatar" />
      </div>
    </header>
  );
}
