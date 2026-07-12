# 초기 실력치 baseline 재생성 (B2-1 마무리) — 설계 스펙

- **작성**: 팀원 B (송아름), 2026-07-12
- **task**: B2-1 마무리 — 2026-07-11 회의 결정 4건을 `initial_limits.py`·`monitoring_whitelist.py`에 반영하고 산출물(`v1`) 재생성
- **선행**: 회의(2026-07-11) 전 안건 확정 · upstream v4.6 sync(PR #20 — `control_limits` DDL 확보)
- **DoD**: ① 4결정 반영 재생성물(limits/whitelist/qa/meta) ② KEEP\* 6그룹 확정 ③ 분위수 오탐율 < σ 오탐율 실측 ④ 기존 47 tests 통과 유지 ⑤ config 마이그레이션(하드코딩 제거)
- **상태**: 설계 승인 대기

---

## 1. 목적 & 범위

2026-07-11 회의에서 확정된 4건의 결정을 초기 실력치 산출 코드에 반영하고, `v1` 산출물을
재생성한다. 동시에 upstream sync로 `config/params.yaml`에 등재된 파라미터를 코드가 로드하도록
바꿔 헌법 6-1(하드코딩 금지) 잔여 위반을 해소한다.

### 범위 경계 (In / Out)

| In (이 설계) | Out (별도 task) |
|---|---|
| C6_1 실험구간 baseline 제외 + 근거 보존 | 리플레이 런타임 감시 skip 로직 (시뮬레이터/엔진 — 불필요, §3.1 참조) |
| C54·C56 정착 이동 · D_CH5960 제외 | 결정 B = KEEP\* 그룹 N5~N8 룰 제외 (**B3-1 넬슨 엔진**) |
| 조합② 2-track: KEEP\* 분위수 관리선 컬럼 산출 | control_limits DB 시딩 (3단계 — DDL은 확보, join 로직은 후속) |
| config 마이그레이션 (등재 8개 로드) | API Contract line 44 · 데이터 사전 C6_1 갱신 (**PM 소유**) |
| 죽은 코드 정리 (`MIN_TRIM_N`·`MIN_GROUP_N`) | 소표본 가드 (라이브 재산정 **B4-3**) |

> **핵심 분리**: 이 작업은 "관리선 산출물(CSV)"까지다. 어느 관리선을 실제 판정에 쓰는지
> (`method` 선택·N5~N8 제외)는 넬슨 엔진(B3-1)과 DB 시딩(3단계)의 몫이다.

---

## 2. 2-track 산출물 스키마 (조합②)

**원칙**: `initial_limits.py`는 **모든 그룹에 대해 ±3σ와 분위수 경계를 둘 다 계산**한다
(분위수는 같은 표본에서 저렴하게 산출). 어느 방식을 쓸지(`method`)는 KEEP\* 판정을 아는
`monitoring_whitelist.py`가 확정한다 — 두 스크립트의 역할 분리를 유지한다.

### 2-1. `initial_limits_v1.csv` 신규/기존 컬럼

| 컬럼 | 뜻 | 비고 |
|---|---|---|
| `center`, `sigma`, `ucl`, `lcl`, `k_sigma` | ±3σ 관리선 (기존) | 전 그룹 |
| `q_low`, `q_high` | 분위수 **레벨** = `0.00135` / `0.99865` (±3σ 등가, 고정) | 전 그룹 (상수) |
| `q_lcl`, `q_ucl` | 그 레벨의 **경계값** (`np.quantile`) | 전 그룹 |

> `method` 컬럼은 여기서 만들지 않는다(초기값은 σ 산물). 분위수 레벨을 ±3σ 등가인
> 0.135%/99.865%로 고정한 근거: README QA 실측이 이 레벨 기준(KEEP\* 오탐 4.56% → 1.28%).

### 2-2. `monitoring_whitelist_v1.csv` 신규 컬럼

| 컬럼 | 뜻 |
|---|---|
| `method` | `quantile` (decision=KEEP\*) / `sigma` (그 외) |

### 2-3. DB 시딩 시 매핑 (3단계 — 참고)

`control_limits` 적재 시 두 CSV를 그룹키로 join하여 `method`별로 확정한다:

- `method='sigma'`  → `ucl/lcl` = ±3σ, `k_sigma`=3.0, `q_low/q_high`=NULL
- `method='quantile'` → `ucl/lcl` = `q_ucl/q_lcl`(경계값), `q_low/q_high`=레벨, `k_sigma`=NULL, `sigma`=참고

> 이 매핑은 upstream `db/init.sql`의 `control_limits` 스키마(method/q_low/q_high/k_sigma)와 정합.

---

## 3. 결정 반영 상세

### 3-1. C6_1 실험구간 baseline 제외
- **변경**: 표본 확정 시 recipe `C6_1` wafer를 제외하고 `C6_0`만 사용.
- **보존(삭제 아님)**: `meta.json`에 `excluded_experimental` 기록 — `{recipe, wafer_count, reason, period}`.
- **리플레이 감시 skip은 별도 코드 불필요(YAGNI)**: `whitelist`에 C6_1 그룹이 아예 없으므로,
  넬슨 엔진은 화이트리스트에 없는 그룹을 감시하지 않는다 → 자동 skip. "실험 → baseline 없음 →
  skip"이 데이터 부재로 자연 성립. 별도 `is_experimental` 분기를 baseline 산출 코드에 넣지 않는다.

### 3-2. C54·C56 정착 이동
- **변경**: `SENSORS_TRANSIENT_ONLY = ["C18","C27","C54","C56"]` → `["C18","C27"]`.
  C54·C56은 `SENSORS_SETTLED`로 이동(정착 window 통계 산출).
- **양쪽 관리 안 함**: 과도 구간은 산출하지 않는다(회의 결정 — 과도 오탐 리스크). W7에서 정착-only
  미탐이 보이면 그때 확장.

### 3-3. D_CH5960 제외
- **변경**: `DERIVED_SETTLED = ["D_VDC_RES","D_CH5960"]` → `["D_VDC_RES"]`.
  `add_derived_features`에서 `D_CH5960` 계산 삭제. `load_data` usecols의 `C59/C60`도 제거
  (D_VDC_RES용 `C12`는 유지). C59/C60 재구성 개념은 데이터 사전에 유지(A는 raw 사용, 별개).

### 3-4. 조합② (2-track)
- §2 스키마대로 분위수 컬럼 산출 + whitelist `method` 부여. σ-track은 현행 유지.

---

## 4. config 마이그레이션 (헌법 6-1)

upstream sync로 아래 8개가 `params.yaml`(`spc` 섹션)에 등재됨. 코드 상수 → config 로드로 교체.
**전 값이 현재 코드 상수와 일치**(동작 보존, 2026-07-12 확인).

| 파라미터 | config 위치 | 사용처 | 조치 |
|---|---|---|---|
| `trim_quantile` (0.01) | `spc` | initial_limits | config 로드 |
| `false_alarm_warn_pct` (2.0) | `spc` | initial_limits · whitelist | config 로드 (공용) |
| `cv_warn` (0.5) | `spc` | initial_limits | config 로드 |
| `activity_min` (0.05) | `spc` | whitelist | config 로드 |
| `mag_min` (0.10) | `spc` | whitelist | config 로드 |
| `min_trim_n` (100) | `spc` | ~~initial_limits~~ | **코드에서 제거**(§5). config는 B4-3용 존치 |
| `min_group_n` (30) | `spc` | ~~initial_limits~~ | **코드에서 제거**(§5). config는 B4-3용 존치 |
| `time_gap_threshold_hours` (72) | `spc` | 넬슨 엔진 | 이 task 무관 |

- **로드 방식**: 기존 `load_limit_config()`(`limit_engine` 섹션)에 더해 `spc` 섹션 로더 추가.
  키 부재 시 매직넘버 대체 없이 명시적 실패(헌법 6-1, 기존 패턴 유지).
- **`min_trim_n`·`min_group_n`은 config에서 삭제하지 않는다** — params.yaml은 PM 승인 영역이고,
  라이브 재산정(B4-3)에서 재사용 예정이므로 존치. 코드만 사용 중단.

### 4-1. 👑 PM 등재 요청 (기록)
- **`q_low`/`q_high`(분위수 레벨 0.00135/0.99865)는 아직 config 미등재.** 이번엔 코드 상수 +
  `# TODO(config): PM 등재 요청 — 분위수 레벨` 주석으로 두고, **PM에 config 등재를 요청**한다
  (등재 후 config 로드로 교체). 값 자체는 고정 확정(±3σ 등가).

---

## 5. 죽은 코드 정리 (C6_1 제외의 파급)

C6_1(유일한 소표본 n<100 그룹)이 빠지면 전 그룹 표본이 `ROLLING_N`(500)에 도달 → 아래가 무발동:

- **`MIN_TRIM_N` 가드 제거**: `if n_raw >= MIN_TRIM_N` 분기 삭제, 트림을 항상 적용.
  - ⚠️ **선검증 게이트**: 제거 전 재생성 표본에서 **전 그룹 `n_raw >= 100` 실측 확인**. 하나라도
    미달이면 제거하지 않고 사유를 남긴다(설계 가정 붕괴 방지).
- **`MIN_GROUP_N`/`low_n` QA 플래그 제거**: 미발동 죽은 코드. 소표본 가드는 1회성 baseline이 아니라
  라이브 재산정(B4-3)의 책임(그 경로는 이 파일을 쓰지 않음).

---

## 6. 검증 (DoD 근거)

1. **분위수 효과 실측**: 재생성 후 KEEP\* 6그룹에서 `false_alarm_pct`(σ) 대비 분위수 경계 적용 시
   오탐율이 낮아짐을 산출·기록(README 실측 4.56% → 1.28% 재현). W7 미탐검증의 선행 근거.
2. **KEEP\* = 6그룹 확정**: 재생성 whitelist에서 KEEP\* 그룹 수·구성(전부 C6_0) 확인.
3. **회귀**: 기존 `pytest src/agent_b_spc/tests/` 47 passed 유지.
4. **config 동작 보존**: 마이그레이션 전후 산출물 diff가 (4결정 반영분 외) 없음 확인.
5. **선검증 게이트**(§5): 전 그룹 n≥100.

---

## 7. 문서 후속 (구현 후)

| 문서 | 갱신 |
|---|---|
| `src/agent_b_spc/README.md` | 그룹 수·KEEP\*/KEEP·센서 구성·QA 요약 등 재생성 숫자 반영 |
| `src/agent_b_spc/회의안건_요약_B.md` | 로드맵 1단계 체크박스 반영 |
| (PM 소유) API Contract line 44 · 데이터 사전 | 이 task 밖 — PM 승인 요청 |

---

## 8. 변경 대상 파일 요약

| 파일 | 변경 |
|---|---|
| `initial_limits.py` | 3.1~3.4 반영, 분위수 컬럼, config 로드, 죽은 코드 제거 |
| `monitoring_whitelist.py` | `method` 컬럼, config 로드(activity/mag/false_alarm) |
| `limits/*.csv`, `*_meta.json`, `qa_report_v1.md`, `whitelist_v1.md` | 재생성 |
| `tests/` | 분위수 컬럼·config 로드·method 부여 테스트 보강 |
| `README.md`, `회의안건_요약_B.md` | 구현 후 갱신 |
