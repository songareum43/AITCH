-- =============================================================================
-- 능동형 제조 AI 플랫폼 v4.5 — PostgreSQL 초기 테이블 스키마
-- Docker Compose 기동 시 자동 실행됨 (docker-entrypoint-initdb.d)
--
-- [v4.4 → v4.5 개정 — 2026-07-07, PM 승인 (헌법 3-1/3-2)]
--   · 신규: quals (Qual 판정 마스터 — 3개 테이블이 참조하던 qual_id의 부모 테이블 부재 해소)
--   · wafer_predictions: measured_at 컬럼 추가 — fdc.actual(v4.6 초안) 도착 시
--     actual_c65와 함께 UPDATE (별도 wafer_actuals 테이블 신설 취소)
--   · NOTICE 테이블 수 정정 (실제 14개였음 → 15개로)
--
-- [v4.2 → v4.4 개정 — 2026-07-03, PM 승인 (헌법 3-1/3-2)]
--   · r2r_recommendations 폐기 → limit_corrections (Recipe 보정 → 실력치 재설정)
--   · 신규: incidents, approval_records, wafer_dispositions, tttm_comparisons,
--           sim_events, qual_snapshots, rag_documents
--   · 확장: wafer_predictions(+anomaly/spc_flags/is_qual),
--           spc_violations(+window/limit_version/alert_id/incident_id),
--           agent_reports(옵션명 limit_option), ct_decisions(+ct_type/qual)
--   · 네이밍: 헌법 6-4 준수 (snake_case 복수형, *_at, is_*, idx_<table>_<cols>)
--   · chamber_id: 시뮬레이터가 부여하는 가상 챔버 (SIM_CH_1 ~ SIM_CH_6)
--   · LangGraph 체크포인터 테이블은 라이브러리가 자체 생성 (별도 스키마 langgraph)
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS langgraph;

-- 1. Pipeline A: Wafer 단위 C65 예측 결과 -----------------------------------
CREATE TABLE IF NOT EXISTS wafer_predictions (
    id              BIGSERIAL PRIMARY KEY,
    wafer_id        VARCHAR(32)   NOT NULL,
    lot_id          VARCHAR(32),
    chamber_id      VARCHAR(32)   NOT NULL,
    recipe_id       VARCHAR(16),
    predicted_c65   FLOAT         NOT NULL,
    actual_c65      FLOAT,                              -- fdc.actual 도착 시 UPDATE (label_delay 경과 후) — v4.5
    measured_at     TIMESTAMPTZ,                        -- 실측(WT) 확보 시점 — v4.5
    drift_score     FLOAT,
    anomaly_score   FLOAT,
    shap_top3       JSONB,
    spc_flags       JSONB,
    is_qual         BOOLEAN       NOT NULL DEFAULT FALSE,
    model_version   VARCHAR(32),
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_wafer_predictions_wafer   ON wafer_predictions (wafer_id);
CREATE INDEX IF NOT EXISTS idx_wafer_predictions_chamber ON wafer_predictions (chamber_id, created_at);

-- 2. Pipeline C(SPC): Nelson Rule 위반 (판정·기록) ---------------------------
CREATE TABLE IF NOT EXISTS spc_violations (
    id              BIGSERIAL PRIMARY KEY,
    alert_id        VARCHAR(64)   NOT NULL,
    incident_id     VARCHAR(64),
    chamber_id      VARCHAR(32)   NOT NULL,
    recipe_id       VARCHAR(16),
    step            SMALLINT,
    sensor_window   VARCHAR(16)   NOT NULL DEFAULT 'settled',
    rule_id         VARCHAR(8)    NOT NULL,
    sensor_id       VARCHAR(16)   NOT NULL,
    severity        VARCHAR(16)   NOT NULL,
    current_value   FLOAT,
    limit_version   VARCHAR(16)   NOT NULL DEFAULT 'v1',
    control_limit_upper FLOAT,
    control_limit_lower FLOAT,
    context_score   FLOAT,
    description     TEXT,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_spc_violations_chamber  ON spc_violations (chamber_id, created_at);
CREATE INDEX IF NOT EXISTS idx_spc_violations_incident ON spc_violations (incident_id);

-- 3. Pipeline C(SPC): TTTM 비교 ---------------------------------------------
CREATE TABLE IF NOT EXISTS tttm_comparisons (
    id              BIGSERIAL PRIMARY KEY,
    chamber_id      VARCHAR(32)   NOT NULL,
    reference_type  VARCHAR(32)   NOT NULL DEFAULT 'fleet_median',
    reference_id    VARCHAR(64),
    tttm_score      FLOAT         NOT NULL,
    top_gap_sensor  VARCHAR(16),
    gap_pct         FLOAT,
    is_reference_suspect BOOLEAN  NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_tttm_comparisons_chamber ON tttm_comparisons (chamber_id, created_at);

-- 4. Incident — 알람 그룹핑 단위 (승인은 Incident당 1건, 헌법 1-4) -----------
CREATE TABLE IF NOT EXISTS incidents (
    id              BIGSERIAL PRIMARY KEY,
    incident_id     VARCHAR(64)   NOT NULL UNIQUE,
    chamber_id      VARCHAR(32)   NOT NULL,
    lifecycle       VARCHAR(16)   NOT NULL DEFAULT 'open',
    severity_max    VARCHAR(16),
    priority_score  FLOAT,
    suspect_window_start VARCHAR(32),
    suspect_window_end   VARCHAR(32),
    claimed_by      VARCHAR(64),
    reopen_count    SMALLINT      NOT NULL DEFAULT 0,
    is_escalated    BOOLEAN       NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    closed_at       TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_incidents_lifecycle ON incidents (lifecycle, priority_score DESC);

-- 5. Pipeline D(B 소유): 실력치 재설정 이력 (구 r2r_recommendations 대체) ----
CREATE TABLE IF NOT EXISTS limit_corrections (
    id              BIGSERIAL PRIMARY KEY,
    correction_id   VARCHAR(64)   NOT NULL UNIQUE,
    incident_id     VARCHAR(64),
    qual_id         VARCHAR(64),
    chamber_id      VARCHAR(32)   NOT NULL,
    recipe_id       VARCHAR(16)   NOT NULL,
    step            SMALLINT      NOT NULL,
    sensor_window   VARCHAR(16)   NOT NULL DEFAULT 'settled',
    sensor_id       VARCHAR(16)   NOT NULL,
    limit_version_before VARCHAR(16) NOT NULL,
    limit_version_after  VARCHAR(16),
    center_before   FLOAT,
    center_after    FLOAT,
    ucl_after       FLOAT,
    lcl_after       FLOAT,
    delta_pct       FLOAT,
    trigger_type    VARCHAR(16)   NOT NULL DEFAULT 'incident',  -- incident / qual / periodic (정기 자동 리캘리브레이션 — 멘토 확인)
    calc_window_n   SMALLINT,                       -- rolling window 표본 수 (mean ± 3σ 산식, EWMA 폐기)
    status          VARCHAR(16)   NOT NULL DEFAULT 'PROPOSED',
    shadow_false_alarm_reduction_pct FLOAT,
    shadow_missed_detection SMALLINT,
    effective_from  TIMESTAMPTZ,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_limit_corrections_key ON limit_corrections (chamber_id, recipe_id, step, sensor_window, sensor_id);

-- 5b. Recipe R2R 이력 (v4.5 신설 — 멘토 정정: Recipe 수정도 서비스 포함, 승인 후 적용) --
CREATE TABLE IF NOT EXISTS recipe_corrections (
    id              BIGSERIAL PRIMARY KEY,
    recipe_correction_id VARCHAR(64) NOT NULL UNIQUE,     -- RCP-<YYYYMMDD>-<CHAMBER>-<SEQ>
    incident_id     VARCHAR(64)   NOT NULL,
    chamber_id      VARCHAR(32)   NOT NULL,
    recipe_id       VARCHAR(16)   NOT NULL,
    step            SMALLINT      NOT NULL,
    parameter_id    VARCHAR(16)   NOT NULL,               -- 튜닝 대상 setpoint (C코드, 예: 'C1','C4')
    value_before    FLOAT,
    value_after     FLOAT,
    delta_pct       FLOAT,
    shap_basis      JSONB,                                -- 제안 근거 SHAP 기여
    rag_evidence    JSONB,                                -- Process KB 근거 요약
    status          VARCHAR(16)   NOT NULL DEFAULT 'PROPOSED',  -- PROPOSED/APPROVED/REJECTED/APPLIED/VERIFIED
    verify_result   JSONB,                                -- 적용 후 N wafer 효과 검증
    applied_at      TIMESTAMPTZ,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_recipe_corrections_incident ON recipe_corrections (incident_id);

-- 6. Wafer Disposition — 인터락/HOLD/스크랩 ----------------------------------
CREATE TABLE IF NOT EXISTS wafer_dispositions (
    id              BIGSERIAL PRIMARY KEY,
    wafer_id        VARCHAR(32)   NOT NULL,
    lot_id          VARCHAR(32),
    chamber_id      VARCHAR(32)   NOT NULL,
    incident_id     VARCHAR(64)   NOT NULL,
    status          VARCHAR(16)   NOT NULL DEFAULT 'HOLD',
    hold_reason     TEXT,
    system_recommendation VARCHAR(16),
    recommendation_basis  TEXT,
    decided_by      VARCHAR(64),
    decided_at      TIMESTAMPTZ,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_wafer_dispositions_status   ON wafer_dispositions (status, chamber_id);
CREATE INDEX IF NOT EXISTS idx_wafer_dispositions_incident ON wafer_dispositions (incident_id);

-- 7. Approval Records — 감사 추적 + RAG 학습 자산 (헌법 1-1) -----------------
CREATE TABLE IF NOT EXISTS approval_records (
    id              BIGSERIAL PRIMARY KEY,
    incident_id     VARCHAR(64)   NOT NULL,
    request_type    VARCHAR(32)   NOT NULL,
    status          VARCHAR(16)   NOT NULL DEFAULT 'PENDING',
    selected_option VARCHAR(32),
    original_value  JSONB,
    modified_value  JSONB,
    decision_reason TEXT,
    approver        VARCHAR(64),
    approver_role   VARCHAR(32),
    requested_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    decided_at      TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_approval_records_status   ON approval_records (status, requested_at);
CREATE INDEX IF NOT EXISTS idx_approval_records_incident ON approval_records (incident_id);

-- 8. Agent 리포트 (C 소유 — 병렬 옵션 + Supervisor 판정) ---------------------
CREATE TABLE IF NOT EXISTS agent_reports (
    id              BIGSERIAL PRIMARY KEY,
    report_id       VARCHAR(64)   NOT NULL UNIQUE,
    incident_id     VARCHAR(64)   NOT NULL,
    chamber_id      VARCHAR(32)   NOT NULL,
    severity_score  INT,
    suspected_root_causes JSONB,
    recipe_option   JSONB,                                -- 옵션① Recipe Tuning 리포트 (v4.5)
    limit_option    JSONB,
    manual_option   JSONB,
    supervisor_recommendation VARCHAR(32),
    supervisor_reason TEXT,
    supervisor_confidence FLOAT,
    disposition_recommendation JSONB,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_agent_reports_incident ON agent_reports (incident_id);

-- 9. RAG: 과거 사례 ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS historical_cases (
    id              BIGSERIAL PRIMARY KEY,
    case_id         VARCHAR(64)   NOT NULL UNIQUE,
    chamber_id      VARCHAR(32),
    nelson_rule     VARCHAR(8),
    sensor_id       VARCHAR(16),
    action_type     VARCHAR(32),
    action_taken    TEXT,
    delta_pct       FLOAT,
    outcome_false_alarm_reduction_pct FLOAT,
    outcome_missed_detection BOOLEAN,
    is_success      BOOLEAN,
    is_seed         BOOLEAN       NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

-- 10. RAG: 문서 메타데이터 (Qdrant 페이로드 페어링) --------------------------
CREATE TABLE IF NOT EXISTS rag_documents (
    id              BIGSERIAL PRIMARY KEY,
    doc_id          VARCHAR(64)   NOT NULL UNIQUE,
    kb_type         VARCHAR(32)   NOT NULL,
    title           TEXT,
    source          TEXT,
    qdrant_collection VARCHAR(64),
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

-- 11. MLOps: CT 재학습 (2종 — 헌법 3-3) --------------------------------------
CREATE TABLE IF NOT EXISTS ct_decisions (
    id              BIGSERIAL PRIMARY KEY,
    ct_id           VARCHAR(64)   NOT NULL UNIQUE,
    ct_type         VARCHAR(16)   NOT NULL,               -- ct0_bias(Model R2R) / ct1_lgbm / ct2_ae (v4.5)
    trigger_reason  VARCHAR(64)   NOT NULL,               -- cycle_end / residual_bias / qual_approved 등
    residual        FLOAT,                                -- ct0: 실측-예측 격차 (v4.5)
    bias_applied    FLOAT,                                -- ct0: 적용 bias, 상한 clamp 후 (v4.5)
    qual_id         VARCHAR(64),
    drift_score     FLOAT,
    model_version_before VARCHAR(32),
    model_version_after  VARCHAR(32),
    champion_challenger_result VARCHAR(16),
    rmse_before     FLOAT,
    rmse_after      FLOAT,
    retrain_status  VARCHAR(16)   NOT NULL DEFAULT 'PENDING',
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

-- 12. Qual 스냅샷 — TTTM 보조 참조 (Qual 통과 시 저장) ---------------
CREATE TABLE IF NOT EXISTS qual_snapshots (
    id              BIGSERIAL PRIMARY KEY,
    snapshot_id     VARCHAR(64)   NOT NULL UNIQUE,
    chamber_id      VARCHAR(32)   NOT NULL,
    qual_id         VARCHAR(64)   NOT NULL,
    sensor_stats    JSONB         NOT NULL,
    is_active       BOOLEAN       NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

-- 12b. Qual 판정 마스터 — PM 후 Qual 5장 검증 결과 (API Contract 8절, S7 화면) — v4.5
CREATE TABLE IF NOT EXISTS quals (
    id              BIGSERIAL PRIMARY KEY,
    qual_id         VARCHAR(64)   NOT NULL UNIQUE,
    chamber_id      VARCHAR(32)   NOT NULL,
    wafer_ids       JSONB         NOT NULL,             -- QUAL 모드 5장
    ae_anomaly_mean FLOAT,
    tttm_gap_pct    FLOAT,
    nelson_violations SMALLINT,
    c65_within_normal BOOLEAN,
    thresholds      JSONB,                              -- 판정 당시 config C2 스냅샷
    proposed_verdict VARCHAR(8),                        -- PASS / FAIL
    approval_status VARCHAR(16)   NOT NULL DEFAULT 'PENDING',
    approved_by     VARCHAR(64),
    decided_at      TIMESTAMPTZ,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_quals_chamber ON quals (chamber_id, created_at);

-- 13. 시뮬레이터 Ground Truth (Scorecard 채점 전용) --------------------------
--     파이프라인(A/B/C 서비스)은 이 테이블을 읽지 않는다 — 답안지 커닝 금지
CREATE TABLE IF NOT EXISTS sim_events (
    id              BIGSERIAL PRIMARY KEY,
    event_id        VARCHAR(64)   NOT NULL UNIQUE,
    scenario_id     VARCHAR(64)   NOT NULL,
    chamber_id      VARCHAR(32)   NOT NULL,
    sensor_id       VARCHAR(16),
    pattern         VARCHAR(32),
    magnitude_pct   FLOAT,
    injected_at     TIMESTAMPTZ   NOT NULL,
    ground_truth_type VARCHAR(32) NOT NULL,
    correct_action  VARCHAR(32),
    correct_disposition VARCHAR(16),
    c65_effect      VARCHAR(16)   NOT NULL DEFAULT 'none',
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

DO $$
BEGIN
    RAISE NOTICE '✅ FDC Platform DB v4.5 초기화 완료: 15개 테이블 + langgraph 스키마';
END $$;
