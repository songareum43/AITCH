// S0 상단 바 — Pending badge(→S3), heartbeat 상태, 마지막 데이터 수신 시각
import { Link } from "react-router-dom";
import { useGlobal } from "../state/GlobalContext";

export default function TopBar() {
  const { pendingCount, heartbeatOk, lastDataAt } = useGlobal();

  return (
    <header className="topbar">
      <Link to="/incidents" className="pending-badge" title="승인 큐로 이동 (S3)">
        Pending <strong>{pendingCount}</strong>
      </Link>
      <div className="topbar-right">
        <span className={heartbeatOk ? "hb ok" : "hb bad"}>
          ● {heartbeatOk ? "파이프라인 정상" : "연결 끊김"}
        </span>
        <span className="last-recv">
          마지막 수신: {lastDataAt ? new Date(lastDataAt).toLocaleTimeString("ko-KR") : "—"}
        </span>
      </div>
    </header>
  );
}
