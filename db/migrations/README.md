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
| `0004_add_settle_converged.sql` | `limit_corrections.settle_converged` (B6-3-e ② 미수렴 폴백 플래그 영속 — `a906bb5` 가 init.sql 에만 넣어 기동 중 DB 에는 안 붙던 컬럼) | B · 2026-07-26 |
| `0005_agent_reports_supervisor_history.sql` | `agent_reports.supervisor_history` JSONB — D10 Supervisor 판단 변경 이력 append-only (#97 리뷰 공약 · 새 테이블 대신 컬럼, 3-2) **(#100 · 미머지 — 파일은 그 브랜치에 있다)** | PM · 2026-08-04 |
| `0006_tttm_suspect_sensors.sql` | `tttm_comparisons.suspect_sensors` JSONB (경로① reference_suspect decouple — 실제 공통이동 센서 목록) | B · 2026-08-05 (#113) |
| `0007_incidents_incident_type.sql` | `incidents.incident_type` — 7/28 P6-1 이 init.sql·그루퍼 INSERT 를 같은 커밋에서 고치면서 빠뜨린 소급분 (아래 번호 재조정 이력의 "철회" 참조) | C · 2026-08-07 (#130) |
| `0008_chamber_inhibits.sql` | `chamber_inhibits` 신규 — RTD 자동 정지 이력 (헌법 1-1 예외 4 · S1 배지·uptime 단일 소스 · 부분 유니크 = 챔버당 열린 inhibit 1건) | PM · 2026-08-06 |
| `0009_chamber_inhibits_scope.sql` | `chamber_inhibits.scope`·`equipment_id` — 정지 스코프 2단화(챔버/장비. 멘토 8/6 "장비 단위로도 정지한다"). 장비 정지도 행은 챔버별 + `scope='equipment'` 로 묶어 신호·해제 로직 무변경 재사용 | PM · 2026-08-06 |

> **번호 재조정 이력 (2026-08-06)**: chamber_inhibits 계열은 0004 → 0006 → **0008/0009** 로 두 번
> 밀렸다. 워크트리 6개가 병행 개발되며 같은 번호를 각자 집은 결과다(0004는 guard 브랜치의
> settle_converged, 0006은 #113 의 tttm_suspect_sensors 와 충돌). **전부 멱등이라 이미 적용한
> DB 는 재적용해도 무해**하다. 재발 방지: 새 마이그레이션 번호는 `git branch -r` 의 미머지
> 브랜치까지 확인하고 딴다. (~~`0007` 은 결번~~ → **철회 (2026-08-07, #118 C 리뷰 조율)**:
> C 컨테이너화 브랜치의 `0007_incidents_incident_type.sql` 이 그 번호를 실사용한다 — 7/28
> P6-1 이 init.sql 에만 넣고 마이그레이션을 빠뜨린 `incidents.incident_type` 의 소급분.
> 3-2 규약(7/31 신설)보다 사흘 앞선 변경이라 생긴 구멍으로, 구 볼륨 환경에서 **Incident
> 적재가 7/29에 조용히 멈춰 있던** 원인. 다음 번호는 **0010부터**.)

`0001` 은 적용 전 **중복 PENDING 0건**을 확인하는 가드를 포함한다. 적용 선행 조건인
23505 흡수는 **두 함수 모두** 반영됐다 — `approval_graph.open_pending` (선행) ·
`ct2_deploy_approval.open_ct2_pending` (**#100 · 미머지** — dev 반영은 그 PR 머지 시점).
후자는 흡수와 함께 **커넥션 반납 위생**도 같이 넣었다: 예외가 그대로 나가면 aborted
트랜잭션 상태의 커넥션이 pool 로 돌아가 **다음 대여자**가 InFailedSqlTransaction 을 맞는다.

## 적용 상태 (2026-08-07 기준)

| 파일 | 상태 |
|---|---|
| `0001` | **적용 완료 (2026-08-03)** — ① 위반 조회 0건 → ② `uq_approval_pending_per_incident` 생성 → ③ **앱 가드 정합 완료(08-03, #100)** |
| `0002`·`0003` | 로컬 DB 적용됨 (07-31 — `agent_reports` supervisor/brief 컬럼 실재 확인 08-02) |
| `0004` | 로컬 DB 적용됨 (07-26 — `limit_corrections.settle_converged`) |
| `0005` | **미적용** — #100 머지 후 각자 1회 적용. 쓰기 배선이 C 후속이라 선적용 무해(컬럼 NULL 존재만) |
| `0006` | **머지 직후 각자 1회 적용 필수** (#113 — `tttm_writer` 라이브 적재가 이 컬럼에 쓴다. 미적용 시 UndefinedColumn 으로 tttm 적재 중단) |
| `0007` | **머지 직후 각자 1회 적용 필수** (#130 — 미적용이면 그루퍼가 Incident 를 하나도 못 만든다. 프로세스는 살아 있고 로그만 남아 **밖에서는 정상으로 보인다**) |
| `0008`·`0009` | PM 로컬 적용됨 (08-06) — RTD 자동 정지 계열 |

> ⚠️ **적용 상태는 각자 로컬 DB 기준이다.** 위 표는 PM 로컬에서 확인한 값이고,
> 팀원 DB 에 자동으로 반영되지 않는다 — `git pull` 후 각자 1회 적용해야 한다.

### 내 DB 가 뒤처졌는지 한 줄로 보기

```powershell
docker exec fdc-postgres psql -U fdc_admin -d fdc_platform -t -c "SELECT CASE WHEN EXISTS(SELECT 1 FROM information_schema.columns WHERE table_name='incidents' AND column_name='incident_type') THEN 'OK' ELSE 'MISSING' END"
```

`MISSING` 이면 `0007` 미적용이다 (`pg_data` 볼륨을 2026-07-28 이전에 만든 환경 전부 해당).

