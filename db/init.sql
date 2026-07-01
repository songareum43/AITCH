-- =============================================================================
-- 능동형 제조 AI 플랫폼 v4 — PostgreSQL 초기 테이블 스키마
-- Docker Compose 기동 시 자동 실행됨 (docker-entrypoint-initdb.d)
-- =============================================================================

-- ---------------------------------------------------------------------------
-- Pipeline A: Wafer 단위 C65 예측 결과
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS wafer_predictions (
    id              BIGSERIAL PRIMARY KEY,
    wafer_id        VARCHAR(32)   NOT NULL,        -- C64 (예: C64_1)
    chamber_id      VARCHAR(32),                    -- C6  (예: C6_0)
    equipment_id    VARCHAR(32),                    -- C14 (예: C14_0)
    predicted_c65   FLOAT         NOT NULL,
    actual_c65      FLOAT,
    drift_score     FLOAT,
    shap_top3       JSONB,                          -- [{"sensor":"RF_Vdc","contribution":0.58}, ...]
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_wafer_pred_wafer   ON wafer_predictions (wafer_id);
CREATE INDEX idx_wafer_pred_chamber ON wafer_predictions (chamber_id);
CREATE INDEX idx_wafer_pred_time    ON wafer_predictions (created_at);

-- ---------------------------------------------------------------------------
-- Pipeline C: SPC 위반 이벤트 (Nelson Rules + TTTM)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS spc_violations (
    id              BIGSERIAL PRIMARY KEY,
    chamber_id      VARCHAR(32)   NOT NULL,
    equipment_id    VARCHAR(32),
    rule_id         VARCHAR(8)    NOT NULL,         -- N1 ~ N8
    sensor_id       VARCHAR(64)   NOT NULL,         -- 예: RF_Vdc, Chamber_Pressure
    severity        VARCHAR(16)   NOT NULL,         -- CRITICAL / WARNING / INFO
    current_value   FLOAT,
    control_limit_upper FLOAT,
    control_limit_lower FLOAT,
    context_score   FLOAT,                          -- 이상 심각도 가중치
    tttm_score      FLOAT,
    tttm_reference  VARCHAR(32),                    -- 기준 Chamber ID
    description     TEXT,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_spc_chamber ON spc_violations (chamber_id);
CREATE INDEX idx_spc_rule    ON spc_violations (rule_id);
CREATE INDEX idx_spc_time    ON spc_violations (created_at);

-- ---------------------------------------------------------------------------
-- Pipeline D: R2R 보정 권고
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS r2r_recommendations (
    id              BIGSERIAL PRIMARY KEY,
    chamber_id      VARCHAR(32)   NOT NULL,
    equipment_id    VARCHAR(32),
    trigger_rule    VARCHAR(8),                     -- 보정을 유발한 Nelson Rule
    param_name      VARCHAR(64)   NOT NULL,         -- 예: rf_bias_power
    current_value   FLOAT,
    proposed_value  FLOAT,
    delta_pct       FLOAT,
    ewma_lambda     FLOAT         DEFAULT 0.3,
    predicted_effect TEXT,
    historical_success_rate FLOAT,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

-- ---------------------------------------------------------------------------
-- Pipeline E: Agent 리포트 (v4 신규)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS agent_reports (
    id              BIGSERIAL PRIMARY KEY,
    chamber_id      VARCHAR(32)   NOT NULL,
    equipment_id    VARCHAR(32),
    severity_score  INT,
    suspected_root_causes JSONB,                    -- ["RF bias power drift", ...]

    -- 병렬 Agent 옵션
    r2r_option      JSONB,                          -- {"action":"RF Bias Power -3.5%", ...}
    manual_option   JSONB,                          -- {"action":"Inspect ESC O-ring", ...}

    -- Supervisor Agent 추천
    supervisor_recommendation VARCHAR(32),          -- r2r_option / manual_option
    supervisor_reason TEXT,
    supervisor_confidence FLOAT,

    -- 승인 워크플로우 상태
    approval_status VARCHAR(16)   NOT NULL DEFAULT 'PENDING',  -- PENDING / APPROVED / REJECTED
    approved_by     VARCHAR(64),
    rejection_reason TEXT,
    approved_at     TIMESTAMPTZ,

    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_agent_status ON agent_reports (approval_status);
CREATE INDEX idx_agent_time   ON agent_reports (created_at);

-- ---------------------------------------------------------------------------
-- RAG: 과거 사례 (Historical Cases)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS historical_cases (
    id              BIGSERIAL PRIMARY KEY,
    case_id         VARCHAR(64)   NOT NULL UNIQUE,  -- CASE-2025-09-ETCH-014
    chamber_id      VARCHAR(32),
    equipment_id    VARCHAR(32),
    nelson_rule     VARCHAR(8),
    sensor          VARCHAR(64),
    action_taken    TEXT,
    param_delta_pct FLOAT,
    c65_reduction_pct FLOAT,
    success         BOOLEAN,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

-- ---------------------------------------------------------------------------
-- MLOps: CT(Continuous Training) 재학습 결정
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ct_decisions (
    id              BIGSERIAL PRIMARY KEY,
    trigger_reason  VARCHAR(64)   NOT NULL,         -- drift_threshold_exceeded, pm_event
    drift_score     FLOAT,
    model_version_before VARCHAR(32),
    model_version_after  VARCHAR(32),
    retrain_status  VARCHAR(16)   NOT NULL DEFAULT 'PENDING',
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

-- 완료 메시지
DO $$
BEGIN
    RAISE NOTICE '✅ FDC Platform DB 초기화 완료: 6개 테이블 생성됨';
END $$;
