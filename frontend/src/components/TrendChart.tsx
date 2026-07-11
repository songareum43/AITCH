// C65 예측 추이 메인 차트 — 관리한계 밴드 + 위반 마커 (순수 SVG, 라이브러리 무의존)
import { CENTER, UCL } from "../mock/monitoring";

interface Props {
  data: number[];
  accent?: string;
  height?: number;
}

const W = 720;
const PAD = { l: 44, r: 12, t: 14, b: 22 };

export default function TrendChart({ data, accent = "var(--accent)", height = 240 }: Props) {
  const innerW = W - PAD.l - PAD.r;
  const innerH = height - PAD.t - PAD.b;
  const lo = Math.min(...data, CENTER) - 60;
  const hi = Math.max(...data, UCL) + 40;
  const x = (i: number) => PAD.l + (i / (data.length - 1)) * innerW;
  const y = (v: number) => PAD.t + innerH - ((v - lo) / (hi - lo)) * innerH;

  const line = data.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const area = `${PAD.l},${y(data[0])} ${line} ${x(data.length - 1)},${PAD.t + innerH} ${PAD.l},${PAD.t + innerH}`;
  const gridVals = [600, 700, 800, 900, 1000].filter((v) => v > lo && v < hi);

  return (
    <svg viewBox={`0 0 ${W} ${height}`} className="block w-full">
      <defs>
        <linearGradient id="c65fill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={accent} stopOpacity="0.22" />
          <stop offset="100%" stopColor={accent} stopOpacity="0" />
        </linearGradient>
      </defs>

      {/* 그리드 + y축 라벨 */}
      {gridVals.map((v) => (
        <g key={v}>
          <line x1={PAD.l} x2={W - PAD.r} y1={y(v)} y2={y(v)} stroke="var(--border)" strokeWidth={1} />
          <text x={PAD.l - 8} y={y(v) + 3.5} textAnchor="end" fontSize={10}
            fill="var(--text-muted)" style={{ fontVariantNumeric: "tabular-nums" }}>{v}</text>
        </g>
      ))}

      {/* 관리 상한(UCL) — 이상 기준선만 유채색 (HMI 문법) */}
      <line x1={PAD.l} x2={W - PAD.r} y1={y(UCL)} y2={y(UCL)}
        stroke="var(--status-critical-fg)" strokeWidth={1.2} strokeDasharray="5 4" opacity={0.75} />
      <text x={W - PAD.r} y={y(UCL) - 5} textAnchor="end" fontSize={10} fontWeight={600}
        fill="var(--status-critical-fg)">UCL {UCL}</text>
      <line x1={PAD.l} x2={W - PAD.r} y1={y(CENTER)} y2={y(CENTER)}
        stroke="var(--text-muted)" strokeWidth={1} strokeDasharray="2 4" opacity={0.5} />

      {/* 시리즈 */}
      <polygon points={area} fill="url(#c65fill)" />
      <polyline points={line} fill="none" stroke={accent} strokeWidth={1.8}
        strokeLinejoin="round" strokeLinecap="round" />

      {/* UCL 초과 위반 마커 */}
      {data.map((v, i) =>
        v > UCL ? (
          <circle key={i} cx={x(i)} cy={y(v)} r={3.2}
            fill="var(--status-critical-fg)" stroke="var(--surface)" strokeWidth={1.2} />
        ) : null,
      )}

      {/* 현재값 */}
      <circle cx={x(data.length - 1)} cy={y(data[data.length - 1])} r={4} fill={accent}>
        <animate attributeName="r" values="3.5;5;3.5" dur="2s" repeatCount="indefinite" />
      </circle>
    </svg>
  );
}
