# =============================================================================
# lattice.py   —  G1 도달 격자(점수 공간 구조) 분석          [Step 6 · B]
# =============================================================================
# 스펙: 카탈로그 v1 §3-6 G1(★★) · 실행계획 B_v1 §4 B0.
#
# [무엇을 하나]
#   v0 배점으로 **도달 가능한 점수 조합을 전수 열거**하고, 게이트(31) 위/아래로
#   갈리는 구조를 분석한다. **데이터 불요 — 순수 계산.**
#
# [왜 필요한가]
#   설계 §6은 31의 근거를 *"'축 1개 + α'(최대 ~25)와 '축 2개 수렴'(최소 ~30대)의
#   분리선"* 이라 적었다. 그런데 배점표 자체가 "이해용 가안 v0"이므로, **31은 가안
#   위에 얹힌 가안**이다. 이 스크립트는 그 분리가 **의도된 설계인지, 배점 눈금
#   (5·10·15·20·30)이 만든 우연인지**를 판단할 재료를 만든다.
#
# [핵심 질문 4개]
#   Q1. 정확히 30점(1점 차 탈락)인 조합은 무엇인가 — 축 2~3개 수렴이 탈락하는가?
#   Q2. 31 인근이 사역(희박)인가, 밀집인가 — 배점이 흔들리면 판정이 뒤집히는가?
#   Q3. 단독 축으로 게이트에 닿는가 — "수렴 요구" 전제가 성립하는가?
#   Q4. 게이트를 넘는 최소 물리 시나리오는 무엇인가?
#
# [규칙]
#   - 배점은 **params.yaml 경유**(`ContextScoreConfig.load()`) — 하드코딩 금지(6-1).
#   - 격자는 **분석 도구**다. 산식의 정본은 `context_score.py`·`combine.py`이며
#     여기서는 그 결과를 재현만 한다(로직 분기 시 정본 우선).
# =============================================================================
from __future__ import annotations

import argparse
import collections
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from src.common.context_score.config import ContextScoreConfig

# --- 격자 해상도 --------------------------------------------------------------
# e3(위반 크기) = size_per_sigma × 초과σ 로 **연속값**이라 전수 열거가 불가능하다.
#   0~3σ 를 1σ 단위로 이산화한다. 근거:
#     ⓐ N1 은 3σ 밴드 **밖**에서 발화하므로 초과σ 는 0 부터 시작한다(밴드 경계 = 0σ 초과).
#     ⓑ 3σ 초과(= 관리선 폭의 두 배 지점)면 이미 극단이라, 그 위는 게이트 판정에
#        영향이 없다(어차피 통과).
#   ⚠️ **SPC 축만 구조적으로 상한이 없다** — e3 가 연속이라 이론상 무한대. 다른 두 축
#      (TTTM·AE)은 밴드 배점이라 최대값이 고정이다. 이 **비대칭**이 Q3 해석의 전제다.
_EXCEED_SIGMA_GRID = (0.0, 1.0, 2.0, 3.0)

# 게이트 인근 히스토그램 표시 범위(±) — 사역 판정용 관찰 창.
_GATE_WINDOW = 5


@dataclass(frozen=True)
class Combo:
    """도달 가능한 점수 조합 1건 — element 값과 산출 점수."""

    e1: float           # 룰 기본점(대표 룰 1개 — 축 내 max)
    e3: float           # 위반 크기(초과σ × size_per_sigma)
    e4: float           # TTTM 밴드 가점
    e5: float           # reference_suspect 감점(음수로 보관)
    e6: float           # AE anomaly 밴드
    e7: float           # AE drift 밴드
    is_transient: bool  # m1 과도 할인 적용 여부

    @property
    def spc(self) -> float:
        """SPC 축(A1) = e1 + e3. e2(지속성)는 v0 미사용(스펙 결정1)."""
        return self.e1 + self.e3

    @property
    def tttm(self) -> float:
        """TTTM 축(A2) = e4 − e5 의 net. **음수 허용** — 참조 오염이 총점을 끌어내린다."""
        return self.e4 + self.e5          # e5 는 음수로 보관

    @property
    def ae(self) -> float:
        """AE 축(A3) = max(e6, e7). 단일 ae_raw 파생이라 합산 금지(이중계상 +72% 실측)."""
        return max(self.e6, self.e7)

    @property
    def active_axes(self) -> int:
        """기여가 **양수**인 축 수. TTTM net 이 음수/0 이면 미계상(수렴 판정 기준)."""
        return sum(1 for v in (self.spc, self.tttm, self.ae) if v > 0)

    def score(self, cfg: ContextScoreConfig) -> float:
        """최종 점수 — orchestrator 와 동일 순서(할인 → 합산 → clip)."""
        raw = self.spc + self.tttm + self.ae
        if self.is_transient:                      # m1: 전 축 × discount (combine 前·D-3)
            raw *= cfg.transient_discount
        return max(cfg.clip_min, min(cfg.clip_max, raw))


def _element_grids(cfg: ContextScoreConfig) -> dict:
    """params 값에서 element별 도달 가능 값 집합을 만든다(하드코딩 금지).

    e1 은 `rule_base` 의 **고유값**만 쓴다 — 룰이 8종이어도 배점은 3종(10·12·15)이라
    격자 크기를 줄이면서 도달 가능 점수 집합은 동일하다(축 내 max 라 대표 1개만 기여).
    """
    return {
        "e1": [0.0] + sorted({float(v) for v in cfg.rule_base.values()}),
        "e3": [cfg.size_per_sigma * s for s in _EXCEED_SIGMA_GRID],
        "e4": [0.0, cfg.tttm_warning_pts, cfg.tttm_critical_pts],
        "e5": [0.0, -cfg.reference_suspect_penalty],
        "e6": [0.0] + [float(p) for p in cfg.ae_band_pts],
        "e7": [0.0, cfg.ae_pts_drift_lo, cfg.ae_pts_drift_hi],
    }


def enumerate_combos(cfg: ContextScoreConfig, include_transient: bool = True) -> list:
    """도달 가능한 조합 전수 열거.

    **제약 1개**: 위반이 없으면(e1=0) e3 도 0 이다 — 위반 dict 가 있어야 크기를 잰다.
    이 제약을 안 걸면 "위반 없는데 초과σ 만 있는" 물리적으로 불가능한 조합이 섞인다.
    """
    g = _element_grids(cfg)
    out = []
    for e1 in g["e1"]:
        for e3 in (g["e3"] if e1 > 0 else [0.0]):
            for e4 in g["e4"]:
                for e5 in g["e5"]:
                    for e6 in g["e6"]:
                        for e7 in g["e7"]:
                            for tr in ((False, True) if include_transient else (False,)):
                                out.append(Combo(e1, e3, e4, e5, e6, e7, tr))
    return out


def gate_split(combos: list, cfg: ContextScoreConfig, gate: float) -> dict:
    """게이트 위/아래 분리 요약."""
    passed = [c for c in combos if c.score(cfg) >= gate]
    return {"total": len(combos), "passed": len(passed), "failed": len(combos) - len(passed)}


def near_gate_histogram(combos: list, cfg: ContextScoreConfig, gate: float,
                        window: int = _GATE_WINDOW) -> dict:
    """게이트 ±window 구간의 점수별 조합 수 — **사역(dead zone) 판정용**.

    희박하면 배점이 흔들려도 판정이 안 바뀐다(강건). 밀집하면 1~2점 변화로 대량
    역전이 일어난다(취약) → 임계를 밀도 최저점으로 옮기는 것이 정석(G3 연계).
    """
    c = collections.Counter(round(x.score(cfg)) for x in combos
                            if gate - window <= x.score(cfg) <= gate + window)
    return dict(sorted(c.items()))


def just_below_gate(combos: list, cfg: ContextScoreConfig, gate: float,
                    min_axes: int = 2, transient: bool = False) -> list:
    """게이트 **바로 아래**(가장 큰 미달 점수)에서 축 min_axes 개 이상인 조합.

    "축 2~3개가 수렴했는데 탈락"이 곧 Q1 이다. 축 조합(spc·tttm·ae)이 같으면
    element 구성이 달라도 같은 사건이므로 **dedup** 한다.
    """
    below = [c for c in combos if c.is_transient == transient and c.score(cfg) < gate]
    if not below:
        return []
    edge = max(c.score(cfg) for c in below)
    seen, out = set(), []
    for c in sorted(below, key=lambda x: (-x.active_axes, x.spc)):
        if c.score(cfg) != edge or c.active_axes < min_axes:
            continue
        key = (c.spc, c.tttm, c.ae)
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


def solo_axis_reach(combos: list, cfg: ContextScoreConfig, transient: bool = False) -> dict:
    """축 **하나만** 양수일 때의 최대 도달 점수 — Q3("수렴 요구" 전제 검증).

    ⚠️ SPC 는 e3 가 연속이라 격자 상한(`_EXCEED_SIGMA_GRID` 최대)에 종속된다.
    "SPC 단독 최대"는 **격자 한계값**이지 구조적 상한이 아니다(모듈 주석 참조).
    """
    out = {}
    for name, get in (("SPC", lambda c: c.spc), ("TTTM", lambda c: c.tttm),
                      ("AE", lambda c: c.ae)):
        solo = [c for c in combos
                if c.is_transient == transient and c.active_axes == 1 and get(c) > 0]
        out[name] = max((c.score(cfg) for c in solo), default=0.0)
    return out


def reachable_scores(combos: list, cfg: ContextScoreConfig, transient: bool = False,
                     lo: float = 0.0, hi: float = 100.0) -> list:
    """[lo, hi] 구간에서 **실제로 도달 가능한** 점수값 목록(오름차순).

    배점이 이산이라 점수 공간에 **구멍**이 생긴다. 게이트가 그 구멍에 놓이면
    임계값의 **실효**가 명목값과 달라진다(예: 31 이 도달 불가면 실효는 `≥ 다음 도달값`).
    """
    return sorted({c.score(cfg) for c in combos
                   if c.is_transient == transient and lo <= c.score(cfg) <= hi})


def effective_gate(combos: list, cfg: ContextScoreConfig, gate: float,
                   transient: bool = False) -> Optional[float]:
    """명목 게이트의 **실효값** — gate 이상인 최소 도달 점수. 없으면 None.

    `effective != gate` 이면 그 임계는 **점수 공간의 구멍 위에 놓여 있다**는 뜻이다.
    """
    above = [s for s in reachable_scores(combos, cfg, transient) if s >= gate]
    return above[0] if above else None


def minimal_passing(combos: list, cfg: ContextScoreConfig, gate: float,
                    transient: bool = False) -> list:
    """게이트를 넘는 **최소 조합**들 — Q4(게이트의 물리적 의미).

    통과분 중 최저 점수대의 축 조합을 dedup 해 반환한다.
    """
    ok = [c for c in combos if c.is_transient == transient and c.score(cfg) >= gate]
    if not ok:
        return []
    lo = min(c.score(cfg) for c in ok)
    seen, out = set(), []
    for c in sorted(ok, key=lambda x: (x.score(cfg), -x.active_axes)):
        if c.score(cfg) != lo:
            continue
        key = (c.spc, c.tttm, c.ae)
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


# --- 리포트 ------------------------------------------------------------------

def _fmt_combo(c: Combo) -> str:
    """축 구성 한 줄 표기."""
    return f"SPC {c.spc:>5.0f} · TTTM {c.tttm:>5.0f} · AE {c.ae:>5.0f}  (축 {c.active_axes}개)"


def build_report(cfg: ContextScoreConfig, gate: float) -> str:
    """G1 분석 결과를 마크다운으로. 판단 문단은 사람이 채운다(수치만 제공)."""
    combos = enumerate_combos(cfg)
    normal = [c for c in combos if not c.is_transient]
    split = gate_split(combos, cfg, gate)
    hist = near_gate_histogram(combos, cfg, gate)
    edge = just_below_gate(combos, cfg, gate)
    solo = solo_axis_reach(combos, cfg)
    minimal = minimal_passing(combos, cfg, gate)
    scores = sorted({c.score(cfg) for c in combos})

    L = [f"# G1 도달 격자 분석 (게이트 {gate:g})", ""]
    # 배점 스탬프 — **이 리포트가 어떤 config 로 만들어졌는지 문서가 스스로 밝힌다.**
    #   산출물이 전제를 안 적으면 나중에 "이 표가 어느 배점 기준이지?" 를 알 수 없고,
    #   그 혼동이 실제로 사고를 냈다(2026-08-08: e4/e5 가 이미 0 인데 15/30 으로 오판).
    L += ["| 배점 전제 (이 리포트 생성 시점 `params.yaml`) | 값 |", "| --- | ---: |",
          f"| e4 TTTM warning / critical | {cfg.tttm_warning_pts:g} / {cfg.tttm_critical_pts:g} |",
          f"| e5 reference_suspect 감점 | {cfg.reference_suspect_penalty:g} |",
          f"| e1 rule_base (N1/N3) | {cfg.rule_base.get('N1', 0):g} / {cfg.rule_base.get('N3', 0):g} |",
          f"| e3 size_per_sigma | {cfg.size_per_sigma:g} |",
          f"| m1 과도 할인 | ×{cfg.transient_discount:g} |",
          f"| 게이트 (`spc.context_score_agent_min`) | {gate:g} |", ""]
    L += ["| 항목 | 값 |", "| --- | --- |",
          f"| 조합 수 | {split['total']:,} (정상 {len(normal):,} + 과도 {len(normal):,}) |",
          f"| 도달 가능 점수 | {len(scores)}종 |",
          f"| 게이트 통과 / 미달 | {split['passed']:,} / {split['failed']:,} |", ""]

    # Q0 — 임계가 도달 가능한 값인가(구멍 위에 놓였는가). 다른 모든 해석의 전제.
    eff_n = effective_gate(combos, cfg, gate, transient=False)
    eff_t = effective_gate(combos, cfg, gate, transient=True)
    near_n = reachable_scores(combos, cfg, False, gate - _GATE_WINDOW, gate + _GATE_WINDOW)
    # `effective_gate` 는 gate 이상 도달 점수가 **하나도 없으면 None** 을 낸다(정당한 반환).
    #   그건 "임계가 구멍 위" 보다 심한 상태 — **어떤 조합으로도 게이트를 못 넘는다** = 그 구간은
    #   사실상 영구 침묵이다. 포맷에서 터뜨리지 말고(구 코드는 `{None:g}` 로 TypeError) 그 사실을
    #   표에 드러낸다. (실측 2026-08-08: e4/e5 를 0 으로 두자 과도 구간이 도달 불가가 됐다)
    def _fmt(v):
        return f"{v:g}" if v is not None else "**도달 불가**"

    def _mark(v):
        if v is None:
            return "❌ **어떤 조합으로도 미달**"
        return "✅" if v == gate else "❌ **구멍 위**"

    L += ["## Q0. 임계의 실효값 — 도달 가능한 점수인가", "",
          "| 구간 | 명목 게이트 | **실효 게이트** | 일치 |", "| --- | ---: | ---: | --- |",
          f"| 정상 | {gate:g} | {_fmt(eff_n)} | {_mark(eff_n)} |",
          f"| 과도(×{cfg.transient_discount:g}) | {gate:g} | {_fmt(eff_t)} | {_mark(eff_t)} |", "",
          f"정상 구간 도달 점수({gate - _GATE_WINDOW:g}~{gate + _GATE_WINDOW:g}): "
          f"`{'` · `'.join(f'{s:g}' for s in near_n)}`", ""]
    if eff_n != gate:
        L += [f"> ⚠️ **명목 {gate:g} 은 정상 구간에서 도달 불가**하다. 실효는 `≥ {eff_n:g}`.",
              "> 배점이 이산(5·10·12·15·20·30)이라 점수 공간에 구멍이 있고, 임계가 그 위에 놓였다.",
              "> 즉 **31 이라는 숫자를 방어할 근거가 배점 눈금에는 없다** — 30 과 32 사이 어디에",
              "> 두어도 동일하게 동작한다. 이는 '31 = 축1개와 축2개의 분리선'(설계 §6)이라는",
              "> 서술이 **가안 배점 위에서만 성립**함을 보여준다.", ""]

    L += [f"## Q2. 게이트 ±{_GATE_WINDOW} 밀도 (사역 판정)", "",
          "| 점수 | 조합 수 | |", "| ---: | ---: | --- |"]
    for k, v in hist.items():
        mark = " ← **게이트**" if k == round(gate) else ""
        L.append(f"| {k} | {v} | {'█' * max(1, v // 8)}{mark} |")
    L += ["", "> 밀집 = 배점 1~2점 변화로 대량 역전(취약). 희박 = 강건.", ""]

    L += ["## Q1. 게이트 바로 아래 — 축 2개 이상 수렴인데 탈락", ""]
    if edge:
        L.append(f"미달 최고점 **{edge[0].score(cfg):g}점** 조합 (축 구성 dedup):")
        L += ["", "```"] + [f"  {_fmt_combo(c)}" for c in edge] + ["```", ""]
    else:
        L += ["해당 없음.", ""]

    L += ["## Q3. 단독 축 도달성", "", "| 축 | 단독 최대 | 게이트 |", "| --- | ---: | --- |"]
    for k, v in solo.items():
        L.append(f"| {k} | {v:g} | {'통과' if v >= gate else '**미달**'} |")
    L += ["", "> ⚠️ SPC 단독 최대는 e3 격자 상한(3σ)에 종속 — **구조적 상한이 아니다**.",
          "> TTTM·AE 는 밴드 배점이라 최대값이 고정. **이 비대칭이 해석의 전제**.", ""]

    L += ["## Q4. 게이트를 넘는 최소 조합", ""]
    if minimal:
        L.append(f"최소 통과점 **{minimal[0].score(cfg):g}점**:")
        L += ["", "```"] + [f"  {_fmt_combo(c)}" for c in minimal] + ["```", ""]

    L += ["## 판단 (작성 필요)", "",
          "> ⚠️ **이 섹션은 수기 작성분이다.** 기존 산출물을 재생성하면 여기가 덮어써진다 —",
          "> **`results/lattice_v0.md` 의 판단 섹션을 먼저 보존한 뒤 병합**할 것.", "",
          "- [ ] **Q0** 임계가 구멍 위라면, 명목값을 실효값으로 정정할 것인가?",
          "- [ ] 단독 축 미달은 **의도(수렴 요구)**인가, 눈금의 우연인가?",
          "- [ ] 축 2~3개 수렴 탈락은 설계 논리와 모순되는가?",
          "- [ ] 게이트 인근 밀집이면 임계를 밀도 최저점으로 옮길 것인가?",
          "- [ ] SPC 단독 무한 도달(e3 연속)이 다른 축과의 형평에 문제가 되는가?", ""]
    return "\n".join(L)


def main() -> None:
    """CLI — params.yaml 실값으로 격자를 만들어 리포트를 출력/저장한다."""
    p = argparse.ArgumentParser(description="G1 도달 격자 분석 (Step 6)")
    p.add_argument("--gate", type=float, default=None,
                   help="게이트 임계. 미지정 시 params spc.context_score_agent_min")
    p.add_argument("--out", type=Path, default=None, help="마크다운 저장 경로")
    args = p.parse_args()

    # Windows 콘솔·리다이렉트는 기본 cp949 라 '—' 하나에 UnicodeEncodeError 로 죽는다.
    # (`--out` 저장은 utf-8 이라 멀쩡한데 마지막 print 만 터져서 exit=1 로 보인다.)
    try:
        sys.stdout.reconfigure(encoding="utf-8")     # type: ignore[union-attr]
    except (AttributeError, OSError):                # 비-TextIO stdout 은 건너뛴다
        pass

    cfg = ContextScoreConfig.load()
    gate = args.gate if args.gate is not None else _load_gate()
    report = build_report(cfg, gate)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report, encoding="utf-8")
    print(report)                                   # noqa: T201 — CLI 리포트(사람이 읽는 산출물)


def _load_gate(path: Optional[Path] = None) -> float:
    """params `spc.context_score_agent_min` — 게이트 정본(B7). 하드코딩 금지(6-1)."""
    import yaml

    from src.common.config_util import _key, _section

    cfg_path = path or ContextScoreConfig.load.__defaults__[0]
    with open(cfg_path, encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    spc = _section(raw, "spc", cfg_path)
    return float(_key(spc, "context_score_agent_min", "spc", cfg_path))


if __name__ == "__main__":
    main()
