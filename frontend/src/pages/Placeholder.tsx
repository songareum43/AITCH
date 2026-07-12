// 화면별 플레이스홀더 — W4~W6에서 실제 화면(P4-2·P5-2·P6-2·P6-3)으로 교체
import { Hammer } from "lucide-react";
import { useGlobal } from "../state/GlobalContext";

interface Props {
  screenId: string;
  title: string;
  plannedTask: string; // 일정표 task ID
}

export default function Placeholder({ screenId, title, plannedTask }: Props) {
  const { chamber } = useGlobal();
  return (
    <div className="mx-auto max-w-5xl">
      <div className="mb-5 flex items-center gap-3">
        <span
          className="rounded-md px-2 py-0.5 text-[12px] font-bold"
          style={{ background: "var(--accent-soft)", color: "var(--accent)" }}
        >
          {screenId}
        </span>
        <h1 className="text-lg font-bold" style={{ color: "var(--text)" }}>{title}</h1>
      </div>

      <div className="panel flex flex-col items-center gap-3 px-8 py-14 text-center">
        <Hammer size={28} strokeWidth={1.8} style={{ color: "var(--text-muted)" }} />
        <div className="text-[15px] font-semibold" style={{ color: "var(--text)" }}>
          구현 예정 — {plannedTask}
        </div>
        <p className="max-w-md text-[13px]" style={{ color: "var(--text-muted)" }}>
          이 화면은 화면 정의서 v1.1의 {screenId} 스펙으로 구현됩니다. 전역 Chamber 필터:{" "}
          <strong style={{ color: "var(--text)" }}>{chamber}</strong>
        </p>
      </div>
    </div>
  );
}
