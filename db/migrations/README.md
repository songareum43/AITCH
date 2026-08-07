# DB 마이그레이션 규약 (2026-07-31 신설 — PM)

## 왜 필요한가

`db/init.sql` 은 **신규 설치 전용**이다. 전 테이블이 `CREATE TABLE IF NOT EXISTS` 이고,
compose 가 마운트한 `/docker-entrypoint-initdb.d/` 는 **데이터 디렉토리가 빌 때만** 실행된다.
즉 컬럼을 추가하고 init.sql 을 다시 돌려도 **이미 떠 있는 DB 에는 아무 일도 일어나지 않는다.**

7/30~31 사이 이 벽에 세 사람이 각자 부딪혔다 — C 는 `brief_version` 등 3종을 못 붙여 대기,
A 는 `db/migrations/0001` 을 자체 규약으로 만들었고, PM 은 `scripts/` 에 따로 만들었다.
같은 문제에 세 가지 답이 생기던 것을 여기서 하나로 합친다.

> `docker compose down -v` 로 볼륨을 지우면 반영되지만 **쓰지 않는다** — `control_limits`·
> `y_thresholds` 재시딩이 필요하고 Qdrant KB 스냅샷까지 날아가, 로컬마다 상태가 갈린다.

## 규약

1. 파일명 `db/migrations/NNNN_<snake_case>.sql` — 4자리 일련번호, 충돌 시 뒤 번호를 쓴다.
2. **멱등**하게 쓴다 — `ADD COLUMN IF NOT EXISTS`, 인덱스는 `IF NOT EXISTS` 또는 존재 확인
   `DO` 블록. 두 번 돌려도 안전해야 한다 (누가 이미 돌렸는지 추적하지 않는다).
3. 파일 끝에 **확인 쿼리**를 넣는다 — 적용됐는지 눈으로 보고 넘어갈 수 있게.
4. `db/init.sql` 도 **같은 PR 에서 함께** 갱신한다 (신규 설치 경로 정합 — 헌법 4-3).
   init.sql 은 PM 소유(3-1)이므로 타 파트는 PM 리뷰를 받는다.
5. 컬럼 **추가**만 자유롭다. 삭제·개명은 헌법 3-2 위반이다.

## 실행 (PowerShell — stdin 파이프 금지)

```powershell
docker cp db\migrations\0002_agent_reports_supervisor_cols.sql fdc-postgres:/tmp/m.sql
docker exec fdc-postgres psql -U fdc_admin -d fdc_platform -v ON_ERROR_STOP=1 -f /tmp/m.sql
```

`Get-Content | psql` 파이프는 인코딩·개행이 변형돼 구문 오류를 낸다(2026-07-30 실측).
`-v ON_ERROR_STOP=1` 이 없으면 트랜잭션 안의 에러가 **조용히 전체 롤백**으로 끝나 "완료"처럼
보인다. 두 가지 모두 실제로 당한 사고다.

## 적용 순서

새 컬럼을 **읽는 코드보다 마이그레이션이 먼저** 나가야 한다. 순서가 뒤집히면 그 컬럼을
SELECT 하는 서비스가 전부 죽는다 — 팀 전체 로컬에서 동시에.

권장: 마이그레이션 PR 을 먼저 머지 → 각자 `git pull` 후 위 명령 1회 → 소비 코드 머지.

## 목록

| 파일 | 내용 | 도입 |
|---|---|---|
| `0001_approval_pending_unique.sql` | `approval_records` PENDING 부분 유니크 인덱스 (헌법 1-4 DB 강제) | A · PR #73 |
| `0002_agent_reports_supervisor_cols.sql` | `supervisor_verdict`·`supervisor_evidence`·`supervisor_counter` (S4 근거·반증 유실 갭) | PM · 2026-07-31 |
| `0003_brief_versioning_and_snapshot.sql` | `brief_version`·`covered_signatures`·`evidence_snapshot` (서사층/증거층 분리 — PR #70 결정) | PM · 2026-07-31 |
| `0004_add_settle_converged.sql` | `limit_corrections.settle_converged` (B6-3-e ② 미수렴 폴백 플래그 영속) | B · 2026-07-26 |
| `0006_tttm_suspect_sensors.sql` | `tttm_comparisons.suspect_sensors` JSONB (경로① reference_suspect decouple — 실제 공통이동 센서 목록) | B · 2026-08-05 |
| `0007_incidents_incident_type.sql` | `incidents.incident_type` (P6-1 소급 — `01afdfd` 가 init.sql·그루퍼를 같이 고쳤는데 마이그레이션이 없었다) | C · 2026-08-07 |

> **번호 예약 주의** — `0005`(`agent_reports_supervisor_history`)·`0008`·`0009`(`chamber_inhibits*`)는
> **미머지 브랜치가 이미 선점**하고 있다(`fix/ct2-pending-race`·`feat/rehearsal-0805-guard`·
> `feat/rtd-auto-inhibit`). 새 번호를 잡기 전에 `git ls-tree -r --name-only <ref> -- db/migrations`
> 로 **원격 전 브랜치를 훑는다** — dev 만 보면 비어 보이는 번호가 남의 PR 안에 있다.

`0001` 은 적용 전 **중복 PENDING 0건**을 확인하는 가드를 포함한다. 적용 선행 조건인
`open_pending` 의 23505 흡수는 `src/orchestrator/approval_graph.py` 에 반영되어 있다.
⚠️ 다만 **CT² 경로(`ct2_deploy_approval.open_ct2_pending`)는 아직 check-then-insert 뿐**이고
23505 흡수는 PR #100(`fix/ct2-pending-race`) 에 있다 — **미머지**. 인덱스가 걸린 뒤 그 경로에서
경합이 나면 예외가 그대로 올라간다(자동 promote 가 꺼져 있어 실사용 확률은 낮다).

## 적용 상태 (2026-08-07 기준)

| 파일 | 상태 |
|---|---|
| `0001` | **로컬 DB 적용됨 (08-07)** — PM 지시(08-05)에 따라 적용. 가드가 "위반 0건 확인" 후 인덱스 생성. ⚠️ 공유·데모 DB 적용은 위 CT² 각주(PR #100) 확인 후 |
| `0002`·`0003` | 로컬 DB 적용됨 (07-31 — `agent_reports` supervisor/brief 컬럼 실재 확인 08-02) |
| `0004` | 로컬 DB 적용됨 (07-26 — `limit_corrections.settle_converged`) |
| `0006` | **로컬 DB 적용됨** — 구 "미적용" 표기는 낡은 것이었다 (08-07 실물 조회로 정정) |
| `0007` | **로컬 DB 적용됨 (08-07)** — 적용 전 그루퍼가 `UndefinedColumn` 으로 **Incident 를 하나도 못 만들고 있었다** |

### 내 DB 가 뒤처졌는지 한 줄로 보기

```powershell
docker exec fdc-postgres psql -U fdc_admin -d fdc_platform -t -c "SELECT CASE WHEN EXISTS(SELECT 1 FROM information_schema.columns WHERE table_name='incidents' AND column_name='incident_type') THEN 'OK' ELSE 'MISSING' END"
```

`MISSING` 이면 **그루퍼가 Incident 를 하나도 못 만드는 상태**다 (`pg_data` 볼륨을 2026-07-28
이전에 만든 환경 전부 해당). 프로세스는 살아 있고 로그만 남으므로 **밖에서는 정상으로 보인다** —
`incidents` 건수를 직접 세지 않으면 안 드러난다.

