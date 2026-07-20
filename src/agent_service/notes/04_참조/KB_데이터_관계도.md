# KB 데이터 관계도 (헷갈릴 때 여기부터)

> **최종 갱신**: 2026-07-13 · *살아있는 문서 — 파일명에 날짜를 붙이지 않는다(갱신마다 링크가 깨지므로)*

> 목적: "카드 수정"과 "재시딩"이 왜 다른지, 어떤 파일이 어디서 나오는지 한눈에.
> 최종 갱신: 2026-07-13 (v2 재시딩 반영)

---

## 0. 제일 헷갈리는 것 — "손잡이(knob)"가 두 군데에 따로 산다

FDC 이상 → Recipe 튜닝을 하려면 **"어떤 설정값(손잡이)을 돌릴까"** 를 알아야 한다.
이 "손잡이 지식"이 **성격이 다른 두 곳**에 각각 들어있어서 헷갈린다.

| | 트랙 A: 지식 카드 | 트랙 B: 합성 로그 |
|---|---|---|
| 무엇 | SHAP축 → 손잡이 **매핑 규칙**(손으로 씀) | 과거 조치 **사례/로그**(자동 생성) |
| 파일 | `process_knowledge/tuning_axis_cards_raw.json` | `recipe_r2r_log/…`, `limit_change_log/…` |
| 고치는 법 | **카드 직접 수정** | **생성기 재시딩 + 파생 스크립트 수정** |
| 같은 병 | C12·C31·C57을 손잡이로 착각 | C12·C17을 파라미터로 착각 |

**핵심: 둘 다 "측정 센서를 손잡이로 혼동"한 같은 병이지만, 고치는 방법이 다르다.**

---

## 1. 5개 KB 컬렉션과 소스 파일

```
rag_kb/
├── process_knowledge/       ← ③축 손잡이 "지식 카드" (손 저작)
│     tuning_axis_cards_raw.json ──(generate_tuning_axis.py)──▶ process_knowledge_tuning_seed.jsonl
│
├── historical_case/         ← 과거 판례 (합성)
│     [src/agent_service/cases_synthetic_v2.jsonl]  ← PM 생성기 원본(raw)
│         │ (convert_synthetic_to_kb.py)
│         ▼
│     historical_cases_synthetic_v2.jsonl  ← 판례 KB (임베딩 대상)
│         │ (derive_postgres_logs.py)     ← 여기서 아래 2개가 "파생"됨
│         ├──▶ recipe_r2r_log/recipe_corrections_from_synthetic_v2.jsonl
│         └──▶ limit_change_log/limit_corrections_from_synthetic_v2.jsonl
│
├── recipe_r2r_log/          ← Recipe R2R 로그 (① 합성 파생분 + ② 손저작 seed)
│     recipe_corrections_from_synthetic_v2.jsonl  (historical_case에서 파생)
│     recipe_r2r_log_seed.jsonl                    (손 저작 — 07-08, ⚠️아래 3번)
│
└── limit_change_log/        ← 실력치 변경 로그 (① 합성 파생분 + ② 손저작 seed)
      limit_corrections_from_synthetic_v2.jsonl   (historical_case에서 파생)
      limit_change_log_seed.jsonl                  (손 저작 — 07-08)
```

**중요:** `recipe_r2r_log`·`limit_change_log`는 **독립 소스가 아니다.** historical_case에서
`derive_postgres_logs.py`로 **뽑아낸 결과물**이다. → 그래서 historical_case를 v2로 재시딩하면
이 둘도 다시 만들어야 한다.

**적재 규칙:** 각 컬렉션 폴더의 `*.jsonl`을 **전부 glob해서 임베딩**한다.
→ 옛 버전을 폴더에 남겨두면 **중복 적재**된다. 그래서 v1은 `_archive/`로 뺀다.

---

## 2. 2026-07-13 리뷰 대응 — 무엇을, 왜, 어떻게

### 트랙 A (카드 직접 수정) — ✅ 완료
`process_knowledge/tuning_axis_cards_raw.json` → 스크립트로 seed/sample/stats 재생성.

| 카드 | 고친 것 | 근거 |
|---|---|---|
| 104 플라즈마 | knob `C12·C31` → **`C1(RF_Power_Set)`** | C12=레짐 도장(손잡이 금지 7/10), C31=실측, C1=confirmed setpoint |
| 103 압력 | knob → **"미확정"** | C57/C58=레시피 불변(He Backside 냉각), 레시피 정의서 입수 불가 → 에스컬레이션 |
| 101 온도 | 그대로(`temp_setpoint`) | "실측 컬럼 미대응" 표시로 정확 |

### 트랙 B (v2 재시딩) — ✅ 완료
원인은 **PM 옛 생성기**(7/10 확정 전 어휘)와 **파생 스크립트의 틀린 손잡이 표**.

수정 2곳:
1. **원천**: PM v2 생성기가 손잡이(`knob_param`)를 **직접 발급**(실존 setpoint C코드만, C12·C17 제외, temp·pressure는 recipe에서 빼고 에스컬레이션).
2. **파생**: `convert_synthetic_to_kb.py`가 `knob_param`을 통과시키고, `derive_postgres_logs.py`가
   센서로 손잡이를 **재유도하지 않고** 그 `knob_param`을 그대로 사용하도록 수정.
   (옛 표 `C11→C12`, `C17→C17`가 바로 리뷰가 지적한 원인이었음. v1은 폴백으로 하위호환 유지.)

검증 결과(from_synthetic_v2):
- recipe parameter_id 분포: **C1 452 · C4 93 · C5 103** (C12·C17 = **0건**)
- recipe delta: 음수 318 / 양수 330, |delta|>3% = **0건**, 범위 −3.0~3.0
- recipe is_success: 0.421 (성공/실패 현실 혼합 — 옛 0.618 해소)
- limit delta: 음수 886, |delta|>5% = **0건**, 범위 −5.0~5.0

---

## 3. ⚠️ 남은 것 / 주의점

1. ~~`recipe_r2r_log_seed.jsonl`의 C57·옛 스키마~~ → **해결(2026-07-13)**: 옛 E14 seed 2종
   (recipe·limit, 100% E14 챔버 + Postgres 전환 전 벡터 스키마)을 `_archive/*.pre_v2_reseed`로 이동.
   v2 from_synthetic(SIM_CH)이 완전 대체.
2. ~~가스 손잡이 불일치~~ → **해결(2026-07-13)**: **C4·C5를 정본**으로 확정(v2 로그 기준).
   가스 카드 knob = `C4·C5·C48`(모두 confirmed setpoint)로 갱신, 확신도 ✅.
3. **임베딩(적재)은 아직**: v2 jsonl 파일만 만든 상태. Qdrant `cases_v2` 컬렉션 재적재는
   임베딩 모델/EC2 확정 후 별도 단계(헌법 4-2: 새 컬렉션 + CHANGELOG).
4. **옛 seed 생성기 2종**(`generate_recipe_r2r_log.py`·`generate_limit_change_log.py`)은 E14·옛 스키마를
   찍어내는 stale 코드 → 재실행 금지. 필요 시 별도 정리.

---

## 4. 재현 명령 (참고)

```bash
# 트랙 A: 카드 재생성
cd rag_kb/process_knowledge && python generate_tuning_axis.py

# 트랙 B: v2 재시딩 (raw → KB → 파생로그)
cd rag_kb/historical_case
python convert_synthetic_to_kb.py --src ../../cases_synthetic_v2.jsonl \
    --out historical_cases_synthetic_v2.jsonl
python derive_postgres_logs.py --src historical_cases_synthetic_v2.jsonl \
    --out-limit  ../limit_change_log/limit_corrections_from_synthetic_v2.jsonl \
    --out-recipe ../recipe_r2r_log/recipe_corrections_from_synthetic_v2.jsonl
```
（인자 없이 실행하면 v1 기본값으로 동작 — 하위호환 유지）
