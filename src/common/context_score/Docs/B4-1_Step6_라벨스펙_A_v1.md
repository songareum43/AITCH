# B4-1 Step6 — 라벨 스펙 (A 리플레이 → B 오탐/미탐 채점) v1

> 작성: 팀원 B(송아름) · 2026-08-04 · 대상: 팀원 A(민지)
> 목적: A의 P0-3 리플레이가 내는 **정답 라벨(주입 구간)** 을 B의 `label_eval` 채점기가 읽을 수 있게,
> **어떤 필드를 어떤 형식으로 보장해야 하는지** 계약으로 못박는다.
> 근거: `src/simulator/scenario_injector.py`(시나리오 스키마) · `label_eval.py`(③ 채점기) · P0-3 handoff(`B4-1_Step6_P0-3_리플레이_handoff_A_v1.md`, 덤프 스키마)

---

## 0. 한 줄 — A는 새 형식 안 만들어도 됩니다

**라벨 소스 = 이미 있는 시나리오(`sim_events`) 스키마 그대로.** A는 리플레이를 돌리고 시나리오 정의만
완전하게 채우면 되고, **B가 어댑터로 `label_eval` 매니페스트를 생성**한다. 이 문서 = *"B 어댑터가
필요로 하는 시나리오 필드 + 덤프 조인 키"* 의 계약. (리플레이 실행법·덤프 스키마는 P0-3 handoff 참조.)

> ⛔ **`sim_events`는 오프라인 채점 전용 답안지 — 라이브 파이프라인은 절대 조회 금지**(누수, 헌법 1-3). 상세 §6.

```
A 산출: 시나리오(sim_events) + joined 덤프(chamber_wafer_index 포함)
              │  B 어댑터(label_adapter)
              ▼
   label_eval 매니페스트  [{chamber_id, sensor_id, wafer_ids[], ground_truth}]
              │  label_eval.evaluate_labels
              ▼
   오탐률(정상구간 발화) · 미탐률(주입센서 미발화) · 탐지지연 · 룰별 분해
```

---

## 1. 라벨 소스 = 시나리오(sim_events) 스키마

`scenario_injector.normalize_scenario`가 강제하는 필드 (= A가 보장할 것):

| 필드 | 타입 | 필수 | 의미 |
|---|---|---|---|
| `scenario_id` | str | ✅ | 시나리오 식별자 (예: `CHAIN-drift-ch3`) |
| `pattern` | str | ✅ | `drift`·`shift`·`spike`·`oscillation`·`pm_reset` 중 |
| `chambers` | list[str] | ✅ | 주입 대상 챔버 (예: `["SIM_CH_3"]`) — 공통원인은 다중 |
| `sensor` 또는 `sensors` | str/list | ✅ | 주입 대상 센서 (예: `C11` / `["C17"]`) — storm은 다중 |
| `start_after_wafers` | int | ✅ | 주입 시작 = 챔버별 통산 순번(1-based) |
| `duration_wafers` | int | ✅* | 주입 지속 길이. **drift 필수** · spike=1(자동) · shift/oscillation도 넣어줄 것 |
| `ground_truth` | str | ✅ | 라벨 (아래 §3 — **fault vs normal 구분 필수**) |
| `magnitude_sigma` | float | ✅** | 주입 강도(σ, pm_reset 면제) — 채점엔 불요, T7 강도 스윕용 |
| `period_wafers` | int | oscillation | 교대 주기 (기본 매 wafer) |

`*` spike는 duration=1 자동이라 생략 가능, 그 외(drift·shift·oscillation)는 **반드시** 넣어야 주입 창이
"1장(spike)"으로 오판되지 않는다. `**` pm_reset은 magnitude_sigma 면제.

---

## 2. 조인 = `chamber_wafer_index` ↔ 주입 창

덤프의 각 wafer는 `chamber_wafer_index`(챔버별 통산 순번, 1-based — P0-3 handoff §2)를 갖는다.
어댑터는 이걸로 **어느 wafer가 주입 구간인지** 판정한다:

```
주입 창(chamber, sensor) = { wafer :
    wafer.chamber_id ∈ scenario.chambers
    AND wafer.sensor  = scenario.sensor(s)          # 센서 스코프
    AND start_after_wafers ≤ wafer.chamber_wafer_index < start_after_wafers + duration_wafers }
```

- **웨이퍼 신원 = (chamber_id, wafer_id)** — 시뮬이 같은 wafer 를 여러 챔버에 복제하므로 챔버 스코프.
- 그 창의 wafer_ids 를 모아 `{chamber_id, sensor_id, wafer_ids[], ground_truth}` 로 만든다.
- **주입 창 밖 전부 = 정상**(오탐 분모).

---

## 3. ground_truth 구분 — fault(탐지 대상) vs normal(억제 대상)

`label_eval`은 **fault `type`만 "탐지해야 할 사건"(미탐 검증 대상)** 으로 본다. 각 시나리오 실제
`ground_truth.type`을 분류하면:

| ground_truth.type | 시나리오 | 분류 | 근거 |
|---|---|---|---|
| `baseline_shift` | drift_c11 | ✅ **fault** | 실드리프트 — SPC 탐지 대상 |
| (spike/hard_fault) | hard_fault_spike_c31 | ✅ **fault** | 경성 고장 |
| `control_hunting` | oscillation_c62 | ✅ **fault** | 발진(N4) — 정비 대상 |
| `multi_sensor_shift` | alarm_storm_ch2 | ✅ **fault** | 다중센서 storm |
| `regime_transition` (verdict=quiet) / `pm_reset` | qual_quiet | ⛔ **normal** | 정상 복귀 — 발화 시 오탐 |
| **`common_cause`** | multi_chamber_common_c17 | ⚠️ **합의 필요 ①** | e5 억제 설계와 충돌 (아래) |
| **`regime_transition` (verdict=loud)** | qual_loud_ch4 | ⚠️ **합의 필요 ②** | Qual 경로 vs SPC 경로 (아래) |

> 명확분: drift·spike·oscillation·storm = fault / quiet qual·pm_reset = normal. **판단 필요 2건은 아래.**

### ⚠️ 합의 필요 ① — `common_cause` (multi_chamber_common_c17)

공통원인 다중챔버 이상은 **의도적으로 억제**하는 설계다 (T5: 4챔버 동시 발화 → e5 `reference_suspect`
감점으로 게이트 아래, `correct_action=escalate`). 그래서:
- **"SPC 알람이 안 터지는 게 정상(억제 성공)"** 으로 보면 → **미탐 대상 아님**(normal 취급).
- **"escalate 는 해야 하니 SPC도 잡아야"** 로 보면 → **미탐 대상**(fault).
- **결정 필요**: common_cause를 미탐 검증에서 **제외**(억제 성공 = 정상)할지, **포함**(escalate 미도달 = 미탐)할지. — A + T5 설계(reference_suspect) 담당과 합의.

### ⚠️ 합의 필요 ② — `regime_transition` verdict=loud (qual_loud_ch4)

"요란한 Qual"은 **Qual 2지표 경로(B5-2)** 가 판정하고, `is_qual` wafer는 **SPC 채점 자체를 skip**한다
(덤프 `skip_reason="is_qual"`, score=null). 그래서:
- **SPC 미탐 대상에서 제외**(Qual 경로 몫)가 자연스러우나 → 그럼 이 시나리오는 SPC 채점 모집단에서 빠짐.
- 단 qual **전후**(정착·재수립 구간)의 SPC 발화는 여전히 오탐/탐지 대상일 수 있음.
- **결정 필요**: qual_loud 주입 창을 SPC 미탐 검증에서 **제외**(Qual 경로가 담당)할지, 어느 구간(전/중/후)을 SPC 채점에 넣을지. — A + Qual 설계(B5-2) 정합 확인.

---

## 4. A가 보장할 것 (체크리스트)

- [ ] 모든 **fault 시나리오**에 `duration_wafers`(spike 제외) + `ground_truth` + `sensor(s)` + `chambers` + `start_after_wafers`
- [ ] `ground_truth` 를 **fault/normal 로 구분** (§3) — fault 라벨 목록 B와 합의
- [ ] 덤프에 **`chamber_wafer_index`** 포함 (alert_seam 이 이미 캡처 — P0-3 handoff §2, **확인만**)
- [ ] **무주입 정상 스트림**(2일치·4챔버)도 덤프 — 오탐률 분모 (P0-3 ⓑ)
- [ ] 다중 센서(storm)·다중 챔버(common cause)는 `sensors`·`chambers` 를 **list 로** (어댑터가 조합 전개)

---

## 5. 엣지 케이스 (어댑터 처리)

| 케이스 | 시나리오 | 어댑터 처리 |
|---|---|---|
| 다중 센서 storm | `alarm_storm_ch2`(sensors=[…]) | 센서마다 주입 창 1개씩 전개 |
| 공통원인 다중 챔버 | `multi_chamber_common_c17`(chambers=[…]) | (챔버×센서) 조합마다 창 전개 |
| oscillation | `oscillation_c62`(period_wafers) | 창 = [start, start+duration) 전체(주기 무관, 창 내 탐지면 성공) |
| spike | `hard_fault_spike_c31`(duration=1) | 창 = 1 wafer |
| pm_reset·qual | 정상 전환 | fault 아님 → 정상 취급(§3) |

---

## 6. 경계 · 확인 항목

### ⛔ 접근 제약 (누수 방지 — 최우선)

**`sim_events`(주입 답안지)는 오프라인 채점(Scorecard·label_eval·label_adapter) 전용이다. 라이브
파이프라인(SPC 엔진·컨슈머·발행 경로)은 절대 읽지 않는다.**

- 근거: **헌법 1-3 데이터 누수 완전 차단** + DB 네이밍 규칙("파이프라인 코드에서 `sim_events` 조회
  = 금지 — 답안지 커닝, Scorecard 전용").
- 라이브가 답안지를 보면 = 미래/정답 정보로 판정하는 것 = 누수. **PR 즉시 차단 대상.**
- 허용 경로: `label_adapter`·`label_eval`·`rescore`(전부 오프라인 재채점) **만**. 이들은 리플레이가
  **끝난 뒤** 덤프+답안지를 대조하는 것이라 라이브 판정에 개입하지 않는다.
- 실무 가드: 라이브 코드에서 `sim_events` import/query 금지. 답안지 조인은 **덤프의
  `chamber_wafer_index`** 로만(§2) — 라이브는 이 인덱스를 *생성*만 하고 답안지와 *대조*는 안 한다.

### 소유·합의

- **A 소유**: 리플레이 실행 · 시나리오 정의(위 필드) · 덤프 생성(`chamber_wafer_index` 포함).
- **B 소유**: 어댑터(`label_adapter`: sim_events + 덤프 → 매니페스트, **오프라인**) · `label_eval` 채점 · 마스크/T18.
- **A·B 합의 필요 (2건, §3)**:
  - **① `common_cause`** — 미탐 검증 **제외**(e5 억제 성공=정상) vs **포함**(escalate 미도달=미탐). A + T5(reference_suspect) 담당.
  - **② `regime_transition` loud (qual_loud)** — SPC 미탐 검증 **제외**(Qual 경로 몫) vs 어느 구간 포함. A + Qual 설계(B5-2).
  - 나머지 type(drift·spike·oscillation·storm=fault / quiet·pm_reset=normal)은 명확 — 합의 불요.
- **스코프**: anomaly/pred 축은 A3-3 전까지 dummy(P0-3 handoff §5) → 이 라벨 채점은 **SPC·TTTM 축** 유효.
  AE 축 라벨 채점은 A3-3 이후.

---

## 부록. label_eval 매니페스트 예시 (어댑터 산출물)

```jsonc
[
  { "chamber_id": "SIM_CH_3", "sensor_id": "C11",
    "wafer_ids": ["C64_10231", "C64_10232", ...],   // chamber_wafer_index ∈ [start, start+duration)
    "ground_truth": "baseline_drift" },
  { "chamber_id": "SIM_CH_2", "sensor_id": "C31",
    "wafer_ids": ["C64_20887"],                       // spike = 1장
    "ground_truth": "hard_fault" }
]
```
→ `label_eval.evaluate_labels(records, manifest)` = 오탐률·미탐률·탐지지연·룰별(오탐 vs 탐지) 표.
