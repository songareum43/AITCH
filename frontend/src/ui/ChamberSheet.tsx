import type { LiveChamberView } from "../live/useLiveFdc";

/**
 * 챔버 **현재 상태** — 좌: 감시 축 3종 실측(C4·C11·C17) / 우: Drift · C65(AI) · SHAP · Nelson.
 * 전부 라이브 값이다 (구 백지 도면 선화는 2026-08-08 제거 — 아래 주석 참조).
 */
export default function ChamberSheet({ v, onQual }: { v: LiveChamberView; onQual?: () => void }) {
  const ch = v.ch;
  return (
    <div className="sheet">
      {/*
       * 머리줄 — 구 `DWG · CH03 ETCH CHAMBER · REV.4` (2026-08-08 개정).
       * 세 가지가 문제였다:
       *   ① `DWG` — 도면(drawing) 약자인데 아는 사람만 안다. 다른 카드는 전부 한글 제목이라
       *      이 카드만 암호처럼 읽혔다. → 카드 제목 문법(`.chead`)과 같은 한글 제목.
       *   ② `CH03` — 앱 전체가 `CH3` 인데 여기만 0 을 채워 다른 챔버처럼 보였다. → `CH3`.
       *   ③ `REV.4` — **가장 큰 문제**. 바로 앞이 `ETCH CHAMBER` 라 도면 개정판으로 읽히는데
       *      실제 값은 `ch.rev`, 즉 **레시피 개정**이다 (mock/fdc: recipe "OX-ETCH-114", rev 4).
       *      → 레시피 이름에 붙여 `OX-ETCH-114 rev4` 로 적어 소속을 분명히 한다.
       * 제목은 선화를 걷어내면서 「챔버 도면」 → **「현재 상태」**로 바뀌었다 (아래 참조).
       */}
      <div className="strip">
        <span className="t">현재 상태</span>
        <span className="cap num" title={`${ch.id} · 레시피 ${ch.recipe} 개정 ${ch.rev}`}>
          {ch.id} · {ch.recipe} rev{ch.rev}
        </span>
        <span
          className={"runchip " + ch.runState.toLowerCase()}
          onClick={(ch.runState === "PM" || ch.tagOverride === "PROV") && onQual ? onQual : undefined}
          style={(ch.runState === "PM" || ch.tagOverride === "PROV") && onQual ? { cursor: "pointer" } : undefined}
          title={ch.runState === "PM" ? "Qual 판정 보기 (S7)" : ch.tagOverride === "PROV" ? "가한계 — Qual 판정·레짐 진행 (S7)" : undefined}
        >
          {ch.runState}{ch.runState === "PM" || ch.tagOverride === "PROV" ? " · QUAL →" : ""}
        </span>
        {ch.alarmText
          ? <span className="alarm" style={{ marginLeft: "auto" }}>{ch.alarmText}</span>
          : <span className="cap num" style={{ color: "var(--faint)", marginLeft: "auto" }}>이상 없음</span>}
      </div>

      <div className="bodyx">
        {/*
         * 챔버 선화(SVG 도면)는 **걷어냈다** (2026-08-08).
         *
         * 그림이 지고 있던 정보는 감시 축 3종(C4·C11·C17)의 현재값뿐이었고, 챔버 모양 자체는
         * 라이브 데이터가 아니라 늘 같은 그림이었다 — 값 세 개를 위해 카드 가로의 62%,
         * 세로 268px 을 쓰고 있었다. 게다가 **같은 3종은 「장비 전경」의 챔버 콜아웃이 이미
         * 보여준다**(σ 막대로). 이 화면이 답할 질문은 "지금 이 챔버가 어떤가"이고 그 답은
         * 아래 SPC 파형·SHAP·관리선이 진다. 선화가 비운 자리는 파형이 가져갔다
         * (차트 214 → 302px — svg 가 `preserveAspectRatio="none"` 이라 높이가 곧 가독성이다).
         *
         * 값은 버리지 않는다: 공학단위 실측은 여기가 유일하다(전경은 σ 막대다).
         * 선화 안에 흩어져 있던 것을 **한 줄씩 읽는 목록**으로 세운다.
         * (되살리려면 git 이력의 `.bp` svg 블록을 이 자리에 되돌리면 된다.)
         */}
        <div className="senscol">
          <div className="pnl">
            <div className="k">C4 GAS FLOW</div>
            <div className={"v num" + (ch.c4Alarm ? " warn" : "")}>{v.sensors.c4}</div>
          </div>
          <div className="pnl">
            <div className="k">C11 DC BIAS</div>
            <div className="v num">{v.sensors.c11}</div>
          </div>
          <div className="pnl">
            <div className="k">C17 TEMP</div>
            <div className="v num">{v.sensors.c17}</div>
          </div>
        </div>

        <div className="sidep">
          <div style={{ display: "flex", gap: 8, flex: 1 }}>
            <div className="pnl">
              <div className="k">Drift</div>
              <div className={"v num" + (ch.sev === "critical" ? " warn" : "")}>
                {v.drift}<small> σ</small>
              </div>
              <div className="fleetd num" title="fleet median 대비 편차 (TTTM)">FLEET Δ {v.fleetDelta}</div>
            </div>
            <div className="pnl">
              <div className="k">
                C65 예측 <span style={{ color: "var(--mint)", fontSize: 9 }}>● AI</span>
              </div>
              <div className="v num" style={{ color: "var(--mint-deep)" }}>{v.c65}</div>
              {ch.predConf != null && (
                <div className="fleetd num" title="예측 신뢰도">CONF {ch.predConf.toFixed(2)}</div>
              )}
            </div>
          </div>

          <div className="pnl line" style={{ flex: 1.35, justifyContent: "flex-start" }}>
            <div className="k" style={{ marginTop: 2 }}>SHAP 상위 기여</div>
            {ch.shap.length === 0 && (
              <div className="shr" style={{ color: "var(--faint)" }}>PM 중 — 추론 없음</div>
            )}
            {ch.shap.map((s) => (
              <div key={s.code}>
                <div className="shr">
                  <span>{s.name} <b>{s.code}</b></span>
                  <span className="sv num">{s.val.toFixed(2)}</span>
                </div>
                <div className="sbar"><i style={{ width: `${s.pct}%` }} /></div>
              </div>
            ))}
          </div>

          {v.nelsonLabel && (
            <div className="nelstrip">
              <div>{v.nelsonLabel.split(" · ").slice(0, 2).join(" · ")}</div>
              <div className="nsub">{v.nelsonLabel.split(" · ").slice(2).join(" · ")}</div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
