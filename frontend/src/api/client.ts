// Gateway API 클라이언트 — 모든 호출은 /api/* (Vite 프록시 → FastAPI 8000)

export interface HealthResponse {
  status: string;
  ts: string;
  components: Record<string, string>;
  last_data_received_at: string | null;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch("/api/health");
  if (!res.ok) throw new Error(`health ${res.status}`);
  return res.json();
}

export interface PushEvent {
  type: string;
  ts: string;
  pending_count: number;
}

/** SSE 구독 (S0 상단바: heartbeat·pending badge). 반환값 호출 시 구독 해제. */
export function subscribeEvents(onEvent: (e: PushEvent) => void, onError: () => void): () => void {
  const es = new EventSource("/api/events");
  es.onmessage = (m) => onEvent(JSON.parse(m.data) as PushEvent);
  es.onerror = () => onError();
  return () => es.close();
}
