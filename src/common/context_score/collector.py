# =============================================================================
# collector.py   —  [담당: B 골격 · 조인 정책 공동]  Step3
# =============================================================================
# 역할: wafer_id 1:1 조인으로 `joined` 이벤트를 만든다. 여기서 "멈춘다" —
#       점수 매기기는 하지 않는다. 점수는 얇은 오케스트레이터(context_score.py)가
#       네 축 함수를 dispatch 한다 (계획서 §1 마지막 문단).
#
# [출력 — joined 이벤트 스키마]  (계획서 §4-①, 인터페이스 계약. 변경 시 A·B 합의)
#   joined = {
#       wafer_id,
#       chamber_id,
#       ts,
#       violations[],   # B — Nelson 위반 dict 전체
#                       #     (current_value·관리선·sensor_window 포함)
#       tttm,           # B — chamber_rollup
#                       #     {score, top_gap_sensor, reference_suspect, ...}
#       prediction,     # A — prediction_cache.get(wafer_id) 결과
#                       #     {predicted_c65, drift_score, anomaly_score,
#                       #      shap_top3, is_qual}
#       is_transient,   # C42 과도 플래그 (context_score 에서 m1 ×0.5 할인용)
#   }
#
# [★⑤ 파일 소유]  (계획서 §5 ★⑤)
#   B 초안: 이 파일은 B 단독 골격. 예측은 prediction_cache(A) "인터페이스만" 호출.
#   → A 코드를 직접 편집하지 않으므로 캐시 계약만 맞으면 병렬 작업 충돌 없음.
#   (필요 시 공동 파일로 전환 가능)
#
# [★③ 예측 결측 정책]  (계획서 §5 ★③ — B 초안)
#   prediction_cache.get(wafer_id) 가 None 이면:
#     - prediction 키를 None(또는 빈 dict)으로 두고 그대로 joined 발행.
#     - AE·pred 축 기여는 0 처리(오케스트레이터/축 함수에서), SPC/TTTM 알람은
#       지연 없이 진행. 로그만 남긴다.
#     - (선택) 짧은 TTL 유예 가능하나 SPC 축을 막지 않는다.
#
# [조인 정책 — 공동 결정]
#   - 키: wafer_id 1:1. chamber_id·ts 정합성 확인.
#   - 결측/중복/순서역전 처리 규칙을 여기 한 곳에서 명문화 (A·B 공동).
#
# [규칙]
#   - 데이터 누수 금지: 조인 과정에서 미래 정보(후행 타겟)를 끌어오지 않는다 (1-3).
#   - 매직넘버(TTL 등) → params.yaml.
#   - print 금지 → logging. docstring 필수.
# =============================================================================
