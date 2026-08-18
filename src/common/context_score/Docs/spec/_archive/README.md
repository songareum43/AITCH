# `_archive/` — 통합 계획서로 승계된 스펙

| 항목 | 내용 |
|---|---|
| **왜 여기 있나** | Step 4공통·5·5b를 **한 계획서로 통합해 일괄 구현**하기로 결정(2026-07-28, A 회의). 아래 4개 문서의 확정 결정이 **`../../B4-1_Step4_5_5b_통합구현계획서_v2.md`로 승계**됨 |
| **삭제가 아니다** | 설계 근거·기각 이력 추적용으로 보존. 구현 중 "왜 이렇게 정했지"가 나오면 여기를 본다 |
| **작업 입력은 통합 계획서** | 구현은 계획서를 읽고 한다. 이 폴더는 **참조용**이며 여기 문서를 갱신하지 않는다 |

## 보관 문서

| 문서 | 승계처 |
|---|---|
| `B4-1_Step4_공통_orchestrator_combine_스펙플랜.md` | 계획서 M1(G1~G3) — combine·orchestrator·계측 |
| `B4-1_Step5_publisher_억제_배선_스펙플랜.md` | 계획서 M2(G4)·M4(G6·G7) — 억제·AlertModel 조립·발행·`spc_violations` |
| `B4-1_Step5b_B9_crazy_wafer_스펙플랜.md` | 계획서 M3(G5) — crazy emit 3함수 |
| `_carryover_Step5_반영대상.md` | 계획서 §0 검증 정정표 · INSERT 격리 등 |

## ⚠️ 승계 확인 결과 (2026-07-28)

계획서 대조에서 **아래 항목은 확인됨**:

- `member_wafers`(C 요청) 9건 · `alert_id` 채번 18건 · `AlertModel` 조립 7건 · crazy/5b 42건
- **V8** — `reference_id`·`chamber_id`는 **DB 전용, alert 유입 금지**(B4-2 §9 ⑧) 명시 반영
- 계측기·`contribution_log` 7건 — **Step 6이 쓸 입력**
- carryover(INSERT 격리 등) 10건

**계획서에 없는 항목 2건** — 원본은 `src/agent_b_spc/specs/B4-2_TTTM엔진_설계.md` **§9**에 살아 있다(아카이브 대상 아님). 필요 시 거기서 챙긴다.

| B4-2 §9 | 항목 | 상태 |
|---|---|---|
| ③ | `reference_suspect` **개별 억제 \+ 에스컬 라우팅**(코어는 플래그만) | 계획서는 **플래그를 alert에 싣는 것까지만** 다룸. 억제·라우팅 자체는 미기재 — C Supervisor 4지선다 ④(데모 3.5)가 소비하므로 B는 플래그 전달로 충분한지 확인 필요 |
| ⑦ | `reference_suspect` **디바운스**(플래핑 방지) | **미기재.** `_reverse_rule`이 매 wafer set/discard라 경계 진동 시 alert 플래핑 가능. B4-2 §3-3이 "잦은 전이 억제는 B4-1 디바운스(§9 ⑦)"로 이월해 둔 항목 |

> 아카이브 시점: 2026-07-28 · 옮긴 사람: 팀원 B(송아름)
