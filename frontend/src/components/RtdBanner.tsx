// S1 — RTD 3단 장비 정지 「제안」 배너 (경로① reference_suspect 연속 K · 2026-08-04)
// 상태 파생 카드: 런이 K 미만으로 끊기면 스스로 내려간다. 자동 정지 아님 — 결정은 사람(헌법 1-1).
import { useRtd } from "../live/useRtd";

export default function RtdBanner() {
  const st = useRtd();
  if (!st || !st.proposed) return null;
  const l = st.lane1;
  return (
    <div
      className="col-span-12 rounded-2xl px-5 py-4"
      style={{ background: "color-mix(in srgb, var(--crit) 12%, transparent)", border: "1px solid var(--crit)" }}
    >
      <div className="flex items-center gap-3">
        <span className="dot" style={{ background: "var(--crit)" }} />
        <span className="text-[13px] font-bold" style={{ color: "var(--crit)" }}>
          RTD 정지 제안 — 참조(fleet median) 오염 신호 {l.max_open_run}롤업 연속 (기준 K={l.k})
        </span>
      </div>
      <div className="mt-1 text-[12px]" style={{ color: "var(--text-muted)" }}>
        {l.chambers.map((c) => `${c.chamber_id} ${c.open_run}`).join(" · ")} — 챔버 개별이 아닌 장비 단위
        사건 신호입니다. 자동 정지 아님 — 엔지니어 판단 대상. (경로② 격리 승격은 2단 배선 대기)
      </div>
    </div>
  );
}
