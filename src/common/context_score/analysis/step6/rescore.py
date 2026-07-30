# =============================================================================
# rescore.py   —  P0-2 오프라인 재채점 하네스 (모드 A: cfg 스윕)   [Step 6 · B]
# =============================================================================
# 스펙: 카탈로그 v1 P0-2 · 실행계획 B_v1 §3 W2.
#
# [무엇을 하나]
#   `joined` 이벤트 목록 + cfg → **점수·게이트 판정을 일괄 재산출**한다.
#   배점·가중·할인·게이트를 바꿔가며 **초 단위로** 비교하는 것이 목적이다.
#
# [왜 되나 — 재채점이 가능한 구조적 이유]
#   `joined`(위반·TTTM·예측)는 **배점과 무관**하다. 배점은 그 뒤 점수 계산에만 쓰이므로
#   조인까지는 한 번만 하면 된다. 그리고 축 함수가 전부 **순수·cfg 주입식**이라
#   Kafka·DB 없이 함수 호출만으로 라이브와 동일한 점수를 재현할 수 있다.
#
#       [리플레이 1회]  raw → 조인 → joined 덤프(JSONL)
#       [재채점 N회]    joined + cfg' → context_score() → 점수·게이트     ← 여기
#
# [모드 A / 모드 B 경계]
#   **모드 A(이 파일)** — joined 불변. 배점·가중·할인·게이트 변경용.
#       쓰는 케이스: T1·T2·T5·T15·T16·T19·T21·G2·G3·G6·G7
#   **모드 B(후속·B3에서 구현)** — raw CSV → 엔진 리런. **위반 생성 자체가 바뀌는** 변경용.
#       쓰는 케이스: T18(룰 프루닝)·T14(집계 대안)·T3(분위수)
#       └ 룰을 끄면 위반 dict 이 안 생기므로 joined 가 달라진다 → 모드 A로는 불가.
#
# [규칙]
#   - cfg 스윕은 `dataclasses.replace()` — **params.yaml 정본을 실험값으로 덮지 않는다**
#     (실행계획 §7-5). 확정값만 최종 PR 에서 반영.
#   - 게이트는 params 경유(6-1). 스윕 시에도 명시 인자로 받는다.
#   - 재채점은 **부작용 0** — 계측 로그를 쓰지 않는다(라이브 로그 오염 방지).
# =============================================================================
from __future__ import annotations

import dataclasses
import json
import logging
from pathlib import Path
from typing import Iterable, Optional

from src.common.context_score.axes.score_ae import explain_ae
from src.common.context_score.axes.score_spc import explain_spc
from src.common.context_score.axes.score_tttm import explain_tttm
from src.common.context_score.combine import combine
from src.common.context_score.config import ContextScoreConfig
from src.common.context_score.context_score import _apply_transient_discount, _clip, _safe
from src.common.context_score.axes.score_ae import score_ae
from src.common.context_score.axes.score_pred import score_pred
from src.common.context_score.axes.score_spc import score_spc
from src.common.context_score.axes.score_tttm import score_tttm

logger = logging.getLogger(__name__)


def load_joined(path: Path) -> list:
    """joined 덤프(JSONL) 로드. 손상 행은 **스킵 + 로그**(전체가 죽지 않게, 6-2 정신).

    덤프는 `alert_seam` 의 `SPC_JOINED_DUMP_PATH` 훅 또는 모드 B 오프라인 생성분이다.
    """
    out, bad = [], 0
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                bad += 1
                logger.warning("joined 덤프 %s:%d 파싱 실패 — 스킵", path.name, i)
                continue
            if isinstance(obj, dict):           # `json.loads` 성공 ≠ dict (헌법 7장 실수 목록)
                out.append(obj)
            else:
                bad += 1
    if bad:
        logger.warning("joined 덤프 %s — 손상 %d행 스킵 (유효 %d행)", path.name, bad, len(out))
    return out


def score_one(joined: dict, cfg: ContextScoreConfig, with_elements: bool = False) -> dict:
    """joined 1건 → 점수 분해 dict. **`context_score()` 와 동일 산식**(순서까지).

    정본을 그대로 호출하지 않고 여기서 재현하는 이유는 **축·중간값을 함께 얻기 위함**이다
    (`context_score` 는 최종 float 만 반환). 대신 정본과 **같은 헬퍼**(`_safe`·
    `_apply_transient_discount`·`_clip`·`combine`)를 import 해 쓰므로 산식이 갈라지지 않는다 —
    일치는 테스트로 고정한다(`test_rescore.py`).

    Args:
        with_elements: True 면 element 분해(e1~e7)도 포함(T11·T18·T5 분석용).
    """
    pred = joined.get("prediction")
    scores = {
        "spc": _safe(score_spc(joined.get("violations") or [], cfg)),
        "tttm": _safe(score_tttm(joined.get("tttm"), cfg)),
        "ae": _safe(score_ae(pred, cfg)),
        "pred": _safe(score_pred(pred, cfg)),
    }
    scores = _apply_transient_discount(scores, bool(joined.get("is_transient", False)), cfg)
    raw = combine(scores, cfg)
    final = _clip(raw, cfg.clip_min, cfg.clip_max)

    out = {
        "wafer_id": joined.get("wafer_id"),
        "chamber_id": joined.get("chamber_id"),
        "chamber_wafer_index": joined.get("chamber_wafer_index"),
        "ts": joined.get("ts"),
        "s_spc": scores["spc"], "s_tttm": scores["tttm"],
        "s_ae": scores["ae"], "s_pred": scores["pred"],
        "raw_combined": raw, "final": final,
        "is_transient": bool(joined.get("is_transient", False)),
        "prediction_present": pred is not None,
        # 발행 조건(D-9) — 게이트 해석의 모집단. "Nelson 위반이 있는 알람"만 게이트가 결정한다.
        "has_violation": bool(joined.get("violations")),
    }
    if with_elements:
        out.update(explain_spc(joined.get("violations") or [], cfg))
        out.update(explain_tttm(joined.get("tttm"), cfg))
        out.update(explain_ae(pred, cfg))
    return out


def rescore(joined_events: Iterable, cfg: ContextScoreConfig, gate: float,
            with_elements: bool = False) -> list:
    """joined 목록 → 재채점 결과 목록(+ `gate_open`).

    `gate_open` 은 **명시 인자**로 판정한다 — cfg 안에 게이트가 없기도 하고(별도 params 키),
    스윕 시 임계만 바꿔 돌리는 경우가 많기 때문이다.
    """
    rows = []
    for j in joined_events:
        r = score_one(j, cfg, with_elements)
        r["gate_open"] = r["final"] >= gate
        rows.append(r)
    return rows


def override(cfg: ContextScoreConfig, **fields) -> ContextScoreConfig:
    """cfg 사본에 필드 덮어쓰기 — **params.yaml 은 건드리지 않는다**(정본 보호·§7-5).

    `ContextScoreConfig` 가 frozen dataclass 라 `dataclasses.replace()` 로만 바꾼다.
    `__post_init__` 검증(AE 밴드 길이·오름차순 등)이 사본에도 걸리므로 오설정이 즉시 드러난다.

    Example:
        >>> cfg2 = override(cfg, rule_base={"N1": 12.0}, size_per_sigma=3.0)
    """
    return dataclasses.replace(cfg, **fields)


def summarize(rows: list, gate: Optional[float] = None) -> dict:
    """재채점 결과 요약 — 스윕 비교용 최소 지표.

    라벨이 없으므로 **오탐·미탐은 여기서 세지 않는다**(그건 `scorer.py` 몫). 여기서는
    분포·통과 건수만 낸다 — T1 기준선·G6 비용 곡선의 1차 입력.
    """
    if not rows:
        return {"n": 0, "gate_open": 0, "gate_open_rate": 0.0}
    finals = sorted(r["final"] for r in rows)
    n = len(finals)
    opened = sum(1 for r in rows if r.get("gate_open"))

    def _p(q: float) -> float:
        return finals[min(n - 1, int(q * n))]

    return {
        "n": n,
        "gate": gate,
        "gate_open": opened,
        "gate_open_rate": opened / n,
        "with_violation": sum(1 for r in rows if r.get("has_violation")),
        "final_p50": _p(0.50), "final_p90": _p(0.90), "final_p99": _p(0.99),
        "final_max": finals[-1],
    }


def sweep(joined_events: list, cfg: ContextScoreConfig, candidates: dict,
          gate: float) -> dict:
    """여러 cfg 후보를 같은 데이터에 돌려 비교 — Step 6 튜닝 루프의 뼈대.

    Args:
        candidates: `{후보명: {필드: 값}}` — 각각 `override(cfg, **필드)` 로 적용.
            빈 dict 를 주면 기준선(v0 그대로).

    Returns:
        `{후보명: summarize(...)}`. 미탐 판정은 라벨이 필요하므로 `scorer.py` 에서 합류한다.
    """
    out = {}
    for name, fields in candidates.items():
        c = override(cfg, **fields) if fields else cfg
        out[name] = summarize(rescore(joined_events, c, gate), gate)
    return out
