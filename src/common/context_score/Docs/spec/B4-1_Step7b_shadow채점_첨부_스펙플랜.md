# B4-1 Step 7b — `needs_approval`에 shadow 채점 첨부 · 스펙 / 플랜

| 항목 | 내용 |
|---|---|
| **태스크** | 정기 리캘리 `needs_approval` 건에 **오탐 감소율 채점**(`evaluate_shadow`)을 붙여 `limit_corrections`에 기록 |
| **성격** | Step 7 위에 얹는 **부가 배선**. 순수 코어 `evaluate_shadow`는 B5-1b 완료 |
| **선행** | **Step 7 라이브 관통 확인 후 착수** — Step 7이 실제로 도는 게 확인된 뒤가 순서상 안전 |
| **경계 밖** | 재산정·게이팅·트리거(Step 7) · 승인 UI(PM) · 미탐 채점(B5-1b §4 — 멘토 확정 "오탐 감소만 정량화") |
| **작성** | 팀원 B(송아름) · 2026-07-28 · 상태: **스펙 확정(v1.1) · 구현 대기** (개정 이력 하단) |

---

## 0. 결정 요약 (현재 정본)

> 스펙 확정·**구현 미착수**. Step 7 라이브 관통 확인 후 착수(선행). 순수 코어 `evaluate_shadow`는 B5-1b 완료. 상태 바뀌면 이 줄을 고침.

- **[스코프] ⏳ Step 7 후 착수** — 정기 리캘리 `needs_approval` 건에 오탐 감소율(`shadow_far_pct`) 채점을 붙여 `limit_corrections`에 기록. 현재 `evaluate_shadow`의 유일한 라이브 소비자(drift 경로는 X1 후 두 번째).
- **[D1] shadow = 트랜잭션 밖 순수 계산 + INSERT 1회** — DB 미접촉·실패는 `None`으로 축약. 락 밖 CPU replay·`correction_id` 불요·45그룹 롤백 회피를 동시 해소.
- **[D2] `cur` = loader dict**(`self.limits.get(gk)`) — `_current()` 행 금지(ucl·lcl 없어 KeyError). `new_limits`는 `**cur` 오버레이로 `limit_version`·`method` 승계.
- **[D3] `_shadow_buf` = Point 30장 버퍼** — Step 7 `_recalc_buf` 옆에 나란히, 분리 보관(~1MB)·PM 시 pop. 호출자 gk·NaN 필터 필수.
- **[D4] UNKNOWN = NULL**(0.0 아님) — "판정 불가" vs "측정했으나 개선 0%" 구분(C 승인 Brief 오독 방지).
- **[D5] verdict = 참고 수치, 게이트 아님** — `FAIL`이어도 `record_proposed`를 막지 않음(HITL·헌법 1-1).
- **[D6] writer 파라미터 = `settle_converged` 선례 옆 positional-default** — `shadow_far_pct`·`shadow_missed`(=NULL) 추가, `base` dict에 무조건 포함. 스키마·config 신규 0(기존 컬럼·키).

---

## 1. 배경 · 근거

합의안 **A5**: `shadow_eval_wafers: 30 — 소급 채점 창, drift 재설정·**상한 초과 승인 전환**만 (Phase 2 신규 수립 제외)`. A5 원문이 *"상한 **내** 정기 자동 재산정은 섀도 없이 즉시 적용"* 을 명시 제외하므로, **"상한 초과 정기" = Step 7의 `needs_approval`이 포함 대상**이다.

`evaluate_shadow`(B5-1b) 라이브 호출처는 현재 **0건**(테스트만)이다. Phase 2 신규 수립은 A5가 제외, `verify_forward`는 B6-3-c가 배선 → **현재로선 Step 7b가 유일한 소비자**(X1 구현 시 drift 경로가 두 번째).

**효과**: 승인 화면에 `delta_sigma` 숫자 하나가 아니라 "이 재설정을 적용하면 지난 30장 기준 오탐이 N% 줄어든다"가 붙는다 — 헌법 1-1 HITL이 근거 있는 판단이 된다.

---

## 2. 확정 결정

### D1. shadow는 **트랜잭션 밖 순수 영역**에서 계산하고 INSERT 1회로 기록

```python
# ── 트랜잭션 밖 (순수·DB 미접촉) ───────────────────
far_pct = self._eval_shadow(chamber, gk, cur, proposal)   # 실패·UNKNOWN → None

# ── 트랜잭션 안 ─────────────────────────────────
if proposal.decision == "needs_approval":
    record_proposed(conn, proposal, shadow_far_pct=far_pct)   # keyword-only
```

```python
def _eval_shadow(self, chamber, gk, cur, proposal) -> float | None:
    """shadow 채점 — DB 미접촉·실패는 None으로 축약."""
    try:
        pts = [p for w in self._shadow_buf.get(chamber, ()) for p in w
               if p.group_key == gk and p.value is not None and not isnan(p.value)]
        if len(pts) < _SHADOW_MIN_POINTS:
            return None
        if len({p.limit_version for p in pts}) > 1:      # 창 내 버전 혼재
            logger.warning("shadow 창에 limit_version 혼재 — skip: %s", gk)
            return None
        old_l = {gk: cur}
        new_l = {gk: {**cur, "center": proposal.new_center, "ucl": proposal.new_ucl,
                      "lcl": proposal.new_lcl, "sigma": proposal.new_sigma}}
        r = evaluate_shadow(old_l, new_l, pts, self.shadow_cfg, group_key=gk)
        return None if r["verdict"] == "UNKNOWN" else r["false_alarm_reduction_pct"]
    except Exception:                                     # noqa: BLE001
        logger.exception("shadow 채점 실패 — 컬럼 NULL로 진행: %s", gk)
        return None
```

**불변식**: *shadow는 DB를 만지지 않는다. 실패는 `None`으로 축약되어 값 하나로만 전파된다.*

이 형태가 세 문제를 동시에 닫는다.

| 문제 | 해소 |
|---|---|
| `record_proposed`가 **`correction_id`를 반환하지 않는다**(`recalc_writer.py:185,202`). 조기 반환 2경로(`record_proposed:185` 내)가 있어 "호출 = 행 존재"도 보장 안 됨 | INSERT에 함께 실으므로 **id를 꺼낼 필요가 없다** |
| UPDATE 경로면 `_update_shadow_cols`의 DBAPI 예외가 트랜잭션을 오염시켜 **챔버 45그룹 전체 롤백** | 계산이 트랜잭션 밖 |
| CPU 바운드 replay(그룹당 엔진 2개 × 30점)가 `SELECT … FOR UPDATE` 락 보유 구간에 들어감 | 락 밖으로 이동 |

### D2. `cur`는 **loader dict**를 쓴다

🔴 `recalc_writer._current()` 행을 넘기면 안 된다 — 그 SELECT(`:30`)에 **`ucl`·`lcl`이 없어** `old_limits`가 비대칭으로 터진다: quantile 그룹은 첫 point부터 `KeyError`, sigma 그룹은 **위반이 실제 발생한 순간에만** `_make_violation`에서 `KeyError`(UNKNOWN 케이스는 조용히 통과 → **테스트로 잡기 최악**).

`cur = self.limits.get(gk)`는 Nelson 필수 6키(`center·sigma·ucl·lcl·method·limit_version`)와 정확히 일치하며 `spc_consumer.py:542`이 같은 선례다. `new_limits`는 `**cur` 오버레이라 `limit_version`·`method`가 자동 승계된다.

⚪ `q_low`/`q_high`/`k_sigma`는 불요 — Nelson이 읽지 않는다(`_zones` quantile 분기는 이미 산출된 `lcl`/`ucl` 사용).

### D3. `_shadow_buf` — Point 30장 버퍼 (Step 7 D3에 추가)

| 이름 | 형태 | maxlen |
|---|---|---|
| `_shadow_buf[chamber]` | `deque[list[Point]]` | `limit_engine.shadow_eval_wafers`(30) |

Step 7의 `_recalc_buf` 적재 자리에 나란히 `setdefault(...).append(list(points))`. 4챔버 합쳐 ~5,400 Point(~1MB) — 500장 버퍼를 Point로 승격하면 ~18MB이므로 **분리 보관**. PM 시 `_recalc_buf`와 함께 pop.

**호출자 필터 필수** — `evaluate_shadow`는 정렬만 하고 gk·NaN 필터가 없다(`verify_forward:147-149`와 비대칭). 안 하면 `n_wafers`가 부풀어 지표가 왜곡된다.

### D4. UNKNOWN은 `0.0`이 아니라 **NULL**

`evaluate_shadow`는 `measurable=False`일 때 `reduction=0.0`을 반환한다(`shadow_eval.py:121`). 그대로 저장하면 **"판정 불가"와 "측정했으나 개선 0%"가 DB에서 구분되지 않는다.** 이 컬럼은 C가 그대로 읽어(`agent_service/app/db.py:67`) 승인 Brief에 표시하므로 오독이 된다. 스키마 변경 0.

### D5. verdict는 **게이트가 아니라 참고 수치**

`FAIL`이어도 `record_proposed`를 막지 않는다 — 막으면 사람이 볼 기회가 사라져 **HITL이 깨진다**(헌법 1-1).

### D6. writer 파라미터 추가 — `settle_converged` 선례 옆에 나란히 (2026-07-28 갱신)

> **B6-3-e 선례**: dev 머지로 `_insert_correction`(`recalc_writer.py:112`)·`record_proposed`(`:185`)에 이미 **`settle_converged=None` 파라미터가 추가**돼 있다(positional-with-default, `base` dict에 `:128`로 무조건 포함). shadow 2컬럼도 **같은 자리·같은 패턴**으로 얹는다.

`_insert_correction(..., settle_converged=None, shadow_far_pct=None, shadow_missed=None)`. `base` dict에 **기본값 `None`으로 무조건 포함**해야 `text()` named bind가 안전하다("미전달 시 NULL"은 그 구현일 때만 성립 — settle_converged가 이미 이 방식). 호출부는 `apply_auto`·`record_proposed:202` 2곳뿐이라 무영향(record_proposed는 이미 settle_converged를 넘김 → shadow 인자만 추가). `shadow_missed_detection`은 **NULL 유지**(미탐 미채점).
- ⚠️ **스타일 결정**: 원 D6는 keyword-only(`*`)를 원했으나 B6-3-e는 positional-default를 씀. **일관성 위해 positional-default 채택**(settle_converged와 동형) — 호출부 2곳뿐이라 안전.

---

## 3. 구현 흐름

| 단계 | 내용 | 영향 | 파일 |
|---|---|---|---|
| S1 | `_insert_correction`·`record_proposed`에 keyword-only 파라미터 | 없음(additive) | `recalc_writer.py` |
| S2 | `_shadow_buf` 적재(Step 7 D3 자리에 1줄) | 메모리만 | `spc_consumer.py` |
| S3 | `_eval_shadow` \+ `needs_approval` 분기 배선 | 기능 점등 | `spc_consumer.py` |

---

## 4. 계약 · config

**스키마 변경 0** — `limit_corrections.shadow_false_alarm_reduction_pct`(FLOAT)·`shadow_missed_detection`(SMALLINT)은 `db/init.sql:162-163` **기존 컬럼**, 둘 다 NULL 허용.

**config 신규 키 0** — `shadow_eval_wafers`(30)·`shadow_pass_false_alarm_reduction_min_pct`(35.0) 기존. `_SHADOW_MIN_POINTS`는 모듈 상수(⚠️ shadow 채점 여부를 가르므로 **경계선상** — 실측 후 `params.yaml` 이관 검토).

---

## 5. 테스트

- `needs_approval` 그룹에만 호출 / `auto_applied`·`no_change`엔 미호출
- **`cur`가 loader dict** — `_current()` 행 주입 시 quantile은 첫 point, sigma는 위반 발생 시점에 KeyError (양쪽 재현)
- **UNKNOWN → 컬럼 NULL**(0.0 아님) · 표본 `_SHADOW_MIN_POINTS` 미만 → `None` · 창 내 `limit_version` 혼재 → WARNING \+ skip
- shadow 예외 → `record_proposed` 행은 남고 컬럼만 NULL · **트랜잭션 롤백 0**
- verdict `FAIL`이어도 PROPOSED 기록됨
- `apply_auto` 경로는 shadow 컬럼 NULL (회귀)

---

## 6. 실측 항목 (measure-first)

`UNKNOWN` 빈도와 그 원인을 리허설에서 잰다. **계측 = `n_wafers`(gk 일치분 실제 장수) \+ `old_flagged` 룰별 내역** — 그래야 "표본 부족"인지 "진짜 무위반"인지 갈린다.

UNKNOWN을 밀어올리는 기전(추정 아님, 코드 근거):

1. **M7 경로** — `reset_ref is None or sigma_ref <= EPS`(`recalc_engine.py:149`)면 이동량과 무관하게 `needs_approval`. A5 문언 밖이나 보수적·무해
2. **창 불일치** — 재산정 500장 vs shadow 30장. 드리프트가 앞쪽에서 끝났으면 최근 30장은 이미 새 center 근방
3. **콜드스타트 워밍업 결손** — replay 엔진은 버퍼 0에서 시작 → 앞 8점이 N2(9점 창), 앞 13점이 N4(14점 창)를 구조적으로 못 냄(유효 창 ≈ 22)
4. **표본 부족** — PM clear·A7 제외 직후

> ⚠️ "0.5σ는 3σ 밴드 안쪽이라 UNKNOWN이 잦다"는 **틀린 추론**이다 — `_replay_flagged`는 **8룰 중 하나라도** 발동한 wafer를 세고, **N2**(9점 전부 center 한쪽)는 sub-σ 이동에 민감하다. 3σ 논거는 N1에만 해당한다.

---

## 7. 헌법 · 파급

**헌법** — 1-1 ✅(verdict를 게이트로 쓰지 않아 HITL 유지) · 1-3 ✅(과거 Point만 replay) · 3-2 ✅(스키마 무변경) · 6-1 ✅(config 신규 0)

**파급 문서 (구현 PR과 함께)**

| 대상 | 갱신 |
|---|---|
| `specs/B5-1b_섀도평가_스펙플랜.md` §9 이월 | "트리거 게이팅 = **호출자**" → **호출자 확정 = Step 7b**. 라이브 호출처 0건 상태 해소 |
| `specs/B4-3_실력치재산정_설계.md` (writer 절) | `_insert_correction` shadow 2컬럼 keyword-only 추가 |
| `docs/config_파라미터_합의안_v1.md` **A6** (PM 소유·승인 필요) | "**미탐 0건** & 가성알람 ≥35% 감소" → **오탐 감소 단일 기준**(2026-07-22 미탐 미채점 확정, `shadow_eval.py`(미탐 미채점)) |
| `docs/데모_서사_발표_스토리보드_v1.md` 데모 1 대본 (PM 소유) | 낭독 문구 "오탐 41% 감소, **미탐 0**" → 미탐 미채점 반영 |

---

## 개정 이력

> 덧붙이기는 여기에만.

- **2026-07-28 (v1)**: 초안 작성 — D1~D6 확정(shadow 트랜잭션 밖 순수·loader dict `cur`·30장 버퍼·UNKNOWN NULL·비게이트·writer 파라미터).
- **2026-07-28 (v1.1)**: **dev 머지 반영** — line 갱신(record_proposed :185·spc_consumer :542·init.sql :162-163·shadow_eval :121). D6: B6-3-e가 `settle_converged` 파라미터를 이미 추가(선례) → shadow 파라미터는 그 옆에 positional-default로 나란히(원 keyword-only에서 변경). 검증 정확: `_current` SELECT :30·recalc_engine M7 :149.
- **2026-07-29**: **템플릿(`_스펙플랜_템플릿_v1`) 3단 구조로 재편** — §0 결정 요약(정본) 신설, 개정 이력 하단 분리, 메타 v1.1 행 → 개정 이력 이동. 본문 D1~D6·파급 무변경.
