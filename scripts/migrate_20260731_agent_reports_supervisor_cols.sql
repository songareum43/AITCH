-- agent_reports 에 Supervisor 판정 3필드 추가 (2026-07-31 — 적재 유실 갭)
--
-- 왜: LLM 이 verdict(4지선다)·evidence(근거)·counter_evidence(반증)를 생성하는데
-- report_writer 가 selected·reason·confidence 만 적재해 S4 근거·반증이 "—" 로 비었다.
-- init.sql 은 신규 설치용으로 같은 컬럼을 반영했고, 이 파일은 **운영 DB 소급용**이다.
-- 헌법 3-2: 컬럼 추가(ALTER)는 허용 — 기존 컬럼 삭제·개명 없음.
--
-- 실행 (PowerShell — stdin 파이프 금지, reset_demo_state.sql 과 동일 규약):
--   docker cp scripts\migrate_20260731_agent_reports_supervisor_cols.sql fdc-postgres:/tmp/mig.sql
--   docker exec fdc-postgres psql -U fdc_admin -d fdc_platform -v ON_ERROR_STOP=1 -f /tmp/mig.sql
--
-- 이후: c-agent 재시작(새 INSERT 가 3필드 포함) + 게이트웨이 재시작(fetch_pending 동봉).
-- 구 행은 NULL 로 남는다 — 화면·수합이 폴백 처리하므로 무해. 재적재는 하지 않는다.

ALTER TABLE agent_reports
    ADD COLUMN IF NOT EXISTS supervisor_verdict  VARCHAR(32),
    ADD COLUMN IF NOT EXISTS supervisor_evidence JSONB,
    ADD COLUMN IF NOT EXISTS supervisor_counter  TEXT;

-- 확인 — 3행이 나와야 정상
SELECT column_name, data_type FROM information_schema.columns
 WHERE table_name = 'agent_reports' AND column_name LIKE 'supervisor_%'
   AND column_name IN ('supervisor_verdict','supervisor_evidence','supervisor_counter')
 ORDER BY 1;
