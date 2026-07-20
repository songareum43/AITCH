# tool 3종 구현 맵 — 데이터 소스 · 가드 (C5-2, 2026-07-20)

> **최종 갱신**: 2026-07-20 · *살아있는 문서 — 파일명에 날짜를 붙이지 않는다(갱신마다 링크가 깨지므로)*

> Supervisor(C5-3) 입력이 되는 리포트 3종이 **각각 무엇을 근거로, 무엇을 코드로 막는지** 한 장 요약.
> 스키마 정본 = `docs/Agent_프롬프트_라이브러리_v1.md` §1~§3 · 구현 = `app/tools/`

---

## 1. 한눈에

| | ① recipe (레시피) | ② limit (실력치) | ③ maintenance (정비) |
|---|---|---|---|
| **판단 축** | 공정 조건 이탈 | 기준선 노후 | 진짜 장비 이상 |
| **프롬프트** | §1 | §2 | §3 |
| **리포트 타입** | `RecipeOption` | `LimitOption` | `ManualOption` |
| **report_id** | `RCP-` | `LIM-` | `MNT-` |
| **정량 소스(B)** | B5-4 튜닝 엔진 | B4-3 재산정 엔진 | **없음** |
| **가드 수** | 3 | 3 | 2 |
| **정량 연결** | 스텁(B5-4 7/31) | 스텁(B4-3 완료·전달경로 미정) | 해당 없음 |
| **근거 연결** | Qdrant ✅ + PG로그 ✅ | Qdrant ✅ + PG로그 ✅ | Qdrant ✅ (PG로그 없음) |

**공통 뼈대**: 재료 조회 → `build_payload` → `generate_structured`(JSON 강제·재시도 D3=2·fallback) →
`report_id` 덮어쓰기 → 가드 → 리포트. LLM 백엔드는 주입(테스트=Mock / 운영=vLLM).

---

## 2. 데이터 소스

### 2-0. 출처는 5가지 — **저장소가 아니라 역할로 가른다**

| 출처 | 무엇 | 저장소 | 누가 | 신뢰 성격 |
|---|---|---|---|---|
| **ⓐ alert** | `fdc.alert` 원문 (violations·tttm·context_score·prediction_context) | Kafka | **B** (B4-1) | 실측 — 이미 도착 |
| **ⓑ B 정량 엔진** | `tuning` · `recalc` | API | **B** (B5-4·B4-3) | 수치의 **유일한 소스** — LLM 창작 금지 |
| **ⓒ KB (근거)** | 서사: `knob_map`·`kb_hits`·`cases`·`manual_hits`<br>정밀: `limit_logs`·`recipe_logs` | **Qdrant 3컬렉션<br>+ Postgres 로그 2종** | **C** | 근거 — 이번 조치의 수치는 아님 |
| ~~ⓓ 운영 상태~~ | ~~chamber 상태·PM 이력~~ — **폐기 (2026-07-20)**. 아래 2-3 참조 | — | — | C는 원데이터를 받지 않는다 |
| **ⓔ config** | 가드 임계값 (`params.yaml`) | 파일 | 팀 합의 | 판정 기준 |

> **ⓐ와 ⓑ는 둘 다 B가 준 것이지만 성격이 다르다.** ⓐ는 알람에 실려 이미 도착한 실측이고,
> ⓑ는 별도 엔진이 계산해줘야 하는 정량이다(아직 스텁).
>
> **ⓒ와 ⓓ는 둘 다 Postgres를 쓰지만 역할이 다르다.** ⓒ는 *과거* 근거(무슨 일이 있었고 뭐가
> 통했나), ⓓ는 *현재* 상태(지금 이 챔버가 어떤 국면인가)다. 저장소로 가르면 헷갈린다.

**⚠️ KB는 Qdrant만이 아니다** — `config/kb_schema.yaml:9`가 역할 경계를 이렇게 정했다:

> **KB = 근거 서사 + 의미검색(Qdrant) · Postgres = 정밀 수치 + 정확 필터 + 통계 + 감사**

2026-07-10에 `limit_change_log`·`recipe_r2r_log` 2종이 **Qdrant → Postgres로 전환**됐다.
로그는 "비슷한 걸 찾는" 대상이 아니라 "그 사건의 수치를 정확히 꺼내는" 대상이기 때문.
그래서 근거 조회가 **2단**이다 (형제 관계 — `historical_case`가 부모가 아님):

```
historical_case 벡터 검색  →  payload.incident_id  →  Postgres 로그  →  정밀 수치
   (무슨 일이 있었나·서사)                            (얼마나 바꿨고 결과가 어땠나)
```

구현: `app/db.py`(읽기 전용·무중단) · 시딩: `scripts/seed_kb_logs.py`(멱등)
적재 실적: `limit_corrections` 1,775행 · `recipe_corrections` 648행

### 2-1. tool별 재료

| tool | 재료 | 출처 | 무엇을 참조하나 | 상태 |
|---|---|---|---|---|
| **recipe** | `alert` | **ⓐ** | 전문 그대로 payload에 실림 | ✅ |
| | `tuning` | **ⓑ** B5-4 | 스텁은 `alert.violations[0].current_value`에서 D6 내 역산 | ⚠️ 스텁 |
| | `knob_map` | **ⓒ** Qdrant `process_knowledge` (tuning_axis 5장, 전수) | — | ✅ |
| | `kb_hits` | **ⓒ** Qdrant `process_knowledge` | 검색어 = **ⓐ** `sensor`+`sensor_name` (짧게) | ✅ |
| | `cases` | **ⓒ** Qdrant `historical_case` | 검색어 = **ⓐ** `sensor`+`name`+`rule_id`+`description` | ✅ |
| | **`recipe_logs`** | **ⓒ** PG `recipe_corrections` | **ⓒ** `cases[].incident_id` 로 페어링 | ✅ 648행 |
| **limit** | `alert` | **ⓐ** | 전문 그대로 | ✅ |
| | `recalc` | **ⓑ** B4-3 | 스텁은 **ⓐ** `control_limit_upper/lower`에서 σ 역산 | ⚠️ 스텁 |
| | `cases` | **ⓒ** Qdrant `historical_case` | recipe 검색분 재사용 (같은 컬렉션·검색어) | ✅ |
| | **`limit_logs`** | **ⓒ** PG `limit_corrections` | **ⓒ** `cases[].incident_id` 로 페어링 | ✅ 1,775행 |
| **maintenance** | `alert` | **ⓐ** | 전문 그대로 (특히 severity·급변 패턴) | ✅ |
| | `manual_hits` | **ⓒ** Qdrant `error_manual` | 검색어 = **ⓐ** `sensor`+`name`+`description`+**`severity`** | ✅ (검색어 초안) |
| | `cases` | **ⓒ** Qdrant `historical_case` | 재사용 | ✅ |
| | — | **ⓑ·PG로그 없음** | 정비는 B 정량 API도 조치로그 테이블도 없다 → 정답지가 ⓒ(벡터 검색) | — |

> **`cases` → `*_logs` 페어링은 한 번만 조회해 나눠 쓴다** (`pipeline._fetch_pairing_logs`).
> `incident_id`가 없는 사례는 조용히 제외되어 서사 근거로만 쓰인다(신규 데이터엔 없을 수 있음 —
> `kb_schema.yaml:123` "발번 필수"). 페어링 키가 하나도 없으면 **DB를 아예 치지 않는다.**

### 2-3. `chamber_context` 폐기 (2026-07-20) — 왜 없앴나

라이브러리 §2·§3·§4 [입력]에 `chamber_context`(pm_count·개방 후 경과·provisional·정비 이력)가
있었다(PM 초안, 7/13 인수 — B4-3 엔진이 존재하기 전에 도메인 논리로 작성). **전부 제거했다.**

**이유: C는 원데이터를 받지 않는다.** 필요했던 정보가 전부 *이미 가공된 형태*로 존재한다:

| 알고 싶던 것 | 실제 담당 | 어디에 |
|---|---|---|
| 이 챔버만 이상한가 | **TTTM** (fleet median 대비 편차) | **ⓐ** alert `tttm` |
| PM 후 얼마나 지났나 (마모) | **`cycle_phase`** (early/mid/late) | **ⓒ** `historical_case` payload |
| PM 직후 문제인가 | **`pattern='post_pm_gap'`** | **ⓒ** `historical_case` payload |
| 이 챔버가 최근 뭘 정비했나 | **`chamber_id` payload 필터** (index 有) | **ⓒ** `historical_case` |
| 마모인가 (인과) | **증상→원인→조치** 매칭 | **ⓒ** `error_manual` |
| PM 사이클 보정 | A7 seasoning 제외·reset_ref 누적 | **ⓑ** B recalc가 이미 반영 |
| 가한계 구간인가 | **`trigger_type='provisional'`** | **ⓑ** B recalc |
| 대시보드 표시용 pm_count | `QualVerdictConfirmed` 직접 구독 | Dashboard S2·S7 (C 경유 아님) |

C가 `pm_count`를 직접 받아 판단하면 **B가 이미 한 판단을 다시 하는 것**이고("정량은 B, 근거는 C"
경계 위반), 대시보드에 실어 나르면 **같은 값이 두 경로로 흘러** 시점 차로 어긋난다.

> 🔎 **후속 개선**: `historical_case` 검색에 `chamber_id` payload 필터가 아직 안 걸려 있다
> (Qdrant로 전환한 이유가 payload 필터인데 미사용). 걸면 "이 챔버의 정비 이력"이 되지만,
> 너무 좁히면 사례 0건이 될 수 있어 **EC2 스모크에서 챔버당 사례 수 실측 후 판단**.

### 2-2. 스텁이 "창작"이 아닌 이유

`_stub_tuning_api`·`_stub_recalc_api`는 값을 지어내지 않는다. **ⓐ(alert)의 실측값에서 역산**한다:

```
recipe : alert.violations[0].current_value        → ±3%(D6) 내 소폭 튜닝안
limit  : alert.violations[0].control_limit_upper/lower → center·σ 역산 → 0.3σ 이동안
```

즉 **B가 준 실측(ⓐ)을 근거로 B가 낼 법한 대역(ⓑ)을 흉내낸 것**이고,
B 실물이 오면 이 함수 하나만 교체하면 된다. 스텁 도장(`_provisional: True`)이 재료에 남는다.

> 없는 재료는 **null/[]로 명시**한다. 숨기면 LLM이 근거를 지어낸다(§0 불확실성 원칙).
> Qdrant(ⓒ) 실패는 빈 결과 + 경고 — 파이프라인 무중단(헌법 6-2).

---

## 3. 가드 — 무엇을 코드로 막나

> 정답지 출처 기호는 2-0 표와 같다: **ⓐ**alert **ⓑ**B 정량엔진 **ⓒ**KB(Qdrant+PG로그) **ⓓ**운영상태 **ⓔ**config
>
> 원칙: **YES/NO는 코드, 판단은 프롬프트.** 물리 위험(설비가 실제로 바뀌는 것)만 코드로 강제한다.
> 과하게 막으면 LLM 판단이 죽고 가드끼리 밟는다.

### ① recipe — 숫자 → 손잡이 → delta (순서 중요)

| 가드 | 막는 것 | 정답지 | 걸리면 |
|---|---|---|---|
| **숫자** (규칙1·6) | tuning 수치 창작 / 변조 | **ⓑ** `tuning` | 창작→무효화·에스컬 / 변조→B값 교정 |
| **손잡이** (규칙4) | 조정 불가 센서 튜닝 (C17 측정·C12 레짐) | **ⓒ** `knob_map` **화이트리스트** | 튜닝안 제거 + `hypothesis=regime_signal` |
| **delta 상한** (규칙2) | D6 ±3% 초과 | **ⓔ** `agent.recipe_delta_max_pct` | 튜닝안 제거 + escalate |

### ② limit — 숫자 → 변동폭 상한 → 가한계

| 가드 | 막는 것 | 정답지 | 걸리면 |
|---|---|---|---|
| **숫자** (규칙1·6) | recalc 수치 창작 / 변조 (σ 포함) | **ⓑ** `recalc` | 창작→무효화 / 변조→B값 교정 |
| **변동폭 상한** (헌법 1-1ⓐ) | 1회 이동 > A2 **0.5σ** | **ⓑ** `recalc.delta_sigma` vs **ⓔ** `reset_delta_max_sigma` | 재설정안 제거 + escalate |
| **가한계** (규칙4·R2) | provisional 구간 정기 재설정 | **ⓑ** `recalc.trigger_type=='provisional'` | 재설정안 제거 + escalate |

> **손잡이 가드 없음** — 실력치엔 '조정 손잡이' 개념이 없다.
> **단위는 σ가 정본** (B4-4 %→σ). `delta_pct`는 center≈0에서 왜곡되어 [비권장]·기본 null.
> **§2 규칙5(섀도 미탐>0 → confidence↓)**: 현재 재산정의 섀도 평가는 B5-1b(7/28)라 M2 시점엔
> 없지만, `limit_logs`의 **과거 섀도 실적**(1,775건)으로 대체 인용 가능 — 단 그것이 이번
> 재산정의 검증이 아님을 uncertainty에 명시해야 한다.

### ③ maintenance — 출처 → downtime

| 가드 | 막는 것 | 정답지 | 걸리면 |
|---|---|---|---|
| **출처** (규칙1·§6) | manual_hits·cases **둘 다 0건**인데 조치를 냄 | **ⓒ** 검색 결과 | `action` 무효화 + escalate (KB 미커버) |
| **downtime** (규칙4) | 재료에 없는 다운타임 추정값 | **ⓒ** 검색 결과 | 값 제거 + 사유를 `uncertainty`에 기록 |

> **숫자 가드 대신 출처 가드** — B 정량 API가 없어 정답지가 '검색 결과'다.
> 검증은 **재료 유무까지만**. 조치 문구가 매뉴얼과 얼마나 같은지를 코드가 판정하면
> 동의어·요약·번역으로 오탐이 쏟아진다 → 문구 충실도는 프롬프트·근거카드(§5) 소관.

---

## 4. 가드 무발동 조건 (오탐 방지 — 판정 근거 없으면 통과)

| 가드 | 통과시키는 조건 | 이유 |
|---|---|---|
| 손잡이 | `knob_map` 비었음 | 조회 실패 시 전부 강등되면 무중단이 깨진다 |
| 변동폭 상한 | `delta_sigma` 없음 | B 미제공 시 σ 판정 불가 |
| 가한계 | `trigger_type` 없음 | B recalc 미연결 동안은 판정 불가 — B 규격 확정 시 살아난다 |
| 출처 | 재료가 하나라도 있음 | 근거 존재 = 프롬프트 소관 |
| (가드 아님) 로그 페어링 | `incident_id` 0건 / PG 미기동 | 3초 타임아웃 후 빈 결과 — 근거만 얕아지고 파이프라인은 산다 |

---

## 5. 미결 (C5-2 잔여 · B/PM 확인)

| # | 내용 | 대상 |
|---|---|---|
| 1 | **B4-3 재산정 결과 전달 경로 미정** — 엔진은 완료(순수 함수)지만 C가 받을 API/파일/DB가 없음. 어느 태스크에도 미등재 | B |
| 2 | ✅ **로그 페어링 완료 (2026-07-20)** — `app/db.py` + `scripts/seed_kb_logs.py`, 2,423행 적재·실조회 확인 | — |
| 3 | **B `decision`(auto_applied/needs_approval)과 C 상한 가드 역할 중복** — B는 누적 상한(A3 1.0σ)까지 보는데 C는 1회분만. B 판정 존중이 맞을 듯 | B |
| 4 | **`LimitOption.delta_sigma` 추가 승인** — PM결정요청서 제출 (소비자 = 대시보드 S4, P5-2 7/24 전 필요) | PM |
| 5 | **현재 재산정의 섀도 평가는 M2(7/24)에 없음** — B5-1b(7/28) 분리. 단 `limit_logs` 과거 섀도 실적으로 §2 규칙5 **부분 대체 가능**(7/20 페어링 후) | 공유 |
| 6 | **alert에 `anomaly_score` 없음** — §3 규칙2가 요구하는 근거 재료 미도착 | B |
| 7 | ✅ **`chamber_context` 폐기 (2026-07-20)** — 2-3 참조. 가한계 가드는 `recalc.trigger_type` 기반으로 전환 | — |
| 8 | **리포트 적재(`agent_reports`·`recipe_corrections`·`limit_corrections`) 태스크 일정표에 0건** — 계약 §5가 "[C 통합 Agent]" 구간으로 적재를 명시하고, §6 트리거("리포트 3종 수합 완료 시 Supervisor 실행")·프론트 S3/S4가 이를 소비. **누락으로 보임** | PM |
| 9 | `error_manual` 검색어 초안 — recipe 실측(7/18)은 다른 컬렉션 것. EC2 스모크에서 실측 필요 | C (EC2) |

---

## 6. Supervisor(C5-3)가 받게 되는 것

리포트 3종의 **공통 필드**(`OptionReportBase`): `report_id` · `confidence` · `rationale` ·
`uncertainty` · `evidence_cards` · `escalate_reason`

Supervisor 4지선다와의 대응:

| 판단 | 근거가 되는 리포트 | 신호 |
|---|---|---|
| 진짜 장비 이상 → 정비 + 스크랩 | ③ manual_option | N1/CRITICAL 급변, 단일 챔버 |
| 공정 조건 이탈 → Recipe R2R | ① recipe_option | 손잡이 매핑됨, delta 상한 내 |
| 기준선 노후 → 실력치 재설정 | ② limit_option | 추세 룰 위주, PM 후 경과, TTTM 갭 낮음 |
| 모두 아님 → 공정 검토 에스컬 | 전부 `escalate_reason` 有 / 저confidence | 가드 강등 또는 근거 부족 |

> **가드에 걸린 리포트는 `escalate_reason`이 채워지고 수치가 비어 있다** —
> Supervisor는 이걸 "이 옵션은 지금 실행 불가"로 읽어야 한다.
