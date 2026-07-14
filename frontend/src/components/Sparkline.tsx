// 미니 추이선 — 챔버 카드용 (의존성 없는 순수 SVG)
interface Props {
  data: number[];
  width?: number;
  height?: number;
  stroke?: string;
  limit?: number; // 관리 상한 (넘는 구간 강조용 기준선)
}

export default function Sparkline({ data, width = 120, height = 34, stroke = "var(--text-muted)", limit }: Props) {
  const min = Math.min(...data, limit ?? Infinity);
  const max = Math.max(...data, limit ?? -Infinity);
  const span = max - min || 1;
  const x = (i: number) => (i / (data.length - 1)) * width;
  const y = (v: number) => height - ((v - min) / span) * (height - 4) - 2;
  const points = data.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");

  return (
    <svg width={width} height={height} className="block">
      {limit !== undefined && (
        <line x1={0} x2={width} y1={y(limit)} y2={y(limit)}
          stroke="var(--status-critical-fg)" strokeDasharray="3 3" strokeWidth={1} opacity={0.5} />
      )}
      <polyline points={points} fill="none" stroke={stroke} strokeWidth={1.6}
        strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={x(data.length - 1)} cy={y(data[data.length - 1])} r={2.4} fill={stroke} />
    </svg>
  );
}
