# =============================================================================
# tests/test_e2e.py   —  통합 흐름 테스트 (주입 → alert → DB)
# =============================================================================
# 대상: collector → context_score(오케스트레이터) → publisher 전 구간.
#
# [시나리오(가이드)]
#   1) joined 이벤트를 주입 (violations·tttm·prediction·is_transient).
#   2) 오케스트레이터가 s1..s4 dispatch → combine → clip/할인 → final_score.
#   3) publisher 가 억제 집행 → alert_id 채번 → fdc.alert 조립·발행.
#   4) spc_violations 적재 확인.
#
# [검증 포인트]
#   - ★③ 예측 결측: prediction=None 이어도 SPC/TTTM 알람은 지연 없이 발행,
#     AE/pred 축 기여 0, 로그 기록.
#   - C42 과도(is_transient=True) → m1 ×0.5 할인 반영.
#   - fdc.alert 필수 필드 존재: wafer_id·chamber_id·rule_id·severity·
#     context_score (계약 §2-1, 변경 금지 필드).
#   - alert_id 포맷: ALERT-<YYYYMMDD>-<CHAMBER>-<SEQ> (6-4).
#
# [규칙]
#   - Kafka/DB 는 fake/mock 또는 테스트 컨테이너로 격리.
#   - 계측(instrumentation) 훅 호출 여부·contribution_log 덤프도 확인.
# =============================================================================
