// S1 — RTD 배너 2종 (2026-08-06 자동 정지 승격 — 헌법 1-1 예외 4)
//   ① 자동 정지 발효 배너: /chambers/status 폴링 — inhibit 발효 중인 챔버 표시 (신규)
//   ② 정지 「제안」 배너: 경로① reference_suspect 연속 K (기존 — useRtd)
// 상태 파생 카드: 조건이 사라지면 스스로 내려간다.
// 토큰 주의(8/4 시연 실측): 이 앱의 styles.css 에는 --crit/--text-muted/.chip 이 없다.
//   라이브 트리 토큰(--pink / --pink-soft / --pink-deep / --faint / --mono)만 쓴다.
import { useRtd } from "../live/useRtd";
import { useChamberStatus } from "../live/useChamberStatus";
// ChamberStatus 형·폴링은 live/useChamberStatus.ts 공용 훅으로 이동 (2026-08-06 #75 — Header 와 공유)

export default function RtdBanner() {
  const st = useRtd();
  const chambers = useChamberStatus();
  const inhibited = chambers.filter((c) => c.inhibited);
  const showProposal = !!(st && st.proposed);
  if (!inhibited.length && !showProposal) return null;

  return (
    <>
      {/*
       * ⚠ 마크업은 **클래스 기반**이다 (`.rtdb*`) — dev 병합 시 인라인으로 되돌아온 것을
       *   다시 옮겼다 (2026-08-08). 내용·로직은 dev 판 그대로다.
       *   이유: 이 배너는 「종합 현황」 의사결정 줄에서 **카드들과 나란히 서는 한 칸**이라
       *   `.ovgroup .rtdb` 가 폭·면색·모서리를 그 줄에 맞춘다. 인라인 `margin:0 0 14px` +
       *   왼쪽 막대 스타일은 전폭 배너 시절 모양이라 그 줄에서 혼자 어긋나고, 무엇보다
       *   연분홍 면 위 분홍 글씨라 안 읽혔다(병합 실측).
       *   `.rtdb*` 규칙 7줄이 이 파일 하나만 바라보므로, 여기서 인라인으로 돌아가면
       *   그 CSS 는 조용히 죽는다.
       */}
      {/* ① 자동 정지 발효 — 예외 4: 정지는 자동, 해제는 Requal 승인 하류만 */}
      {inhibited.length > 0 && (
        <div className="rtdb stop">
          <div className="rtdbh">
            <span className="dot" />
            <span className="t">
              {inhibited.some((c) => c.scope === "equipment") ? (
                <>
                  RTD 자동 정지 발효 — <span className="num">
                    {inhibited.find((c) => c.equipment_id)?.equipment_id ?? "장비"}
                  </span> <b>장비 단위</b> 생산 중단 (공용 설비 공통 원인 · {inhibited.length}챔버)
                </>
              ) : (
                <>
                  RTD 자동 정지 발효 —{" "}
                  <span className="num">
                    {inhibited.map((c) => c.chamber_id.replace("SIM_", "")).join(" · ")}
                  </span>{" "}
                  챔버 생산 중단
                </>
              )}
            </span>
          </div>
          <div className="rtdbs">
            {inhibited.map((c) => (
              <span key={c.chamber_id} className="num" style={{ marginRight: 10 }}>
                {c.chamber_id.replace("SIM_", "")} · {c.incident_id}
                {c.inhibited_at ? ` · ${new Date(c.inhibited_at).toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit" })}~` : ""}
                {` · uptime ${c.uptime_pct.toFixed(1)}%`}
              </span>
            ))}
            {" — 해제는 Requal 승인 후 자동 (수동 해제 경로 없음 · 헌법 1-1 예외 4)"}
          </div>
        </div>
      )}

      {/* ② 정지 제안 (경로① — 기존 유지) */}
      {showProposal && st && (
        <div className="rtdb">
          <div className="rtdbh">
            <span className="dot" />
            <span className="t">
              RTD 정지 제안 — 참조(fleet median) 오염 신호 <span className="num">{st.lane1.max_open_run}</span>롤업 연속
              (기준 K=<span className="num">{st.lane1.k}</span>)
            </span>
          </div>
          <div className="rtdbs">
            <span className="num">{st.lane1.chambers.map((c) => `${c.chamber_id} ${c.open_run}`).join(" · ")}</span>
            {" — 챔버 개별이 아닌 장비 단위 사건 신호입니다. 자동 정지 아님 — 엔지니어 판단 대상."}
            {" (경로② 격리 승격은 2단 배선 대기)"}
          </div>
        </div>
      )}
    </>
  );
}
