# B4-1 Step 3·4(B축) — collector + score_spc/score_tttm · 스펙·플랜

| 항목 | 내용 |
| --- | --- |
| **태스크** | B4-1 공용 모듈의 **B 소유 슬라이스** — Step 3 `collector.py`(seam 확장·조인) + Step 4의 B축 순수함수 `axes/score_spc.py`·`axes/score_tttm.py` + config + 캐시 배선 |
| **성격** | 경량 합본 스펙·플랜. **✅ 구현 완료·머지**(collector·score_spc·score_tttm·캐시 3a/3b) |
| **경계 밖** | Step 2 `prediction_cache`(A) · Step 4 `combine`/오케스트레이터(공동 → **Step4 공통 스펙**) · Step 5 발행·억제·B9(B) · Step 6 튜닝(→ `Context_Score_튜닝플랜_Step6.md`) |
| **전제** | 폴더 구조 A 합의(2026-07-24) — consumer는 `agent_b_spc`·엔진 import·context score 로직은 공용 모듈. ⚠️ `src/common/` 소유권 **헌법 3-1 미등재**(이월·non-blocking) |
| **참조** | `B4-1_공동구현_역할분담_v1.md` · `ContextScore_요소_그룹핑_v1.md` · `넬슨_감시그룹_센서값_v1.md` · `TTTM_이탈판정_정리_v1.md` · `Context_Score_알람_게이트_설계_v1.md`(§4 배점 가안) · `spc_consumer.py`(seam) · `nelson_engine.py`·`tttm_engine.py`(반환 계약) |
| **작성** | 팀원 B(송아름) · 2026-07-24 · 상태: **구현 완료** (개정 이력 하단) |

---

## 0. 결정 요약 (현재 정본)

> 이 슬라이스는 전부 구현·머지됨. 상태 바뀌면 이 줄을 고침.

- **[스코프] ✅ 완료**: `collector.py`(build_joined) · `axes/score_spc.py` · `axes/score_tttm.py` · config flat 키 · 캐시 배선(3a NullCache → 3b 실 캐시). **465 passed**(432 무회귀).
- **[D1] 축 = 무상태 순수 raw float** — `score_spc(violations, cfg)`·`score_tttm(tttm, cfg)`. cfg 주입. **0~100 clip·과도 ×0.5·pred 가중·Phase 게이팅은 전부 combine(공동)** — 축은 Phase·C42·타 축 모름. ✅
- **[D2] e2 지속성 = v0 보류(0)** — Nelson edge라 한 wafer로 "연속 유지" 판정 불가 → 무상태. `persistence_bonus` 키만 선등재. (N3 추세가 지속성 구조적 보상 / Step 6 episode.) ✅
- **[D3] joined 스키마(§3-2)** — `wafer_id·chamber_id·recipe_id·ts·violations·tttm·prediction·is_transient·is_qual`. `recipe_id` ✅ 승계(build_joined). 조인 키=wafer_id 1:1. ✅
- **[D4] seam = 6-튜플** — `(wafer_id, chamber_id, ts, violations, tttm_obj, recipe_id)`. 원형 `violations[]` 전달(축약 spc_flags 아님). `_to_spc_flags`는 Step 5 병렬 채널용 **유지**. ✅
- **[D5] 예측 캐시 = consumer 소유·주입** — collector는 `get`만(무변경). `get()` 축약키 → **collector가 §2 계약명으로 정규화**(`_normalize_prediction`). 결측 시 prediction=None으로 진행(대기 없음). ✅
- **[D6] 캐시 배선 3종 = consumer** — 인스턴스(from_config)·구독→upsert(`_valid` 앞·예외격리)·purge(monotonic). ✅ 완료.
- **[D7] A1 다스트림 집계 = max** · **캡 없음**(전역 clip만) · **is_transient = wafer 단위 bool**. (Step 6 튜닝 대상.) ✅
- **⏳ Step 5 선결(F1)**: 3b는 캐시 **채우기(upsert)만**, read(get)=production collector 어댑터=**Step 5**. A 발행기가 Step5 前 라이브면 "미조인 만료" WARNING → Step5 어댑터 결선 필요(§6).

---

## 1. 스코프

- **포함(B, 완료)**: Step 3 `collector.py`(seam 확장 + wafer_id 1:1 조인 → joined) · Step 4 `score_spc`·`score_tttm`(순수 raw float) · config `context_score_*` flat · 캐시 배선 3종 · 테스트.
- **stub만(A 합류)**: `combine`·`context_score.py` 오케스트레이터 = 주입식 뼈대(→ **Step4 공통 스펙**).

---

## 2. 배경 · 설계 · 근거 (본문 — 유지 대상)

### 2-A. 확정 결정 (근거 · 기각 대안)

**계약을 바꾸는 것 (D1~D3)**
1. **e2 지속성 = v0 보류(0)** — 근거: Nelson edge 트리거라 한 wafer 리스트로 "연속 유지" 불가 → `score_spc`는 무상태 순수. 기각: 상태 유지(엔진 episode 필요=Step 6).
2. **cfg = 주입** — `ContextScoreConfig.load()`(config_util 명시적 실패)를 함수 밖(오케스트레이터/컨슈머)에서 로드해 넘김. cfg에 `k_sigma` 포함.
3. **축은 raw 기여 반환**(음수 가능·무상한) — clip·할인·게이팅은 전부 combine. 근거: 축 진짜 독립(타 축·Phase·C42 모름) → 결합 정책 변경이 축에 안 번짐.

**기본값 (Step 6 튜닝 대상)**
4. **다스트림 A1 = max** — 근거: 보수·오탐 억제 우선. Step 6에서 상관 실측 후 합/soft-OR 검토.
5. **배점 = 설계 §4 가안(e2 제외) v0** — ⚠️ e2=0이라 설계 §5 예시2 총합 72 아니라 **62**(15+0+15+15+17). 게이트(≥31) 유지. (설계 예시 정정=doc-sync.)
6. **캡 없음 — 전역 clip만** — `stream_cap` 키 v0 미등재(`params.yaml:7` "null=명시적 에러" 규약 충돌·소비처 없음). 캡 개념은 튜닝 플랜만.
7. **is_transient = wafer 단위 bool** — 위반 중 `sensor_window=='transient'` 존재(실제 리터럴 `initial_limits.py:185`).

**예측 캐시 배선 (Step 3 · A Step2 연동)**
- **(a1) 캐시 = 주입-or-생성** — consumer `__init__` `prediction_cache=None` → 실 `PredictionCache.from_config(cfg)`. (기존 nelson/tttm 패턴, 테스트 fake 주입.)
- **(a2) collector 전달 = consumer 단일 소유 → `build_joined` per-call 주입.** 별도 공유 배선 없음.
- **(a3) `from_config(cfg: dict)`** — 무인자 아님(params 전체 dict 요구, `cfg.get("prediction_cache")`) → consumer가 yaml 로드해 전달.
- **(b) purge = 기존 `clock`(monotonic)/`_sweep_idle` 캐던스 재사용** — 별도 타이머·스레드 X. 주기=`spc.prediction_cache_purge_interval_sec`(잠정 60s, B절). **소유 분리: 캐시 데이터(ttl/max)=A `prediction_cache:` 섹션 / 캐던스=B.**
- **(f) 예측 dict 네이밍 정규화** — 근거: `joined["prediction"]`은 A(score_ae/pred)·B(B9·alert) **공유 인터페이스**. A `get()` 축약키를 그대로 흘리면 하류가 A 내부명(가변)에 커플링 → collector가 §2 계약명으로 매핑(`pred→predicted_c65` 등). 기각: passthrough(맵 확장) — collector 변경·계약 경계(A필드 only) 오염. **필드 확장 불요**(A entry에 하류 필요값 전부 존재) — 네이밍만.

### 2-B. 크로스파트 (A 캐시 — 해소됨)

- ✅ **A 캐시 착륙·대조 완료(2026-07-25, `29462cb`)**: `upsert(dict)->bool`·`get(wafer_id)->dict|None`·`purge_expired()->int` 이름·반환 일치. `from_config(cfg)` 인자 확정. payload 키 §2 준수. `prediction_cache:` 섹션(ttl 900·max 5000) 등재.
- ✅ **(f) 공유 인터페이스 계약명 읽기 — 해소(2026-07-28, A 코드 대조)**: `score_ae`가 `prediction.get("anomaly_score")`·`get("drift_score")`, `score_pred`가 `get("predicted_c65")`(+seam `phase`·`p95_threshold`)로 **계약명 읽음** = collector 정규화 출력과 일치. 축약키 읽는 곳 0건. **Step3-4 A 결정 8/8 완료.**

### 2-C. 이월 → Step 6 (상세=튜닝 플랜)

| 항목 | v0 | Step 6 |
| --- | --- | --- |
| e2 지속성 | 0(보류) | 엔진 episode 노출 후 가산 |
| 다스트림 A1 | max | 상관 실측 → 합/soft-OR |
| 배점·게이트 | §4 가안·31 | 동시 튜닝(미탐0 하 호출 최소) |
| 캡 | 없음 | 오탐 확인 후 stream_cap·e3 캡 |
| is_transient | wafer bool | 혼재 시 per-signal |
| Nelson 룰 프루닝 | 전체 활성 | 룰별 기여 채점 후 비활성 |
| (정정) AE Drift/Anomaly 라벨 | §4 표 뒤바뀜 | z=anomaly·밴드=drift로 정정 |

---

## 3. 구현 (as-built)

### 3-1. seam 변경 (`spc_consumer.py`)

```python
# 변경 후 (6-튜플)
self.collector((wafer_id, chamber_id, ts, violations, tttm_obj, recipe_id))
#   chamber_id = rows[-1]["chamber_id"]
#   recipe_id  = rows[-1]["recipe_id"](=C6) — 5b B9·score_pred p95 챔버×레시피 조회용(2026-07-27 승계)
#   ts         = _normalize_ts(min(r["timestamp"] for r in rows)) = wafer t0 → "+00:00"(now() 아님)
#   violations = nelson.feed(p) 원형 누적(축약 아님)
```

- **이유**: `score_spc`의 e1(룰점)·e3(위반크기)에 `current_value`·`control_limit_upper/lower`·`rule_id`·`sensor_window` 필요 — 축약형엔 없음.
- **ts = t0**: 위반 timestamp가 t0(`agg("C10","min")`, `nelson_engine.py:236`)라 seam ts도 t0로 통일(Incident 병합 이벤트시간 정렬 일관). violations=[](TTTM 단독)도 확보.
- **연쇄 수정(무회귀)**: `_tally_verify(..., bool(violations))` · `logger.info(... nelson=%s ...)` · `if not violations and not tttm_obj`.
- **`_to_spc_flags` 삭제 금지** — Step 5 `fdc.alert`의 `spc_flags` 병렬 채널(헌법 3-3 SHAP 독립) 재사용.
- **seam→`build_joined` 어댑터**: seam은 6-튜플 단일 인자. ⚠️ `build_joined` 6번째 위치인자는 `prediction_cache`, `recipe_id`는 그 뒤(keyword)라 **`build_joined(*p, cache)`는 recipe_id↔cache 뒤바뀜(버그)**. 올바른 예: `collector = lambda p: sink(build_joined(*p[:5], self.prediction_cache, recipe_id=p[5]))`. 현재 `main()` collector 미주입 → **production 결선=Step 5**.

**캐시 배선 3종 (consumer)**
- **① 인스턴스** — `__init__` `prediction_cache=None` → `PredictionCache.from_config(_load_params_dict())` · `TOPIC_PREDICTION` 상수 · `_last_purge_at`(clock 초기화) · purge interval 로드.
- **② 구독→upsert** — subscribe 4토픽(`fdc.prediction` 추가). ⚠️ **dispatch는 `_valid` 앞**(correction/agent 자리) — 뒤에 두면 raw 필수필드 미충족 `skipped_invalid` 무음 드롭. `cache.upsert()` try-except 격리(캐시 예외가 루프 안 죽임, 6-2).
- **③ purge** — poll 루프 `_sweep_idle()` 옆 `if clock()-_last_purge_at >= interval: purge_expired()`. **clock=monotonic**(NTP 후행·시각 역행에도 주기 정상).

### 3-2. joined 스키마 (`collector.build_joined`)

```
joined = {
  "wafer_id":     str,
  "chamber_id":   str,           # seam 전달
  "recipe_id":    str | None,    # seam 전달(rows[-1]["recipe_id"]=C6). 미지정 None
  "ts":           str,           # wafer t0("+00:00") — 위반과 동일 기준·TTTM 단독도 확보·now() 아님
  "violations":   list[dict],    # Nelson 원형(_make_violation) — 없으면 []
  "tttm":         dict | None,   # chamber_rollup(score·top_gap_sensor·reference_suspect·...)
  "prediction":   dict | None,   # collector가 A get() 축약키를 §2 계약명으로 정규화 {predicted_c65, drift_score, anomaly_score, shap_top3, is_qual, ts} — 결측 None
  "is_transient": bool,          # violations 중 sensor_window=='transient' 존재
  "is_qual":      bool,          # prediction.is_qual 승계 — 없으면 False
}
```
- 결측 정책: prediction 없으면 None으로 진행(대기 없음). AE·pred 축 0 기여(combine). SPC/TTTM 알람 지연 없음·로그만.

### 3-3. `score_spc(violations, cfg) -> float` (A1 그룹)

> §2-A1: {e1 룰점·e2 지속성·e3 위반크기} = 같은 스트림 파생 → 합산 금지·포화 집계.

1. `violations`를 스트림키 `(chamber_id, recipe_id, step, sensor_window, sensor_id)`로 그룹핑.
2. **스트림 내부(포화)**:
   - `e1` = 스트림 룰 중 **최대** `cfg.rule_base[rule_id]`(룰 개수 합산 금지 — 대표룰 1개).
   - `e3` = `초과_σ × cfg.size_per_sigma`, `초과_σ = max(0, (current−UCL)/σ or (LCL−current)/σ)`, **`σ = (UCL−LCL)/(2×cfg.k_sigma)`**(k_sigma=`limit_engine.control_limit_k_sigma` 재사용·TTTM sigma_ref 동일식).
   - **σ 가드**: `σ≤0`(UCL−LCL≤0 퇴화)이면 `e3=0`(ZeroDivision 회피). **`e1`은 유지**(σ-무관 룰 N2·N3·N4 발행).
   - **비대칭 분위수 밴드**: 좌우 비대칭이라 전폭/2k 단일 σ는 꼬리 근사(엔진 sigma_ref 동일 한계). v0 수용·Step 6 side별 검토.
   - `e2` = 0(v0). `stream_score = e1 + e3`.
3. **스트림 간**: `A1 = max(stream_score)`. 위반 0 → 0.0.
4. 반환: raw float(clip 없음).
- **방어(B3)**: 비-dict 위반 원소 skip · 키 결측 `.get`+None 가드(부록/개정 이력).

### 3-4. `score_tttm(tttm, cfg) -> float` (A2 그룹)

> §2-A2: {e4 score(+)·e5 reference_suspect(−)} = net.

1. `tttm is None`(또는 빈) → 0.0.
2. `e4`: `score(=|gap_σ|) ≥ cfg.tttm_critical(3.0)` → `tttm_critical_pts(30)` · `≥ tttm_warning(2.0)` → `tttm_warning_pts(15)` · 그 외 0. (임계는 기존 spc 키 재사용, 신규는 `*_pts`만.)
3. `e5`: `reference_suspect` True → `reference_suspect_penalty(20)` 감점.
4. 반환: `A2 = e4 − e5`(음수 허용 — 참조오염이 총점 끌어내림).
- **방어(B3)**: `score` 비수치→0 취급(`>=` TypeError 방지).

### 3-5. collector 뼈대 · config

- `build_joined(wafer_id, chamber_id, ts, violations, tttm_obj, prediction_cache, recipe_id=None)` — §3-2 조립. 순수(부작용 0). `prediction_cache`는 `get(wafer_id)` 인터페이스만 의존. collector 자체는 무변경(A 캐시 실물 돼도 코드 불변).
- **config(`params.yaml` spc 절 flat)**: `context_score_rule_base`(N1:10·N3:15·그외 12)·`_size_per_sigma`(5)·`_persistence_bonus`(10 미사용)·`_tttm_warning_pts`(15)·`_tttm_critical_pts`(30)·`_reference_suspect_penalty`(20)·`_transient_discount`(0.5)·`prediction_cache_purge_interval_sec`(60). `stream_cap` 미등재. k_sigma·tttm 임계는 기존 키 재사용. (ttl 900·max 5000 = A `prediction_cache:` 섹션.)

---

## 4. 테스트 플랜 (`test_axes.py`·collector·consumer)

- **score_spc**: 예시1 A1≈10.5 · 위반0→0 · UCL/LCL 양방향 · **스트림 내부 max**(N1+N3 → e1=max(10,15)=15, 합산 25 아님) · **스트림 간 max** · **σ 가드**(UCL==LCL → e3=0·e1 유지).
- **score_tttm**: 2.3→15 · 3.1→30 · suspect→−20 · None→0 · **net 음수**(2.3+suspect→−5).
- **collector**: 세 채널 wafer_id 정합 · prediction None 진행 · is_transient 리터럴 · is_qual 승계(없으면 False) · **ts=wafer t0**(TTTM 단독도) · recipe_id 승계.
- **spc_consumer 무회귀**: seam 6-튜플 갱신 후 무회귀(432→465, 캐시 케이스 포함).

---

## 5. 헌법 체크

- **6-1**: 배점·할인계수 cfg · logging(결측 로그) · docstring · 매직넘버 cfg. ✅
- **6-2**: consumer 역직렬화 skip · `cache.upsert` 예외 격리(루프 생존). ✅
- **3-3**: `_to_spc_flags`(SHAP 독립 병렬 채널) 유지 · 축은 rule 순위 미개입. ✅
- **1-2**: 이 슬라이스 fdc.alert 발행 안 함(=Step 5). **1-3**: 미래정보 없음. **3-1**: `src/common/` 미등재(이월 → PM). ◐
- **4-3**: flat 신규 키 → `config_파라미터_합의안` doc-sync(PM). ◐

---

## 6. 크로스파트 요약 (A · C · PM)

| 대상 | 항목 | 결정 vs 전달 | 상태 |
| --- | --- | --- | --- |
| **A** | (f) score_ae/pred가 **계약명**(`predicted_c65`…) 읽기 = 공유 인터페이스 | 공동 확정 | ✅ 완료(2026-07-28, 코드 대조) |
| **A** | 캐시 인터페이스(upsert/get/purge·from_config) | 대조 | ✅ 완료(2026-07-25) |
| **PM** | config flat 키 doc-sync(`config_파라미터_합의안`) · 설계 §5 예시2 총합 72→62 정정 | doc-sync | ⏳ |
| **PM** | `src/common/` 소유 3-1 등재(미등재 이월) | 승인 | 느긋 |
| **Step 5(B)** | production collector 어댑터(reader) — A 발행 라이브 前 결선(미조인 만료 방지, F1) | 선결 | ⏳ Step 5 |
| **C** | — 이 슬라이스 직접 의존 없음(joined는 내부, C는 Step 5 fdc.alert 소비) | 없음 | - |

---

## 개정 이력

> 덧붙이기는 여기에만.

- **2026-07-24**: 초안 + **서브에이전트 코드대조 검토 반영본**(blocker 4·반영 6건) — cfg k_sigma 포함·seam ts=t0·σ 가드·스트림 max anti-double-count·is_transient 리터럴 확인·설계 §5 총합 62 정정.
- **2026-07-24**: A 캐시 착륙 지연 → **Step 3 2단계 분할**(3a 즉시·A무관 / 3b A착륙 후). 예측 캐시 배선 결정(a1~b3) 추가. score_spc/score_tttm+test_axes ✅ 완료(20 테스트).
- **2026-07-24 [3a]**: collector(build_joined)·seam 변경(spc_flags→violations·chamber_id/ts)·NullCache 플레이스홀더 ✅ 머지(432 무회귀).
- **2026-07-25**: **A 캐시 착륙·대조 완료**(`29462cb`) — 인터페이스 일치·`from_config(cfg)` 확정·(f) get 축약키→계약명 정규화 결정.
- **2026-07-26 [3b]**: live 캐시 배선 3종(from_config 교체·구독→upsert `_valid` 앞·monotonic purge) ✅ 완료(465 passed). **Step5 선결(F1)** 표면화: reader=Step5 어댑터.
- **2026-07-27**: seam 5→**6-튜플**(recipe_id 승계, 5b B9·score_pred p95 공유). joined §3-2에 recipe_id 추가. 어댑터 예시 버그(`build_joined(*p, cache)` recipe↔cache 뒤바뀜) 정정.
- **2026-07-28**: score_spc/score_tttm B3 방어 가드(비-dict·비수치) 추가. **템플릿(`_스펙플랜_템플릿_v1`) 3단 구조로 재편**(정본 요약/본문/개정 이력 분리). **(f) 공유 인터페이스 계약명 읽기 해소** — A `score_ae`/`score_pred` 코드 대조로 계약명 읽기 확인 → **A 결정 8/8 완료**.
