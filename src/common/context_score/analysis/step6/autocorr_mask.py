# =============================================================================
# autocorr_mask.py  —  자기상관 후보 마스크 (T18 prep)   [Step 6 · B]
# =============================================================================
# [무엇을 하나]  전 스트림의 lag-1 자기상관을 재서, 자기상관이 높은 스트림의 **런/감작 룰**
#   (N2·N5~N8 — 독립 가정이라 자기상관에서 과발화, T11 v2 진단)을 **감점/드롭 후보**로 표시한다.
#   N1(순간 3σ)은 자기상관과 무관하게 유효하므로 **절대 후보에서 제외**(K1 미탐 0 보호).
#
# [경계]  여기선 "후보 지목"까지만. 실제 감점/드롭/유지 **확정은 T18에서 라벨 리플레이로
#   K1(미탐 0)을 검증한 뒤** 정한다(멘토 단서: 실데이터 확인 전 결정 금지). 마스크는 T18이
#   검증할 대상을 좁혀주는 역할.
#
# [입력]  stream_autocorr: {stream_key: [시간순 값]}  ·  build_mask: {stream_key: lag1|None}
# [산출]  {stream_key: {lag1, decision, recommended_action, candidate_rules}} + 요약.
# =============================================================================
from __future__ import annotations

import math
from collections import Counter

# 매직넘버 금지(헌법 6-1) — 파일 상단 상수. 임계는 build_mask 인자로 재정의 가능(추후 params 키화).
DEFAULT_AUTOCORR_THRESHOLD = 0.3      # lag-1 이 이 값을 넘으면 런 룰 후보(우선 0.3, 튜닝 대상)
MIN_N = 10                            # lag-1 산출 최소 표본(미만이면 판정 불가)

_ALWAYS_KEEP = frozenset({"N1"})      # 순간 3σ — 자기상관 무관, K1 신호. 절대 후보 아님
# 자기상관 취약 런/감작 룰(독립 가정): N2(9점런)·N5(2σ)·N6(1σ)·N7(15점)·N8(1σ혼합).
# N3(추세)·N4(교대)는 판단 대상 — 진짜 드리프트엔 유효할 수 있어 v0 후보에서 제외.
_RUN_RULES = ("N2", "N5", "N6", "N7", "N8")


def stream_autocorr(series_by_stream: dict) -> dict:
    """{stream_key: [시간순 값]} → {stream_key: lag-1 자기상관 | None}.

    lag-1 = 연속 두 값의 Pearson 상관(val[i] vs val[i+1]). 표본 < `MIN_N` 또는 분산 0(상수)
    이면 None(판정 불가 — 보수적으로 마스크가 keep 처리). 정상·정상상태 구간 값 권장(구간 내
    드리프트는 lag-1 을 부풀림 — docstring caveat).
    """
    out: dict = {}
    for key, vals in series_by_stream.items():
        v = [x for x in vals if x is not None and not (isinstance(x, float) and math.isnan(x))]
        if len(v) < MIN_N:
            out[key] = None
            continue
        a, b = v[:-1], v[1:]
        out[key] = _pearson(a, b)
    return out


def _pearson(a: list, b: list) -> float | None:
    """두 동일길이 수열의 Pearson 상관 (분산 0이면 None)."""
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if va <= 0 or vb <= 0:
        return None
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    return cov / math.sqrt(va * vb)


def aggregate_autocorr(per_segment: dict) -> dict:
    """{stream_key: [레짐별 lag1|None ...]} → {stream_key: median(정의값)|None}.

    자기상관은 **정상상태 구간(레짐)별로** 재야 한다 — cross-regime 이어붙이기는 PM 리셋의
    평균 레벨차가 lag-1 을 가짜로 1.0 까지 부풀린다. 그래서 레짐별 lag-1 을 낸 뒤 여기서
    **median**(강건)으로 합친다. 정의된 값이 없으면 None.
    """
    out: dict = {}
    for key, segs in per_segment.items():
        vals = sorted(v for v in segs if v is not None)
        if not vals:
            out[key] = None
        else:
            m = len(vals) // 2
            out[key] = vals[m] if len(vals) % 2 else (vals[m - 1] + vals[m]) / 2
    return out


def build_mask(autocorr: dict, threshold: float = DEFAULT_AUTOCORR_THRESHOLD,
               fire_rates: dict | None = None) -> dict:
    """{stream_key: lag1|None} → 스트림별 후보 마스크.

    자기상관 > threshold 인 스트림의 런 룰(`_RUN_RULES`)을 **감점 후보**로 표시. `fire_rates`
    (그 스트림에서 실제 발화하는 rule_id 집합)를 주면 후보를 **발화하는 런 룰로 좁힌다**(감점할
    게 없는 룰은 뺀다). N1 은 항상 유지. 판정 불가(None)·낮은 자기상관·후보 없음 → keep_all.

    Returns:
        `{stream_key: {lag1, decision('downweight_candidate'|'keep_all'), recommended_action,
        candidate_rules[]}}`. recommended_action='downweight' — 보수적 기본(드롭은 T18이 K1
        확인 후에만). 확정 아님 — T18 라벨 검증 대상.
    """
    mask: dict = {}
    for key, lag1 in autocorr.items():
        cands: list = []
        if lag1 is not None and lag1 > threshold:
            firing = fire_rates.get(key) if fire_rates else None
            for r in _RUN_RULES:
                if firing is None or r in firing:
                    cands.append(r)
        if cands:
            mask[key] = {"lag1": lag1, "decision": "downweight_candidate",
                         "recommended_action": "downweight", "candidate_rules": cands}
        else:
            mask[key] = {"lag1": lag1, "decision": "keep_all",
                         "recommended_action": "keep", "candidate_rules": []}
    return mask


def mask_summary(mask: dict) -> dict:
    """마스크 → 리포트용 요약: 전체/후보 스트림 수 + 룰별 후보 스트림 수."""
    rule_counts: Counter = Counter()
    n_cand = 0
    for entry in mask.values():
        if entry["candidate_rules"]:
            n_cand += 1
            for r in entry["candidate_rules"]:
                rule_counts[r] += 1
    return {"n_streams": len(mask), "n_candidate_streams": n_cand,
            "rule_candidate_counts": dict(rule_counts)}
