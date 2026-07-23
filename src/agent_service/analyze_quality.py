# -*- coding: utf-8 -*-
"""근거의 질(③) · 오답 방향(②) **사후 분석기** — 저장본 재계산 (LLM 재호출 없음).

eval_supervisor.py 가 남긴 supervisor_results_<tag>.jsonl 을 읽어, 지금까지 **손으로 세던**
지표 두 축을 코드로 재현한다. EC2·LLM 을 부르지 않으므로 쿼터 0 이어도 언제든 돈다.

두 축 (시작메모 §4):
    ② 오답의 방향  — 틀렸을 때 **어디로** 틀렸나 (되돌릴 수 있는 쪽인가)
    ③ 근거의 질    — **맞아도** 제대로 맞았나 (정답 옵션이 확신 1위였나·카드는 있었나)

⚠️ 이건 계약/빌드 도구가 아니라 **실험 계측**이다. eval_supervisor.py 의 채점(①)을
건드리지 않는다(그 하네스는 CI 게이트라 안전해야 함). 검증되면 score() 에 접거나
멘토 확인(②는 "🔷 멘토 확인 후 구현" 상태) 후 정식 편입한다.

사용:
    python -m src.agent_service.analyze_quality --tag round8
    python -m src.agent_service.analyze_quality --path notes/eval/supervisor_results_round8.jsonl

정합 검증(2026-07-23): R8 손측정 = 정답옵션 conf 1위 아님 10/22 · 카드0장 0/22 · manual 매뉴얼근거 21/22.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Optional

SERVICE_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(SERVICE_ROOT.parents[1]))

from src.agent_service.app.schemas.report import VERDICT_TO_OPTION  # noqa: E402

# --- ② 가역성 매핑 (verdict → 되돌림 가능성) ------------------------------------
# 비용 순위가 아니라 "되돌릴 수 있는가" 한 축이다(시작메모 §4-②). 이름 주의: 위험도 아님.
#   불가역 = 정비(챔버가 물리적으로 바뀜)          → equipment_fault
#   가역   = recipe ±3% · 관리선 0.5σ (되돌릴 수 있음) → process_shift · baseline_aging
#   무개입 = 이관(사람에게 넘김, 아무것도 안 바꿈)   → escalate
REVERSIBILITY: dict[str, str] = {
    "equipment_fault": "불가역",
    "process_shift": "가역",
    "baseline_aging": "가역",
    "escalate": "무개입",
}
REV_ORDER = ("불가역", "가역", "무개입")

# ③ manual 근거의 비변별성 근사 탐지: 매뉴얼 존재 자체를 근거로 든 [KB] 라인.
#   "뭘 찾아도 항상 뭔가 찾아준다"(§4) — 완벽 탐지가 아니라 근사. 판정 규칙은 멘토/후속에서 확정.
_KB_TAG = "[KB"


def results_path(tag: Optional[str], path: Optional[str]) -> Path:
    """--path 우선, 없으면 --tag 로 supervisor_results_<tag>.jsonl 를 조립."""
    if path:
        p = Path(path)
        return p if p.is_absolute() else SERVICE_ROOT.parents[1] / p
    name = f"supervisor_results_{tag}.jsonl" if tag else "supervisor_results.jsonl"
    return SERVICE_ROOT / "notes" / "eval" / name


def load(path: Path) -> list[dict[str, Any]]:
    """jsonl 로드 — 깨진 줄은 스킵(6-2 정신)."""
    if not path.exists():
        raise SystemExit(f"결과 파일 없음: {path}")
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def _scored(records: list[dict]) -> list[dict]:
    """채점 대상 = 정답 있음 · 게이트 통과 · 판정 존재 (eval_supervisor.score 와 동일 정의)."""
    return [r for r in records
            if r.get("sup_verdict_answer") and not r.get("is_gated") and "sup_verdict_predict" in r]


def _conf_by_option(rec: dict) -> dict[str, float]:
    """tool_reports → {option_type: confidence}. 사후 분석의 핵심 원자재."""
    return {t["option_type"]: t.get("confidence", 0.0) for t in rec.get("tool_reports", [])}


# --- ③ 근거의 질 (맞은 건 = hit 기준) --------------------------------------------
def evidence_quality(scored: list[dict]) -> None:
    hits = [r for r in scored if r["sup_verdict_predict"] == r["sup_verdict_answer"]]
    n = len(hits)
    print("\n" + "=" * 72)
    print(f"③ 근거의 질 — '맞아도 제대로 맞았나' (정답/hit {n}건 기준)")
    print("=" * 72)
    if not n:
        print("  hit 0건 — 계산 대상 없음")
        return

    # A. 정답 옵션이 confidence 1위가 아니었나 (escalate 는 대응 옵션이 없어 제외)
    a_hits = [r for r in hits if VERDICT_TO_OPTION.get(r["sup_verdict_answer"]) is not None]
    a_not_top = []
    for r in a_hits:
        confs = _conf_by_option(r)
        ans_opt = VERDICT_TO_OPTION[r["sup_verdict_answer"]]
        if not confs or ans_opt not in confs:
            continue
        if confs[ans_opt] < max(confs.values()):  # 동점은 1위로 본다(관대)
            a_not_top.append(r)
    print(f"\n  A. 정답 옵션이 confidence 1위 아님 : {len(a_not_top)}/{len(a_hits)}  "
          f"← '맞혔지만 확신은 딴 데'")
    for r in a_not_top:
        confs = _conf_by_option(r)
        ans_opt = VERDICT_TO_OPTION[r["sup_verdict_answer"]]
        top = max(confs, key=confs.get)
        print(f"       {r['alert_id']}: 정답옵션 {ans_opt}={confs[ans_opt]:.2f} < "
              f"{top}={confs[top]:.2f}")

    # B. 카드 0장으로 맞힘 (근거 없이 정답 — 운·과적합 의심)
    b_zero = [r for r in hits if r.get("tool_cards_n", 0) == 0]
    print(f"\n  B. 근거카드 0장으로 맞힘        : {len(b_zero)}/{n}  ← 0 이어야 건강")
    for r in b_zero:
        print(f"       {r['alert_id']} ({r['sup_verdict_answer']})")

    # C. manual 근거가 '매뉴얼 존재'뿐 (비변별 근거 — 근사 탐지)
    c_hollow = [r for r in hits
                if any(t["option_type"] == "manual_option" and _KB_TAG in (t.get("rationale") or "")
                       for t in r.get("tool_reports", []))]
    print(f"\n  C. manual 리포트가 [KB] 매뉴얼-존재 근거 사용 : {len(c_hollow)}/{n}  "
          f"(≈ 근사 — 변별력 0 신호)")
    print("     ⚠️ 정규식 근사다. '매뉴얼에 항목이 있다'는 것 자체는 근거가 아님(§4) — "
          "판정 규칙 확정은 멘토/후속.")


# --- ② 오답의 방향 (틀린 건 기준) ------------------------------------------------
def error_direction(scored: list[dict]) -> None:
    wrong = [r for r in scored if r["sup_verdict_predict"] != r["sup_verdict_answer"]]
    print("\n" + "=" * 72)
    print(f"② 오답의 방향 — '틀렸을 때 어디로' (오답 {len(wrong)}건 기준)")
    print("  🔷 멘토 확인 대기 축 — 계산은 근거 확보용, 프레임 확정은 멘토")
    print("=" * 72)
    if not wrong:
        print("  오답 0건")
        return

    # 가역성 혼동행렬 (행=정답의 가역성, 열=판정의 가역성)
    matrix: dict[str, Counter] = {k: Counter() for k in REV_ORDER}
    for r in wrong:
        a = REVERSIBILITY.get(r["sup_verdict_answer"])
        p = REVERSIBILITY.get(r["sup_verdict_predict"])
        if a and p:
            matrix[a][p] += 1
    w = 6
    print("\n  가역성 혼동행렬 (행=정답, 열=판정)")
    print("  " + " " * w + "".join(f"{c:>8}" for c in REV_ORDER))
    for a in REV_ORDER:
        row = "".join(f"{matrix[a][p] or '·':>8}" for p in REV_ORDER)
        print(f"  {a:<{w}}{row}")

    # 헤드라인: 불가역 오답 = 되돌릴 수 있는(또는 무개입) 사안을 불가역(정비)으로 오판
    irrev = [r for r in wrong
             if REVERSIBILITY.get(r["sup_verdict_predict"]) == "불가역"
             and REVERSIBILITY.get(r["sup_verdict_answer"]) != "불가역"]
    print(f"\n  🔴 불가역 오답 : {len(irrev)}/{len(wrong)}  "
          f"← 되돌릴 수 있는/이관할 사안을 '정비'로 오판 (제일 비싼 실수)")
    for r in irrev:
        print(f"       {r['alert_id']}: 정답={r['sup_verdict_answer']}"
              f"({REVERSIBILITY.get(r['sup_verdict_answer'])}) → "
              f"판정={r['sup_verdict_predict']}(불가역)")

    # 반대 방향: 무개입(이관)해야 하는데 개입 (놓친 에스컬레이션)
    missed_esc = [r for r in wrong
                  if REVERSIBILITY.get(r["sup_verdict_answer"]) == "무개입"
                  and REVERSIBILITY.get(r["sup_verdict_predict"]) != "무개입"]
    print(f"  🟡 무개입 놓침 : {len(missed_esc)}/{len(wrong)}  "
          f"← 이관했어야 하는데 스스로 조치 판정")


def main() -> int:
    ap = argparse.ArgumentParser(description="근거의 질(③)·오답 방향(②) 사후 분석기")
    ap.add_argument("--tag", type=str, help="라운드 라벨 (supervisor_results_<tag>.jsonl)")
    ap.add_argument("--path", type=str, help="결과 jsonl 직접 지정 (--tag 보다 우선)")
    args = ap.parse_args()

    path = results_path(args.tag, args.path)
    records = load(path)
    scored = _scored(records)
    hits = sum(1 for r in scored if r["sup_verdict_predict"] == r["sup_verdict_answer"])
    print(f"\n분석 대상: {path.name}")
    print(f"전체 {len(records)}건 · 채점 {len(scored)}건 · 정답 {hits}건 "
          f"({hits / len(scored) * 100:.1f}%)" if scored else "채점 대상 0건")

    evidence_quality(scored)
    error_direction(scored)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
