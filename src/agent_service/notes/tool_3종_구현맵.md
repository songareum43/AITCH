# tool 3종 구현 맵 — 데이터 소스 · 가드 (C5-2, 2026-07-20)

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
| **연결 상태** | 스텁(B5-4 7/31) | 스텁(B4-3 완료·전달경로 미정) | RAG 실연결 |

**공통 뼈대**: 재료 조회 → `build_payload` → `generate_structured`(JSON 강제·재시도 D3=2·fallback) →
`report_id` 덮어쓰기 → 가드 → 리포트. LLM 백엔드는 주입(테스트=Mock / 운영=vLLM).

---

## 2. 데이터 소스

| tool | 재료 | 출처 | 상태 |
|---|---|---|---|
| **recipe** | `tuning` | B5-4 튜닝 API | ⚠️ 스텁 (`_stub_tuning_api`, D6 ±3% 대역) |
| | `knob_map` | Qdrant `process_knowledge` (tuning_axis 5장) | ✅ 실조회 |
| | `kb_hits` | Qdrant `process_knowledge` | ✅ 실검색 |
| | `cases` | Qdrant `historical_case` | ✅ 실검색 |
| **limit** | `recalc` | B4-3 재산정 API | ⚠️ 스텁 (`_stub_recalc_api`) |
| | `chamber_context` | Postgres (chamber 상태) | ❌ **미연결 — 전부 null** |
| | `cases` | Qdrant `historical_case` (recipe 검색분 재사용) | ✅ 실검색 |
| **maintenance** | `manual_hits` | Qdrant `error_manual` | ✅ 실검색 (검색어는 초안) |
| | `cases` | Qdrant `historical_case` (재사용) | ✅ 실검색 |
| | `chamber_context` | Postgres (정비 이력) | ❌ **미연결 — 전부 null** |

> 없는 재료는 **null/[]로 명시**한다. 숨기면 LLM이 근거를 지어낸다(§0 불확실성 원칙).
> Qdrant 실패는 빈 결과 + 경고 — 파이프라인 무중단(헌법 6-2).

---

## 3. 가드 — 무엇을 코드로 막나

> 원칙: **YES/NO는 코드, 판단은 프롬프트.** 물리 위험(설비가 실제로 바뀌는 것)만 코드로 강제한다.
> 과하게 막으면 LLM 판단이 죽고 가드끼리 밟는다.

### ① recipe — 숫자 → 손잡이 → delta (순서 중요)

| 가드 | 막는 것 | 정답지 | 걸리면 |
|---|---|---|---|
| **숫자** (규칙1·6) | tuning 수치 창작 / 변조 | `tuning` | 창작→무효화·에스컬 / 변조→B값 교정 |
| **손잡이** (규칙4) | 조정 불가 센서 튜닝 (C17 측정·C12 레짐) | `knob_map` **화이트리스트** | 튜닝안 제거 + `hypothesis=regime_signal` |
| **delta 상한** (규칙2) | D6 ±3% 초과 | `agent.recipe_delta_max_pct` | 튜닝안 제거 + escalate |

### ② limit — 숫자 → 변동폭 상한 → 가한계

| 가드 | 막는 것 | 정답지 | 걸리면 |
|---|---|---|---|
| **숫자** (규칙1·6) | recalc 수치 창작 / 변조 (σ 포함) | `recalc` | 창작→무효화 / 변조→B값 교정 |
| **변동폭 상한** (헌법 1-1ⓐ) | 1회 이동 > A2 **0.5σ** | `recalc.delta_sigma` · `limit_engine.reset_delta_max_sigma` | 재설정안 제거 + escalate |
| **가한계** (규칙4·R2) | provisional 구간 정기 재설정 | `chamber_context.provisional` | 재설정안 제거 + escalate |

> **손잡이 가드 없음** — 실력치엔 '조정 손잡이' 개념이 없다.
> **단위는 σ가 정본** (B4-4 %→σ). `delta_pct`는 center≈0에서 왜곡되어 [비권장]·기본 null.

### ③ maintenance — 출처 → downtime

| 가드 | 막는 것 | 정답지 | 걸리면 |
|---|---|---|---|
| **출처** (규칙1·§6) | manual_hits·cases **둘 다 0건**인데 조치를 냄 | 검색 결과 | `action` 무효화 + escalate (KB 미커버) |
| **downtime** (규칙4) | 재료에 없는 다운타임 추정값 | 검색 결과 | 값 제거 + 사유를 `uncertainty`에 기록 |

> **숫자 가드 대신 출처 가드** — B 정량 API가 없어 정답지가 '검색 결과'다.
> 검증은 **재료 유무까지만**. 조치 문구가 매뉴얼과 얼마나 같은지를 코드가 판정하면
> 동의어·요약·번역으로 오탐이 쏟아진다 → 문구 충실도는 프롬프트·근거카드(§5) 소관.

---

## 4. 가드 무발동 조건 (오탐 방지 — 판정 근거 없으면 통과)

| 가드 | 통과시키는 조건 | 이유 |
|---|---|---|
| 손잡이 | `knob_map` 비었음 | 조회 실패 시 전부 강등되면 무중단이 깨진다 |
| 변동폭 상한 | `delta_sigma` 없음 | B 미제공 시 σ 판정 불가 |
| 가한계 | `provisional`이 None | **현재 항상 해당 — Postgres 미연결로 발동 불가** |
| 출처 | 재료가 하나라도 있음 | 근거 존재 = 프롬프트 소관 |

---

## 5. 미결 (C5-2 잔여 · B/PM 확인)

| # | 내용 | 대상 |
|---|---|---|
| 1 | **B4-3 재산정 결과 전달 경로 미정** — 엔진은 완료(순수 함수)지만 C가 받을 API/파일/DB가 없음. 어느 태스크에도 미등재 | B |
| 2 | **B `decision`(auto_applied/needs_approval)과 C 상한 가드 역할 중복** — B는 누적 상한(A3 1.0σ)까지 보는데 C는 1회분만. B 판정 존중이 맞을 듯 | B |
| 3 | **`LimitOption.delta_sigma` 추가 승인** — PM결정요청서 제출 (소비자 = 대시보드 S4, P5-2 7/24 전 필요) | PM |
| 4 | **섀도 평가는 M2(7/24)에 없음** — B5-1b(7/28) 분리. §2 규칙5 발동 불가 | 공유 |
| 5 | **alert에 `anomaly_score` 없음** — §3 규칙2가 요구하는 근거 재료 미도착 | B |
| 6 | `chamber_context` Postgres 미연결 → 가한계 가드 발동 불가 | C 후속 |
| 7 | `error_manual` 검색어 초안 — recipe 실측(7/18)은 다른 컬렉션 것. EC2 스모크에서 실측 필요 | C (EC2) |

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
