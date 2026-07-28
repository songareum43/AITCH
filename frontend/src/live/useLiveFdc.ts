// 라이브 시뮬레이션 레이어 — 베이스(mock/fdc) 위에 스트림을 얹는다.
// SPC 곡선 = append-only: 자기 웨이퍼가 도착할 때만 오른쪽 끝에 1점 추가, 왼쪽 1점 탈락.
// 과거 점은 동결(불변). 플릿 스트림(펄스)과 차트는 같은 웨이퍼를 공유한다.
//
// 센서 구조: 챔버당 3개 센서(C4·C11·C17) 시리즈를 병렬 유지 — 한 wafer = 센서 3개 측정 동시 기록.
// S1 차트는 "주시 센서"(spcLabel의 센서 — 알람 유발/워스트 기여) 기본, 칩으로 전환 가능.
//
// σ 캘리브레이션: 차트 y좌표 ↔ σ는 단일 매핑(yOf/sigOf)으로 왕복하며,
// 헤더 큰 숫자·칩·LIVE 툴팁·TODAY Δ·Nelson 밴드는 전부 "곡선"에서 파생된다 (숫자 따로 그림 따로 금지).
//
// 실배선 시 이 훅 내부만 교체: 초기 이력 = REST(A4-1), append = SSE 구독.
import { useEffect, useMemo, useRef, useState } from "react";
import {
  chambers as baseChambers, incidents as baseIncidents,
  initialPulse, pulseNextNo, fmtAge,
  type Chamber, type Incident, type PulseItem,
} from "../mock/fdc";

/** 결정적 의사난수 (seed, n 기반 — 리렌더 간 일관) */
const prand = (seed: number, n: number): number => {
  const x = Math.sin(seed * 127.1 + n * 311.7) * 43758.5453;
  return x - Math.floor(x);
};
const jit = (seed: number, n: number, amp: number): number =>
  (prand(seed, n) - 0.5) * 2 * amp;

const N_POINTS = 40;            // 곡선 점 개수 = 최근 40 wafer (S1은 최근 창, 장기 이력은 S2)
/** 마지막 점(LIVE) x — 데이터의 끝. 축·UCL선·진행 중 밴드 전부 여기서 끝난다 (우측은 툴팁 여백) */
export const X_MAX = 490;
const CHAMBER_WAFER_SEC = 12;   // 챔버 1대의 wafer 처리 시간 (데모 스케일)
export const xGrid = Array.from({ length: N_POINTS }, (_, i) =>
  Math.round((i * X_MAX) / (N_POINTS - 1)));

// σ ↔ y 단일 매핑 (UCL +3σ = y58, 1σ당 38px) — SpcFlow 축도 이 매핑 사용
export const yOf = (sig: number): number => 58 + (3 - sig) * 38;
export const sigOf = (y: number): number => 3 + (58 - y) / 38;
const clampY = (y: number): number => Math.min(176, Math.max(26, y));

/** S1 차트 대상 센서 (도면 콜아웃 3종) */
export const SENSOR_KEYS = ["C4", "C11", "C17"] as const;
export type SensorKey = (typeof SENSOR_KEYS)[number];
const SENSOR_LABEL: Record<SensorKey, string> = {
  C4: "C4 GAS FLOW", C11: "C11 DC BIAS", C17: "C17 TEMP",
};

/** σ ↔ 공학단위 환산 — 중심 = 도면 센서 기준치(ch.sensors), 1σ 폭 = 센서 종별 상수 */
const SENSOR_UNIT: Record<SensorKey, { sig: number; unit: string; dec: number }> = {
  C4: { sig: 6, unit: "sccm", dec: 1 },
  C11: { sig: 2.2, unit: "V", dec: 1 },
  C17: { sig: 0.8, unit: "°C", dec: 1 },
};
const SENSOR_CENTER: Record<SensorKey, "c4" | "c11" | "c17"> = { C4: "c4", C11: "c11", C17: "c17" };

/** σ값 → 공학단위 문자열 (예: sig=3 → UCL 실측 한계) */
function engOf(ch: Chamber, sensor: SensorKey, sig: number): string | null {
  if (ch.sensors == null) return null;
  const u = SENSOR_UNIT[sensor];
  const center = ch.sensors[SENSOR_CENTER[sensor]];
  return `${(center + sig * u.sig).toFixed(u.dec)} ${u.unit}`;
}

/** 주시 센서 = spcLabel의 첫 토큰 (알람 유발/워스트 기여 — 실배선 시 fdc.alert에서 자동 선정) */
export const watchOf = (ch: Chamber): SensorKey =>
  (ch.spcLabel.split(" ")[0] as SensorKey);

/** (챔버, 센서)의 σ 레벨 (y좌표) — 주시 센서만 챔버 레벨, 나머지는 저준위 정상 */
function levelFor(ch: Chamber, ci: number, si: number): number {
  const isWatch = SENSOR_KEYS[si] === watchOf(ch);
  if (isWatch) return ch.sev === "critical" ? yOf(3.1) : yOf(ch.drift ?? 0);
  return yOf(0.3 + prand(ci * 7 + si * 3 + 1, 0) * 0.35); // 0.3~0.65σ 정상 대역
}

/** 초기 이력 — critical 주시 센서는 상승 스토리, 그 외/PM은 자기 레벨 주변 동결 노이즈 */
function initSeries(ch: Chamber, ci: number, si: number): number[] {
  const level = levelFor(ch, ci, si);
  const seed = ci * 13 + si * 5 + 3;
  return Array.from({ length: N_POINTS }, (_, i) => {
    if (ch.sev === "critical" && SENSOR_KEYS[si] === watchOf(ch)) {
      const t = i / (N_POINTS - 1);
      return clampY(yOf(1.0) + (level - yOf(1.0)) * t + jit(seed, i, 5));
    }
    return clampY(level + jit(seed, i, SENSOR_KEYS[si] === watchOf(ch) ? 6 : 5));
  });
}

/** 신규 점 — wafer 순번으로 결정, 자기 레벨 주변 진동 */
function genY(ch: Chamber, ci: number, si: number, waferNo: number): number {
  const hot = ch.sev === "critical" && SENSOR_KEYS[si] === watchOf(ch);
  const amp = hot ? 8 : SENSOR_KEYS[si] === watchOf(ch) ? 7 : 5;
  return clampY(levelFor(ch, ci, si) + jit(ci * 41 + si * 17 + 7, waferNo, amp));
}

export interface SensorChart {
  sensor: SensorKey;
  /** 이 센서가 주시(알람 유발) 센서인가 */
  isWatch: boolean;
  points: [number, number][];
  /** UCL 위반 연속 구간 전체 — 회복해도 과거 위반은 기록 유지. open=헤드까지 진행 중 */
  nelsonBands: { x1: number; x2: number; open: boolean }[];
  headSig: number | null;
  /** 헤드 실측값 (공학 단위 — LIVE 툴팁용) */
  headEng: string | null;
  /** UCL(+3σ)의 공학 단위 임계치 — 기준선 라벨용 */
  uclEng: string | null;
  /** 헤더 아래 델타 라벨 — (헤드 σ − 좌측 끝 σ) 라이브 산출 */
  delta: string;
}

export interface LiveChamberView {
  ch: Chamber;
  /** 칩 표기 (수치는 주시 센서 헤드 파생, PROV/PM은 라벨) */
  sigChip: string;
  drift: string;        // "3.42" | "—"  (주시 센서 헤드 σ, 2자리)
  driftSigma: string;   // "3.4"  (주시 센서 헤드 σ, 1자리)
  c65: string;          // "1,284" | "—"
  sensors: { c11: string; c32: string; c17: string; c4: string };
  /** 센서 3종 차트 (C4·C11·C17) — SpcFlow가 선택 렌더 */
  charts: SensorChart[];
  /** fleet median 대비 주시 센서 헤드 σ 편차 (TTTM 관점) — PM은 "—" */
  fleetDelta: string;
  /** Nelson 위반 라벨 + 지속시간 (라이브) */
  nelsonLabel: string | null;
}

export interface LiveState {
  views: LiveChamberView[];
  incidents: (Incident & { age: string; ageM: number })[];
  pulse: (PulseItem & { fresh: boolean })[];
  lag: string;
  worst: string;
}

/** SIM_CH_3 → CH3 (실피드 chamber_id → 목업 챔버 키) */
const chOf = (chamberId: unknown): string =>
  String(chamberId ?? "").replace(/^SIM_?CH_?/, "CH");

export function useLiveFdc(): LiveState {
  const [tick, setTick] = useState(0);           // 2s — 연속 계측(센서 트레이스)만
  const [waferTick, setWaferTick] = useState(0); // 플릿 wafer 클럭 — wafer 단위 수치(σ·C65) 갱신
  const [pulse, setPulse] = useState<PulseItem[]>(initialPulse);
  const liveRef = useRef(false);                 // P5-4b — 실피드 연결 시 목업 wafer 클럭 정지
  // 챔버별 최신 wafer C65 — 시트 표시와 스트림의 단일 소스 (초기값 = 스트림 초기 항목)
  const [lastC65, setLastC65] = useState<Record<string, number>>(
    () => Object.fromEntries(initialPulse.map((p) => [p.ch, p.c65])),
  );
  const [ageBump, setAgeBump] = useState(0);
  // [챔버][센서] y 시리즈 — 초기 이력에서 시작, 이후 append-only
  const [series, setSeries] = useState<number[][][]>(
    () => baseChambers.map((ch, ci) => SENSOR_KEYS.map((_, si) => initSeries(ch, ci, si))),
  );
  const waferNo = useRef(pulseNextNo);
  const freshRef = useRef(false);

  // 센서 지터 — 2s (측정 진행 중인 현재값만 흔들림)
  useEffect(() => {
    const t = setInterval(() => setTick((v) => v + 1), 2000);
    return () => clearInterval(t);
  }, []);

  // P5-4b (2026-07-24) — 실피드 배선: 초기 이력 = REST(/api/predictions/recent),
  // append = SSE(/api/predictions/stream). 성공 시 목업 wafer 클럭 정지·실 wafer가 클럭.
  // 실패/피드 빈 상태 = 목업 유지 (시연 안전망 — 기존 동작 그대로).
  // 주의: 센서 곡선(σ)은 시각화 레이어(목업 형상) 유지 — fdc.prediction엔 센서 원시값이
  // 없음. 실 곡선은 raw 피드 경로 신설 후(M3 전, #6 완성분).
  useEffect(() => {
    let es: EventSource | null = null;
    let cancelled = false;
    const toPulse = (d: any): PulseItem => ({
      wafer: String(d.wafer_id ?? "—"),
      c65: Math.round(Number(d.predicted_c65 ?? 0)),
      warn: Number(d.predicted_c65 ?? 0) >= 1404,   // 실데이터 C65 P95
      ch: chOf(d.chamber_id),
      lot: String(d.lot_id ?? "L—"),
    });
    const applyWafer = (d: any) => {
      const ch = chOf(d.chamber_id);
      const n = waferNo.current++;
      freshRef.current = true;
      setPulse((prev) => [toPulse(d), ...prev.slice(0, 7)]);
      setLastC65((m) => ({ ...m, [ch]: Math.round(Number(d.predicted_c65 ?? 0)) }));
      setSeries((prev) => prev.map((bySensor, ci) => {
        const c = baseChambers[ci];
        if (c.id !== ch || c.drift == null) return bySensor;
        return bySensor.map((ys, si) => [...ys.slice(1), genY(c, ci, si, n)]);
      }));
      setWaferTick((v) => v + 1);
    };
    (async () => {
      try {
        const r = await fetch("/api/predictions/recent?n=8", { signal: AbortSignal.timeout(2500) });
        if (!r.ok || cancelled) return;
        const b = await r.json();
        const items: any[] = Array.isArray(b?.items) ? b.items : [];
        if (!items.length) return;                       // 피드 비면 목업 유지
        liveRef.current = true;
        setPulse(items.slice(0, 8).map(toPulse));        // recent = 최신 우선 — 그대로 시딩
        setLastC65((m) => {
          const next = { ...m };
          for (const d of [...items].reverse()) next[chOf(d.chamber_id)] = Math.round(Number(d.predicted_c65 ?? 0));
          return next;
        });
        es = new EventSource("/api/predictions/stream");
        es.addEventListener("prediction", (ev) => {
          try { applyWafer(JSON.parse((ev as MessageEvent).data)); } catch { /* 스킵 */ }
        });
      } catch { /* 게이트 오프라인 — 목업 유지 */ }
    })();
    return () => { cancelled = true; es?.close(); };
  }, []);

  // 플릿 웨이퍼 틱 — 간격 = 챔버 처리시간 ÷ 활성 챔버 수 (챔버 수 반응형).
  // 라운드로빈: 이번 wafer의 챔버만 센서 3종 시리즈가 1점씩 전진 → 펄스 태그와 차트 갱신이 1:1.
  useEffect(() => {
    const active = baseChambers.filter((c) => c.drift != null).map((c) => c.id);
    const intervalMs = Math.round((CHAMBER_WAFER_SEC * 1000) / Math.max(1, active.length));
    const Y_P95 = 1404; // 실데이터 C65 P95 — 위험 wafer 기준 (시트 예측과 동일 스케일)
    const t = setInterval(() => {
      if (liveRef.current) return;               // P5-4b — 실피드가 클럭을 잡으면 목업 정지
      const n = waferNo.current++;
      const chId = active[n % active.length];
      const chObj = baseChambers.find((c) => c.id === chId);
      const c65 = Math.round((chObj?.c65 ?? 980) + jit(7, n, 38)); // 챔버 예측 베이스 ± 자연 변동
      freshRef.current = true;
      setPulse((prev) => [
        { wafer: `W26-0714-${n}`, c65, warn: c65 >= Y_P95, ch: chId, lot: `L${231 + (n % 3)}` },
        ...prev.slice(0, 7),
      ]);
      setLastC65((m) => ({ ...m, [chId]: c65 }));
      setSeries((prev) => prev.map((bySensor, ci) => {
        const ch = baseChambers[ci];
        if (ch.id !== chId || ch.drift == null) return bySensor;
        return bySensor.map((ys, si) => [...ys.slice(1), genY(ch, ci, si, n)]);
      }));
      setWaferTick((v) => v + 1);
    }, intervalMs);
    return () => clearInterval(t);
  }, []);

  // 경과시간 — 60s에 +1분
  useEffect(() => {
    const t = setInterval(() => setAgeBump((v) => v + 1), 60000);
    return () => clearInterval(t);
  }, []);

  const views = useMemo<LiveChamberView[]>(() => {
    // fleet median (TTTM 관점) — 활성 챔버 "주시 센서" 헤드 σ의 중앙값
    const headSigs = baseChambers
      .map((ch, ci) => {
        if (ch.drift == null) return null;
        const wi = SENSOR_KEYS.indexOf(watchOf(ch));
        return sigOf(series[ci][wi][N_POINTS - 1]);
      })
      .filter((v): v is number => v != null)
      .sort((a, b) => a - b);
    const fleetMedian = headSigs.length ? headSigs[Math.floor(headSigs.length / 2)] : 0;

    return baseChambers.map((ch, ci) => {
      const s = ci + 1;
      // C65 예측 = 해당 챔버의 "최신 스트림 wafer" 값 — Live Wafer와 단일 소스 (모순 방지)
      const c65 = ch.c65 == null ? null : (lastC65[ch.id] ?? ch.c65);

      // 센서 3종 차트 — 한 wafer = 한 측정 = 곡선 1점, 전 점 동결
      const step = xGrid[1] - xGrid[0];
      const charts: SensorChart[] = SENSOR_KEYS.map((sensor, si) => {
        const ys = series[ci][si];
        const points = ys.map((y, i) => [xGrid[i], y] as [number, number]);
        const headSig = ch.drift == null ? null : sigOf(points[points.length - 1][1]);
        const tailSig = ch.drift == null ? null : sigOf(ys[0]);
        const isWatch = sensor === watchOf(ch);

        // Nelson 밴드 = UCL(+3σ) 위반 연속 구간 전체 — 회복해도 과거 위반 기록은 남는다
        const nelsonBands: SensorChart["nelsonBands"] = [];
        if (ch.drift != null) {
          let runStart = -1;
          for (let i = 0; i < points.length; i++) {
            const viol = points[i][1] < ch.ucl;
            if (viol && runStart < 0) runStart = i;
            if ((!viol || i === points.length - 1) && runStart >= 0) {
              const runEnd = viol ? i : i - 1;
              const open = viol && i === points.length - 1;
              nelsonBands.push({
                x1: Math.max(0, points[runStart][0] - step / 2),
                x2: open ? X_MAX : points[runEnd][0] + step / 2,
                open,
              });
              runStart = -1;
            }
          }
        }

        let delta: string;
        if (headSig == null || tailSig == null) delta = ch.deltaLabel;
        else if (isWatch && !ch.deltaLabel.includes("TODAY")) delta = ch.deltaLabel; // 가한계 등 특수 문구 유지
        else {
          const d = headSig - tailSig;
          delta = `${d >= 0 ? "+" : ""}${d.toFixed(1)}σ TODAY · ${SENSOR_LABEL[sensor]}`;
        }

        return {
          sensor, isWatch, points, nelsonBands, headSig, delta,
          headEng: headSig == null ? null : engOf(ch, sensor, headSig),
          uclEng: engOf(ch, sensor, 3),
        };
      });

      // 도면 센서 수치 = 차트 헤드와 단일 소스 (σ 위치 → 공학단위 환산 + 미세 지터) — 차트/도면 모순 방지
      const headOf = (k: SensorKey) => charts.find((c) => c.sensor === k)?.headSig ?? 0;
      const engNum = (k: SensorKey) =>
        ch.sensors == null ? 0 : ch.sensors[SENSOR_CENTER[k]] + headOf(k) * SENSOR_UNIT[k].sig;
      const sensors = ch.sensors == null
        ? { c11: "—", c32: "—", c17: "—", c4: "—" }
        : {
            c4: `${(engNum("C4") + jit(s * 9, tick, 0.3)).toFixed(1)} sccm`,
            c11: `${(engNum("C11") + jit(s * 3, tick, 0.1)).toFixed(1)} V`,
            c17: `${(engNum("C17") + jit(s * 7, tick, 0.08)).toFixed(1)}°C`,
            c32: `${Math.max(0, ch.sensors.c32 + jit(s * 5, tick, 0.4)).toFixed(0)} W`,
          };

      const watchChart = charts.find((c) => c.isWatch) ?? charts[0];
      const headSig = watchChart.headSig;
      const fd = headSig == null ? null : headSig - fleetMedian;
      const fleetDelta = fd == null ? "—" : `${fd >= 0 ? "+" : ""}${fd.toFixed(1)}σ`;
      const nelsonLabel = ch.nelson ? `${ch.nelson} · ${12 + ageBump}m 지속` : null;
      const sigChip = ch.tagOverride ?? (headSig != null ? `${headSig.toFixed(1)}σ` : "—");

      return {
        ch,
        sigChip,
        drift: headSig == null ? "—" : headSig.toFixed(2),
        driftSigma: headSig == null ? "—" : headSig.toFixed(1),
        c65: c65 == null ? "—" : c65.toLocaleString(),
        sensors,
        charts,
        fleetDelta,
        nelsonLabel,
      };
    });
  }, [tick, waferTick, series, ageBump, lastC65]);

  const liveIncidents = useMemo(
    () => baseIncidents.map((inc) => ({
      ...inc,
      age: fmtAge(inc.ageMin + ageBump),
      ageM: inc.ageMin + ageBump,
    })),
    [ageBump],
  );

  const pulseView = useMemo(() => {
    const fresh = freshRef.current;
    freshRef.current = false;
    return pulse.map((p, i) => ({ ...p, fresh: fresh && i === 0 }));
  }, [pulse]);

  const ch3 = views.find((v) => v.ch.id === "CH3");
  const lag = tick % 4 === 1 ? "1s" : "0s";

  return {
    views,
    incidents: liveIncidents,
    pulse: pulseView,
    lag,
    worst: ch3 ? `${ch3.driftSigma}σ` : "—",
  };
}
