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
> **Step 3 갱신(2026\-07\-24)**\: A Step2 예측 캐시(`prediction_cache`) 연동 결정 추가(아래 "예측 캐시 배선" · §3·§7·§8·§10) · **A 캐시 착륙 지연 → Step 3 2단계 분할(3a 지금·A무관 / 3b A착륙 후, §10)**.

**먼저 정한 3 (계약을 바꾸는 것)**

1. **e2 지속성 \= v0 보류(0).** Nelson edge 트리거라 한 wafer 리스트만으론 "연속 유지" 불가 → `score_spc`는 **무상태 순수**. `persistence_bonus` 키는 선등재·미사용. (N3 추세가 지속성을 이미 구조적으로 보상 / Step 6에서 엔진 episode 노출로.)
2. **cfg \= 주입.** `ContextScoreConfig.load()`(config\_util 명시적 실패) 인스턴스를 함수에 넘김. 로드는 함수 밖(오케스트레이터/컨슈머). 시그니처 \= `score_spc(violations, cfg)`·`score_tttm(tttm, cfg)`. **cfg에 `k_sigma` 포함**(\#6).
3. **축은 raw 기여 반환**(음수 가능·무상한). **0\~100 clip·과도 ×0.5·pred 가중/Phase 게이팅은 전부 combine(공동).** 축은 Phase·C42·타 축을 모름(진짜 독립).

**기본값 4 (Step 6 튜닝 — 상세는 튜닝 플랜)**

4. **다스트림 A1 집계 \= max**(보수·오탐 억제 우선).
5. **배점 \= 설계 §4 가안 (e2 제외분) v0.** ⚠️ e2\=0이라 설계 §5 예시2 총합은 72가 아니라 **62**(15\+0\+15\+15\+17) — "72 재현" 아님. 게이트(≥31)는 유지(62≥31). 설계 예시 정정은 doc\-sync.
6. **캡 없음 — 전역 0\~100 clip(combine)만.** `stream_cap` 키는 **v0 미등재**(`params.yaml:7` "null\=명시적 에러" 규약과 충돌·소비처 없음). 캡 개념은 튜닝 플랜에만.
7. **is\_transient \= wafer 단위 bool**(위반 중 `sensor_window=='transient'` 존재 — 실제 리터럴, `initial_limits.py:185`).

**예측 캐시 배선 결정 (Step 3 · A Step2 연동 — 2026\-07\-24)**

collector(순수)는 `get`만 쓰지만, 캐시를 살리는 **consumer 배선 3종**이 Step 3 seam 파트에 얹힌다(§3·§7·§8·§10). 결정:

- **(a1) 캐시 획득 \= 주입\-or\-생성.** consumer `__init__`에 `prediction_cache=None` 추가 — **3a: None→`NullCache()`(placeholder, `.get→None`), 3b: None→`PredictionCache.from_config()`**(A 착륙 후 교체). 기존 nelson/tttm/provisional 패턴 동일(테스트 fake 주입).
- **(a2) collector 전달 \= consumer 단일 소유 → `build_joined`에 per\-call 주입**(§7 시그니처). 별도 공유 배선 없음.
- **(b1) purge 트리거 \= 기존 `clock`/`_sweep_idle` 캐던스 재사용**(단일 poll 스레드 — 별도 타이머·스레드 X).
- **(b2) purge 주기 \= 잠정 60s**(TTL 900의 1/15 · 실측 후 튜닝).
- **(b3) purge 키 \= `spc.prediction_cache_purge_interval_sec`**(B절, `wafer_idle_flush_sec` 옆 — consumer 캐던스라 B 소유). `ttl_seconds`·`max_entries`는 A의 `prediction_cache:` 섹션 → **캐시 데이터\=A / 캐던스\=B**로 소유 분리.

**크로스파트 확인 (스펙 참조·A와 병렬)**

> ✅ **A 캐시 착륙 완료(2026-07-25, `29462cb`)**\: `prediction_cache.py` 실구현(`from_config`/`upsert`/`get`/`purge_expired`) + `prediction_cache:` config 섹션(`ttl_seconds 900`·`max_entries 5000`) 등재. 아래 (c)~(f)는 **대조 결과·반영본** — **3b 실배선 착수 가능**(3a는 이미 머지, collector에 (f) 정규화만 추가).

- **(c) 캐시 인터페이스 계약 — ✅ A 착륙 대조 완료(2026-07-25, `29462cb`)**: `upsert(dict)->bool`·`get(wafer_id)->dict|None`·`purge_expired()->int` **이름·반환 일치**. 두 곳 차이 → 아래 반영: **(a3) `from_config`는 무인자 아님 = `from_config(cfg: dict)`**(params 전체 dict 요구, `cfg.get("prediction_cache")`) → consumer가 params 로드해 전달. **`get()` 반환은 축약키 `{pred, drift, anomaly, shap, is_qual, ts}`**(원본 페이로드명 아님 · A 코드가 "계약 고정 대상 아님"=가변으로 명시) → **collector가 §2 계약명으로 정규화**(아래 (f)).
- **(c') `fdc.prediction` 페이로드 키** — A `upsert`가 읽는 원본 키 `wafer_id·predicted_c65·drift_score·shap_top3·anomaly_score·is_qual`(+ts/timestamp) = 계약 §2 준수 확인. 단 **캐시 `get()` 반환은 축약**(위 (c))이라 하류는 (f) 정규화 후 계약명으로 읽음.
- **(d) 역직렬화 경계** — consumer \= JSON 디코드 \+ 실패 skip(6\-2) / 필드검증·순서역전 방어 \= A `upsert`.
- **(e) `ttl_seconds`(900)·`max_entries`(5000)** — ✅ A `prediction_cache:` 섹션 신설·등재 완료(2026-07-25). top-level 섹션(조정권 A)·실측 후 튜닝.
- **(f) 예측 dict 네이밍 정규화 (신규 결정 2026-07-25)** — `joined["prediction"]`은 **A(score_ae/pred)·B(B9·alert) 공유 인터페이스**. A `get()` 축약키를 그대로 흘리면 하류가 A 내부명(가변)에 커플링 → **collector가 A get() → §2 계약명으로 매핑**(`pred→predicted_c65`·`drift→drift_score`·`anomaly→anomaly_score`·`shap→shap_top3`, `is_qual`·`ts` 유지). **필드 확장은 불요**(A entry에 하류 필요값 전부 존재 — B9 predicted_c65·anomaly_score 포함) — **네이밍만** 정규화. ⚠️ **A score_ae/pred도 계약명 읽기 = A 확정 필요**(공유 계약).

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
- **chamber\_id·ts를 seam으로 전달(\#1·③ 반영)**\: joined는 `chamber_id`·`ts`를 요구하는데 wafer\_id만으론 소스 부족. chamber\_id는 `rows[-1]`, ts는 wafer t0에서.
- **ts \= t0(첫 샘플, \#8 반영)**\: 위반 timestamp가 t0(\=`agg("C10","min")`, `nelson_engine.py:236`)라, seam ts도 **t0로 통일**(rows\[\-1\] 마지막 샘플 아님 — Incident 병합 이벤트시간 정렬 일관). `violations=[]`(TTTM 단독)일 때 `tttm_obj`엔 ts 없어(`chamber_rollup`) 소스 확보 겸함. `_normalize_ts`가 "Z"→"\+00:00" 변환이라 결과는 "\+00:00"(UTC). **now() 아님.**
- `_process_wafer` 수정: `spc_flags += _to_spc_flags(...)` → `violations += self.nelson.feed(p)`.
- **연쇄 수정(무회귀)**\: ⓐ `_tally_verify(chamber_id, bool(spc_flags))` → `bool(violations)` ⓑ `logger.info(... nelson=%s ...)` 인자 ⓒ `if not spc_flags and not tttm_obj:` → `violations`.
- `_to_spc_flags`는 **삭제 금지** — Step 5 `fdc.alert`의 `spc_flags` 병렬 채널(헌법 3\-3 SHAP 독립)에서 재사용.
- ⚠️ `test_spc_consumer.py` seam 페이로드 shape assert 갱신(tuple \= `(wafer_id, chamber_id, ts, violations, tttm_obj)`). **432 무회귀가 이 단위 합격선.**
- **seam→`build_joined` 어댑터(검토 L\-2)**\: seam은 `self.collector((5-튜플))` **단일 인자**라, production collector는 튜플 언팩 \+ 캐시 주입 어댑터여야 함 — 예: consumer가 `collector = lambda p: sink(build_joined(*p, self.prediction_cache))`로 구성(테스트는 `collector=list.append` 유지). 현재 `main()`에 collector 미주입(`:720`)이라 **production 결선 신규**.

**예측 캐시 배선 (Step2 A 연동 — §2 결정)**

> **단계 분할(3a/3b · §10)**\: 아래 3종의 **실배선은 3b(A 캐시 착륙 후)**. **3a**(지금)에선 `self.prediction_cache`를 **NullCache**(`.get→None`)로 두어 seam·collector 어댑터만 배선(예측축 0·무크래시), **3b**가 NullCache→실 `from_config`로 교체 \+ 구독·purge 추가(spc\_consumer 2차 터치).

seam 튜플은 **그대로**(캐시는 consumer가 소유·collector에 주입, 튜플에 안 실림). consumer에 추가할 **3종**\:

- **① 인스턴스** — `__init__`에서 `self.prediction_cache = prediction_cache or PredictionCache.from_config(cfg)` (**a3 정정: A from_config는 cfg=params dict 요구** — consumer가 yaml 로드해 전달 · 주입\-or\-생성, a1 · 3a는 `NullCache()`). 신규: `prediction_cache=None` param·`TOPIC_PREDICTION` 상수·`self._last_purge_at`(clock() 초기화)·purge interval 로드(`load_idle_flush_sec` 패턴).
- **② 구독→upsert (예외 격리 \+ dispatch 위치 · 3b)** — subscribe 3토픽 → **4토픽**(`fdc.prediction` 추가). **⚠️ 분기 위치(검토 L\-3)**\: prediction dispatch는 `_valid`(raw 스키마 검사) **앞**에 둔다(correction/agent와 동일 `spc_consumer.py:266~273` 자리) — 뒤(`_dispatch`, `:292`)에 두면 prediction이 raw 필수필드 미충족으로 `skipped_invalid` **무음 드롭**됨. 처리: `if msg.topic()==TOPIC_PREDICTION: JSON 역직렬화 → cache.upsert(dict)`. **불량 메시지(`JSONDecodeError`·`wafer_id` 결측)는 `run()` 중단 없이 skip\+log\+continue**(6\-2). **`cache.upsert()`도 try\-except 격리**(nelson/tttm `feed` 패턴 — 캐시 예외가 루프 안 죽임).
- **③ purge (monotonic 시계 · 3b)** — poll 루프에서 `_sweep_idle()` 옆에 `if clock()-self._last_purge_at >= purge_interval_sec: cache.purge_expired(); _last_purge_at=clock()` (b1·b2). **`clock` \= `time.monotonic`(기존 `__init__` 주입 — `time.time()` 아님. NTP 후행·시각 역행에도 주기 정상).**
- collector 호출 시 `self.prediction_cache`를 `build_joined(...)`에 넘김(a2, 위 어댑터).

> **검토 반영(2026\-07\-24)**\: ② 역직렬화·upsert 예외 격리 \+ **dispatch를 `_valid` 앞에**(L\-3) · ③ 시계\=monotonic · L\-2 어댑터 결선 명시. \*\*① `is_transient`\*\*는 grep 확인 `initial_limits.py:185` 유일값 소문자 `'transient'`(혼용 없음)라 **정확 일치 유지**(`'trans'`는 \#7 과거 버그값).

* * *

## 4\. `joined` 이벤트 스키마 (collector 산출)

```
joined = {
  "wafer_id":     str,
  "chamber_id":   str,           # seam 전달(rows[-1]["chamber_id"], spc_consumer.py:370)
  "ts":           str,           # wafer t0 이벤트시간(seam 전달·"+00:00") — 위반 timestamp와 동일 기준·TTTM 단독도 확보·now() 아님
  "violations":   list[dict],    # Nelson 원형(_make_violation) — 없으면 []
  "tttm":         dict | None,   # chamber_rollup(score·top_gap_sensor·reference_suspect·...)
  "prediction":   dict | None,   # collector가 A get() 축약키를 §2 계약명으로 정규화 {predicted_c65, drift_score, anomaly_score, shap_top3, is_qual, ts} — 결측 시 None ((f))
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
- `raw = prediction_cache.get(wafer_id)`(없으면 None) → **§2 계약명 정규화**(`_normalize_prediction`: `pred→predicted_c65`·`drift→drift_score`·`anomaly→anomaly_score`·`shap→shap_top3`, `is_qual`·`ts` 유지 · raw None이면 None, (f)) → `joined["prediction"]`. · `is_transient` 산출(`sensor_window=='transient'`) · `is_qual` 승계(**prediction 없거나 키 없으면 False**).
- 순수(부작용 0) — 컨슈머가 seam에서 호출. `prediction_cache`는 **`get(wafer_id)` 인터페이스만** 의존 → A Step 2와 병렬(fake `{}.get`로 테스트).
- **캐시 소유·주입(§2 결정)**\: consumer가 캐시 **단일 인스턴스 소유**(`from_config`, 주입\-or\-생성 a1) → `build_joined`에 **per\-call 주입**(a2). collector 자체는 `get`만·**무변경**(A Step2 캐시가 실물이 돼도 collector 코드 불변 — 인터페이스 일치).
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
  prediction_cache_purge_interval_sec: 60 # B4-1 Step3 — purge_expired 호출 주기(잠정, 실측 튜닝). consumer 캐던스=B절, wafer_idle_flush_sec 옆(b3)
```

- **`stream_cap` 미등재**(결정6 — 전역 clip만·`params.yaml:7` null 규약 충돌 회피).
- **σ 복원용 k\_sigma는 기존 `limit_engine.control_limit_k_sigma`(3.0) 재사용**(신규 키 없음, \#6).
- `tttm_warning`(2.0)·`tttm_critical`(3.0) 임계는 **기존 spc 키 재사용**(중복 등재 금지). 신규는 `*_pts`만.
- **`prediction_cache_purge_interval_sec`(잠정 60s)는 spc 절(B)** — consumer poll 캐던스라 `wafer_idle_flush_sec` 옆. **`ttl_seconds`(900)·`max_entries`(5000)는 A의 별도 `prediction_cache:` 섹션 — ⚠️ 현재 params에 부재(A 신설 대기·검토 M\-2)·top\-level 섹션이라 절별 조정권(A\~E) letter 미배정 → A와 확정.** 소유 분리(캐시 데이터\=A / 캐던스\=B).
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

> **Step 3 2단계 분할 (A 캐시 착륙 지연 → `spc_consumer` 2회 터치, 2026\-07\-24)**\: 3a \= A 무관·지금 / 3b \= A 캐시 착륙·확정 후.

1. config `context_score_*` **flat 키** \+ `prediction_cache_purge_interval_sec`(잠정 60s) 등재(가안) \+ 합의안 doc\-sync 티켓.
2. `axes/score_spc.py`·`axes/score_tttm.py` \+ `test_axes.py` (순수·A 무관). **✅ 완료(스펙 재구현·20 테스트 통과 2026\-07\-24).**
3. **\[3a · 지금 · A 무관\]** `collector.py`(build\_joined, 순수) \+ `test`(fake 캐시). **\+ seam 변경**(`spc_consumer.py`\: spc\_flags→violations · chamber\_id/ts · collector 어댑터 L\-2) — 캐시는 **NullCache 플레이스홀더**(`.get→None` → 예측축 0·무크래시, `__init__`에 `prediction_cache` 속성만 자리잡음) \+ `test_spc_consumer.py` 갱신 → **432 무회귀**. *(spc\_consumer 1차 터치.)*
4. **\[3b · A 캐시 착륙·확정 후\]** ✅ **구현 완료(2026-07-26)** — live 캐시 배선 3종: `__init__` 기본값 **NullCache → 실 `PredictionCache.from_config(cfg)` 교체** · `fdc.prediction` 구독→upsert(`_valid` 앞) · purge 주기(monotonic) \+ `test_spc_consumer` 캐시 케이스 → 465 passed(432 무회귀). *(spc\_consumer 2차 터치.)*
   > ⚠️ **Step5 선결(검토 F1, 2026-07-26)**\: 3b는 캐시를 **채우기만**(upsert) 하고 **read(get)는 production collector 어댑터=Step5**다. **A 발행기가 Step5 前에 라이브**면, 예측이 upsert되나 아무도 `get()` 안 해 캐시 A `_read` 미갱신 → **wafer마다 "미조인 만료" WARNING 폭주**. → **Step5에서 `collector = lambda p: sink(build_joined(*p, self.prediction_cache))` 어댑터 결선(§3 L-2)을 A 발행 라이브 前에** 넣거나, 그때까지 `fdc.prediction` 구독 보류. (스펙상 reader=Step5라 회귀 아님 — 위험 표면화만.)
5. 자체리뷰 → 서브에이전트 코드대조 검토 → 반영.
6. combine·오케스트레이터 stub 뼈대는 A 합류 지점에 열어둠(주입식).

> **3b 선결 — ✅ A 캐시 착륙·대조 완료(2026-07-25)**\: (c) 인터페이스 대조 완료(upsert/get/purge 일치) · (a3) `from_config(cfg)` 인자 요구 확정 · (c') payload 키 §2 준수 · **(f) get 축약키 → 계약명 정규화 결정**. 남은 A 확정 = **(f) A score_ae/pred가 계약명(`predicted_c65`…)을 읽는지**(공유 인터페이스). collector엔 `_normalize_prediction`만 추가.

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
