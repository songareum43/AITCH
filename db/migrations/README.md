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

`0001` 은 적용 전 **중복 PENDING 0건**을 확인하는 가드를 포함한다. 적용 선행 조건인
`open_pending` 의 23505 흡수는 `src/orchestrator/approval_graph.py` 에 반영되어 있다.

## 적용 상태 (2026-08-02 기준)

| 파일 | 상태 |
|---|---|
| `0001` | **미적용 — PM 판단 대기** (#73 초안 절차 승계: ① 위반 조회 0건 확인 → ② 본문 → ③ 앱 가드 정합) |
| `0002`·`0003` | 로컬 DB 적용됨 (07-31 — `agent_reports` supervisor/brief 컬럼 실재 확인 08-02) |
| `0004` | 로컬 DB 적용됨 (07-26 — `limit_corrections.settle_converged`) |
| `0006` | **미적용 — 소비 코드보다 먼저 적용 필요** (`tttm_writer` 라이브 적재가 이 컬럼에 씀) |

