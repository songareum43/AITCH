// 챔버 평면도(top-down) 도식 — AITCH 시그니처 비주얼.
// 외곽 = 챔버 벽, 눈금 = 가스 포트, 내부 원 = wafer, 외곽 아크 = RF time(PM 사이클 진행률)
interface Props {
  status: "NORMAL" | "WARNING" | "CRITICAL" | "INHIBIT" | "PM_QUAL";
  rfProgress: number; // 0~1 — PM 사이클 내 위상
  size?: number;
}

const FG: Record<Props["status"], string> = {
  NORMAL: "var(--status-normal-fg)",
  WARNING: "var(--status-warning-fg)",
  CRITICAL: "var(--status-critical-fg)",
  INHIBIT: "var(--status-inhibit-fg)",
  PM_QUAL: "var(--status-pm-fg)",
};

export default function ChamberSchematic({ status, rfProgress, size = 56 }: Props) {
  const c = size / 2;
  const rWall = c - 3;
  const rWafer = c - 13;
  const abnormal = status === "WARNING" || status === "CRITICAL" || status === "INHIBIT";
  const fg = FG[status];
  const arcLen = 2 * Math.PI * rWall;

  return (
    <svg width={size} height={size} className="block shrink-0">
      {/* RF time 진행 아크 (PM 사이클 위상) */}
      <circle cx={c} cy={c} r={rWall} fill="none" stroke="var(--border)" strokeWidth={2} />
      <circle
        cx={c} cy={c} r={rWall} fill="none"
        stroke={abnormal ? fg : "var(--text-muted)"} strokeWidth={2}
        strokeDasharray={`${arcLen * rfProgress} ${arcLen}`}
        strokeLinecap="butt"
        transform={`rotate(-90 ${c} ${c})`}
        opacity={0.9}
      />
      {/* 가스 포트 눈금 4방 */}
      {[0, 90, 180, 270].map((deg) => (
        <line
          key={deg}
          x1={c} y1={4.5} x2={c} y2={8.5}
          stroke="var(--border-strong)" strokeWidth={1.5}
          transform={`rotate(${deg} ${c} ${c})`}
        />
      ))}
      {/* wafer (노치 포함) */}
      <circle
        cx={c} cy={c} r={rWafer}
        fill={abnormal ? `color-mix(in srgb, ${fg} 16%, var(--surface))` : "var(--surface-2)"}
        stroke={abnormal ? fg : "var(--border-strong)"} strokeWidth={1.4}
      />
      <circle cx={c} cy={c - rWafer + 2.5} r={1.6} fill={abnormal ? fg : "var(--border-strong)"} />
      {/* 중심 상태 점 */}
      <circle cx={c} cy={c} r={2.2} fill={abnormal ? fg : "var(--text-muted)"}>
        {abnormal && <animate attributeName="opacity" values="1;0.2;1" dur="1.6s" repeatCount="indefinite" />}
      </circle>
    </svg>
  );
}
