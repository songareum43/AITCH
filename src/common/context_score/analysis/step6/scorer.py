# =============================================================================
# scorer.py   —  W3 채점기 (라벨 대조 → 오탐·미탐·탐지지연)      [Step 6 · B]
# =============================================================================
# 스펙: 채점기 입출력 설계메모 v1 §4 · 실행계획 B_v1 §3 W3 · 카탈로그 v1 K1~K3.
#
# [무엇을 하나]
#   재채점 결과(`rescore.rescore()`)에 **라벨**을 붙여 오탐·미탐·탐지지연을 센다.
#   Step 6 의 모든 판정(K1 미탐 0 / K2 오호출 최소)이 이 출력으로 내려진다.
#
# [라벨 3원 — 실행계획 R1]
#   ① `sim_events.jsonl`  — 시나리오 리플레이 **정본**(실제 주입 시점)
#   ② `events_ledger.csv` — synthetic_1y 보조(강도 다양성·장기 구간)
#   ③ 축별 기대표          — `ground_truth.type` 별 어느 축이 켜져야 하는가(P3 정답지)
#
# [핵심 설계 — 라벨은 이진이 아니다]
#   drift 는 램프라 **주입 직후엔 안 걸리는 것이 정상**이다(2.5σ/300장 → 5장 시점에 0.04σ).
#   이 구간을 "미탐"으로 세면 채점이 붕괴한다. 그래서 wafer 를 **4구간**으로 나눈다:
#       pre(주입 전) · grace(유예 — 채점 제외) · injected(이상) · post(회복)
#   grace 길이는 패턴별(실행계획 R3): spike=0 · drift=누적 1σ 도달까지 · oscillation=주기 1회.
#
# [경계 — 여기서 하지 않는 것]
#   라우팅 정확성(M12)·Incident 그룹핑(M13)·Qual 판정은 **PM Scorecard(P7-1)** 몫이다.
#   본 채점기는 **축 기여 채점 + `c65_effect` 음성 검증**에 한정한다(설계메모 §7).
#
# [상태] 골격 — 라벨 로더는 리플레이 산출(`sim_events`) 도착 후 실측으로 채운다(B4).
# =============================================================================
from __future__ import annotations

import csv
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# wafer 구간 분류 — 채점 규칙의 축.
PHASE_PRE = "pre"            # 주입 전 — 알람 뜨면 오탐
PHASE_GRACE = "grace"        # 유예 — **채점 제외**(감지 불가 구간)
PHASE_INJECTED = "injected"  # 이상 — 알람 없으면 미탐
PHASE_POST = "post"          # 종료 후 — 회복 관찰(별도)
PHASE_NONE = "none"          # 주입 무관 챔버/구간 — 알람 뜨면 오탐

# 판정 결과.
VERDICT_OK = "ok"                    # 정상 구간·조용
VERDICT_FALSE_ALARM = "false_alarm"  # 정상 구간·게이트 통과 → K2
VERDICT_MISS = "miss"                # 이상 구간·게이트 미달 → **K1 위반**
VERDICT_DETECTED = "detected"        # 이상 구간·게이트 통과
VERDICT_EXCLUDED = "excluded"        # grace / 인덱스 결측 → 채점 제외

# 패턴별 유예 산정(R3). drift 는 "램프가 누적 1σ 에 도달하는 wafer" 까지 — 1σ 는 e3 눈금
#   (size_per_sigma = 5점/σ)과 정합한다. 값은 T7 실측으로 보정한다.
_GRACE_SIGMA_THRESHOLD = 1.0


@dataclass(frozen=True)
class Injection:
    """주입 1건(라벨). `sim_events` 또는 `events_ledger` 에서 만든다."""

    scenario_id: str
    chamber_id: Optional[str]       # None = 전 챔버(합성 데이터의 소스 스트림 이벤트)
    sensors: tuple
    pattern: str                    # drift · spike · shift · oscillation · pm_reset · leak …
    start_index: int                # 챔버 내 wafer 순번(1-based) — `chamber_wafer_index` 와 대조
    duration: int                   # wafer 수. spike 는 1
    magnitude_sigma: Optional[float]
    ground_truth: dict = field(default_factory=dict)

    @property
    def end_index(self) -> int:
        """이상 구간의 마지막 인덱스(포함)."""
        return self.start_index + max(1, self.duration) - 1

    def grace_len(self) -> int:
        """패턴별 유예 길이(wafer) — R3.

        drift 는 선형 램프라 `누적 |σ| >= 1` 이 되는 시점까지 제외한다:
            `duration × (1 / |magnitude_sigma|)`.
        spike/shift 는 즉시 최대치라 0, oscillation 은 주기 1회분(기본 2).
        """
        p = self.pattern
        if p == "drift" or p == "gradual_rise":
            m = abs(self.magnitude_sigma or 0.0)
            if m <= 0:
                return 0
            return int(self.duration * min(1.0, _GRACE_SIGMA_THRESHOLD / m))
        if p == "oscillation":
            return 2
        return 0                     # spike · shift · sudden_drop · leak — 즉시 반영


def classify(row: dict, injections: list) -> tuple:
    """재채점 행 1건 → `(phase, injection|None, offset)`.

    `chamber_wafer_index` 가 없으면 **채점 제외**한다 — 라벨을 붙일 수 없는 행을 정상으로
    간주하면 조용한 오라벨이 된다(seam 미주입·재시작 구간).
    """
    idx = row.get("chamber_wafer_index")
    if idx is None:
        return PHASE_NONE, None, None

    for inj in injections:
        if inj.chamber_id is not None and inj.chamber_id != row.get("chamber_id"):
            continue
        if idx < inj.start_index:
            continue
        offset = idx - inj.start_index
        if idx > inj.end_index:
            continue
        return (PHASE_GRACE if offset < inj.grace_len() else PHASE_INJECTED), inj, offset
    return PHASE_NONE, None, None


def judge(row: dict, phase: str) -> str:
    """구간 + 게이트 통과 여부 → 판정.

    ⚠️ **게이트 미통과가 곧 미탐은 아니다** — `severity=critical` 우회·수동 요청이라는
    다른 경로가 있다(설계 게이트 3중화). 여기서는 **게이트 관점의 미탐**만 세고,
    우회 커버분 분리는 G7 에서 한다(카탈로그 T6 판정 규약).
    """
    if row.get("chamber_wafer_index") is None or phase == PHASE_GRACE:
        return VERDICT_EXCLUDED
    opened = bool(row.get("gate_open"))
    if phase == PHASE_INJECTED:
        return VERDICT_DETECTED if opened else VERDICT_MISS
    return VERDICT_FALSE_ALARM if opened else VERDICT_OK


def score_rows(rows: list, injections: list) -> list:
    """재채점 결과 전체에 라벨·판정 부여."""
    out = []
    for r in rows:
        phase, inj, offset = classify(r, injections)
        out.append({**r,
                    "phase": phase,
                    "scenario_id": inj.scenario_id if inj else None,
                    "wafer_offset": offset,
                    "verdict": judge(r, phase)})
    return out


def summarize(labeled: list) -> dict:
    """시나리오별 + 전체 집계 — 설계메모 §4 출력 형식.

    `detection_delay_wafers` = 이상 구간에서 **처음 게이트를 넘은** wafer 의 offset.
    끝까지 못 넘었으면 None(= 그 시나리오는 미탐).
    """
    by: dict = {}
    for r in labeled:
        sid = r.get("scenario_id") or "__none__"
        b = by.setdefault(sid, {"n": 0, "false_alarms": 0, "misses": 0,
                                "detected": 0, "excluded": 0, "first_detect_offset": None})
        b["n"] += 1
        v = r["verdict"]
        if v == VERDICT_FALSE_ALARM:
            b["false_alarms"] += 1
        elif v == VERDICT_MISS:
            b["misses"] += 1
        elif v == VERDICT_DETECTED:
            b["detected"] += 1
            off = r.get("wafer_offset")
            if off is not None and (b["first_detect_offset"] is None
                                    or off < b["first_detect_offset"]):
                b["first_detect_offset"] = off
        elif v == VERDICT_EXCLUDED:
            b["excluded"] += 1

    total = {
        "n": len(labeled),
        "false_alarms": sum(b["false_alarms"] for b in by.values()),
        "misses": sum(b["misses"] for b in by.values()),
        "detected": sum(b["detected"] for b in by.values()),
        "excluded": sum(b["excluded"] for b in by.values()),
    }
    scored = total["n"] - total["excluded"]
    total["false_alarm_rate"] = (total["false_alarms"] / scored) if scored else 0.0
    total["k1_pass"] = total["misses"] == 0          # **절대 가드** — 미탐 1건이면 후보 기각
    return {"by_scenario": by, "total": total}


def compare(baseline: dict, candidate: dict) -> dict:
    """두 후보 비교 — K1 우선 규약을 코드로 강제.

    **K1 을 만족하는 후보 집합 안에서만 K2 로 고른다**(카탈로그 §0 판정 규약).
    미탐이 늘면 오탐이 아무리 줄어도 `accept=False` 다.
    """
    b, c = baseline["total"], candidate["total"]
    k1 = c["misses"] == 0 and c["misses"] <= b["misses"]
    return {
        "k1_pass": c["misses"] == 0,
        "miss_delta": c["misses"] - b["misses"],
        "false_alarm_delta": c["false_alarms"] - b["false_alarms"],
        "false_alarm_rate": (b["false_alarm_rate"], c["false_alarm_rate"]),
        "accept": bool(k1 and c["false_alarms"] < b["false_alarms"]),
        "reason": ("미탐 증가 — 즉시 기각" if c["misses"] > b["misses"]
                   else "미탐 0 미충족 — 기각" if c["misses"] > 0
                   else "오탐 개선 없음" if c["false_alarms"] >= b["false_alarms"]
                   else "채택 후보(미탐 0 · 오탐 감소)"),
    }


# --- 라벨 로더 (골격 — 실데이터 도착 후 확정) --------------------------------

def load_sim_events(path: Path, scenarios: Optional[dict] = None) -> list:
    """`sim_events.jsonl`(정본) → Injection 목록.

    ⚠️ `duration_wafers` 는 답안지에 **없다** — 시나리오 YAML 에만 있으므로 `scenarios`
    (`{scenario_id: yaml_dict}`)로 보충한다. 미제공 시 spike 취급(duration=1).
    """
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            logger.warning("sim_events 파싱 실패 — 스킵: %s", line[:60])
            continue
        sid = e.get("scenario_id")
        y = (scenarios or {}).get(sid, {})
        out.append(Injection(
            scenario_id=sid,
            chamber_id=e.get("chamber_id"),
            sensors=tuple(e.get("sensor_ids") or []),
            pattern=e.get("pattern", ""),
            start_index=int(e.get("injected_at_wafer_index", 0)),
            duration=int(y.get("duration_wafers", 1)),
            magnitude_sigma=e.get("magnitude_sigma"),
            ground_truth=e.get("ground_truth", {}),
        ))
    return out


def load_events_ledger(path: Path, chamber_id: Optional[str] = None) -> list:
    """`events_ledger.csv`(synthetic_1y 보조) → Injection 목록.

    ⚠️ **챔버 구분이 없다** — 합성 데이터는 단일 소스 스트림이고 시뮬레이터가 4챔버로
    복제하므로 **모든 이벤트가 전 챔버에 동시 출현**한다(= 공통원인 성격).
    `chamber_id=None` 이면 전 챔버 대조, 지정하면 그 챔버만.
    """
    out = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            start, end = int(r["wafer_start"]), int(r["wafer_end"])
            out.append(Injection(
                scenario_id=r["event_id"],
                chamber_id=chamber_id,
                sensors=(r["sensor"],),
                pattern=r["kind"],
                start_index=start,
                duration=end - start + 1,
                magnitude_sigma=float(r["magnitude_sigma"]),
                ground_truth={"type": r["kind"], "note": r.get("note", "")},
            ))
    return out
