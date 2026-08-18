# B3 구현 지시서 — 하네스 모드 B (오프라인 엔진 리런)

> Claude Code 인계용. 이 문서 하나로 착수 가능하도록 사전 조사·결정을 담았다.
> 작성: 팀원 B · 2026-07-30 (결정 4건 반영 · v1.1) · 브랜치 `feat/b4-1-step6-tuning`
> 기준 상태: B2(하네스 모드 A·채점기 골격) \+ W4(persistence) 완료 · 테스트 918 passed / 3 skipped

> **✅ 구현 완료 (2026-07-30) — `analysis/step6/replay.py`(334줄) + `tests/test_replay.py`(13 테스트).**
> 완료기준 8/8 충족 · 전체 **934 passed 무회귀** · 라이브 코드 0줄 수정. 착수 중 결정 2건 반영:
> **① anchor = 오프라인 CSV(옵션 A, §2 D1)** — DB(SIM_CH_\* offset)가 C24_0 과 직접 비교 불가.
> **② 표본선택 ⓒ 하이브리드(§2 D5·§4-1)** — synthetic R1/R5/R9(다중에피소드 C6_1)은 lenient 폴백.
> **R1 대조 = train_data.csv 로 정확 재현(오차 ~2e-13, §4-2).** 실측: synthetic 13레짐 skip 0.

---

## 0. 먼저 읽을 것

| 파일 | 왜 |
| --- | --- |
| `CLAUDE.md` | 프로젝트 헌법 — 특히 1-3(누수) · 3-1(디렉토리 소유권) · 6-1(매직넘버) · 6-2(예외 격리) · 6-4(센서 C코드) · 7장(자주 하는 실수) |
| `Docs/B4-1_Step6_검증실행계획_B_v1.md` | **정본 계획** — §3 W2(모드 A/B 경계) · §4 B3 |
| `analysis/step6/rescore.py` | 모드 A. **모드 B의 출력이 이것의 입력**이다 |
| `analysis/step6/results/t19_examples_v0.md` | 배점 현황·게이트 이슈 |

---

## 1. 목표

**raw CSV → 엔진 리런 → `joined` JSONL** 파이프라인을 만든다.

모드 A는 `joined` 를 받아 **점수만** 다시 매긴다. 그런데 **룰을 끄면 위반 dict 자체가 생성되지
않아** `joined` 가 달라진다 → 모드 A로는 불가. 그래서 엔진부터 다시 도는 경로가 필요하다.
이것이 T18(룰 프루닝)·T14(집계 대안)·T3(분위수)의 전제다.

```
raw CSV (synthetic_1y)
  → ① 레짐 분할(C33 리셋) + 레짐별 관리선
  → ② 웨이퍼 요약 → Point 목록
  → ③ NelsonEngine.feed(point) → 위반 목록
  → ④ build_joined(...) → joined dict
  → ⑤ JSONL 덤프 (+ 메타)
       ↓
     rescore.py (모드 A) 가 그대로 소비
```

**산출물**: `analysis/step6/replay.py`(파일명 재량) + 단위 테스트 + 실행 메타.

---

## 2. 확정된 결정 (2026-07-30, B·사용자 합의)

| # | 항목 | 결정 | 근거 |
| --- | --- | --- | --- |
| **D1** | 관리선 조달·anchor | **오프라인 CSV anchor** (구현 확정 2026-07-30, 옵션 A): `initial_limits_v1.csv`(값·C24_0 무오프셋) ⋈ `monitoring_whitelist_v1.csv`(`method`) | ~~DB 로드~~ 는 `control_limits`가 **SIM_CH_\*(오프셋)**이라 `C24_0`(D4)과 직접 `==` 안 됨(offset만큼 center·ucl·lcl 상이, sigma만 동일). CSV에 method 없는 문제는 **whitelist CSV의 `method` 조인**으로 해소. anchor=DB의 **시딩 원본**이라 offset 없이 전 필드 정확 비교 |
| **D2** | 레짐 처리 | **2층 — PM(레짐)마다 관리선을 재산출해 갈아끼운다** | 라이브는 PM마다 리베이스한다(헌법 1-1). R0 관리선 고정으로 1년을 돌리는 것은 **시스템이 하지 않을 행동**이라 T1으로 쓸 수 없다 |
| **D3** | `limit_version` | **레짐별 `v1`~`v13` 순차 부여** | D2의 귀결. 엔진은 `pm_count` 증가(레짐 경계)로 window flush + `limit_version` 변경으로 rebaseline → 경계 처리 자동 정합 |
| **D4** | `chamber_id` | **원본 `C24_0` 그대로** (재네이밍 금지) | `SIM_CH_*` 는 시뮬레이터가 **오프셋·노이즈를 얹은** 값이라 우리 데이터와 **다른 것**이다. 같은 이름을 쓰면 나중에 라이브 덤프와 무심코 섞여 사과-오렌지 비교가 된다. 이름이 다르면 안 섞여서 안전하다 |
| **D5** | 표본선택 하이브리드(ⓒ) | **단일블록 C6_1=strict / 다중에피소드=lenient 폴백**(2026-07-30 구현) | synthetic R1/R5/R9은 C6_1이 흩어져(각 6·다·다 에피소드) strict 정산이 깨진다. 하드 실패 대신 **C6_1 전부 제외·C6_0 전체(−seasoning)로 폴백 + 경고**해 조용한 손실 없이 커버(§4-1). clean 레짐은 strict라 anchor 정합 유지 |

> **구간 선택은 호출자가 df를 필터해 전달**한다(케이스별 구간 상이 — T1↔레짐 일치 / T11·T18↔표본
> 많을수록 유리). `run_replay(df, ...)`는 넘어온 df의 전 레짐을 처리한다. **R1 대조는 anchor 출처인
> `train_data.csv`로** 한다(단일블록 → 정확 재현). synthetic 전체 replay는 D5로 R1/R5/R9 커버.

---

## 3. 확인된 사실 (조사 완료 — 재조사 불필요)

### 3-1. 데이터 위치·구조

경로: `_to_Delete/synthetic_1y/synthetic_1y/` *(정리 중인 위치 — 이동됐으면 `events_ledger.csv` 로 찾을 것)*

| 파일 | 내용 |
| --- | --- |
| `full_year_2018-12-01_2019-11-30.csv.gz` | 66MB · **834,036 행** · **80,294 wafer** · C코드 평면 컬럼 |
| `synth_2019-MM.csv.gz` | 월별 분할(02~11). **개발·테스트는 이걸로** |
| `events_ledger.csv` | 주입 이벤트 **16건** — `event_id,kind,sensor,wafer_start,wafer_end,magnitude_sigma` |
| `pm_ledger.csv` | PM **11건** — `time,kind`. ⚠️ 파싱 시 `format="ISO8601"` 필요(소수점 유무가 섞여 있음) |

- **`C10` = epoch 초**(시간 컬럼). `C24` = `C24_0` 단일. `C6` = `C6_0`(79,956) / `C6_1`(338, 실험).
- `C7`(step) = 1/4/5/6/7. `C42` = 0/1(과도 플래그). `C64` = wafer id.
- 예측(`C65` 계열 A 산출물)은 **없다** — raw 센서 데이터다(§4-4).

### 3-2. 레짐 구조 — **C33 리셋 12회** (pm_ledger 11회와 다름)

```
C33 리셋 : [3692, 12313, 17481, 23268, 28811, 39367, 44789, 51099, 56711, 67093, 72753, 77562]
pm_ledger:        12313, 17481, 23268, 28811, 39367, 44789, 51099, 56711, 67093, 72753, 77562
                 ↑ 3692 가 pm_ledger 에 없다
```

**`3692` 는 `limits/initial_limits_v1_meta.json` 의 `"reset_position": 3692` 와 같다** — 즉 DB
관리선이 산출된 세그먼트의 시작점이다. `pm_ledger` 는 합성 시 주입한 PM만 기록한 것으로 보인다.

⇒ **레짐 경계는 `C33` 리셋으로 잡는다**(`determine_sample_wafers` 도 C33을 쓴다). `pm_ledger` 를
쓰면 R1 경계를 놓친다.

| 레짐 | wafer 범위 | 장수 | 이벤트 | 앞1000장 오염 | C6_1 |
| --- | --- | ---: | ---: | --- | ---: |
| R0 | 0~3691 | 3,692 | 0 | | 0 |
| **R1** | **3692~12312** | **8,621** | 5 | ⚠️ 2 | 98 |
| R2 | 12313~17480 | 5,168 | 1 | ⚠️ 1 | 0 |
| R3 | 17481~23267 | 5,787 | 1 | | 0 |
| R4 | 23268~28810 | 5,543 | 3 | | 0 |
| R5 | 28811~39366 | 10,556 | 0 | | 118 |
| R6 | 39367~44788 | 5,422 | 0 | | 0 |
| R7 | 44789~51098 | 6,310 | 0 | | 0 |
| R8 | 51099~56710 | 5,612 | 2 | | 0 |
| R9 | 56711~67092 | 10,382 | 3 | ⚠️ 1 | 122 |
| R10 | 67093~72752 | 5,660 | 1 | ⚠️ 1 | 0 |
| R11 | 72753~77561 | 4,809 | 0 | | 0 |
| R12 | 77562~80293 | 2,732 | 0 | | 0 |

**R1 이 DB 관리선의 출처 레짐**이다(산출 구간 wafer 5125~11938 · PM 0회 · 단일 레짐).

### 3-3. 이어붙일 seam

| 위치 | 시그니처 | 용도 |
| --- | --- | --- |
| `nelson_engine.py:40` | `Point(group_key, wafer_id, timestamp, value, pm_count, limit_version)` | 엔진 입력 |
| `nelson_engine.py:62` | `NelsonEngine(limits, whitelist, active_rules=RULES, time_gap_hours=None)` | 판정 |
| `nelson_engine.py:116` | `.feed(point) -> list[dict]` | 위반 반환 |
| `collector.py:87` | `build_joined(wafer_id, chamber_id, ts, violations, tttm_obj, prediction_cache, recipe_id=None)` | joined 조립 |
| `control_limits_loader.py:43` | `load(engine) -> (limits: dict, whitelist: set)` | DB 관리선(`method` 포함) |
| `initial_limits.py` | `LimitConfig.load()` · `add_derived_features` · `build_wafer_summaries` · `compute_limits` · `determine_sample_wafers` | 레짐별 산출 |
| `qual_snapshot_loader.py` | `normalize_group_key(C24, C6, C7, sensor_window, sensor_id)` | 그룹키 — **직접 만들지 말 것** |

### 3-4. 좋은 소식 ① — 엔진 파일을 고치지 않아도 된다

실행계획 §3 W2 는 *"`_active_specs` seam 파라미터화(엔진 파일 수정 최소)"* 라고 적었으나,
**확인 결과 `active_rules` 가 이미 생성자 인자다**:

```python
NelsonEngine(limits, whitelist, active_rules=RULES, time_gap_hours=None)
```

⇒ T18 룰 프루닝은 **필터한 리스트를 넘기기만 하면 된다. 엔진 수정 0.**
(`_active_specs` 는 그 위에서 method/σ 조건을 추가로 거르는 내부 함수 — **건드리지 말 것**.)

### 3-5. 좋은 소식 ② — CSV 는 이미 배치 형식이다

`_aggregate_to_points(rows, limits)`(`spc_consumer.py:137`)는 **라이브 `fdc.raw`(중첩 dict)를
배치 형식으로 되돌리는** 함수다. `synthetic_1y` CSV 는 **이미 C코드 평면 컬럼**이라 그
역리네이밍 단계가 불필요하다.

⇒ `_aggregate_to_points` 를 호출하지 말고 **그 내부 단계만** 재사용한다:

```
add_derived_features(df) → build_wafer_summaries(df) → normalize_group_key → Point
```

산식을 재구현하면 관리선과 **사과-오렌지 비교**가 되어 판정이 붕괴한다
(`_aggregate_to_points` docstring "결정 3").

---

## 4. 함정 — 반드시 처리할 것

### 4-1. ★ 레짐별 관리선 산출 (D2 구현부)

**목표**: 레짐 Rn 의 앞부분에서 관리선을 산출하고, 그 레짐 구간엔 그 관리선을 적용한다.

**⚠️ `determine_sample_wafers` 를 그대로 쓸 수 없다.** 이 함수는 **마지막 C33 리셋 세그먼트만**
본다(`reset_idx[-1]`). 레짐별로 쓰려고 df 를 잘라 넘기면 조각 안에 리셋이 없어
`ValueError("C33 리셋 지점을 찾지 못했습니다")` 가 난다.

**라이브 코드 수정은 금지**(§5)이므로 다음 중 하나로 우회한다:

- **권장**: `compute_limits(summaries, cfg)` 를 **직접 호출**하고, 표본 선택(seasoning 제외 등)은
  `determine_sample_wafers` 의 규칙을 **오프라인에서 재현**한다 — `cfg.seasoning_wafers` 만큼
  레짐 앞을 버리고, `C6_1`(실험) 블록을 제외.
- 대안: 레짐 시작 직전 wafer 를 1장 포함시켜 잘라 리셋이 감지되게 한다(트릭 — 권장하지 않음).

**산출 파라미터는 `LimitConfig.load()` 로 params.yaml 에서 읽는다** — 하드코딩 금지(헌법 6-1).
anchor 와 같은 cfg 를 써야 R1 대조(§4-2)가 성립한다.

**주의 — 레짐 앞부분 이벤트 오염**: R1·R2·R9·R10 은 앞 1000장에 주입 이벤트가 있다(§3-2 표).
산출 구간에 이벤트가 걸리면 **이상이 정상 범위로 흡수되어 미탐이 늘어난다.** 레짐마다
산출 구간과 `events_ledger` 를 대조해 겹치면 **경고 로그 + 메타에 기록**한다(자동 회피는 하지 말 것 —
구간을 임의로 옮기면 재현성이 깨진다. 사람이 판단하도록 드러내기만 한다). *(이벤트 겹침 대조는
후속 — 현 구현은 mode·표본수만 메타 기록. events_ledger 대조는 T1 착수 시 배선.)*

**✅ `C6_1` 비연속 — ⓒ 하이브리드로 해소 (구현 확정 2026-07-30, 원 계획 개정)**: R1·R5·R9 은
`C6_1` 이 **다중 에피소드**(실측 R1 6·R5·R9 다에피소드)라 strict "복귀블록 뒤" 정산이 깨진다.
~~`RuntimeError` 를 그대로 재현~~ 대신 **strict(단일블록) / lenient(다중에피소드) 하이브리드**로 간다
(D5): 정산이 깨지면 하드 실패가 아니라 **C6_1 전부 제외·C6_0 전체(−seasoning)로 폴백 + 경고 로그**.
조용한 손실이 아니라(모든 C6_0 명시 사용) 투명하게 드러낸다 — §4-1 "드러내기" 정신은 유지하되
R1/R5/R9(주입 이벤트 레짐)을 skip 없이 커버한다. `select_regime_sample` 이 `meta["mode"]` 로 경로
기록. **실측: synthetic 13레짐 중 R1/R5/R9=lenient, 나머지 10개=strict, skip 0.**

### 4-2. ★ R1 대조 — 산출 파이프의 자기검증 (구현 완료)

레짐별 산출 로직이 옳은지 확인하는 **유일한 객관적 수단**이다:

> **R1 에 대해 산출한 관리선 == anchor(`initial_limits_v1.csv`)** 인가?

**대조 기준 = 시딩 원본 CSV** (옵션 A·D1): DB `control_limits` 는 SIM_CH_\*(오프셋)이라 `C24_0` 과
직접 `==` 안 되므로(sigma만 offset 불변), **offset 없는 시딩 원본 `initial_limits_v1.csv`(C24_0)** 와
대조한다. R1 이 anchor 의 출처 레짐이므로 같은 `LimitConfig` 산출은 **같은 값이 나와야 한다.**
어긋나면 산출 파이프에 버그가 있고, 그 상태로 R2~R12 를 산출하면 **모든 후속 숫자가 조용히 틀린다.**

- **⚠️ synthetic R1 은 C6_1 다중에피소드**라 anchor(단일블록 train_data 로 시딩)와 표본이 달라진다
  → **R1 대조는 anchor 의 실제 출처인 `train_data.csv`(단일 C33 리셋·단일 C6_1)로** 한다.
- **✅ 실측 결과**: train_data R1 표본 **6,814 정확 일치**, 45그룹 전부 커버(누락 0), center/sigma/
  ucl/lcl **최대 오차 ~2e-13**(부동소수점 노이즈) → **실질 정확 재현**. 허용오차 `< 1e-9` 로 테스트 고정
  (`test_replay.py::test_r1_reconstruction_matches_anchor`, gated on train_data.csv).
- 이 대조를 **테스트로 고정**한다.

### 4-3. `pm_count` · `limit_version` 주입

`Point` 가 둘 다 요구하고, 엔진은 **레짐 flush** 를 한다(`pm_count` 증가 또는 `limit_version`
변경 시 window 비움). 미처리 시 PM 전후가 한 창에 섞여 위반이 폭증한다.

- `pm_count`: **C33 리셋 기준** 누적 카운트(§3-2). `pm_ledger` 아님.
- `limit_version`: **레짐별 `v1`~`v13`**(D3). R0=`v1`, R1=`v2`, … 처럼 순차 부여하고
  매핑을 메타에 기록한다.

### 4-4. TTTM·AE 축은 비어 있다 — 정상이다

- **TTTM**: fleet median 기반인데 챔버가 하나(`C24_0`)라 비교 대상이 없다 → ≈ 0.
  **억지로 4챔버를 복제하지 말 것**(§5) — 오프셋·노이즈는 시뮬레이터 소유(헌법 3-1)이고,
  그 값은 현재 AE 포화 원인으로 **논쟁 중인 파라미터**다. 임의 재현은 답을 가정하는 순환논리다.
- **AE·pred**: raw 데이터라 A 예측 스트림이 없다. `build_joined` 에 **빈 `prediction_cache`**
  를 주면 `prediction=None` → `score_ae(None)`·`score_pred(None)` = 0. 무크래시 경로는
  테스트로 고정돼 있다(`test_prediction_absent_no_crash`).

⇒ **모드 B 는 "SPC 축 실험 장비"다.**

| 케이스 | 모드 B 단독 | |
| --- | --- | --- |
| T18 룰 프루닝 / T11 공발화 / T14 집계 / T7 강도-점수 | ✅ 충분 | **본래 목적** |
| T1 기준선 / T3 분위수 | ⚠️ **잠정** | TTTM·AE 빠져 점수가 실제보다 낮게 나옴 |

⇒ **모드 B 산출로 G8(배점·임계 확정)을 하면 안 된다.** 룰 레벨 분석만 확정 가능.

### 4-5. 실행 메타를 반드시 남긴다 (재현성)

덤프와 같은 위치에 메타를 쓴다. 이게 없으면 숫자를 나중에 해석할 수 없다:

```json
{"source": "offline_mode_b",
 "chamber_id": "C24_0",
 "wafer_range": [28811, 39366],
 "regime": "R5",
 "limits": {"origin": "computed", "limit_version": "v6",
            "sample_range": [28811, 29311], "n_used": 500,
            "event_overlap": []},
 "limit_config": {"k_sigma": 3.0, "rolling_n": 500, "seasoning_wafers": 10},
 "active_rules": ["N1","N2","N3","N4","N5","N6","N7","N8"],
 "tttm": "disabled(single_chamber)", "prediction": "absent"}
```

### 4-6. 규모 — 개발은 월별 파일로

`full_year` 는 834k 행이다(압축해제만 1.6초, 파싱·엔진은 훨씬 오래). 개발·테스트는
`synth_2019-03.csv.gz` 같은 월별 파일로 하고, 전량 실행은 파이프가 검증된 뒤에 한다.

---

## 5. 제약 (헌법)

- **라이브 코드 수정 금지.** `nelson_engine.py`·`tttm_engine.py`·`collector.py`·`spc_consumer.py`·
  `initial_limits.py`·`control_limits_loader.py` 는 **읽기 전용으로 재사용**한다.
  부득이 수정이 필요하면 **먼저 사유를 보고**할 것(§3-1 디렉토리 소유권).
- **산식 재구현 금지**(§3-5) — 배치 함수를 호출해 쓴다. `normalize_group_key` 도 직접 만들지 말 것.
- **매직넘버 금지**(6-1) — 임계·구간·산출 파라미터는 인자 또는 `params.yaml`(`LimitConfig.load()`).
- **센서는 C코드**(6-4) — 표시명(DC_Bias 등) 하드코딩 금지.
- **`assert` 로 가드 작성 금지** — 명시적 `raise ValueError`(7장: `python -O` 로 방어선 소실).
- **`json.loads` 성공을 dict 로 가정 금지** — `isinstance(dict)` 가드(7장).
- **`print()` 금지** — `logging`(6-1).
- **`params.yaml` 정본 값 변경 금지** — 실험값은 인자 주입(모드 A `override()` 와 같은 원칙).

---

## 6. 완료 기준 — ✅ 8/8 달성 (2026-07-30)

1. ✅ 월별/full 파일 → `joined` JSONL 생성 (스모크: train_data 11,939 joined)
2. ✅ 그 JSONL 을 `rescore.load_joined()` → `rescore.rescore()` 가 **그대로** 소비 (테스트+스모크)
3. ✅ **★ R1 대조 통과** — 산출 관리선 == anchor(`initial_limits_v1.csv`) (§4-2, 오차 ~2e-13). **테스트 고정**
4. ✅ 레짐별 관리선 갈아끼움 — 경계에서 `pm_count` flush + `limit_version` v1→v2 (테스트+스모크)
5. ✅ `active_rules` 필터 → **위반 감소** (T18 준비 — `test_run_replay_active_rules_reduce_violations`)
6. ✅ **실행 메타 기록**(§4-5) — `<out>.meta.json` (레짐별 mode·표본수·버전·config·active_rules). *이벤트 겹침 대조는 후속(T1 배선)*
7. ✅ 단위 테스트 13건 — 레짐분할·표본선택(strict/lenient)·anchor·overlay·R1대조·룰필터·왕복
8. ✅ **전체 green** — **934 passed** (agent_b_spc + common context_score, 실 DB 포함)

> **산출물**: `analysis/step6/replay.py` — 공개 함수 `split_regimes` · `select_regime_sample` ·
> `load_anchor`/`method_map_from_anchor` · `compute_regime_limits` · `compare_to_anchor` · `run_replay`.

---

## 7. 하지 말 것

- ❌ 챔버 4개 복제 (§4-4) — 시뮬레이터 가정을 주입하는 셈
- ❌ `chamber_id` 를 `SIM_CH_*` 로 재네이밍 (D4) — 오프셋이 얹힌 라이브 값과 **다른 것**이다
- ❌ 모드 B 산출로 배점·임계 확정 (§4-4)
- ❌ `_aggregate_to_points` 를 억지로 호출 (§3-5)
- ❌ 이벤트 겹침을 **자동 회피** (§4-1) — 드러내기만 하고 판단은 사람이
- ❌ 레짐 경계를 `pm_ledger` 로 잡기 (§3-2) — R1 경계를 놓친다
- ❌ R1 대조를 건너뛰고 R2~R12 산출 (§4-2) — 버그가 조용히 전파된다
