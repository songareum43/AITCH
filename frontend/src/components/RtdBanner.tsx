// S1 — RTD 3단 장비 정지 「제안」 배너 (경로① reference_suspect 연속 K · 2026-08-04)
// 상태 파생 카드: 런이 K 미만으로 끊기면 스스로 내려간다. 자동 정지 아님 — 결정은 사람(헌법 1-1).
// 토큰 주의(8/4 시연 실측): 이 앱의 styles.css 에는 --crit/--text-muted/.chip 이 없다.
//   라이브 트리 토큰(--pink / --pink-soft / --pink-deep / --faint / --mono)만 쓴다.
import { useRtd } from "../live/useRtd";

export default function RtdBanner() {
  const st = useRtd();
  if (!st || !st.proposed) return null;
  const l = st.lane1;
  return (
    <div
      style={{
        margin: "0 0 14px",
        padding: "12px 16px",
        background: "var(--pink-soft)",
        borderLeft: "3px solid var(--pink)",
        boxShadow: "0 2px 10px rgba(23,50,74,.07)",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <span className="dot" style={{ width: 7, height: 7, background: "var(--pink)" }} />
        <span style={{ font: "700 12.5px var(--mono)", color: "var(--pink-deep)", letterSpacing: ".02em" }}>
          RTD 정지 제안 — 참조(fleet median) 오염 신호 <span className="num">{l.max_open_run}</span>롤업 연속 (기준 K=
          <span className="num">{l.k}</span>)
        </span>
      </div>
      <div style={{ marginTop: 5, fontSize: 11, color: "var(--faint)" }}>
        <span className="num">{l.chambers.map((c) => `${c.chamber_id} ${c.open_run}`).join(" · ")}</span>
        {" — 챔버 개별이 아닌 장비 단위 사건 신호입니다. 자동 정지 아님 — 엔지니어 판단 대상."}
        {" (경로② 격리 승격은 2단 배선 대기)"}
      </div>
    </div>
  );
}
