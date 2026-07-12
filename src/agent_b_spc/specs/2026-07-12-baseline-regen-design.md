# 초기 실력치 baseline 재생성 (B2-1 마무리) — 설계 스펙

- **작성**: 팀원 B (송아름), 2026-07-12
- **task**: B2-1 마무리 — 2026-07-11 회의 결정 4건을 `initial_limits.py`·`monitoring_whitelist.py`에 반영하고 산출물(`v1`) 재생성
- **선행**: 회의(2026-07-11) 전 안건 확정 · upstream v4.6 sync(PR #20 — `control_limits` DDL 확보)
- **DoD**: §6 참조 (재현 근거·신규그룹 판정·C6_1 0건 assert·신규 테스트·W7 승계 포함)
- **상태**: 설계 승인 대기
- **리뷰 반영 (2026-07-12, 팀원 B 1차)**: R1 C6_1 제외 시 타임라인 불연속 → baseline을 **복귀 블록(연속 C6_0)**으로 정의(§3-1·§5). R2 Fail-Fast 스코프 → pytest CI 부재 실측 + 명시적 에러·호출시점 로드·주입(§4-2).
- **리뷰 반영 (2026-07-12, 팀원 B 2차 — 11건)**: 분위수는 **트림 전 표본**서 산출(§2-1) · skip**+로그** 중 로그는 B3-1 후속(§3-1) · 문서 2종 **이미 갱신 완료**→확인만(§1·§7) · 재현 수치 **4.43→0.30%** 정정(§2-1·§6) · DoD② 6그룹 **예측→기준** 재서술(§6) · DoD③ **in-sample 순환**→W7 승계(§6) · **커밋 2단 분리**(§9) · q_low/q_high **이 PR서 등재+로드**로 격상(§4-1) · 오프셋 시딩 q값 shift(§2-3) · 🔌 소비자 통보(§7) · 소소 정정(§7·§8).

---

## 1. 목적 & 범위

2026-07-11 회의에서 확정된 4건의 결정을 초기 실력치 산출 코드에 반영하고 `v1` 산출물을 재생성한다.
동시에 upstream sync로 `config/params.yaml`에 등재된 파라미터를 코드가 로드하도록 바꿔 헌법 6-1
(하드코딩 금지) 잔여 위반을 해소한다.

### 범위 경계 (In / Out)

| In (이 설계) | Out (별도 task) |
|---|---|
| C6_1 실험구간 baseline 제외(복귀 블록 정의) + 근거 보존 | **skip+로그 중 "로그"** = 넬슨 엔진 로그 (B3-1 — §3-1) |
| C54·C56 정착 이동 · D_CH5960 제외 | 결정 B = KEEP\* 그룹 N5~N8 룰 제외 (**B3-1**) |
| 조합② 2-track: KEEP\* 분위수 관리선 컬럼 산출 | control_limits DB 시딩·오프셋 (3단계 — DDL 확보, join은 후속 §2-3) |
| config 마이그레이션 (5개 로드 + q_low/q_high 신규 등재) | (엔진) `time_gap_threshold_hours` 하드코딩 config 이관 (B3-1) |
| 죽은 코드 정리 (`MIN_TRIM_N`·`MIN_GROUP_N`) | 소표본 가드 (라이브 재산정 **B4-3**) |

> **핵심 분리**: 이 작업은 "관리선 산출물(CSV)"까지다. 어느 관리선을 실제 판정에 쓰는지
> (`method` 소비·N5~N8 제외·로그)는 넬슨 엔진(B3-1)과 DB 시딩(3단계)의 몫이다.
> **문서 후속 중 API Contract·데이터 사전은 이미 갱신 완료** — 이 task는 확인만 한다(§7).

---

## 2. 2-track 산출물 스키마 (조합②)

**원칙**: `initial_limits.py`는 **모든 그룹에 대해 ±3σ와 분위수 경계를 둘 다 계산**한다. 어느 방식을
쓸지(`method`)는 KEEP\* 판정을 아는 `monitoring_whitelist.py`가 확정한다 — 두 스크립트의 역할 분리 유지.

### 2-1. `initial_limits_v1.csv` 컬럼 + ⚠️ 표본 규칙 (리뷰 R2-1)

| 컬럼 | 뜻 | 산출 표본 |
|---|---|---|
| `center`, `sigma`, `ucl`, `lcl`, `k_sigma` | ±3σ 관리선 (기존) | **트림 후** `trimmed` (양쪽 1% 트림) |
| `q_low`, `q_high` | 분위수 **레벨** = `0.00135` / `0.99865` (±3σ 등가, 고정) | (상수) |
| `q_lcl`, `q_ucl` | 그 레벨의 **경계값** (`np.quantile`) | **트림 전** `values` (최근 500) |

> **⚠️ 치명 주의 — 트림 표본 분리**: 현행 코드는 `values`(최근 500) → 1% 트림 → `trimmed`에서 σ
> 산출 구조다. **트림은 σ-track 전용이다.** `q_lcl`/`q_ucl`은 반드시 **트림 전 `values`** 에서
> 계산한다. 트림된 표본(양쪽 1% 절단) 위에서 0.135% 분위수를 구하면 경계가 트림 절단선에 붙어
> 자기표본 오탐이 오히려 ~2%(σ보다 나쁨)로 붕괴하고 DoD가 원인불명 실패한다. 근거 실측
> (`analysis/false_alarm_mechanism.py:47`)도 트림 전 원표본 `v`에서 `np.quantile` 호출.
> **재현 근거(6그룹·C6_0): ±3σ 4.43% → 분위수 0.30%** (README·회의 브리핑 실측).
> **표본 민감성 명시**: n=500에서 0.135% 분위수는 사실상 최솟값~2번째 값 보간이라 표본에 민감하다
> (회의 주의 6과 동일 맥락). 시뮬레이터 증량 시 안정화.

### 2-2. `monitoring_whitelist_v1.csv` 신규 컬럼

| 컬럼 | 뜻 |
|---|---|
| `method` | `quantile` (decision=KEEP\*) / `sigma` (그 외) |

> **주의(R5)**: KEEP\* 집합은 C54·C56 정착 이동으로 **자동 확장될 수 있다**(§6 DoD②). `method=quantile`은
> KEEP\* 전체에 규칙적으로 붙으므로, 신규 KEEP\* 그룹도 분위수 대상이 된다 — DoD는 개수를 고정하지 않는다.

### 2-3. DB 시딩 시 매핑 (3단계 — 참고)

`control_limits` 적재 시 두 CSV를 그룹키로 join하여 `method`별로 확정한다:

- `method='sigma'`  → `ucl/lcl` = ±3σ, `k_sigma`=3.0, `q_low/q_high`=NULL
- `method='quantile'` → `ucl/lcl` = `q_ucl/q_lcl`(경계값), `q_low/q_high`=레벨, `k_sigma`=NULL, `sigma`=참고
- **시딩 대상**: `KEEP`·`KEEP*`만 (EXCLUDE/EXCLUDE?는 제외).
- **⚠️ 챔버 오프셋 시딩(회의 결정 6)**: baseline center를 챔버 오프셋만큼 평행이동할 때, **`method=quantile`
  행은 center만이 아니라 `q_lcl`·`q_ucl`(절대 경계값)도 동일 오프셋 이동**해야 한다(경계가 깨지지 않게).
  σ 행은 center 이동 + σ 유지로 UCL/LCL 재계산.

> 이 매핑은 upstream `db/init.sql`의 `control_limits` 스키마(method/q_low/q_high/k_sigma)와 정합.

---

## 3. 결정 반영 상세

### 3-1. C6_1 실험구간 baseline 제외 (타임라인 불연속 — 리뷰 R1)
- **데이터 구조 (실측 2026-07-12)**: 마지막 PM 리셋 세그먼트(8,247장) 안에서
  `C6_0`(1,330장·12/23~12/31) → **`C6_1` 실험(93장·12/31~01/01)** → `C6_0` 복귀(6,824장·01/01~02/08).
  recipe 인코딩은 문자열 `"C6_0"`/`"C6_1"`.
- **변경 (단순 필터 아님)**: `recipe != C6_1` 로만 거르면 실험 전후 C6_0가 시간 공백을 사이에 두고
  한 시계열로 합쳐져 롤링·트림이 **실험 갭을 가로지른다**(실험 중 챔버 조건 shift 가능성으로 오염).
  → **baseline 표본 = 실험 블록 이후의 연속 `C6_0` 구간(복귀 6,824장)** 으로 정의(마지막 `C6_1` wafer
  이후 t0의 `C6_0`만). 표본이 단일 연속 구간이라 갭 가로지름이 **구조적으로 제거**된다.
- **seasoning**: 복귀 블록 첫 `SEASONING_WAFERS`장(실험 후 재안정) 제외. 최근 500장이 블록 끝(Feb)이라
  산출 결과엔 무영향이나 의미상 유지.
- **보존 (삭제 아님)**: `meta.json`에 `excluded_experimental` — 실험 블록 `{recipe:C6_1, n:93, period}` +
  실험 前 C6_0 블록 `{n:1330, reason:"현재 레짐 창 밖(실험 前 생산)"}`.
- **skip은 이 코드에 불필요하나, "로그"는 엔진 후속 (리뷰 R2-2)**: baseline 산출 코드엔 skip 분기가
  필요 없다(whitelist에 C6_1 그룹이 아예 없음). **그러나 회의 결정은 "baseline 없는 그룹 감시 skip+로그"**
  (브리핑 20260711 — C6_1 라운드로빈 재생, 챔버당 ~15장). 현 엔진 `nelson_engine.py:80` `if gk not in
  self.whitelist: return []`는 **무로그 silent skip**이라 "로그"가 미구현. → **B3-1 체크리스트에
  "그룹당 최초 1회 skip 로그"(스팸 없음·오설정 그룹키 감지 겸용) 추가**를 명기한다(이 task 밖).

### 3-2. C54·C56 정착 이동
- `SENSORS_TRANSIENT_ONLY = ["C18","C27","C54","C56"]` → `["C18","C27"]`. C54·C56은 `SENSORS_SETTLED`로.
- **양쪽 관리 안 함**(회의 — 과도 오탐 리스크). W7서 정착-only 미탐 시 확장.

### 3-3. D_CH5960 제외
- `DERIVED_SETTLED = ["D_VDC_RES","D_CH5960"]` → `["D_VDC_RES"]`. `add_derived_features`의 `D_CH5960`
  계산 삭제, `load_data` usecols의 `C59/C60` 제거(`C12`는 D_VDC_RES용 유지). C59/C60 재구성 개념은
  데이터 사전에 유지(A는 raw 사용, 별개).

### 3-4. 조합② (2-track)
- §2 스키마대로 분위수 컬럼 산출 + whitelist `method` 부여. σ-track 현행 유지.

---

## 4. config 마이그레이션 (헌법 6-1)

upstream sync로 8개가 `params.yaml`(`spc`)에 등재됨. **8개 처리 = 5 로드 · 2 코드제거 · 1 엔진(타 task)**.
로드 대상은 현재 코드 상수와 값 일치(동작 보존, 2026-07-12 확인).

| 파라미터 | config | 사용처 | 조치 |
|---|---|---|---|
| `trim_quantile` (0.01) | `spc` | initial_limits | config 로드 |
| `false_alarm_warn_pct` (2.0) | `spc` | initial_limits · whitelist | config 로드 (공용) |
| `cv_warn` (0.5) | `spc` | initial_limits | config 로드 |
| `activity_min` (0.05) | `spc` | whitelist | config 로드 |
| `mag_min` (0.10) | `spc` | whitelist | config 로드 |
| `min_trim_n` (100) | `spc` | ~~initial_limits~~ | **코드 제거**(§5). config는 B4-3용 존치 |
| `min_group_n` (30) | `spc` | ~~initial_limits~~ | **코드 제거**(§5). config는 B4-3용 존치 |
| `time_gap_threshold_hours` (72) | `spc` | 넬슨 엔진 | **이 task 밖** (엔진 하드코딩 이관은 B3-1) |

- **로드 방식**: `spc` 섹션 로더 추가. 키 부재 시 매직넘버 대체 없이 명시적 실패(§4-2).
- **`min_trim_n`·`min_group_n`은 config에서 삭제하지 않는다** — PM 승인 영역이고 B4-3 재사용 예정. 코드만 사용 중단.

### 4-1. 👑 q_low/q_high — 이 PR서 등재+로드 (리뷰 R8, 격상)
- 회의 승인(브리핑 20260711): "q값·pred_weight = **B, 구현 착수 시 등재**" — **지금이 착수 시점.**
- 따라서 TODO 예정이 아니라 **이 PR에서 `q_low`(0.00135)/`q_high`(0.99865)를 `params.yaml`(`spc`, trim_quantile
  인근)에 신규 등재하고 코드가 로드**한다. 값은 고정 확정(±3σ 등가). PR에 등재 사유 명시.

### 4-2. Fail-Fast 스코프 & 테스트 환경 (리뷰 R2)
- **실측 (2026-07-12)**: pytest CI 워크플로 없음(`.github/workflows/`엔 `claude-review.yml`(LLM 리뷰)만).
  기존 테스트는 이 두 모듈을 import하지 않음 → "config 키 누락 → Red 빌드"는 **현재 실재하지 않음**(잠재).
- **원칙 반영**: ⓐ 8키 존재·값 일치 확인(CI는 repo 파일 사용, 별도 mock 불필요) ⓑ 로더는 **누락 키
  이름을 담은 명시적 에러** ⓒ config는 **import 부작용 아닌 호출 시점**(main/함수) 로드 + `compute_limits`/
  `classify`에 **주입** → 신규 유닛테스트 hermetic. 기존 top-level `_LIMIT_CFG` 즉시 로드도 이 패턴으로 정리.

---

## 5. 죽은 코드 정리 (C6_1 제외의 파급)

C6_1(유일한 소표본 n<100) 제외 후 복귀 블록만 쓰면 전 그룹 표본이 `ROLLING_N`(500) 도달 → 무발동:

- **`MIN_TRIM_N` 가드 제거**: `if n_raw >= MIN_TRIM_N` 분기 삭제, 트림 항상 적용(σ-track만).
  - ⚠️ **선검증 게이트**: 제거 전 재생성 표본에서 **전 그룹 `n_raw >= 100` 실측 확인**. 미달 시 제거하지 않고 사유 기록.
- **`MIN_GROUP_N`/`low_n` QA 플래그 제거**: 미발동 죽은 코드. 소표본 가드는 라이브 재산정(B4-3) 책임.
- **표본 연속성 게이트 (리뷰 R1)**: 각 그룹 사용 window(최근 500) 최소 t0 > 마지막 `C6_1` wafer t0 확인.
  위반(복귀 블록 500 미만) 그룹은 무시 말고 flag + 사유(설계상 없어야 정상).

---

## 6. 검증 (DoD)

1. **분위수 효과 = σ 부적합의 증거 (리뷰 R6)**: 재생성 후 KEEP\* 그룹에서 σ 대비 분위수 경계 적용 시
   자기표본 오탐 하락(±3σ **4.43% → 분위수 0.30%** 재현)을 산출·기록.
   - ⚠️ **in-sample 한계 명시**: 자기 표본에 분위수 경계를 재적용하면 낮은 오탐은 **구성상 보장**되는
     값이라 "분위수 < σ"는 사실상 동어반복 → 이는 **"σ 부적합의 증거"**로만 프레이밍한다.
   - **실검증 승계**: 조합②의 진짜 검증은 **W7 Scorecard 미탐 0건**(M2·M8 자동채점). **미탐 발생 시
     B-2 폐기·±3σ 회귀**(회의 주의 1). DoD는 이 승계를 명시.
2. **KEEP\* = 기준(예측 아님) (리뷰 R5)**: C54·C56 정착 이동으로 신규 정착 그룹(~10)이 처음 분류되고,
   "매칭 축 절대 위치·준고정" 특성상 이산/비정규 → KEEP\* 추가 가능(현 과도 그룹 n_distinct 41~46 양자화 경향).
   - **기존 6그룹 재현**: `C61 s1/6/7 · C57 s4 · C58 s4 · C31 s5`(C6_0 분석 기준)이 KEEP\*로 재현.
   - **신규 그룹 판정 기록**: C54·C56 정착 그룹의 KEEP/KEEP\* 판정을 기록. **KEEP\* 추가 발생 시 분위수
     대상 포함 여부 명시**(§2-2 규칙상 자동 포함).
3. **C6_1 0건 assert**: `whitelist` 전체(KEEP/KEEP\*/EXCLUDE 포함)에 recipe `C6_1` 그룹 **0건** assert
   (KEEP만 보면 KEEP 쪽 잔존을 놓침).
4. **신규 테스트 (리뷰 R11)**: 현 47 tests는 전부 엔진 테스트라 이 두 파일 커버리지 0. → `initial_limits`·
   `monitoring_whitelist`에 대한 신규 유닛테스트(분위수 트림 전 산출·method 부여·config 주입·연속성 게이트)를
   **추가하고 DoD에 포함**. 기존 47 tests 회귀 통과 유지.
5. **선검증 게이트**(§5): 전 그룹 n≥100 **및 표본 연속성**(window가 실험 갭 비가로지름).

---

## 7. 문서 후속

| 문서 | 상태/조치 |
|---|---|
| API Contract line 44 (C54/C56 window) | **이미 갱신 완료** (2026-07-10, B 제안·PM 승인) — 확인만 |
| 데이터 사전 C6 행 (C6_1 실험구간·런타임 skip) | **이미 갱신 완료** (2026-07-11 팀 확정) — 확인만 |
| `src/agent_b_spc/README.md` | 구현 후 재생성 숫자 반영 + **`limit_method`→`method` 표기 정리**(DDL 정합, 리뷰 R11) |
| `src/agent_b_spc/회의안건_요약_B.md` | 로드맵 1단계 체크박스 반영 |
| 🔌 **C (fdc.alert 소비자) 통보** | "C54/C56이 이제 settled로도 뜸" 통보 (회의안건 §4) |
| 🔌 파급 확인 | S2 차트 **비대칭 한계 표시**(PM) · Evidence Card **"분위수 기반" 문구**(C — 프롬프트 라이브러리 반영됨, 확인만) |

---

## 8. 변경 대상 파일 & meta

| 파일 | 변경 |
|---|---|
| `config/params.yaml` | `q_low`/`q_high` 신규 등재 (§4-1) |
| `initial_limits.py` | 3.1~3.4, 분위수 컬럼(트림 전), config 로드·주입, 죽은 코드 제거, 연속성 게이트 |
| `monitoring_whitelist.py` | `method` 컬럼, config 로드(activity/mag/false_alarm) |
| `limits/*.csv`, `*_meta.json`, `qa_report_v1.md`, `whitelist_v1.md` | 재생성 |
| `tests/` | **신규**: initial_limits·whitelist 유닛테스트(§6-4) |
| `README.md`, `회의안건_요약_B.md` | 구현 후 갱신 |

- **`meta.json`에 `decisions_applied` 기록** (리뷰 R11): 이번 재생성에 반영된 결정 목록(C6_1 제외·C54/56 정착·
  D_CH5960 제외·조합②)을 남겨 `v1` 재생성 이력을 자기완결화.

---

## 9. 구현 순서 — 커밋 2단 분리 (리뷰 R7)

config 이관과 4결정을 한 번에 바꾸면 §6-1의 "반영분 외 diff 없음"을 판별할 수 없다. → **2단 커밋**:

1. **커밋 ① config 이관 + 상수 교체만** (동작 보존) → 재생성 산출물 **diff=0 증명** (값 일치 확인).
2. **커밋 ② 4결정 반영** (C6_1·C54/56·D_CH5960·조합②) → **기대 diff만** 발생.

> q_low/q_high 등재(§4-1)는 커밋 ②에 포함(조합②의 일부). 커밋 ①은 순수 무동작-변경 리팩터.
