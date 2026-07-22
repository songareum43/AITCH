# 🔴 [C→PM] 어댑터가 Brief 37%를 드랍합니다 — `selected = null` 처리

> 작성: 신은비 (C) · 2026-07-22 · **P5-1 탑재(7/23) 전 확인 필요**
> 대상 파일: `src/orchestrator/supervisor_adapter.py` (PM 소관 — C는 수정하지 않았습니다)

## 한 줄

Brief의 `supervisor_recommendation.selected` 는 **옵션 3종 또는 `null`** 인데,
어댑터가 `null` 을 **필수 위반(드랍)** 으로 처리합니다. 실측 **37%가 드랍**됩니다.

## 현상

```python
# supervisor_adapter.py:29
SELECTABLE = set(OPTION_KEYS) | {"escalate"}      # ← None 이 없음

# supervisor_adapter.py:66  (validate_brief — 필수 위반 = 드랍)
if sel not in SELECTABLE:
    problems.append(f"selected 미지값: {sel!r} (기대 {sorted(SELECTABLE)})")
```

어댑터는 `selected` 자리에 문자열 `"escalate"` 를 기대하지만, C는 `null` 을 보냅니다.

## 실측 (라운드7c — 실 LLM, Brief 41건, 2026-07-22)

| `selected = null` 사유 | 건수 | 성격 |
|---|---|---|
| `verdict = escalate` | 8 | 헌법 1-4 — 확신 없으면 ④ (설계된 동작) |
| 가드 ②(정합) 강등 | 6 | verdict와 안 맞는 옵션을 C가 비움 (§4 규칙8) |
| §6 fallback | 1 | LLM 실패 시 판정 창작 없이 에스컬레이션 |
| **합계** | **15 / 41 = 37%** | **셋 다 정상 동작 — 오류·누락이 아님** |

ADR-31의 드랍률 기준(**>10% 시 완화 검토**)을 크게 넘습니다. 이대로 붙이면
M2 관통에서 Brief 3건 중 1건이 게이트 앞에서 사라집니다.

## 왜 `null` 이 맞는가

- **escalate 는 verdict(판정)이지 option(실행안)이 아닙니다.** `parallel_options` 에
  대응하는 `escalate_option` 이 존재하지 않습니다 (`OptionType` = 3종 Literal).
- ④는 "실행안을 고르지 않고 근거 패키지를 사람에게 넘긴다"는 뜻이므로, 그 표현은 `null` 입니다.
- 계약 §5: *"스키마 단일 소스 = `docs/Agent_프롬프트_라이브러리_v1.md` §1~§5 (소유 C)"*

## 저희 잘못도 있습니다 (조치 완료)

라이브러리 §4의 스키마 예시가 `"selected": "limit_option"` **하나뿐이라 null 케이스를
문서에 적어두지 않았습니다.** 추측하실 수밖에 없었습니다. 죄송합니다.

→ **§4-1 신설**(2026-07-22): null 이 되는 3가지 경우·실측 비율·escalate 예시 JSON 명문화.

## 요청

`SELECTABLE` 에 `None` 을 허용해 주세요 (한 줄).

```python
# 제안
SELECTABLE = set(OPTION_KEYS) | {None}     # escalate 는 verdict 로 판별
```

그리고 라우팅은 **`selected` 단독이 아니라 `verdict` 와 함께** 봐 주세요.
`selected` 만 보면 아래 ①과 ②가 구분되지 않는데, **엔지니어가 할 일이 다릅니다.**

| # | `verdict` | `selected` | 뜻 | 엔지니어가 할 일 |
|---|---|---|---|---|
| ① | `escalate` | `null` | 원인을 앞 3개로 못 좁힘 (헌법 1-4 "모두 아닌가") | **원인 조사부터** — 근거 패키지 |
| ② | `escalate` 외 | `null` | **원인은 확정**, 조치안만 실행 불가 | 수치 보완·수동 조치. 원인 조사 불필요 |
| ③ | 무엇이든 | 옵션 1종 | 실행 가능 | 정상 승인 요청 |

②를 ①로 뭉치면 **시스템이 이미 해낸 판정이 버려집니다.** 실측에서 가드② 6건 중
5건이 `baseline_aging`, 1건이 `process_shift` 였습니다 — 정비팀이 아니라 SPC 담당이
볼 건이고, 원인 조사를 다시 시킬 이유가 없는 건들입니다.

```python
# 참고 구현 — selected 로 드랍 판정하지 않기
if verdict not in VERDICTS: drop()          # verdict 는 항상 채워짐 (필수 검증은 여기서)
sel = rec.get("selected")                   # None 가능 — 위반 아님
route = "승인요청" if sel else ("원인미상" if verdict == "escalate" else "실행불가")
```

> 상세는 라이브러리 **§4-1** (2026-07-22 신설)에 표·예시 JSON과 함께 넣어두었습니다.

## 참고 — 같이 확인하면 좋을 것 2건

1. **`fetch_bundle` 의 evidence 경로** (`supervisor_adapter.py:154`)
   `evidence` 를 `limit_option` JSONB 안에서 찾고 있는데, C의 `OptionSummary` 에는
   evidence 필드가 없습니다. Brief의 `evidence[]`(정확히 3 — 계약 §6)는
   `supervisor_recommendation` 안에 있습니다. 현재 경로로는 항상 `[]` 가 됩니다.
   → `agent_reports` 에 Brief 통합 JSONB 컬럼이 있으면 그쪽이 안전합니다 (스키마는 PM 소관).

2. **`verdict` 저장 자리**
   `agent_reports` 에 verdict 컬럼이 없어 어댑터가 `_verdict_from_selected(sel)` 로
   역산합니다. `selected=null` 이면 역산이 불가능하고, 애초에 verdict는 C의 핵심 산출물이라
   역산보다 적재가 맞습니다. (`supervisor_recommendation VARCHAR(32)` 는 현재 selected 용도)

## C 쪽 검증 상태 (참고)

같은 날 Brief 41건 전수 사전점검 통과 — `report_id` 포맷(6-4) · `incident_id` 주입 반영 ·
`chamber_id` alert 승계 · `approval_status=PENDING` 고정(헌법 1-1) · `evidence` 정확히 3 ·
비선택 옵션 `rejected_because` · JSON 직렬화 왕복.

점검 중 `context_score` 가 LLM 값으로 나가던 것을 발견해 **alert 값 주입으로 수정**했습니다
(B의 게이트 점수를 LLM이 다시 쓰면 S3·S4에 표시되는 점수가 어긋남 — §0 수치 원칙).
