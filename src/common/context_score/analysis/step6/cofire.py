# =============================================================================
# cofire.py  —  T11 Nelson 룰 공발화 매트릭스   [Step 6 · B]
# =============================================================================
# 카탈로그 `B4-1_Step6_테스트케이스_카탈로그_v1.md` T11.
#
# [무엇을 하나]  모드 B 덤프(joined)의 위반에서 **어떤 룰이 같은 (wafer, stream)에서 함께
#   터지는지**를 집계한다. σ-존 룰(N1·N5~N8)은 같은 σ 존을 기준으로 해 겹칠 소지가 크다 —
#   큰 이탈 시 N1(3σ)·N5(2σ)·N6(1σ)가 동시 발화(같은 사건 중복 신고). 이 중복을 실측해
#   **T18 프루닝 후보**를 도출한다.
#
# [입력]  `rescore.load_joined` 로 읽은 joined 레코드 목록 (모드 B `replay.run_replay` 덤프).
# [산출]  발화수·공발화·단독·타룰 커버율 통계 + Markdown 리포트.
# [경계]  룰 레벨 분석 — 모드 B 로 충분(TTTM·AE 불요, §4-4). 배점·임계 확정(G8)은 아님.
# =============================================================================
from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations

# stream = 관리 단위(그룹키). 같은 stream·같은 wafer 에서의 공발화가 T11 관심사(카탈로그).
_STREAM_KEYS = ("chamber_id", "recipe_id", "step", "sensor_window", "sensor_id")
# σ-존 룰(존 필요) vs σ-무관 룰(패턴). σ-존끼리 겹침이 프루닝 1차 후보 (헌법 1-1 예외2 맥락).
_SIGMA_ZONE_RULES = frozenset({"N1", "N5", "N6", "N7", "N8"})
_RULE_ORDER = ["N1", "N2", "N3", "N4", "N5", "N6", "N7", "N8"]


def _stream_key(v: dict) -> tuple:
    """위반 dict → stream 키 (chamber·recipe·step·window·sensor)."""
    return tuple(v.get(k) for k in _STREAM_KEYS)


def _pair(a: str, b: str) -> tuple:
    """정렬쌍 — 공발화 카운트 키를 대칭 1개로 못박는다."""
    return (a, b) if a <= b else (b, a)


def stream_rule_sets(records) -> list:
    """joined 레코드 목록 → **(wafer, stream)별 발화 룰 집합** 목록.

    각 원소 = 한 stream-wafer 에서 함께 터진 rule_id 집합(공발화 이벤트). 위반 0 은 제외.
    같은 wafer 라도 stream(센서·step)이 다르면 별개 이벤트다(카탈로그 "같은 스트림·같은 wafer").
    """
    out: list = []
    for rec in records:
        vs = rec.get("violations") or []
        by_stream: dict = defaultdict(set)
        for v in vs:
            rid = v.get("rule_id")
            if rid:
                by_stream[_stream_key(v)].add(rid)
        out.extend(by_stream.values())
    return out


def stream_regime_rule_sets(records) -> list:
    """**(stream, regime=limit_version)별** 발화 룰 집합 — 한 PM 사이클 내 stream 공발화.

    same-wafer 와 달리 같은 stream·같은 레짐(`limit_version`)에서 **언제든** 함께 터진 룰을
    묶는다. N1(1점)·N2(9점)·N7(15점)처럼 창 길이가 달라 같은 wafer 엔 잘 안 겹치지만, 한 PM
    사이클 안에서 같은 stream 을 여러 룰이 flag 하는지가 **T18 커버리지**(그 룰을 끄면 같은
    stream 을 다른 룰이 잡아주나)의 관건이다. (레짐 경계에서 버퍼 flush 되므로 레짐이 자연 창.)
    """
    by_key: dict = defaultdict(set)
    for rec in records:
        for v in (rec.get("violations") or []):
            rid = v.get("rule_id")
            if rid:
                by_key[_stream_key(v) + (v.get("limit_version"),)].add(rid)
    return list(by_key.values())


def _median(xs: list) -> float:
    """정렬 무관 중앙값 (빈 목록=0.0)."""
    if not xs:
        return 0.0
    s = sorted(xs)
    m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2


def stream_regime_fire_rates(records, wafer_counts: dict) -> dict:
    """**stream-regime 발화율** — 이진 포화(covered %) 대체. 룰별 웨이퍼 대비 실제 비율.

    옛 backbone 지표(`fire/n_events`)는 "한 stream-regime 에서 룰이 **한 번이라도** 터졌나"라
    레짐이 길면 1% 비율로도 100% 로 saturate 했다(§1 지표 착시). 여기선 **분모를 웨이퍼 수로**
    잡아 실제 강도를 낸다.

    Args:
        records: joined 레코드(각 `wafer_id` + `violations[]`). 위반엔 stream 키·`limit_version`.
        wafer_counts: `{(chamber,recipe,step,window,sensor,limit_version): n_wafers}` — 그 stream
            -regime 에서 **평가된** 웨이퍼 수(발화 무관 분모). 모드 B 재산출이 요약에서 공급.

    Returns:
        `{rule: {n_stream_regimes, overall_rate, mean_rate, median_rate, max_rate, presence_pct}}`
        - overall_rate = Σ발화웨이퍼 / Σ평가웨이퍼 (가중 — 대표 단일 수치)
        - mean/median/max_rate = stream-regime별 비율(발화 0 SR 포함)의 통계
        - presence_pct = (대조) 옛 포화 지표 = 룰이 ≥1 발화한 stream-regime 비율
    """
    fired: dict = defaultdict(lambda: defaultdict(set))   # srk → rule → {wafer_id}
    for rec in records:
        wid = rec.get("wafer_id")
        for v in (rec.get("violations") or []):
            rid = v.get("rule_id")
            if rid:
                fired[_stream_key(v) + (v.get("limit_version"),)][rid].add(wid)

    rules = {r for d in fired.values() for r in d}
    out: dict = {}
    for r in rules:
        rates, tot_fire, tot_waf, present = [], 0, 0, 0
        for srk, n in wafer_counts.items():
            if not n:
                continue
            f = len(fired.get(srk, {}).get(r, ()))
            rates.append(f / n)
            tot_fire += f
            tot_waf += n
            if f:
                present += 1
        n_sr = len(rates)
        out[r] = {
            "n_stream_regimes": n_sr,
            "overall_rate": tot_fire / tot_waf if tot_waf else 0.0,
            "mean_rate": sum(rates) / n_sr if n_sr else 0.0,
            "median_rate": _median(rates),
            "max_rate": max(rates) if rates else 0.0,
            "presence_pct": present / n_sr if n_sr else 0.0,
        }
    return out


def cofire_stats(rule_sets: list) -> dict:
    """룰 집합 목록 → 발화수·공발화쌍·단독·타룰 커버율.

    - fire_counts[r]  : r 이 발화한 이벤트 수
    - cofire[(a,b)]   : a·b 가 함께 터진 이벤트 수 (a≤b 정렬쌍)
    - unique[r]       : r **단독**(그 이벤트에 r 만) 발화 수 — 대체 불가 기여
    - covered[r]      : r 발화 중 **다른 룰도 같이** 터진 비율 — 높을수록 흡수됨(프루닝 후보)
    """
    fire: Counter = Counter()
    cofire: Counter = Counter()
    unique: Counter = Counter()
    for s in rule_sets:
        for r in s:
            fire[r] += 1
        if len(s) == 1:
            unique[next(iter(s))] += 1
        for a, b in combinations(sorted(s), 2):
            cofire[_pair(a, b)] += 1
    covered = {r: (n - unique.get(r, 0)) / n for r, n in fire.items() if n}
    return {"fire_counts": dict(fire), "cofire": dict(cofire),
            "unique": dict(unique), "covered": covered, "n_events": len(rule_sets)}


def _report_body(stats: dict, prune_covered_min: float, *, include_prune: bool,
                 h: str = "###", event_label: str = "발화 이벤트") -> list:
    """한 granularity 의 리포트 본문 라인(룰 요약표 + 조건부 매트릭스 + 선택 프루닝 후보)."""
    fire, cofire = stats["fire_counts"], stats["cofire"]
    unique, covered, n = stats["unique"], stats["covered"], stats["n_events"]
    rules = [r for r in _RULE_ORDER if r in fire]

    L = [f"{event_label} **{n:,}건** · 발화 룰 {len(rules)}종", ""]
    L += [f"{h} 룰별 발화·단독·타룰 커버율", "",
          "**타룰 커버율** = 그 룰이 터졌을 때 *다른 룰도 함께* 터진 비율(높을수록 고유 정보 적음). "
          "**단독** = 그 룰만 터진 이벤트(대체 불가 기여).", "",
          "| 룰 | 존 | 발화 | 단독 | 타룰 커버율 |", "| --- | --- | ---: | ---: | ---: |"]
    for r in rules:
        zone = "σ-존" if r in _SIGMA_ZONE_RULES else "σ-무관"
        L.append(f"| {r} | {zone} | {fire[r]:,} | {unique.get(r, 0):,} | {covered[r] * 100:.1f}% |")

    L += ["", f"{h} 공발화 매트릭스 — P(열 발화 | 행 발화) %", "",
          "행 룰이 터졌을 때 열 룰도 같이 터진 비율. 100% 에 가까우면 **행 룰은 열 룰에 흡수**된다.", "",
          "| ↓행\\열→ | " + " | ".join(rules) + " |",
          "| --- | " + " | ".join("---:" for _ in rules) + " |"]
    for ri in rules:
        cells = []
        for rj in rules:
            if ri == rj:
                cells.append("—")
            else:
                c = cofire.get(_pair(ri, rj), 0)
                cells.append(f"{100 * c / fire[ri]:.0f}" if fire[ri] else "0")
        L.append(f"| **{ri}** | " + " | ".join(cells) + " |")
    L += [""]

    if include_prune:
        L += [f"{h} T18 프루닝 후보 (타룰 커버율 높음 + 단독 적음)", "",
              f"기준: 타룰 커버율 ≥ {prune_covered_min * 100:.0f}% (끄면 그 이벤트를 다른 룰이 이미 잡음). "
              "**실제 프루닝은 T18에서 미탐 0(K1) 유지 확인 후 확정** — 여기선 후보만.", ""]
        cands = [r for r in sorted(rules, key=lambda x: (-covered[x], unique.get(x, 0)))
                 if covered[r] >= prune_covered_min]
        if cands:
            for r in cands:
                L.append(f"- **{r}** ({'σ-존' if r in _SIGMA_ZONE_RULES else 'σ-무관'}) — "
                         f"커버율 {covered[r] * 100:.1f}%, 단독 {unique.get(r, 0):,}건 → 유력")
        else:
            L.append("- (강한 후보 없음) — 커버율 기준 미달. T18은 낮은 커버율 룰부터 완만히 검증.")
        L += [""]
    return L


def build_report(stats: dict, *, title: str = "T11 — Nelson 룰 공발화 매트릭스",
                 meta: str | None = None, prune_covered_min: float = 0.9) -> str:
    """단일 granularity 공발화 리포트 (룰 요약 + 조건부 매트릭스 + T18 프루닝 후보)."""
    L = [f"# {title}", ""]
    if meta:
        L += [meta, ""]
    L += _report_body(stats, prune_covered_min, include_prune=True, h="##")
    return "\n".join(L)


def build_t11_report(same_wafer_stats: dict, regime_stats: dict, *,
                     meta: str | None = None, prune_covered_min: float = 0.9) -> str:
    """T11 합본 — ① same-wafer(카탈로그 정의) + ② stream-regime(T18 커버리지 관련) 두 관점."""
    L = ["# T11 — Nelson 룰 공발화 매트릭스", ""]
    if meta:
        L += [meta, ""]
    L += ["> **두 관점**: ① **same-wafer**(카탈로그 정의 — 같은 wafer 점에서 동시 발화) · "
          "② **stream-regime**(한 PM 사이클 내 같은 stream 을 함께 flag — T18 커버리지 관련). "
          "룰마다 창 길이가 달라(N1=1점·N7=15점) 같은 wafer 엔 잘 안 겹치므로, 프루닝 판단은 ②가 정본.",
          "", "---", "", "## ① Same-wafer 공발화 (카탈로그 정의)", ""]
    L += _report_body(same_wafer_stats, prune_covered_min, include_prune=False,
                      h="###", event_label="same-wafer 발화 이벤트")
    L += ["---", "", "## ② Stream-regime 공발화 (T18 프루닝 관련)", ""]
    L += _report_body(regime_stats, prune_covered_min, include_prune=False,
                      h="###", event_label="stream-regime 발화 이벤트")

    # ── ③ 종합 · T18 계획 (backbone 분석 — regime covered 포화라 단순 임계는 오해 소지) ──
    sw_fire, sw_cofire = same_wafer_stats["fire_counts"], same_wafer_stats["cofire"]
    rg_fire, rg_n = regime_stats["fire_counts"], regime_stats["n_events"]
    rg_unique = regime_stats["unique"]
    sw_max = max(((100 * sw_cofire.get(_pair(a, b), 0) / sw_fire[a], a, b)
                  for a in sw_fire for b in sw_fire if a != b), default=(0, "-", "-"))
    backbone = sorted(((r, 100 * c / rg_n) for r, c in rg_fire.items()), key=lambda x: -x[1])
    anchor = backbone[0] if backbone else ("-", 0)
    L += ["---", "", "## ③ 종합 · T18 계획", "",
          f"- **same-wafer**: 최대 겹침 **{sw_max[1]}→{sw_max[2]} {sw_max[0]:.0f}%** — 룰마다 창 길이가 "
          "달라(N1=1점·N7=15점) 서로 **다른 wafer 에서 발화**. 점 단위론 상호보완(겹침 낮음).",
          f"- **stream-regime**: 한 PM 사이클 안에선 거의 모든 flagged stream 이 다수 룰에 잡힘 "
          f"(covered ~100%). **{anchor[0]} 가 backbone** — {rg_fire.get(anchor[0], 0):,}/{rg_n:,}"
          f"({anchor[1]:.0f}%) stream-regime 에서 발화(단독 {rg_unique.get(anchor[0], 0)}건).", "",
          "**단일 룰 backbone 커버리지** (그 룰만 켜도 잡히는 stream-regime 비율 = fire/n):", "",
          "| 룰 | " + " | ".join(r for r, _ in backbone) + " |",
          "| --- | " + " | ".join("---:" for _ in backbone) + " |",
          "| 커버 % | " + " | ".join(f"{p:.0f}" for _, p in backbone) + " |", "",
          "**해석**: 커버리지 관점 프루닝 여지는 크나(regime 중복 심함), 각 룰은 **탐지 시점(latency)·"
          "심각도**가 달라 *커버리지 중복 ≠ 안전 프루닝*이다. regime covered 가 포화(대부분 100%)라 "
          "단순 임계로 후보를 못 가린다 → **T18 이 실측(미탐)으로 결정**.", "",
          "**T18 계획**:",
          f"1. `{anchor[0]}` backbone + σ-존 대표(`N1` spike) 유지 하에 나머지를 하나씩 끄며 "
          "**미탐 0(K1)·탐지 지연** 측정 (모드 B `active_rules` 필터).",
          "2. 발화 적고 늘 동반되는 룰(예: `N8`)부터 — 커버 손실 대비 노이즈 감소 큼.",
          "3. **실데이터 확인 전 확정 금지**(멘토 단서) — same-wafer 상호보완이라 섣부른 프루닝은 미탐 위험.", ""]
    return "\n".join(L)
