# DB 네이밍 컨벤션 v1

> 근거: 헌법 6-4 (2026-07-03 제정). 적용 실체: `db/init.sql` v4.4 (13개 테이블).
> 위반 시 코드 리뷰(CodeRabbit + Claude)에서 차단됨. 신규 테이블/컬럼은 이 문서 규칙 + PR 사유 명시(헌법 3-2).

---

## 1. 테이블

| 규칙 | 예 (✅) | 반례 (❌) |
|------|--------|----------|
| `snake_case` **복수형** | `limit_corrections`, `wafer_dispositions` | `LimitCorrection`, `wafer_disposition` |
| 도메인 명사 그대로, 축약 금지 | `approval_records` | `appr_rec` |
| 소유 파이프라인을 DDL 주석에 명시 | `-- 5. Pipeline D(B 소유): ...` | 주석 없는 테이블 |

## 2. 컬럼

| 종류 | 규칙 | 예 |
|------|------|-----|
| PK | `id BIGSERIAL PRIMARY KEY` (기술키) | 모든 테이블 공통 |
| 업무키 | `<entity>_id VARCHAR + UNIQUE` — 조회·조인·이벤트 참조는 업무키로 | `incident_id`, `correction_id`, `qual_id` |
| FK 성격 | 참조하는 업무키 이름 **그대로** (재명명 금지) | spc_violations의 `incident_id` |
| 타임스탬프 | `*_at`, 타입은 `TIMESTAMPTZ` | `created_at`, `decided_at`, `effective_from`(예외: 유효시점 관용어) |
| 불리언 | `is_*` | `is_qual`, `is_escalated`, `is_reference_suspect`, `is_seed` |
| 비율/점수 | `*_pct` / `*_score` | `delta_pct`, `gap_pct`, `priority_score`, `context_score` |
| 버전 | `*_version`, 값은 `v1`, `v2`... | `limit_version`, `model_version` |
| 전/후 쌍 | `*_before` / `*_after` | `center_before`, `center_after`, `rmse_before` |
| **센서 참조** | `sensor_id`에 **C코드 그대로** (`C11`) — 발표명(`DC_Bias`) 저장 금지. 매핑은 표시 계층 + `config/sensor_map.yaml` | ❌ `sensor_name VARCHAR = 'DC_Bias'`를 판정 로직에 사용 |

## 3. 인덱스

- `idx_<table>_<의미>` — 예: `idx_incidents_lifecycle`, `idx_limit_corrections_key`
- 복합 인덱스는 대표 의미 하나로 명명 (컬럼 나열식 장문 금지)

## 4. 상태값(문자열 enum) 규약

| 계열 | 표기 | 값 |
|------|------|-----|
| **Lifecycle** (시스템 내부 상태 흐름) | **소문자** | incidents.lifecycle: `open / analyzing / pending / actioned / verifying / closed / reopened` |
| **판정·승인 상태** (사람의 결정 결과) | **대문자** | approval_records.status: `PENDING / APPROVED / MODIFIED / REJECTED / ESCALATED / EXPIRED` · wafer_dispositions.status: `HOLD / SCRAP / RELEASE` · limit_corrections.status: `PROPOSED / SHADOW / APPLIED / ROLLED_BACK / REJECTED` · severity: `CRITICAL / WARNING / INFO` |
| 유형 구분자 | 소문자 snake | `ct_type: ct1_lgbm / ct2_ae` · `kb_type: error_manual / ...` · `reference_type: fleet_median / golden_snapshot` · `sensor_window: transient / settled` |

## 5. 업무 ID 포맷

```
<PREFIX>-<YYYYMMDD>-<CHAMBER>-<SEQ>     예: INC-20260713-SIMCH3-001
```

| PREFIX | 대상 테이블 | 발행 주체 |
|--------|------------|----------|
| `ALERT` | spc_violations.alert_id | B (SPC) |
| `INC` | incidents.incident_id (= LangGraph thread_id) | PM (그룹핑 백엔드) |
| `LIM` | limit_corrections.correction_id | B (실력치 엔진) |
| `MNT` / `SUP` | agent_reports.report_id | C (Agent Service) |
| `QUAL` | qual_id (limit_corrections·ct_decisions 공유) | A (Qual 취합) |
| `CT` | ct_decisions.ct_id | A (MLOps) |
| `CASE` / `MAN` | historical_cases.case_id / rag_documents.doc_id | C (KB) |
| `SIM`(시나리오)·`SIMCH`(챔버) | sim_events / chamber_id | PM (시뮬레이터) |

※ CHAMBER 세그먼트가 무의미한 ID(CT 등)는 생략 가능: `CT-20260713-001`

## 6. JSONB 필드

- 내부 키도 `snake_case` (API Contract와 동일 — camelCase 금지)
- 구조는 API Contract의 해당 JSON 예시와 **동일 스키마** 유지 (예: `shap_top3` = Contract 2절 포맷)
- 예: `spc_flags: [{"sensor": "C11", "rule": "N3"}]`

## 7. 스키마 분리

- 업무 테이블: `public` (기본)
- LangGraph 체크포인터: `langgraph` 스키마 — 라이브러리 자체 생성 테이블, **직접 조회·수정 금지** (감사·조회는 approval_records로)

## 8. 금지 사항 (리뷰 차단)

1. camelCase 컬럼/키 (`createdAt` ❌)
2. 테이블 단수형 (`incident` ❌)
3. 발표용 센서명을 코드·DB에 하드코딩 (`DC_Bias` ❌ → `C11`)
4. 기존 컬럼 삭제·이름 변경 (헌법 3-2 — 추가만 가능)
5. `sim_events`를 파이프라인(A/B/C 서비스)에서 읽는 코드 (답안지 커닝 금지)
6. SQL 예약어 컬럼명 (`order`, `user` 등)

## 9. v4.4 테이블 총괄 (13개)

| # | 테이블 | 소유 | 업무키 | 비고 |
|---|--------|------|--------|------|
| 1 | wafer_predictions | A | wafer_id | +spc_flags/is_qual/model_version |
| 2 | spc_violations | B | alert_id | +sensor_window/limit_version |
| 3 | tttm_comparisons | B | — | +is_reference_suspect |
| 4 | incidents | PM | incident_id | lifecycle·claim·priority |
| 5 | limit_corrections | B | correction_id | 5축 관리 단위, 구 r2r_recommendations 대체 |
| 6 | wafer_dispositions | PM/C | — | HOLD/SCRAP/RELEASE |
| 7 | approval_records | PM | — | 원안+수정값 보존, approver_role 선반영 |
| 8 | agent_reports | C | report_id | limit_option/manual_option |
| 9 | historical_cases | C | case_id | is_seed 구분 |
| 10 | rag_documents | C | doc_id | Qdrant 컬렉션 추적 |
| 11 | ct_decisions | A | ct_id | ct1/ct2, champion_challenger_result |
| 12 | golden_snapshots | B | snapshot_id | TTTM 보조 참조 |
| 13 | sim_events | PM | event_id | **파이프라인 읽기 금지** |
