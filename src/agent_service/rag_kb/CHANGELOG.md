# RAG KB · Qdrant 컬렉션 CHANGELOG

> **목적**: 헌법 4-2("Vector DB 컬렉션 버전 규칙 — 변경 시 CHANGELOG 기록") 이행.
> **적재 일시를 반드시 남긴다** — 이 파일이 없어서 2026-07-28 에 12일 묵은 payload 가
> 서비스되는 것을 늦게 발견했다(아래 2026-07-28 항목 참조).
>
> **소유**: 팀원 C (신은비) · **물리 컬렉션명 규칙**: `<논리명>__<모델슬러그>__<스키마버전>`
> (`vectordb.physical_name` · `config/kb_schema.yaml`)

---

## 현재 상태 (2026-07-28)

| 논리 컬렉션 | 물리명 | 건수 | 마지막 적재 | 소스 |
|---|---|---|---|---|
| `process_knowledge` | `process_knowledge__bge_m3__v1` | 106 | **2026-07-28** | `process_knowledge/*.jsonl` (3종: seed·concept·tuning) |
| `error_manual` | `error_manual__bge_m3__v1` | 586 | 2026-07-16 | `error_manual/error_manual.jsonl` |
| `historical_case` | `historical_case__bge_m3__v1` | 10,000 | 2026-07-16 | `historical_case/historical_cases_synthetic_v2.jsonl` |

**임베딩 설정** (`config/kb_schema.yaml` — 단일 소스)

| | |
|---|---|
| 모델 | `BAAI/bge-m3` (2026-07-09 벤치 5컬렉션 47문항 1위 — MRR 0.901·hit@3 0.96) |
| 모드 | `hybrid` (dense 1024dim Cosine + sparse) — sparse 가 C코드·에러코드 정확 매칭에 이점 |
| 스키마 버전 | `v1` |

> **로그 2컬렉션은 벡터 미적재**: `recipe_r2r_log`·`limit_change_log` 는 2026-07-10 Postgres 전환으로
> 벡터 검색 대상이 아니다(테이블형 조회). `rag_kb/` 아래 jsonl 은 시딩 소스로만 유지.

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

**미이행 (후속)**

- 🟡 **스냅샷 백업 없음** — 헌법 4-2 *"스냅샷으로 백업 후 변경한다"* 미이행. seed 로 재현 가능해
  실무 위험은 낮으나 규약 미충족. S3(`s3://aitch-agent-service/`)에 `kb_snapshots/` prefix 로
  보관하는 것을 후속으로 잡는다. (버킷은 EC2 destroy 와 무관하게 존속)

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
