# -*- coding: utf-8 -*-
"""KB 데이터 정합성 체커 — 리뷰에서 걸렸던 위반을 자동 감시한다.

이번(2026-07-13) 리뷰에서 나온 실패 유형을 규칙으로 박아 재발을 막는다:
  A. deprecated 챔버(E14) 잔존         — SIM_CH_1~6만 허용
  B. recipe parameter_id 가 손잡이가 아님 — setpoint 역할 + 금지코드(C12) 아님
  C. recipe delta 상한/부호            — |delta_pct| ≤ D6(3%) · 음수 존재
  D. limit  delta 상한/부호            — |delta_pct| ≤ A2(5%) · 음수 존재
  E. 옛 스키마 필드 잔존               — chamber/rule_id/equipment (→ chamber_id)
  F. 튜닝 카드 손잡이 정합             — 손잡이 C코드는 setpoint·비금지, 압력=미확정
  G. 미정의 센서코드                   — sensor_mapping 에 없는 C코드 참조

읽기 전용. 위반 있으면 exit 1 (CI 게이트로 사용 가능).
사용: python check_kb_consistency.py
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SENSOR_MAP = HERE / "_shared" / "sensor_mapping.json"

D6_PCT, A2_PCT = 3.0, 5.0          # recipe / limit delta 상한 (params.yaml)
BANNED_AS_KNOB = {"C12"}           # 레짐 도장 — 손잡이 금지 (7/10 확정)
ACCEPTED_MEASURED_KNOBS = {"C41"}  # step_time: role=measured 이나 확정 손잡이(관측 2배 변경)
CCODE = re.compile(r"C\d+")


def bad_knob(code, smap):
    """손잡이로 쓰면 안 되는 C코드인가 — 금지코드거나, 확정 예외 아닌 측정센서."""
    if code in BANNED_AS_KNOB:
        return True
    measured = smap.get(code, {}).get("role") == "measured"
    return measured and code not in ACCEPTED_MEASURED_KNOBS

results = []  # (name, ok, detail)


def add(name, ok, detail=""):
    results.append((name, ok, detail))


def load_jsonl(p):
    return [json.loads(l) for l in p.open(encoding="utf-8") if l.strip()]


def live_jsonl():
    """_archive 제외, 컬렉션 폴더의 live *.jsonl 전부."""
    return [p for p in HERE.glob("*/*.jsonl") if "_archive" not in p.parts]


def main():
    smap = json.load(SENSOR_MAP.open(encoding="utf-8"))["sensors"]

    # ── A. deprecated 챔버 ──────────────────────────────────────────────
    bad_ch = {}
    for p in live_jsonl():
        for r in load_jsonl(p):
            ch = str(r.get("chamber_id") or r.get("chamber") or "")
            if "E14" in ch:
                bad_ch[p.name] = bad_ch.get(p.name, 0) + 1
    add("A. deprecated 챔버(E14) 없음", not bad_ch, str(bad_ch))

    # ── B/C. recipe 로그 ────────────────────────────────────────────────
    rcp_files = [p for p in HERE.glob("recipe_r2r_log/*.jsonl") if "_archive" not in p.parts]
    rcp = [r for p in rcp_files for r in load_jsonl(p)]
    bad_param = sorted({r.get("parameter_id") for r in rcp
                        if bad_knob(r.get("parameter_id", ""), smap)})
    add("B. recipe parameter_id = 유효 손잡이", not bad_param,
        f"위반 코드: {bad_param}")
    rd = [r["delta_pct"] for r in rcp if r.get("delta_pct") is not None]
    over = [d for d in rd if abs(d) > D6_PCT + 1e-9]
    add("C. recipe |delta| ≤ 3% · 음수존재",
        rd and not over and any(d < 0 for d in rd),
        f"초과 {len(over)}건 · 음수 {sum(d<0 for d in rd)}건 · 범위 {min(rd):.1f}~{max(rd):.1f}" if rd else "데이터 없음")

    # ── D. limit 로그 ───────────────────────────────────────────────────
    lim_files = [p for p in HERE.glob("limit_change_log/*.jsonl") if "_archive" not in p.parts]
    lim = [r for p in lim_files for r in load_jsonl(p)]
    ld = [r["delta_pct"] for r in lim if r.get("delta_pct") is not None]
    lover = [d for d in ld if abs(d) > A2_PCT + 1e-9]
    add("D. limit |delta| ≤ 5% · 음수존재",
        ld and not lover and any(d < 0 for d in ld),
        f"초과 {len(lover)}건 · 음수 {sum(d<0 for d in ld)}건 · 범위 {min(ld):.1f}~{max(ld):.1f}" if ld else "데이터 없음")

    # ── E. 옛 스키마 필드 ───────────────────────────────────────────────
    OLD_FIELDS = {"chamber", "rule_id"}   # equipment 는 knowledge 컬렉션서 정상 필드 → 제외
    dirty = {}
    for p in live_jsonl():
        rows = load_jsonl(p)
        if rows:
            hit = OLD_FIELDS & set(rows[0].keys())
            if hit:
                dirty[p.name] = sorted(hit)
    add("E. 옛 스키마 필드(chamber/rule_id) 없음", not dirty, str(dirty))

    # ── F. 튜닝 카드 손잡이 ─────────────────────────────────────────────
    cards = json.load((HERE / "process_knowledge" / "tuning_axis_cards_raw.json").open(encoding="utf-8"))
    # 허용 마커 = C코드가 아닌 정당한 손잡이명·미확정 표기.
    #   'temp_target'  : 목표 지정형 손잡이(BL8, 2026-07-26 개통). 온도 setpoint 컬럼이 수집 밖이라
    #                    대응 C코드가 없다 — 코드측 화이트리스트 `recipe._NAMED_KNOBS` 와 같은 값.
    #   '미확정'        : 압력 축(레시피 정의서 미입수) 정직 표기.
    #   '에스컬레이션'   : 손잡이 C코드는 아는데 **얼마나 돌릴지를 못 재는** 축(2026-08-04 W18).
    #                    D11 스코프 축소(PM 승인 2026-07-30) — 앵커 1개에서 손잡이 4개가 동시
    #                    이동해 축별 귀속이 원리적으로 불가. '미확정'(손잡이가 뭔지 모름)과는
    #                    다른 상태라 마커를 나눈다. 정본 = config/recipe_knob_map.yaml
    #                    status:escalate_only (power·gas_b·time·gas_main).
    #                    ⚠️ 이 마커는 C코드를 포함하지 않아야 한다 — recipe.allowed_knobs 가
    #                    C코드 패턴을 뽑으므로, 코드가 섞이면 화이트리스트에 되살아난다.
    #   ⚠️ 옛 이름 'temp_setpoint' 는 폐기(2026-07-24 e40bebe) — 되살아나면 아래 else 가 잡는다.
    ALLOW_MARKERS = {"미확정", "temp_target", "에스컬레이션"}
    card_bad, pressure_ok = [], False
    for c in cards:
        kp = c["knob_param"]
        vals = kp if isinstance(kp, list) else [kp]
        if c.get("shap_axis") == "압력":
            pressure_ok = (kp == "미확정")
        for v in vals:
            if v in ALLOW_MARKERS:
                continue
            codes = CCODE.findall(v)
            # C코드도 아니고 허용 마커도 아니면 위반. 이 분기가 없으면 옛 이름('temp_setpoint')·
            # 오타('temp_targt')가 **검사 대상에서 빠져 조용히 통과**한다 — 런타임 손잡이 가드
            # (`recipe.allowed_knobs`, 정확 일치 화이트리스트)와 판정이 어긋나는 구멍이었다.
            if not codes:
                card_bad.append(f"{c.get('shap_axis')}:{v}(C코드도 허용 마커도 아님)")
                continue
            for code in codes:
                if bad_knob(code, smap):
                    card_bad.append(f"{c.get('shap_axis')}:{v}({code})")
    add("F. 튜닝카드 손잡이 = setpoint·비금지", not card_bad, f"위반: {card_bad}")
    add("F2. 압력 축 knob = '미확정'", pressure_ok)

    # ── G. 미정의 센서코드 ──────────────────────────────────────────────
    unknown = set()
    for r in rcp:
        s = (r.get("shap_basis") or {}).get("top_sensor")
        if s and s not in smap:
            unknown.add(s)
    for r in lim:
        s = r.get("sensor_id")
        if s and s not in smap:
            unknown.add(s)
    add("G. 미정의 센서코드 없음", not unknown, f"미정의: {sorted(unknown)}")

    # ── 리포트 ──────────────────────────────────────────────────────────
    print("=" * 60)
    print("KB 데이터 정합성 체크")
    print("=" * 60)
    fails = 0
    for name, ok, detail in results:
        mark = "✅ PASS" if ok else "❌ FAIL"
        print(f"{mark}  {name}")
        if not ok and detail:
            print(f"         └ {detail}")
        fails += not ok
    print("-" * 60)
    print(f"{len(results) - fails}/{len(results)} 통과" + (" — 전부 OK" if not fails else f" · ❌ {fails}건 위반"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
