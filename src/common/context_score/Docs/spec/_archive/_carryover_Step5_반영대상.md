# 캐리오버 — Step 5 스펙 작성 시 반영 대상 (A 라이브리뷰 `구조객체화_개정안_v1`)

> **용도**: Step 5(publisher/억제/배선) 스펙·플랜 문서를 새로 쓸 때, 이 표를 그 문서의 **"라이브 전 사전수정" 섹션**에 그대로 반영한다. (Step 4 몫 1-2②·3-2·2-4는 이미 `B4-1_Step4_공통_orchestrator_combine_스펙플랜.md` 부록 B에 반영 완료 — 중복 금지.)
> 작성 2026-07-27 · 팀원 B(송아름) · 라이브 검증 완료분 포함

## Step 5 반영 대상

| # | 항목 | 파일 | 소유 | 조치 | 우선 |
|---|---|---|---|---|---|
| 1-1 | collector 호출 예외 미격리 → 체인 예외 시 `_persist_tttm` 스킵 + offset 커밋 실패(대량 리플레이) | `spc_consumer.py` `_process_wafer` :449 | B | nelson/tttm feed와 동일 개별 try/except로 격리. 트레이드오프 = "SPC 기록·커밋 = must / alert = best-effort + 실패 카운터". 라이브 검증: :449만 미격리 확인됨 | **P1** |
| 2-1 | 예측 도착 vs 조인 타이밍 레이스 (조인이 예측보다 먼저일 수 있음) | 아키텍처(A 발행 + B `_flush`) | 공동 | **가설이지 확정 결함 아님**. ⓐ collector에 예측 hit/miss 카운터부터 달고 리허설 실측 → 결정(measure-first). ⓑ 유예재시도·ⓒ A 조기발행은 실측 후. ★③(예측 결측이 SPC 안 막음)과 정합 | P2 |
| INSERT격리 | publisher 내부 `spc_violations` INSERT가 fdc.alert 발행과 한 묶음이면, 발행 전 예외 시 "전 건 기록" 원칙 위반(기록 유실) | `publisher.py`(신규) | B | **spc_violations INSERT를 fdc.alert 발행보다 먼저·독립 try**로 배치 → "발행 실패해도 기록은 남음". (A 리뷰엔 없는 B 추가분) | **P1** |
| 3-3 | collector 예측 결측 INFO가 2-1 레이스와 겹치면 wafer마다 출력 | `collector.py` :95 | B | 2-1ⓐ 카운터와 세트로 N건당 1회 요약 or debug 강등 | P3 |

## 대상 아님 (참고)
- A 소유(A가 자체 반영): 1-2①(score_pred 수치 가드)·1-3(cache deepcopy)·2-3(ISO ts 파싱)
- 통보만: 2-2(config 병합 순서 = config 먼저) — 코드 유지(헌법 6-1)
- 보류/문서만: 3-1(_enforce_capacity, 현 규모 무해)·3-4(_ever_read 재시작 리셋 = 운영문서 명시)

## 원칙 (Step 5 구현 시)
- 축 total function 계약 + 1-1 격리를 **orchestrator·publisher에도 동일 적용**(LLM/IO 실패가 SPC 기록을 죽이지 않게). (A 리뷰 §5)
