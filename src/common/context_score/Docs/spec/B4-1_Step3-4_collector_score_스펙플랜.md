# B4\-1 Step 3·4(B축) — collector \+ score\_spc/score\_tttm 스펙·플랜

| 항목 | 내용 |
| --- | --- |
| **작성** | 팀원 B(송아름) · 2026\-07\-24 · 상태: **서브에이전트 코드대조 검토 반영본** (blocker 4·반영 6건 — 상세 §2 상단) |
| **성격** | 경량 스펙·플랜 **합본**(§1\~9 스펙 / §10 플랜). B4\-1 공용 모듈의 **B 소유 슬라이스**(Step 3 collector \+ Step 4의 B축 순수함수 2종)만 |
| **경계 밖** | Step 2 `prediction_cache`(A) · Step 4 `combine`/오케스트레이터(공동) · Step 5 발행·억제·B9(B) · Step 6 튜닝(→ **별도 `Context_Score_튜닝플랜_Step6.md`**) |
| **전제** | 폴더 구조 A 합의 완료(2026\-07\-24) — consumer는 `agent_b_spc` 유지·엔진 import·context score 로직은 공용 모듈. 결정 ①\~⑤ 확정. ⚠️ `src/common/` 소유권은 **헌법 3\-1 미등재**(환경구성 트랙·이월·non\-blocking) |
| **참조** | `B4-1_공동구현_역할분담_v1.md` · `ContextScore_요소_그룹핑_v1.md` · `넬슨_감시그룹_센서값_v1.md` · `TTTM_이탈판정_정리_v1.md` · `docs/Context_Score_알람_게이트_설계_v1.md`(§4 배점 가안·§5 예시) · `spc_consumer.py`(seam) · `nelson_engine.py`·`tttm_engine.py`(반환 계약) |

* * *

## 1\. 스코프

**포함(B, 이번 슬라이스)**

- Step 3 — `collector.py`\: seam 확장(`spc_flags` → `chamber_id`·`ts`·full `violations[]`) \+ `wafer_id` 1:1 조인 → `joined`.
- Step 4(B축) — `axes/score_spc.py`·`axes/score_tttm.py`\: 순수 서브함수 2종(raw float 기여·부작용 0).
- config — `context_score_*` **flat 키**(가안 v0) 등재.
- 테스트 — `test_axes.py`(순수) \+ collector 조인 단위 테스트 \+ `spc_consumer` 무회귀.

**stub만(A 합류 지점)**\: `combine`·`context_score.py` 오케스트레이터 — 주입식 stub 뼈대만.

* * *

## 2\. 확정 결정 (구현 앵커)

> 상태: 서브에이전트 코드대조 검토 반영본(2026\-07\-24) — blocker 4·반영 6건 처리. **doc\-sync 필요(PM)**\: ⓐ 설계 §5 예시2 총합 72→**62**(e2 v0 제외분) ⓑ config 배점 \= spc 절 **flat** 등재(`params.yaml:66` 합의 유지·별도 섹션 금지).

**먼저 정한 3 (계약을 바꾸는 것)**

1. **e2 지속성 \= v0 보류(0).** Nelson edge 트리거라 한 wafer 리스트만으론 "연속 유지" 불가 → `score_spc`는 **무상태 순수**. `persistence_bonus` 키는 선등재·미사용. (N3 추세가 지속성을 이미 구조적으로 보상 / Step 6에서 엔진 episode 노출로.)
2. **cfg \= 주입.** `ContextScoreConfig.load()`(config\_util 명시적 실패) 인스턴스를 함수에 넘김. 로드는 함수 밖(오케스트레이터/컨슈머). 시그니처 \= `score_spc(violations, cfg)`·`score_tttm(tttm, cfg)`. **cfg에 `k_sigma` 포함**(\#6).
3. **축은 raw 기여 반환**(음수 가능·무상한). **0\~100 clip·과도 ×0.5·pred 가중/Phase 게이팅은 전부 combine(공동).** 축은 Phase·C42·타 축을 모름(진짜 독립).

**기본값 4 (Step 6 튜닝 — 상세는 튜닝 플랜)**

4. **다스트림 A1 집계 \= max**(보수·오탐 억제 우선).
5. **배점 \= 설계 §4 가안 (e2 제외분) v0.** ⚠️ e2\=0이라 설계 §5 예시2 총합은 72가 아니라 **62**(15\+0\+15\+15\+17) — "72 재현" 아님. 게이트(≥31)는 유지(62≥31). 설계 예시 정정은 doc\-sync.
6. **캡 없음 — 전역 0\~100 clip(combine)만.** `stream_cap` 키는 **v0 미등재**(`params.yaml:7` "null\=명시적 에러" 규약과 충돌·소비처 없음). 캡 개념은 튜닝 플랜에만.
7. **is\_transient \= wafer 단위 bool**(위반 중 `sensor_window=='transient'` 존재 — 실제 리터럴, `initial_limits.py:185`).

* * *

## 3\. seam 변경 (Step 3 핵심)

**현재** (`spc_consumer.py:397`)

```python
self.collector((wafer_id, spc_flags, tttm_obj))   # spc_flags = [{sensor, rule}] (_to_spc_flags 축약)
```

**변경 후**

```python
self.collector((wafer_id, chamber_id, ts, violations, tttm_obj))
#   chamber_id = rows[-1]["chamber_id"]                (spc_consumer.py:370, 이미 가용)
#   ts = _normalize_ts(min(r["timestamp"] for r in rows))  = wafer t0 → "+00:00"
#   violations = nelson.feed(p) 원형 누적
```

- 이유: `score_spc`의 e3(위반크기)·e1(룰점) 계산에 `current_value`·`control_limit_upper/lower`·`rule_id`·`sensor_window`가 필요 — 축약형엔 없음.
- **chamber\_id·ts를 seam으로 전달(\#1·③ 반영)**\: joined는 `chamber_id`·`ts`를 요구하는데 wafer\_id만으론 소스 부족. chamber\_id는 `rows[-1]`, ts는 wafer t0에서. (변경전 설계가 build\_joined 인자·chamber\_id 소스를 누락했던 결함 정정.)
- **ts \= t0(첫 샘플, \#8 반영)**\: 위반 timestamp가 t0(\=`agg("C10","min")`, `nelson_engine.py:236`)라, seam ts도 **t0로 통일**(rows\[\-1\] 마지막 샘플 아님 — Incident 병합 이벤트시간 정렬 일관). `violations=[]`(TTTM 단독)일 때 `tttm_obj`엔 ts 없어(`chamber_rollup`) 소스 확보 겸함. `_normalize_ts`가 "Z"→"\+00:00" 변환하므로 결과는 "\+00:00"(UTC). **now() 아님.**
- `_process_wafer` 수정: `spc_flags += _to_spc_flags(...)` → `violations += self.nelson.feed(p)`.
- **연쇄 수정(무회귀)**\: ⓐ `_tally_verify(chamber_id, bool(spc_flags))` → `bool(violations)` ⓑ `logger.info(... nelson=%s ...)` 인자 ⓒ `if not spc_flags and not tttm_obj:` → `violations`.
- `_to_spc_flags`는 **삭제 금지** — Step 5 `fdc.alert`의 `spc_flags` 병렬 채널(헌법 3\-3 SHAP 독립)에서 재사용.
- ⚠️ `test_spc_consumer.py` seam 페이로드 shape assert 갱신(tuple \= `(wafer_id, chamber_id, ts, violations, tttm_obj)`). **432 무회귀가 이 단위 합격선.**

* * *

## 4\. `joined` 이벤트 스키마 (collector 산출)

```
joined = {
  "wafer_id":     str,
  "chamber_id":   str,           # seam 전달(rows[-1]["chamber_id"], spc_consumer.py:370)
  "ts":           str,           # wafer t0 이벤트시간(seam 전달·"+00:00") — 위반 timestamp와 동일 기준·TTTM 단독도 확보·now() 아님
  "violations":   list[dict],    # Nelson 원형(_make_violation) — 없으면 []
  "tttm":         dict | None,   # chamber_rollup(score·top_gap_sensor·reference_suspect·...)
  "prediction":   dict | None,   # A prediction_cache.get(wafer_id) — 결측 시 None
  "is_transient": bool,          # violations 중 sensor_window=='transient' 존재(#7)
  "is_qual":      bool,          # prediction.is_qual 승계 — 없거나 키 없으면 False
}
```

- **조인 키** \= `wafer_id`(세 채널 모두 wafer 단위 — drift\_score wafer 1:1 확정).
- **chamber\_id·ts 소스(\#1·\#8)**\: seam 전달. ts는 위반과 동일한 wafer t0 기준. `violations`·`tttm` 어느 쪽이 비어도 항상 확보.
- **결측 정책(결정③)**\: `prediction` 없으면 `None`으로 진행(대기 없음). AE·pred 축 0 기여(combine). SPC/TTTM 알람은 지연 없음. 로그만.

* * *

## 5\. `score_spc(violations, cfg) -> float` (A1 그룹)

> 그룹핑 §2\-A1: {e1 룰점 · e2 지속성 · e3 위반크기} \= 같은 스트림 파생 → **합산 금지·포화 집계**.

**절차**

1. `violations`를 스트림키 `(chamber_id, recipe_id, step, sensor_window, sensor_id)`로 그룹핑. (**실제 dict 키명** — `nelson_engine.py:228`·`initial_limits.py:304`, \#5)
2. **스트림 내부(포화)**\:
   - `e1` \= 스트림 룰 중 **최대 기본점** `cfg.rule_base[rule_id]` (룰 개수 합산 금지 — 대표룰 1개).
   - `e3` \= `초과_σ × cfg.size_per_sigma`. `초과_σ = max(0, (current−UCL)/σ if current>UCL else (LCL−current)/σ)`, **`σ = (UCL−LCL)/(2×cfg.k_sigma)`** (k\_sigma \= `limit_engine.control_limit_k_sigma` 재사용 — TTTM `sigma_ref`와 동일식·매직넘버 회피, \#6).
   - **σ 가드(①)**\: `σ ≤ 0`(\= `UCL−LCL ≤ 0`, 퇴화·flat)이면 **`e3 = 0`(ZeroDivision 회피)**. 단 **`e1`은 유지** — σ\-무관 룰(N2·N3·N4)은 σ\=0 그룹에서도 발행(`nelson._active_specs`, `nelson_engine.py:111`). 기존 σ≤0 가드와 정합.
   - **비대칭 분위수 밴드(\#10)**\: 분위수 그룹은 좌우 밴드 비대칭이라 전폭/2k 단일 σ는 꼬리 스케일을 근사(엔진 `sigma_ref` 동일 한계). **v0 수용·Step 6 side별 σ 검토**.
   - `e2` \= **0(v0 보류, 결정1)**.
   - `stream_score = e1 + e3` (캡 없음 — 전역 clip만, 결정6).
3. **스트림 간**\: `A1 = max(stream_score)` (결정4). 위반 0 → `0.0`.
4. 반환: raw `float`(clip 없음 — 결정3).

**배점(config flat — §8)**\: `rule_base` N1\=10/N3\=15/N2·N4·N5\~N8\=12 · `size_per_sigma`\=5 · `k_sigma`\=기존 `control_limit_k_sigma`(3.0) 재사용.

* * *

## 6\. `score_tttm(tttm, cfg) -> float` (A2 그룹)

> 그룹핑 §2\-A2: {e4 score(\+) · e5 reference\_suspect(−)} \= 같은 산식 앞뒷면 → **net**.

**절차**

1. `tttm is None` → `0.0`.
2. `e4`\: `score(=|gap_σ|) ≥ cfg.tttm_critical(3.0)` → `cfg.tttm_critical_pts(30)` · `≥ cfg.tttm_warning(2.0)` → `cfg.tttm_warning_pts(15)` · 그 외 0.
   - `tttm_warning(2.0)`·`tttm_critical(3.0)` 임계는 **기존 `spc:` 키 재사용**(중복 등재 금지). 신규는 `*_pts`만.
3. `e5`\: `reference_suspect` True → `cfg.reference_suspect_penalty(20)` 감점.
4. 반환: `A2 = e4 − e5` (음수 허용 — 결정3, 참조오염이 총점을 끌어내림. 전역 clip은 combine).

* * *

## 7\. collector 뼈대 (Step 3)

- `build_joined(wafer_id, chamber_id, ts, violations, tttm_obj, prediction_cache) -> dict`\: §4 스키마 조립. (**chamber\_id·ts는 seam 전달** — \#1)
- `prediction = prediction_cache.get(wafer_id)`(없으면 None) · `is_transient` 산출(`sensor_window=='transient'`) · `is_qual` 승계(**prediction 없거나 키 없으면 False**).
- 순수(부작용 0) — 컨슈머가 seam에서 호출. `prediction_cache`는 **`get(wafer_id)` 인터페이스만** 의존 → A Step 2와 병렬(fake `{}.get`로 테스트).
- **헌법 6\-1**\: 모든 함수 docstring · `print` 금지·`logging` 사용(결측 로그 포함) · 매직넘버는 cfg로.

* * *

## 8\. config 등재 (`config/params.yaml`)

`params.yaml:66` 합의(별도 `context_score:` 섹션 금지·spc 절 flat 등재) 유지 → **flat 키**(\#3):

```yaml
spc:
  # B4-1 배점 가안 v0 — Scorecard 튜닝(Step6). 조정권=B(spc절). context_score_agent_min(31)·pred_weight(null)과 나란히 flat
  context_score_rule_base: {N1: 10, N2: 12, N3: 15, N4: 12, N5: 12, N6: 12, N7: 12, N8: 12}
  context_score_size_per_sigma: 5
  context_score_persistence_bonus: 10     # e2 v0 미사용, 키만 선등재
  context_score_tttm_warning_pts: 15
  context_score_tttm_critical_pts: 30
  context_score_reference_suspect_penalty: 20
  context_score_transient_discount: 0.5   # m1 — combine(공동) 소비
```

- **`stream_cap` 미등재**(결정6 — 전역 clip만·`params.yaml:7` null 규약 충돌 회피).
- **σ 복원용 k\_sigma는 기존 `limit_engine.control_limit_k_sigma`(3.0) 재사용**(신규 키 없음, \#6).
- `tttm_warning`(2.0)·`tttm_critical`(3.0) 임계는 **기존 spc 키 재사용**(중복 등재 금지). 신규는 `*_pts`만.
- 헌법 4\-3: flat 신규 키 추가 → `config_파라미터_합의안` doc\-sync(PM 티켓). `context_score_agent_min`(31)·`pred_weight`(null) 기존 유지.

* * *

## 9\. 테스트 플랜 (`test_axes.py` — 브로커 불요)

- **score\_spc 기본**\: 예시1(단발 3σ 과도 C31) A1 몫 ≈ 10.5(할인은 combine) · 위반0→0 · UCL/LCL 양방향 초과.
- **스트림 내부 max(\#9)**\: 동일 스트림키에 N1\+N3 동시 발행 → `e1 = max(10,15) = 15` (합산 25 아님 — anti\-double\-count).
- **스트림 간 max**\: 다른 스트림 각각 점수 → A1 \= 최댓값.
- **분위수 그룹(\#9)**\: N5\~N8 제외·N2/N3/N4만 발행 상황의 e1 \+ `σ=(ucl−lcl)/2k` 경로.
- **score\_spc σ 가드(①)**\: `UCL==LCL`(σ\=0) 위반 → **e3\=0·e1 유지**(ZeroDivision 없음).
- **score\_tttm**\: 2.3→15 · 3.1→30 · reference\_suspect→−20 · None→0 · **net 음수(\#9)**\: score 2.3\+suspect → 15−20\=−5.
- **collector**\: 세 채널 wafer\_id 정합 · prediction None 진행 · is\_transient(`'transient'` 리터럴, \#7) · is\_qual 승계(없으면 False) · **ts\=wafer t0 확보**(violations\=\[\]·TTTM 단독일 때도, \#8).
- **설계 §5 예시2**(N3\+TTTM2.3): `score_spc`(N3\=15) \+ `score_tttm`(15) \= **B축 30** (총합은 A축 후 **62** — 72 아님, 결정5).
- **spc\_consumer 무회귀**\: seam shape(`(wafer_id, chamber_id, ts, violations, tttm_obj)`) 갱신 후 432 유지.

* * *

## 10\. 플랜 — 진행 순서

1. config `context_score_*` **flat 키** 등재(가안) \+ 합의안 doc\-sync 티켓.
2. `axes/score_spc.py`·`axes/score_tttm.py` \+ `test_axes.py` (순수·A 무관 — 즉시 검증).
3. `collector.py` \+ `test`(fake 캐시).
4. seam 변경(`spc_consumer.py`) \+ `test_spc_consumer.py` 갱신 → **432 무회귀**.
5. 자체리뷰 → 서브에이전트 코드대조 검토 → 반영.
6. combine·오케스트레이터 stub 뼈대는 A 합류 지점에 열어둠(주입식).

* * *

## 11\. 이월 → Step 6 (포인터만 · 상세 \= `Context_Score_튜닝플랜_Step6.md`)

| \# | v0 동작 | Step 6 |
| --- | --- | --- |
| e2 지속성 | 0(보류) | 엔진 episode 노출 후 가산 |
| 다스트림 A1 | max | 상관 실측 → 합/soft\-OR |
| 배점·게이트 | §4 가안·31 | 동시 튜닝(미탐0 하 호출 최소) |
| 캡 | 없음 | 오탐 확인 후 stream\_cap·e3 캡 |
| is\_transient | wafer bool | 혼재 시 per\-signal |
| (겸행) Nelson 룰 프루닝 | 전체 활성 | 룰별 기여 채점 후 비활성 |
| (정정) AE Drift/Anomaly 라벨 | §4 표 뒤바뀜 | z\=anomaly·밴드\=drift로 정정 |
