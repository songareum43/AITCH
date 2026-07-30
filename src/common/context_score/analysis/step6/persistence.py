# =============================================================================
# persistence.py  —  e2(지속성) **오프라인 관측**                   [Step 6 · B]
# =============================================================================
# 스펙: 실행계획 B_v1 §2-1 결정 R6(2026-07-30 개정) · 설계 §4 배점표 "지속성 +10".
#
# [이 파일이 존재하는 이유 — R6 개정]
#   R6 초안은 e2 를 "제외 확정"이라고 적었으나, 이는 **배점(점수 가산)과 관측(로그)을
#   뭉뚱그린 서술**이었다. 둘은 다른 결정이다:
#       · 배점항 e2 → 이중계상 우려 있음. N2·N3·N4·N7·N8 이 이미 다중 wafer 패턴이라
#                     "지속"을 또 가산하면 같은 현상을 두 번 센다.  ⇒ **비활성 유지**
#       · 관측항 e2 → 점수를 안 건드리므로 이중계상과 **무관**.     ⇒ **수행**(이 파일)
#   R6 는 재검토 조건을 "G2 에서 지속형 미탐이 나오면"으로 걸어뒀는데, 관측을 안 하면
#   그 조건은 영원히 관측되지 않는다 = 사실상 영구 제외. 관측만 살려두면 조건이 실측된다.
#
# [왜 오프라인에서는 가능한가 — "무상태라 불가"의 정확한 범위]
#   `context_score(joined, cfg)` 는 **wafer 1건만** 받는 순수 함수라 "직전 wafer 도 걸렸나"를
#   알 수 없다. 그 제약은 **라이브 orchestrator 에만** 걸린다.
#   재채점 하네스의 입력은 `joined` **순서열**이므로 run-length 를 그냥 세면 된다.
#   ⇒ 라이브 코드는 한 줄도 건드리지 않고 관측만 얻는다.
#
# [경계 — 여기서 하지 않는 것]
#   본 모듈은 **점수를 바꾸지 않는다**. `params.yaml` 의
#   `context_score_persistence_bonus` 는 계속 미배선이고, 정본 `context_score()` 도 불변이다.
#   여기서 내는 `final_with_e2` 는 **"만약 켰다면" 반사실(counterfactual)** 이며,
#   채택 여부는 B4 관측 → B6 공동 세션(G8)에서 결정한다.
# =============================================================================
from __future__ import annotations

import logging
from typing import Iterable, Optional

from src.common.context_score.axes.score_ae import score_ae
from src.common.context_score.axes.score_pred import score_pred
from src.common.context_score.axes.score_spc import _group_streams, _stream_parts
from src.common.context_score.axes.score_tttm import score_tttm
from src.common.context_score.combine import combine
from src.common.context_score.config import ContextScoreConfig
from src.common.context_score.context_score import _apply_transient_discount, _clip, _safe

logger = logging.getLogger(__name__)

# 연속 몇 wafer 부터 "지속"으로 볼 것인가. 2 = 직전 wafer 에도 같은 룰이 걸렸다.
#   설계 §4 는 "연속 윈도우 유지"라고만 쓰고 횟수를 안 정했다 → 가장 느슨한 2 로 시작하고
#   민감도는 `min_run` 인자로 스윕한다(B4).
_DEFAULT_MIN_RUN = 2


def persistence_key(v: dict) -> tuple:
    """지속성 추적 키 = **스트림 + 룰**.

    스트림키(챔버×recipe×step×window×센서)는 `score_spc._stream_key` 와 동일 정의를 쓴다 —
    여기서 따로 만들면 축 함수와 그룹 경계가 갈라진다. 거기에 `rule_id` 를 더하는 이유는
    "같은 센서에서 N1 이 이어지는 것"과 "N1 다음 N3 가 뜬 것"은 **다른 현상**이기 때문이다.
    """
    return (v.get("chamber_id"), v.get("recipe_id"), v.get("step"),
            v.get("sensor_window"), v.get("sensor_id"), v.get("rule_id"))


def compute_runs(joined_events: Iterable, min_run: int = _DEFAULT_MIN_RUN) -> list:
    """joined 순서열 → 이벤트별 run-length 주석. **점수 불변·관측 전용**.

    연속 판정은 `chamber_wafer_index` 가 **정확히 1 증가**할 때만 이어진다. 인덱스가 건너뛰면
    그 사이 wafer 를 보지 못한 것이므로 run 을 끊는다(관측 공백을 "지속"으로 오인하면
    지속성 통계가 부풀려진다 — 보수적 선택).

    ⚠️ 입력 순서를 **신뢰하지 않는다**. 덤프는 4챔버가 도착 순서대로 섞여 append 되므로
    챔버별로 나눠 인덱스 기준 정렬한 뒤 센다.

    Returns:
        입력과 **같은 길이·같은 순서**의 list. 각 원소:
        `{run_by_key: {키: 길이}, run_max: int, persistent: bool, persistent_keys: [...]}`.
        `chamber_wafer_index` 결측 이벤트는 run 0 (판정 불가 — 정상으로 간주하지 않는다).
    """
    events = list(joined_events)
    order: dict = {}                      # chamber → [(index, 원본위치)]
    missing = 0
    for pos, j in enumerate(events):
        idx = j.get("chamber_wafer_index")
        if idx is None:
            missing += 1
            continue
        order.setdefault(j.get("chamber_id"), []).append((idx, pos))
    if missing:
        logger.warning("persistence: chamber_wafer_index 결측 %d건 — run 0 처리(채점 제외 대상)",
                       missing)

    out = [{"run_by_key": {}, "run_max": 0, "persistent": False, "persistent_keys": []}
           for _ in events]
    for _chamber, items in order.items():
        items.sort()                      # 인덱스 오름차순 — 도착 순서 무관
        active: dict = {}                 # 키 → (마지막 인덱스, 현재 run 길이)
        for idx, pos in items:
            seen = set()
            for v in (events[pos].get("violations") or []):
                if not isinstance(v, dict):
                    continue
                k = persistence_key(v)
                if k in seen:             # 같은 wafer 에 같은 키가 중복 — 1회로 센다
                    continue
                seen.add(k)
                last, run = active.get(k, (None, 0))
                run = run + 1 if last == idx - 1 else 1      # 인덱스 불연속이면 리셋
                active[k] = (idx, run)
                out[pos]["run_by_key"][k] = run
            for k in list(active):        # 이번 wafer 에 안 나온 키는 run 종료
                if k not in seen:
                    del active[k]
            runs = out[pos]["run_by_key"]
            out[pos]["run_max"] = max(runs.values(), default=0)
            out[pos]["persistent_keys"] = [k for k, r in runs.items() if r >= min_run]
            out[pos]["persistent"] = bool(out[pos]["persistent_keys"])
    return out


def _spc_with_e2(joined: dict, cfg: ContextScoreConfig, run_by_key: dict,
                 bonus: float, min_run: int) -> float:
    """SPC 축을 e2 **포함**으로 재계산 — 반사실 전용.

    ⚠️ 단순히 최종점수에 bonus 를 더하면 안 된다. SPC 축은 **스트림 간 max** 라,
    지속 중인 스트림에 가산하면 **어느 스트림이 대표가 되는지가 바뀔 수 있다**.
    그래서 스트림별로 (e1 + e3 + e2) 를 만든 뒤 다시 max 를 취한다.

    한 스트림에 여러 룰이 있으면 그중 **하나라도** 지속이면 가산한다(1회만) — 설계 §4 가
    룰별 가산인지 스트림 단위인지 정하지 않아, 이중계상이 덜한 쪽을 택했다.
    """
    streams = _group_streams(joined.get("violations") or [])
    if not streams:
        return 0.0
    best = 0.0
    for vs in streams.values():
        e1, e3 = _stream_parts(vs, cfg)
        hit = any(run_by_key.get(persistence_key(v), 0) >= min_run for v in vs)
        best = max(best, e1 + e3 + (bonus if hit else 0.0))
    return best


def apply_counterfactual(joined_events: Iterable, cfg: ContextScoreConfig, gate: float,
                         bonus: Optional[float] = None,
                         min_run: int = _DEFAULT_MIN_RUN) -> list:
    """"e2 를 켰다면" 반사실 재채점. **정본 점수는 그대로 함께 낸다**(대조용).

    Args:
        bonus: 가산점. None 이면 `cfg.persistence_bonus`(params 선등재 값 10) 사용.

    Returns:
        이벤트별 dict — `final`(정본) · `final_with_e2` · `gate_open` · `gate_open_with_e2`
        · `run_max` · `persistent` · `e2_applied`(실제 가산된 점수).
        `flipped=True` 는 **e2 때문에 게이트를 새로 넘은** 건이다 = R6 재검토의 핵심 지표.
    """
    events = list(joined_events)
    b = cfg.persistence_bonus if bonus is None else bonus
    runs = compute_runs(events, min_run)
    rows = []
    for j, rn in zip(events, runs):
        pred = j.get("prediction")
        tttm, ae, pr = (_safe(score_tttm(j.get("tttm"), cfg)),
                        _safe(score_ae(pred, cfg)), _safe(score_pred(pred, cfg)))
        transient = bool(j.get("is_transient", False))

        def _final(spc_raw: float) -> float:
            s = _apply_transient_discount(
                {"spc": _safe(spc_raw), "tttm": tttm, "ae": ae, "pred": pr}, transient, cfg)
            return _clip(combine(s, cfg), cfg.clip_min, cfg.clip_max)

        streams = _group_streams(j.get("violations") or [])
        base_spc = max((sum(_stream_parts(vs, cfg)) for vs in streams.values()), default=0.0)
        f0 = _final(base_spc)
        f1 = _final(_spc_with_e2(j, cfg, rn["run_by_key"], b, min_run))
        rows.append({
            "wafer_id": j.get("wafer_id"), "chamber_id": j.get("chamber_id"),
            "chamber_wafer_index": j.get("chamber_wafer_index"),
            "run_max": rn["run_max"], "persistent": rn["persistent"],
            "final": f0, "final_with_e2": f1, "e2_applied": f1 - f0,
            "gate_open": f0 >= gate, "gate_open_with_e2": f1 >= gate,
            "flipped": (f1 >= gate) and not (f0 >= gate),
        })
    return rows


def summarize(rows: list) -> dict:
    """반사실 요약 — R6 재검토 판단 재료.

    `flipped` 가 0 이면 "e2 를 켜도 게이트 판정이 하나도 안 바뀐다" = 배점 비활성 유지가
    정답이라는 **실측 근거**가 된다(지금까지는 논증뿐이었다). 반대로 `flipped` 가 있고
    그것이 **미탐 구간**이면 R6 재검토 트리거다 — 그 판정은 `scorer.py` 와 합류해야 한다.
    """
    n = len(rows)
    if not n:
        return {"n": 0}
    persistent = sum(1 for r in rows if r["persistent"])
    runs = [r["run_max"] for r in rows if r["run_max"] > 0]
    return {
        "n": n,
        "persistent": persistent,
        "persistent_rate": persistent / n,
        "run_max_overall": max(runs, default=0),
        "run_mean_when_firing": (sum(runs) / len(runs)) if runs else 0.0,
        "gate_open": sum(1 for r in rows if r["gate_open"]),
        "gate_open_with_e2": sum(1 for r in rows if r["gate_open_with_e2"]),
        "flipped": sum(1 for r in rows if r["flipped"]),
    }
