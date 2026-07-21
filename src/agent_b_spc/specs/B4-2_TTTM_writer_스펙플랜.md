# TTTM DB Writer (③ `tttm_comparisons` 적재) — 경량 Spec+Plan

> 상위 근거: `specs/B4-2_TTTM엔진_설계.md` §9(③ writer) · 인수인계 §3-1.
> **경량 1종 근거**: 알고리즘 0 · 스키마 변경 0 · 기존 패턴(B3-2 `seed_control_limits`) 재사용 → 코드 ~100 / 테스트 ~100줄. 정식 spec+plan 2종은 이 규모에 과다(오버엔지니어링) → spec+plan 통합 1장.
> **개정 (2026-07-15, 외부 리뷰 반영)**: Task 2 벌크 insert(`executemany`) 명시 · Task 3 `is_reference_suspect` bool 왕복 assert 명시 · fixture `with connect()`+`try/finally`(항상 rollback·close 보장). *리뷰의 "부분적재 누수"는 트랜잭션(결정 #5)이 이미 원자성 보장 → 벌크는 성능 사유로만 채택. "실패 시 teardown 미실행" 전제도 부정확(pytest는 테스트 실패해도 teardown 실행) → 실위험인 close 누수만 가드.*
> **개정 (2026-07-15, 정밀·독립 교차리뷰)**: 🔴 무DB **skip 가드**(Task 3, 무DB서 error 방지) · `rollups_to_rows`로 **None-skip 소유**(글루 명시) · `chamber_id`=**alert 최상위(2-1) 정정**("유입 금지" 오기) · 6-1 **docstring·logging** 명시 · `rows=[]`→0 · 엣지 테스트데이터(bool·null) · 엔진 팩토리 출처 명시.
> **개정 (2026-07-21, 라이브 배선 추가)**: writer(Task 1~3)를 컨슈머에 연결하는 **§라이브 배선**(문서 하단) 추가 — best-effort 적재 · `_persist_tttm` 헬퍼 · collector 뒤 배선. "이월 §라이브 영속"을 in-scope로 전환(alert 발행은 B4-1 유지).
> **For agentic workers:** TDD, Step 체크박스. 입력은 **정적 rollup dict 주입**(엔진 불요) · DB는 **롤백 트랜잭션**.

**Goal:** 엔진 `chamber_rollup(chamber_id)` 산출 dict → `tttm_comparisons` 행 적재 writer(`tttm_writer.py`) + 왕복·롤백 검증 테스트. **alert 발행·라이브 영속은 범위 밖**(B4-1·라이브 배선).

**Architecture:** `rollups_to_rows(rollups)`(None 드롭 + `rollup_to_row` 변환) → `write_comparisons(conn, rows)`(INSERT, **commit 안 함**). 테스트: 정적 rollup dict 주입 → writer → INSERT → SELECT 왕복 → **트랜잭션 rollback**(테이블 원복). B3-2 `seed_control_limits` 패턴(SQLAlchemy `text`·dotenv 엔진·`DDL_COLUMNS` 화이트리스트) 재사용.

**Tech Stack:** Python, SQLAlchemy(`text`)·python-dotenv, pytest. DDL은 `db/init.sql`의 기존 `tttm_comparisons`(**변경 없음**).

---

## 결정 (2026-07-15 확정)

| # | 결정 | 확정 | 근거 |
|---|---|---|---|
| 1 | 발화 단위 | **A — 평가되는 모든 비교 기록** | 테이블명 "comparisons"(위반 아님) · §3-1 "누적" · 이상 게이팅은 alert(B4-1) 몫. `None`(평가불가)만 skip, **임계 필터 없음** |
| 2 | 테스트 입력 | **정적 dict 주입 + 계약검사 1** | hermetic(엔진은 자체 38/38). 단 `transform 입력 키 == 엔진 rollup 키` assert로 엔진 필드 rename의 조용한 파손 방지 |
| 3 | 왕복 | **테스트 내 SELECT** (전용 reader ✕) | tttm 읽는 소비자 現 부재(YAGNI). 소비자 등장 시 그쪽이 읽기 형태 정의 |
| 4 | `is_qual` 필터 | **이월(훅만 명시)** | 정적 입력엔 qual 개념 없음 + 상류 라우팅 소관(#⑧). 라이브 배선(B4-1)에서 적용 |
| 5 | 트랜잭션 경계 | **호출자 소유 · writer는 commit 안 함** | §3-1이 롤백 방식 이미 확정. writer가 commit 안 해야 (테스트)롤백 깔끔 · (라이브)호출자 commit로 재사용 |

## 필드 매핑 (엔진 `chamber_rollup` → `tttm_comparisons`)

| 엔진 rollup 키 | DDL 컬럼 | 비고 |
|---|---|---|
| `reference` | `reference_type` | ="fleet_median" (rollup에서 취득, 하드코딩 금지) |
| `chamber_id` | `chamber_id` | alert 최상위 필드(2-1) — tttm 서브객체엔 미중복 |
| `reference_id` | `reference_id` | **DB 전용**(#7, =`limit_version`) |
| `score` | `tttm_score` | |
| `top_gap_sensor` | `top_gap_sensor` | C코드 |
| `gap_pct` | `gap_pct` | nullable |
| `reference_suspect` | `is_reference_suspect` | |
| — | `id` · `created_at` | DB 디폴트(생성 안 함) |

## Global Constraints (헌법 + 불변식)

- **헌법 3-1/3-2**: `tttm_comparisons` DDL 기존 존재 → **DML only, 스키마 변경 0** → PM 승인 불요.
- **헌법 6-1**: (a) 값은 **rollup에서 취득**(`'fleet_median'`/`'initial'` 하드코딩 금지), `DDL_COLUMNS`는 모듈 상수. (b) 두 함수 **docstring 필수**. (c) `print` 금지 — `logging.getLogger(__name__)`로 적재 행수 info 로그(seed·loader 동일).
- **헌법 2-1/2-2**: `reference_id`만 **진짜 DB 전용**(alert에 실으면 신규 필드 → 2-2 발동, B4-1 소관). `chamber_id`는 **이미 `fdc.alert` 최상위 필드(2-1)** — alert에서 빼면 안 됨. 단 tttm 서브객체엔 중복 안 함(엔진 `ALERT_FIELDS`가 이미 제외).
- **헌법 1-2**: `alert_id` 없음 → alert 채널 무관. writer는 발행 안 함.
- **헌법 4-3**: writer 코드 + 이 문서 + README 갱신 = **같은 PR**.
- **불변식**:
  - **writer는 commit 안 함** — 트랜잭션 경계는 호출자(테스트=rollback / 라이브=commit).
  - **`None` rollup·제외 챔버 = 행 생성 안 함** (평가불가 skip. 임계 필터는 없음 — 결정 #1 A).
  - **`control_limits` 불변** — writer는 `tttm_comparisons`만 씀.

## File Structure

| 파일 | 역할 |
|---|---|
| `src/agent_b_spc/tttm_writer.py` | **Create** — `rollup_to_row` · `rollups_to_rows` · `write_comparisons` |
| `src/agent_b_spc/tests/test_tttm_writer.py` | **Create** — 단위 + 왕복·롤백 통합(무DB skip) |
| `src/agent_b_spc/seed_control_limits.py` | 읽기전용 — 엔진 생성(dotenv)·`DDL_COLUMNS`·INSERT 패턴 재사용(B3-2) |
| `db/init.sql` (`tttm_comparisons`) | 읽기전용 — DDL 참조 |

---

# Task 1: transform (`rollup → DDL row`) ✅

**Files:** Create `tttm_writer.py`, `tests/test_tttm_writer.py`
**Interfaces:** `rollup_to_row(rollup: dict) -> dict`(7키→DDL 컬럼 매핑) · `rollups_to_rows(rollups: list[dict|None]) -> list[dict]`(**None 드롭 + 변환** — None-skip을 여기서 소유, 테스트·라이브 공용 진입점). 둘 다 docstring 필수.

- [x] **Step 1 실패 테스트**: 매핑 정확(7→7) / **`rollups_to_rows`가 `None` 드롭**(행 없음) / **계약검사: rollup 키 == 엔진 `ALERT_FIELDS ∪ {reference_id, chamber_id}`**(엔진 rename 시 fail) / `id`·`created_at` 미생성
- [x] **Step 2 구현**: 순수 dict 변환(값은 rollup에서, 하드코딩 0). `_ROLLUP_TO_DDL` 매핑 + dict-comprehension.
- [x] **Step 3 검증**: 그린(6건). *실제 결과: 엔진 `ALERT_FIELDS`를 실 import해 계약검사 → 6 passed.*

# Task 2: DB writer (INSERT · no-commit) ✅

**Files:** Modify `tttm_writer.py`, `tests`
**Interfaces:** `write_comparisons(conn, rows: list[dict]) -> int` — `DDL_COLUMNS` 화이트리스트 INSERT, 반환=행수(docstring 필수). **commit 안 함**(호출자 소유). `conn`=트랜잭션 열린 SQLAlchemy Connection. **불변식**: 모든 row는 정확히 7개 non-default 컬럼 키(executemany 균일 키 요구 — `rollups_to_rows` 산출이라 보장). **`rows=[]` → execute 스킵·`return 0`**.
**벌크 삽입**: `conn.execute(text("INSERT …"), rows)` **1회(executemany)** — 행별 루프 금지. *(원자성은 트랜잭션(결정 #5)에서 옴 — 벌크는 왕복·성능 사유, 라이브 관련.)*

- [x] **Step 1 실패 테스트**: 다중 행 INSERT 행수 / **`rows=[]` → 0 반환·execute 안 함** / **writer가 commit 호출 안 함**(호출자가 롤백하면 0행 잔존)
- [x] **Step 2 구현**: `seed_control_limits`의 `DDL_COLUMNS`·`text` 패턴 재사용하되 **delete-then-insert 복사 안 함**(append-only). `_INSERT_SQL` 모듈 상수 + `conn.execute(_INSERT_SQL, rows)` 벌크 1회 · `DELETE` 없음 · commit 없음 · 적재 행수 logging.
- [x] **Step 3 검증**: 그린(3건). *무DB에서도 계약 검증되도록 `_SpyConn`(execute/commit 기록 대역) 도입 — 벌크 1회·no-commit·`[]`→스킵을 실 DB 없이 확인.*

# Task 3: 왕복·롤백 통합테스트 ✅

**Files:** Modify `tests`
**Interfaces:** engine = `seed_control_limits`의 **dotenv 기반 엔진 생성 재사용**(`make_engine`). **`_db_available()` + `@pytest.mark.skipif`**(DB 미접속 시 skip, `test_control_limits_loader` 동일 패턴). ⚠️ **per-test 데코레이터**(모듈 `pytestmark` 금지 — Task1/2 순수 테스트까지 skip돼선 안 됨). 함수 내 명시적 트랜잭션 — `with engine.connect() as conn`(close 보장) → `trans = conn.begin()` → `try` / `finally: trans.rollback()`(성공·실패 무관 **항상 rollback**, §3-1).

- [x] **Step 1 통합테스트**: 정적 rollup 3건(**`is_reference_suspect` True·False + `gap_pct=None` 1건 포함**) 주입 → writer INSERT → **SELECT 되읽어 값·타입 일치**(왕복 — `is_reference_suspect`→Python `bool`, `gap_pct=None`→NULL→None) / 롤백 후 `tttm_comparisons` 원복(delta 0) / `control_limits` 무변경(`cl_after==cl_before`)
- [x] **Step 2 검증**: 그린 — *이 환경은 DB 접속돼 **실행됨(skip 아님)**, 10/10 통과.* **2단계 sabotage 검증**으로 "즉시 통과가 무의미"를 방어: ① transform 오염은 unit이 잡음(roundtrip은 `expected`를 같은 transform서 파생해 장님) → **매핑=unit / DB층=roundtrip** 책임 경계 실증. ② INSERT 컬럼 누락(DB DEFAULT FALSE) → 스파이 unit 장님·**roundtrip이 잡음** → bool 영속 고유 가치 입증.

---

# 완료 판정 (DoD) — ✅ 전 항목 충족 (2026-07-15)

- [x] 단위 그린: transform(매핑·**계약검사**) / `rollups_to_rows`(None 드롭) / writer(행수·`[]`→0·**no-commit**) — 9건
- [x] **왕복 통과**: 넣은 정적 데이터 == 되읽은 데이터(값·타입 — bool·null gap_pct 포함) — 실 DB 실행
- [x] **롤백 후 빈 상태**: `tttm_comparisons` 원복(delta 0) + `control_limits` 무변경 (§3-1)
- [x] **무DB 환경 = skip(에러 아님)** · 함수 docstring · 적재 행수 logging (6-1) — per-test skipif
- [x] 코드 + 이 문서 + README 같은 PR(4-3)

**최종 결과**: `test_tttm_writer.py` **10 passed**(단위 9 + 왕복 1) · 회귀 nelson/limits/tttm engine 포함 **120 passed** 무회귀. sabotage 2건으로 테스트 유효성 자체 검증.

---

# 이월 (이 문서 밖)

- **`is_qual` 필터**(#⑧): 라이브 배선(B4-1)에서 **앞단 적용** — writer는 받은 rollup 적재만.
- **~~라이브 영속~~ → 하단 §라이브 배선에서 구현** (2026-07-21). **alert 발행**만 B4-1 유지. Task 1~3은 테스트 적재+롤백까지였고, 라이브 commit 적재는 하단 절.
- **전용 reader**: tttm 소비자 등장 시 별도(현재 YAGNI).
- **라이브 직전 DB 비우기**(§3-1): 실가동 전 `tttm_comparisons` 정리(테스트 데이터 일회성 청소) — **운영 체크리스트**(코드 아님).
- **라이브 보존정책**(오래된 행 정리): 결정 #1(A=전부 기록)이라 라이브에서 무한 누적 → 주기적 purge/아카이브 여부는 **소비자 요구·라이브 배선 확정 후 별도 결정**(운영·PM 영역, 현재 writer 설계 무영향).
- **측정시각 vs 적재시각**: DDL은 `created_at`(적재 시각)만 있고 rollup에도 ts 없음 → 비교의 시간 정체성 = 적재 시각. 라이브에서 측정시각이 필요해지면 DDL 컬럼(PM)·rollup 확장 별도(현재 무영향).

---

# 라이브 배선 (컨슈머 → `write_comparisons`) — B4-2 잔여 *(2026-07-21 추가)*

> Task 1~3(writer)은 완료됐고, 이 절은 그 writer를 **라이브 컨슈머에 연결**해 rollup을 실제 `tttm_comparisons`에 적재한다(위 "이월 §라이브 영속"의 실현). 안착 지점 = `spc_consumer.py` `_process_wafer` — `tttm_obj = chamber_rollup(chamber_id)` 산출 직후. writer(Task 2)의 **"commit은 호출자"** 설계에서 **"라이브=commit" 호출자가 바로 이 배선**이다.

## L-0. 목적 · 경계

- **목적**: `_process_wafer`가 만든 `tttm_obj`(rollup)를 `write_comparisons`로 **라이브 DB 적재**. (Task 3는 테스트=rollback, 이 절은 라이브=commit)
- **경계 = 적재 배선만.**
  - alert 발행(collector → B4-1)은 이 절 밖 — persist는 DB만 쓰고 alert 채널 무관(헌법 1-2).
  - `is_qual` 앞단 필터 · dedup(write 멱등) · 보존정책(purge)은 **이월 유지**. *함의: 현 배선은 **qual 웨이퍼 비교도 적재**된다 — `is_qual`이 `fdc.raw` REQUIRED_FIELDS에 부재해 컨슈머가 구분 못 하고, 결정 #1 A(전부 기록)와 정합. is_qual 라우팅은 B4-1 이월.*
  - 재전달 중복 feed 멱등(엔진 청결)은 **B7-1** — 이 절은 persist만, 엔진 feed는 안 건드린다.

## L-1. 결정 (5건 확정 2026-07-21)

| # | 결정 | 확정 | 근거 |
|---|---|---|---|
| **L1** 실패 처리 | write 실패 시? | **best-effort** — 자체 try/except·로그만, 오프셋·collector·feed **무영향** | feed 비멱등(재feed=엔진 이중카운트)이라 오프셋 gate는 SPC 상태 오염. 로그는 곁가지 → 유실 감내(추세 로그). max-retry/dead-letter는 B7-1 |
| **L2** engine None | 없을 때? | **skip** (+ engine None 시 debug 로그) | `self.engine`은 운영(`main`)선 **항상 주입** · None은 raw 단위테스트 편의 → skip이라야 DB 없이 기존 테스트 그대로 통과 |
| **L3** 구조 | 헬퍼 vs 인라인 | **`_persist_tttm(tttm_obj)` 별도 헬퍼** | B7-1 때 L1→gate(또는 write 멱등) 재검토 예정 = **알려진 변경점** → seam 격리. 단위 테스트·가독성 |
| **L4** 위치 | collector와 순서 | **collector 먼저 · persist 마지막** | 실시간 alert 우선(DB degrade가 알림 지연 안 함) · persist 자체 방어라 독립. *(현재 collector=None → B4-1 오면 유효)* |
| **L5** 중복 적재 | 재전달 시 | **append-only 수용 · dedup B7-1 이월** | 재전달 중복 feed(B7-1)와 같은 트랙 · **persist는 엔진 미접촉**이라 중복 행이 엔진 오염 아님 · write 멱등=unique key(스키마 변경·PM) |

## L-2. 처리 흐름 (`_process_wafer`에 추가)

```
[_process_wafer 끝부분]
  ... (기존) tttm_obj = self.tttm.chamber_rollup(chamber_id) ...
  if not spc_flags and not tttm_obj: return
  logger.info("판정 ...")
  if self.collector is not None:
      self.collector((wafer_id, spc_flags, tttm_obj))   # ① 실시간 alert 먼저 (L4)
  self._persist_tttm(tttm_obj)                           # ② 이력 적재 마지막 (L4·내부 가드라 무조건 호출)

[_persist_tttm(tttm_obj)] -> None   (신규)
  if not tttm_obj: return                                # 평가불가 → 적재할 것 없음. `not`=None·{} 방어(엔진은 None만 반환하나 costless 하드닝, Review#3)
  if self.engine is None:                                # L2 — 운영선 안 일어남(main 주입)
      logger.debug("engine 미주입 — tttm 적재 skip"); return
  try:                                                   # L1 best-effort
      rows = rollups_to_rows([tttm_obj])                 # None 드롭(이중 안전) + 7컬럼 row화
      with self.engine.begin() as conn:                  # 호출자=commit (writer는 no-commit) — 블록 나갈 때 커밋
          write_comparisons(conn, rows)                  # append-only INSERT
  except Exception:                                      # 삼킴 → 루프·오프셋·collector 무영향
      logger.exception("tttm 적재 실패 — skip(파이프라인·alert 무영향)")
```

- **왜 persist가 엔진 무영향** — persist는 `write_comparisons`로 **DB만** 쓴다. 엔진(nelson/tttm) in-memory 상태는 위 `for p: feed(p)` 루프만 바꾼다. **두 트랙이 분리**라, 적재 실패·중복 행이 판정 상태를 오염시키지 않는다(결정 L1·L5 근거).
- **왜 이 테스트만 commit** — `_persist_tttm`은 `engine.begin()`으로 **커밋**한다(라이브 경로). Task 3 writer 테스트는 rollback으로 쓰기만 검증했으나, 이 배선의 실 DB 테스트는 **commit→SELECT 되읽기**라 명시 teardown(삭제)이 필요하다.
- **collector 예외 시 persist 스킵 = 의도(결정 L4)** — collector는 **B4-1 seam**이라 B4-2가 감싸 예외를 삼키면 **B4-1 alert 실패를 은폐**한다(오너십 침범 + 헌법 6-2는 각 소유자 책임). 그래서 collector를 try로 감싸지 **않는다**. persist는 자체 try(L1)라 독립적이고, collector 예외로 persist가 스킵되는 건 best-effort 감내 범위(현재 collector=None이라 무발생, B4-1 구현이 자체 방어). *persist 독립이 정말 필요하면 `try: collector() finally: _persist_tttm()`(예외 전파, 삼킴 아님)이 유일한 깔끔한 수단 — None collector·best-effort 로그엔 과함(Review#2 검토, 결정 L4 유지).*

## L-3. 재사용 / 신규

**재사용 (무수정)**
- `tttm_writer.rollups_to_rows` · `write_comparisons` — Task 1·2 (None 드롭 · no-commit · 7컬럼 화이트리스트).
- `SpcConsumer.self.engine` — **B5-1a(M2)에서 이미 주입** · `chamber_rollup` 산출(기존).

**신규 (`spc_consumer.py`)**
- `_persist_tttm(self, tttm_obj: dict | None) -> None` — best-effort 적재 헬퍼(L1·L2 가드).
- `_process_wafer` 끝에 `self._persist_tttm(tttm_obj)` 호출 1줄(collector 뒤 — L4).

## 구현 Task: 라이브 배선 (`_persist_tttm` + `_process_wafer` 호출)

> *(태스크 ID는 결정 L1~L5와 충돌 피해 별도 안 붙임 — 단일 태스크)*

**Files:** Modify `spc_consumer.py`, `tests/test_spc_consumer.py`
**Interfaces:** `_persist_tttm(self, tttm_obj) -> None` — engine None·tttm_obj None → skip · write 예외 삼킴(best-effort). docstring 필수.

- [x] **Step 1 실패 테스트 (순수 — spy engine/writer)**:
  - 정상 rollup → `rollups_to_rows`→`write_comparisons` 호출 · `engine.begin` 트랜잭션 진입
  - **engine None → skip**(write 미호출) · **tttm_obj None → skip**(트랜잭션 안 엶)
  - **write 예외 → 삼킴**(예외 전파 X)·로그 · collector·다음 처리 무영향
  - **순서(L4)** — collector 호출이 persist보다 **먼저**
  - **L1 오프셋 독립(중심 결정 회귀 가드)** — `_persist_tttm` 예외 후에도 `_flush`가 오프셋 `_commit`에 도달(persist가 raise 안 하니 구조적 보장이나, "로그 실패가 SPC 소비를 안 막는다"가 L1 헤드라인이라 명시 고정)
- [x] **Step 1 실 DB (skipif) — ⚠️ 이 테스트만 commit**: 정적 rollup 주입 → `_persist_tttm` → `tttm_comparisons` SELECT 1행 값 일치.
  - **청소(필수)** — `_persist_tttm`이 `engine.begin()`으로 **커밋**한다(Task 3의 rollback 트릭 불가). **패턴 = 기존 `test_correction_e2e`(`test_spc_consumer.py:865-893`)와 동일**: per-test `@skipif(not _db_available())`(**Task 3 원칙 — per-test 데코레이터·모듈 pytestmark 금지, 무가드 autouse도 동일 위반**. 순수 테스트가 DB 접속하면 무DB 무회귀 파손 ← 서브에이전트 High) + 함수 내 **전용 test `chamber_id`(예: `SIM_CH_TEST`, 실챔버 격리)** 로 **DELETE-before(직전 크래시 잔여 청소) + `try/finally` DELETE-after**(성공·실패 무관). `tttm_comparisons`는 **FK 없는 leaf**(`init.sql:82-92`)라 삭제 제약 없음.
    - *autouse fixture를 굳이 쓸 거면 본문 첫 줄 `if not _db_available(): return` 가드 필수. SAVEPOINT 롤백은 `engine.begin()`(풀 신규 커넥션)이라 커넥션-바인드 엔진 주입 필요 → 이 설계엔 DELETE가 실용적.*
  - `control_limits` 무변경 확인.
- [x] **Step 2 구현**: `_persist_tttm` 헬퍼 + `_process_wafer` 호출 1줄(collector 뒤).
- [x] **Step 3 검증**: 그린 + **기존 `_process_wafer` 테스트 무회귀**(engine None이라 skip돼 그대로 통과 — L2 핵심).

## L-4. 불변식 (헌법 정합)

- **6-2 Consumer** — 적재 실패가 루프 안 죽임(try/except·로그, L1). 재전달 중복 feed 멱등은 B7-1(이 절 무관).
- **트랙 분리** — persist는 엔진 in-memory 미접촉(feed와 별개). 적재 실패·중복 행이 판정 상태 오염 0.
- **3-1/3-2** — `write_comparisons` 그대로(DML only, 스키마 변경 0) · `control_limits` 불변.
- **6-1** — `_persist_tttm` docstring · 적재/실패 logging · 매직넘버 0.
- **1-2** — persist는 DB만 · alert 발행은 collector→B4-1(이 절 밖).
- **4-3** — 코드 + 이 문서(이 절) 같은 PR.
