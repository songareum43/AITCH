-- 데모/게이트 시작 전 상태 초기화 — 운영 데이터만 비우고 **시딩 자산은 보존**한다.
--
-- 왜 필요한가: 리허설을 반복하면 옛 Incident 가 화면에 남는다. 2026-07-30 에는 노이즈
-- 버그 시절의 Incident(알람 925건·score 100)가 수정 후 결과와 섞여 보여, 화면 숫자와 DB
-- 숫자가 어긋나 읽히는 혼선이 실제로 났다. 게이트 시연 중에 같은 질문이 나오면 곤란하다.
--
-- ⚠️ `docker compose down -v` 를 쓰지 말 것 — 볼륨을 통째로 날려 **Qdrant KB(C 스냅샷)**
--    까지 사라진다. 이 스크립트는 Postgres 의 운영 테이블만 건드린다.
--
-- 실행:
--   docker exec -i fdc-postgres psql -U fdc_admin -d fdc_platform < scripts/reset_demo_state.sql
--   (PowerShell:  Get-Content scripts\reset_demo_state.sql | docker exec -i fdc-postgres psql -U fdc_admin -d fdc_platform)

BEGIN;

-- ── 보존 (건드리지 않음) ─────────────────────────────────────────────────
--   control_limits    B 시딩 관리선 — 지우면 재시딩 필요 (45센서 × 4챔버)
--   y_thresholds      B5-3 Y 임계
--   rag_documents     KB 본문
--   historical_cases  RAG 사례 자산

-- ── 1. 판정·사건 계열 ────────────────────────────────────────────────────
TRUNCATE TABLE incident_alerts, spc_violations, tttm_comparisons RESTART IDENTITY;
TRUNCATE TABLE incidents RESTART IDENTITY CASCADE;      -- incident_alerts FK 이미 비움

-- ── 2. 승인·조치 계열 ────────────────────────────────────────────────────
TRUNCATE TABLE approval_records, agent_reports, wafer_dispositions,
               recipe_corrections, ct_decisions RESTART IDENTITY;

-- limit_corrections 는 **재산정 이력**이다. 시딩이 남긴 initial 행은 남기고
-- 데모가 만든 것(periodic·incident·qual·provisional)만 지운다.
DELETE FROM limit_corrections WHERE trigger_type IS DISTINCT FROM 'initial';

-- ── 3. 예측·시뮬 계열 ────────────────────────────────────────────────────
TRUNCATE TABLE wafer_predictions, sim_events RESTART IDENTITY;
TRUNCATE TABLE qual_snapshots RESTART IDENTITY;
TRUNCATE TABLE quals RESTART IDENTITY CASCADE;

-- ── 4. LangGraph 체크포인터 ──────────────────────────────────────────────
-- 승인 thread 상태. 안 지우면 옛 thread 가 남아 같은 incident_id 재사용 시
-- "이미 닫힌 thread" 로 409 가 난다 (유령 성공 가드가 정상 동작한 결과지만
-- 데모에서는 새 사건이 안 열리는 것처럼 보인다).
DO $$
BEGIN
  IF to_regclass('public.checkpoints') IS NOT NULL THEN   -- TRUNCATE 에 IF EXISTS 가 없다
    TRUNCATE TABLE checkpoint_writes, checkpoint_blobs, checkpoints;
  END IF;
END $$;

COMMIT;

-- ── 확인 ─────────────────────────────────────────────────────────────────
SELECT 'incidents' t, count(*) n FROM incidents
UNION ALL SELECT 'incident_alerts', count(*) FROM incident_alerts
UNION ALL SELECT 'spc_violations', count(*) FROM spc_violations
UNION ALL SELECT 'approval_records', count(*) FROM approval_records
UNION ALL SELECT 'agent_reports', count(*) FROM agent_reports
UNION ALL SELECT 'wafer_dispositions', count(*) FROM wafer_dispositions
UNION ALL SELECT '--- 보존 확인 ---', NULL
UNION ALL SELECT 'control_limits (보존)', count(*) FROM control_limits
UNION ALL SELECT 'control_limits active', count(*) FROM control_limits WHERE is_active
UNION ALL SELECT 'y_thresholds (보존)', count(*) FROM y_thresholds
ORDER BY 1;

-- ⚠️ 수동 확인 1건 — 가한계(provisional) 잔류
--   앞 데모가 가한계 진입에서 끝났으면 control_limits 에 trigger_type='provisional'
--   행이 active 로 남아 있을 수 있다. 그 챔버는 광폭 관리선으로 시작하게 되므로
--   시연 전 확인이 필요하다. 되돌리기는 B 상태머신 소관이라 자동화하지 않는다.
SELECT chamber_id, count(*) AS provisional_active
  FROM control_limits WHERE is_active AND trigger_type = 'provisional'
 GROUP BY 1;
