# RAG KB · Qdrant 컬렉션 CHANGELOG

> **목적**: 헌법 4-2("Vector DB 컬렉션 버전 규칙 — 변경 시 CHANGELOG 기록") 이행.
> **적재 일시를 반드시 남긴다** — 이 파일이 없어서 2026-07-28 에 12일 묵은 payload 가
> 서비스되는 것을 늦게 발견했다(아래 2026-07-28 항목 참조).
>
> **소유**: 팀원 C (신은비) · **물리 컬렉션명 규칙**: `<논리명>__<모델슬러그>__<스키마버전>`
> (`vectordb.physical_name` · `config/kb_schema.yaml`)

---

## 현재 상태 (2026-08-04)

| 논리 컬렉션 | 물리명 | 건수 | 마지막 적재 | 소스 |
|---|---|---|---|---|
| `process_knowledge` | `process_knowledge__bge_m3__v1` | 106 | **2026-08-04** | `process_knowledge/*.jsonl` (3종: seed·concept·tuning) |
| `error_manual` | `error_manual__bge_m3__v1` | 586 | 2026-07-16 | `error_manual/error_manual.jsonl` |
| `historical_case` | `historical_case__bge_m3__v1` | 10,000 | 2026-07-16 | `historical_case/historical_cases_synthetic_v2.jsonl` |

**임베딩 설정** (`config/kb_schema.yaml` — 단일 소스)

| | |
|---|---|
| 모델 | `BAAI/bge-m3` (2026-07-09 벤치 5컬렉션 47문항 1위 — MRR 0.901·hit@3 0.96) |
| 모드 | `hybrid` (dense 1024dim Cosine + sparse) — sparse 가 C코드·에러코드 정확 매칭에 이점 |
| 스키마 버전 | `v1` |

**로그 2컬렉션 — 벡터 미적재, Postgres 테이블**

`recipe_r2r_log`·`limit_change_log` 는 2026-07-10 Postgres 전환으로 벡터 검색 대상이 아니다(테이블형 조회).
`rag_kb/` 아래 jsonl 은 시딩 소스로 유지한다.

| 논리 KB | Postgres 테이블 | 행수 (2026-07-28) | 백업 도구 |
|---|---|---|---|
| `limit_change_log` | `limit_corrections` | 1,775 | **`pg_dump -t`** |
| `recipe_r2r_log` | `recipe_corrections` | 648 | **`pg_dump -t`** |

⚠️ **"벡터가 아니다"가 "백업이 불필요하다"는 뜻이 아니다** — 도구가 다를 뿐이다.
git 의 jsonl 은 **소스**이고 백업해야 하는 것은 **적재된 상태**다. 둘이 일치한다는 보장이 없다:
2026-07-28 에 Qdrant 가 파일보다 12일 뒤처져 있었는데 **건수로는 안 잡혔다**(카드 수정은 건수 불변).
같은 함정이 Postgres 에도 성립하며, 대조할 기준점이 없으면 알 수가 없다. **"파일이 맞다 ≠ 서비스가 맞다".**

---

## 2026-08-04 — `process_knowledge` 재적재 (W18 손잡이 정본 정합)

| | |
|---|---|
| **적재 일시** | **미상 (적재 로그 부재)** — S3 스냅샷 `20260804/`(14:26 KST)이 적재 완료분을 담았으므로 **그 이전**. 소스 커밋 `2c03eb8` 은 14:33 (적재 → 스냅샷 → 커밋 순) |
| **컬렉션** | `process_knowledge__bge_m3__v1` — **버전 유지** (임베딩 모델·청킹 불변, 헌법 4-2) |
| **건수** | 106 → **106 (불변)** — 카드 내용 수정이므로 건수가 안 바뀐다 |
| **백업** | `s3://aitch-agent-service/kb_snapshots/20260804/` — **부분 갱신** (`process_knowledge.snapshot` 3.4 MiB + manifest). 나머지 3종·로그 2종은 무변경이라 `20260728/` 을 계속 쓴다 — **복원 시 두 폴더를 섞어서 받는다** |

**변경 내용** — `tuning_axis` 카드 5장 (PR #107 · W17·W18)

| 카드 | 이전 | 이후 |
|---|---|---|
| `PK-TUNE-GAS` | `knob_param` = C4·C5·C48 | **C4 하나** (C5·C48 은 에스컬 사유 명시) |
| `PK-TUNE-PLASMA` | "C1 을 조정한다" | `knob_param` = **`"에스컬레이션"`** (측정 짝 부재) |
| `PK-TUNE-ETCHTIME` | 등급 ✅ · `step_time(C41)` | 등급 🔶 · **`"에스컬레이션"`** (setpoint 아님) |
| `PK-TUNE-TEMP` | — | **온도 반복 정책** 추가 (Incident당 1스텝) |
| `PK-TUNE-PRESSURE` | "W5 결정 예정" | 문구 현행화 (압력은 여전히 미확정) |

**사유** — `config/recipe_knob_map.yaml`(B 소유 정본)이 **D11 스코프 축소**(PM 승인 2026-07-30)로
축 4개를 `escalate_only` 로 내렸는데 **Qdrant 카드가 따라오지 않아** 우리 런타임 가드와 B 엔진의
판정이 갈려 있었다. 카드를 정본에 맞췄다.

**검증** — `check_kb_consistency.py` 8/8 · 런타임 화이트리스트(`recipe.allowed_knobs`) ==
yaml active knobs `{C4, temp_target}` 완전 일치 · 전체 테스트 657 passed.

⚠️ **이 항목은 2026-08-05 에 소급 작성했다.** 8/4 당시 백업(S3 manifest)은 제대로 남겼으나
**이 CHANGELOG 를 갱신하지 않아**, git 만 보면 7/28 에서 멈춘 것처럼 보였다 (8/5 세션에서 실제로
그렇게 오독했다). 정보가 없던 게 아니라 **repo 쪽에 안 옮겨진** 경우다 — S3 manifest 는 복원해야
볼 수 있으므로, 변경 요약은 이 파일에도 남긴다.

---

## 2026-07-28 — `process_knowledge` 재적재 (온도 축 `temp_target` 반영)

| | |
|---|---|
| **적재 일시** | 2026-07-28 10:52 ~ 11:00 (KST) |
| **컬렉션** | `process_knowledge__bge_m3__v1` — **버전 유지** (임베딩 모델·청킹 불변 → 신규 컬렉션 불필요, 헌법 4-2) |
| **건수** | 106 → **106 (불변)** — 카드 내용 수정이므로 건수가 안 바뀐다 |
| **방식** | `upsert` (결정적 ID = `uuid5(NAMESPACE_URL, chunk_id)`) → 같은 포인트 덮어쓰기, 중복 0 |

**변경 내용** — 카드 `PK-TUNE-TEMP` (온도 축)

| 필드 | 이전 | 이후 |
|---|---|---|
| `knob_param` | `temp_setpoint` | **`temp_target`** |
| `related_sensors` | `['C17', 'C65']` | **`['C17']`** |

- `temp_setpoint` → `temp_target`: BL8(목표 지정형, 2026-07-11 PM 확정) 채택. 온도 setpoint 컬럼이
  데이터 수집 채널 밖이라 delta(±%) 기준점이 없어, `value_current`/`value_proposed` 로 목표 운전점을
  직접 지정한다. 시뮬 `recipe_applier.TEMP_TARGET_PARAM` 과 정합.
- `C65` 제거: 카드 정의상 `related_sensors` 는 "SHAP 이 지목하는 측정 센서"인데 C65 는 **타겟**이라
  SHAP 이 지목할 수 없다(매칭 오염 위험). Y상관 -0.8 서술은 `cause_effect`·`basis_note` 에 보존.

**사유 — 왜 재적재가 필요했나 🔴**

KB 파일 수정은 **2026-07-24**(`e40bebe`)에 끝났으나 **적재를 하지 않아 서비스가 옛 값을 읽고 있었다.**
2026-07-28 점검에서 발견 — 이 클론의 Qdrant 볼륨이 **2026-07-16 적재분**이었다(12일 경과).

**건수 검사로는 잡히지 않는 유형이다**: 카드 수정은 건수를 바꾸지 않아 `106/586/10,000` 이 모두
정상으로 보였다. payload 를 직접 조회해야 드러난다.

`vectordb.fetch_knob_map` 이 Qdrant 를 **손잡이 매핑의 유일 소스**로 읽으므로, 이 상태에서는
프롬프트(`temp_target` 사용 지시)·코드 가드(`_NAMED_KNOBS={temp_target}`)와 **KB 가 서로 다른 말을 해**
온도 튜닝안이 강등된다. 즉 2026-07-27 온도 개통(`69439d2`)이 서비스에 도달하지 않은 상태였다.

**검증**

```bash
# payload 직접 확인 — 건수가 아니라 값을 본다
curl -s -X POST "http://localhost:6333/collections/process_knowledge__bge_m3__v1/points/scroll" \
  -H "Content-Type: application/json" \
  -d '{"filter":{"must":[{"key":"doc_id","match":{"value":"PK-TUNE-TEMP"}}]},"limit":1,"with_payload":true}'
#   → knob_param: temp_target · related_sensors: ['C17']   ✅
```

- `check_kb_consistency.py` **8/8 통과** (같은 날 규칙 F 보강 — 아래 참조)
- 건수 106 유지 확인

**재현 명령**

```powershell
# ⚠️ foreground 전용 — 백그라운드(detached)면 WDAC 가 torch _C DLL 을 차단해
#    임베딩이 죽은 채 "성공"으로 끝난다 (docs/adr/TSR-0001, 헌법 7장)
python -m src.agent_service.qdrant_ingest --collection process_knowledge
```

**같은 날 동반 조치** — `check_kb_consistency.py` 규칙 F 보강
`ALLOW_MARKERS` 를 `{미확정, temp_setpoint}` → `{미확정, temp_target}` 로 현행화하고,
**"C코드도 허용 마커도 아니면 위반"** 분기를 신설했다. 이전에는 C코드 패턴이 없는 값이
**검사 대상에서 빠져 조용히 통과**했다(옛 이름·오타 포함) — 런타임 손잡이 가드
(`recipe.allowed_knobs`, 정확 일치 화이트리스트)와 판정이 어긋나는 구멍이었다.
반증 확인: 카드를 `temp_setpoint` 로 되돌리면 F 가 **위반으로 잡는다**(이전에는 8/8 통과).

**백업 (헌법 4-2 이행 — 2026-07-28 14:33 KST)**

```
s3://aitch-agent-service/kb_snapshots/20260728/
├── manifest.md                   (4.9 KB)  ← 이 백업의 상태·복원법·제외 항목
├── process_knowledge.snapshot    (3.0 MB)  106건 — temp_target 반영된 첫 스냅샷
├── error_manual.snapshot         (6.8 MB)  586건
├── historical_case.snapshot      (110 MB)  10,000건
└── kb_logs.sql                   (460 KB)  limit_corrections 1,775 + recipe_corrections 648행
```

- 총 120 MB. 버킷은 EC2 destroy 와 무관하게 존속한다.
- **소스 커밋 `3973197`** 시점의 상태다. 매니페스트에 카드 5장의 `knob_param` 표를 함께 남겼다.
- 도구가 타입별로 다르다: 벡터 3종 = **Qdrant 스냅샷 API** / 로그 2종 = **`pg_dump -t`**.
- ⚠️ **스냅샷은 볼륨에 없다.** compose 가 `/qdrant/storage` 만 매핑하고 스냅샷은
  `/qdrant/snapshots`(컨테이너 레이어)에 생긴다 — 컨테이너를 지우면 사라진다.
  생성 → **다운로드** → S3 3단계를 반드시 거쳐야 한다.
- 백업에서 제외: `agent_reports`·`incidents`(런타임 산출물 — 다음 E2E 전 TRUNCATE 대상) ·
  KB 개요 xlsx(재생성이 싸고 diff 불가) · 임베딩 모델 가중치(이미 `hf_cache/` 에 있음).

**다음 변경 시 순서** (헌법 4-2 *"스냅샷으로 백업 **후** 변경"*)
이번엔 재적재를 먼저 하고 사후 백업했다. 다음부터는 **변경 전에** 스냅샷을 뜬다 —
그러면 되돌릴 지점이 생긴다.

---

## 2026-07-16 — 3컬렉션 초기 적재 (소급 기록)

> 당시 CHANGELOG 가 없어 사후에 정리한 항목이다. 로그(`logs/ingest_20260716.log*`) 기준.

| | |
|---|---|
| 적재 일시 | 2026-07-16 17:17 ~ 19:03 (KST) |
| 컬렉션 | `process_knowledge`(106) · `error_manual`(586) · `historical_case`(10,000) |
| 임베딩 | `BAAI/bge-m3` hybrid — 2026-07-09 벤치 확정 |
| 소스 | v2 재시딩분 (2026-07-13 — `historical_cases_synthetic_v2.jsonl` 및 파생) |

⚠️ `historical_cases_synthetic_v2.jsonl` 의 파일 수정 시각이 **19:42**(적재 종료 39분 후)다.
내용 변화 여부는 미확인 — `historical_case` 재적재 필요성은 후속 점검 대상.

---

## 기록 규칙 (다음 사람을 위해)

변경할 때마다 아래를 남긴다:

1. **적재 일시** ← 가장 중요. 이게 없어서 12일을 놓쳤다
2. **건수 (before → after)** — 불변이면 "불변"이라고 명시할 것. 건수만 보고 넘어가는 것을 막는다
3. **바뀐 필드와 값** (before → after)
4. **사유** + 원인 커밋 해시
5. **검증 방법과 결과** — 건수가 아니라 **payload 조회**로
6. **컬렉션 버전 유지/신규 판단 근거** — 임베딩 모델·청킹 변경이면 **새 컬렉션**(헌법 4-2)

---

## 복원·재현 (2026-08-05 신설)

> **왜 여기 적나** — 복원 절차가 S3 manifest 에만 있으면 **복원해야 볼 수 있다**(순환 의존).
> 절차는 스냅샷마다 바뀌지 않으므로 repo 에 두고, **스냅샷별 상태**(건수·크기·소스 커밋)는
> 각 폴더의 `manifest.md` 가 계속 정본이다 — 짝 문서 구조는 그대로 유지한다.

### 백업 색인 — 어느 폴더에서 무엇을 받나

| 대상 | 최신 위치 | 비고 |
|---|---|---|
| `process_knowledge.snapshot` | **`kb_snapshots/20260804/`** | W18 카드 5장 갱신분 |
| `error_manual.snapshot` | `kb_snapshots/20260728/` | 무변경 |
| `historical_case.snapshot` | `kb_snapshots/20260728/` | 무변경 (110 MB — 재임베딩이 가장 비싸다) |
| `kb_logs.sql` | `kb_snapshots/20260728/` | 무변경 |

⚠️ **두 폴더를 섞어서 받는다.** `20260804/` 는 **부분 갱신**이라 그 폴더만 받으면 3종이 빠진다.

### 복원 (S3 → 로컬)

```powershell
aws s3 cp s3://aitch-agent-service/kb_snapshots/20260804/process_knowledge.snapshot .
aws s3 sync s3://aitch-agent-service/kb_snapshots/20260728/ . --exclude "process_knowledge.snapshot"

# 벡터 3종 — 컬렉션마다 물리명이 다르다 (<논리명>__bge_m3__v1)
curl.exe -s -X POST "http://localhost:6333/collections/process_knowledge__bge_m3__v1/snapshots/upload" `
  -F "snapshot=@process_knowledge.snapshot"

# 로그 2종
docker exec -i fdc-postgres psql -U fdc_admin -d fdc_platform < kb_logs.sql
```

### 백업 없이 재현 (처음부터)

```powershell
python -m src.agent_service.qdrant_ingest                            # 벡터 3종 전체
python -m src.agent_service.qdrant_ingest --collection process_knowledge
python -m src.agent_service.scripts.seed_kb_logs                     # 로그 2종 (임베딩 없어 수 초)
```

⚠️ **foreground 전용** — 백그라운드로 돌리면 WDAC 가 torch `_C` DLL 을 차단해 임베딩이 죽고
**근거 0장으로 "성공"** 한다 (`docs/adr/TSR-0001`).

### 백업 후 확인

건수는 카드 수정을 못 잡는다(불변). **payload 를 직접 조회**한다:

```powershell
curl.exe -s -X POST "http://localhost:6333/collections/process_knowledge__bge_m3__v1/points/scroll" `
  -H "Content-Type: application/json" `
  -d '{\"filter\":{\"must\":[{\"key\":\"doc_id\",\"match\":{\"value\":\"PK-TUNE-PLASMA\"}}]},\"limit\":1,\"with_payload\":true}'
```

`knob_param` 이 `"에스컬레이션"` 이면 8/4 갱신분, `["C1(RF_Power_Set)"]` 이면 **7/28 이전으로 되돌아간 것**이다.
후자면 `check_kb_consistency.py` 는 소스 파일만 읽으므로 **8/8 통과가 뜬다** — 이 조회로만 드러난다.
