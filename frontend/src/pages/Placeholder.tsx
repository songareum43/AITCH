// 화면별 플레이스홀더 — W4~W6에서 실제 화면(P4-2·P5-2·P6-2·P6-3)으로 교체
import { useGlobal } from "../state/GlobalContext";

interface Props {
  screenId: string;
  title: string;
  plannedTask: string; // 일정표 task ID
}

export default function Placeholder({ screenId, title, plannedTask }: Props) {
  const { chamber } = useGlobal();
  return (
    <div className="placeholder">
      <h1>
        <span className="screen-id">{screenId}</span> {title}
      </h1>
      <p>전역 Chamber 필터: <strong>{chamber}</strong></p>
      <p className="planned">구현 예정: {plannedTask}</p>
    </div>
  );
}
