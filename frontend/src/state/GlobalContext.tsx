// S0 전역 상태 — chamber 필터 · pending badge · heartbeat · 테마 (화면 정의서 S0)
import { createContext, useContext, useEffect, useState, ReactNode } from "react";
import { fetchHealth, subscribeEvents } from "../api/client";

export const CHAMBERS = ["ALL", "SIM_CH_1", "SIM_CH_2", "SIM_CH_3", "SIM_CH_4", "SIM_CH_5", "SIM_CH_6"];

type Theme = "light" | "dark";
const THEME_KEY = "aitch-theme"; // index.html의 FOUC 방지 스크립트와 동일 키

interface GlobalState {
  chamber: string;
  setChamber: (c: string) => void;
  pendingCount: number;
  heartbeatOk: boolean;
  lastDataAt: string | null;
  theme: Theme;
  toggleTheme: () => void;
}

const Ctx = createContext<GlobalState | null>(null);

export function GlobalProvider({ children }: { children: ReactNode }) {
  const [chamber, setChamber] = useState("ALL");
  const [pendingCount, setPendingCount] = useState(0);
  const [heartbeatOk, setHeartbeatOk] = useState(false);
  const [lastDataAt, setLastDataAt] = useState<string | null>(null);
  const [theme, setTheme] = useState<Theme>(
    () => (document.documentElement.dataset.theme as Theme) || "light",
  );

  const toggleTheme = () => {
    const next: Theme = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.dataset.theme = next;
    localStorage.setItem(THEME_KEY, next);
  };

  // SSE 푸시 (실패 시 heartbeat false → 배너) + /health 초기 확인
  useEffect(() => {
    fetchHealth()
      .then((h) => {
        setHeartbeatOk(h.status === "ok");
        setLastDataAt(h.last_data_received_at);
      })
      .catch(() => setHeartbeatOk(false));

    const off = subscribeEvents(
      (e) => {
        setHeartbeatOk(true);
        setPendingCount(e.pending_count);
        setLastDataAt(e.ts);
      },
      () => setHeartbeatOk(false),
    );
    return off;
  }, []);

  return (
    <Ctx.Provider
      value={{ chamber, setChamber, pendingCount, heartbeatOk, lastDataAt, theme, toggleTheme }}
    >
      {children}
    </Ctx.Provider>
  );
}

export function useGlobal(): GlobalState {
  const v = useContext(Ctx);
  if (!v) throw new Error("GlobalProvider 밖에서 useGlobal 호출");
  return v;
}
