# =============================================================================
# prediction_cache.py   —  [담당: A]  Step2
# =============================================================================
# 역할: fdc.prediction 토픽을 구독해 wafer_id 별 최신 예측을 캐시로 보관한다.
#       collector 가 조인할 때 이 캐시를 "조회"만 한다 (계획서 §2, §3 Step2).
#
# [캐시 스키마]  (계획서 §2 다이어그램)
#   wafer_id -> {
#       pred,        # predicted_c65
#       drift,       # drift_score
#       anomaly,     # anomaly_score
#       shap,        # shap_top3
#       is_qual,     # Qual 여부
#       ts           # 수신 타임스탬프
#   }
#
# [토픽 계약]  (CLAUDE.md 2-1)
#   fdc.prediction 변경 금지 필드: wafer_id, predicted_c65, drift_score, shap_top3
#   → 이 필드명을 그대로 읽는다. 이름 변경/삭제 금지.
#
# [★① 파생 결정 — 구독 배선 주체]  (계획서 §5 ★①)
#   B 선호안 ⓐ: 실제 fdc.prediction "구독 줄"은 spc_consumer(agent_b_spc)가 달고,
#   A 는 이 파일의 "캐시 로직"만 소유한다. → 즉 이 파일은 consumer 로부터
#   메시지(dict)를 받아 캐시에 넣는 순수 함수/클래스 형태로 설계.
#   (consumer 를 common 으로 옮겨 공동편집하는 ⓑ 안이 채택되면 여기 구조 조정)
#
# [작성 가이드]
#   - 캐시 자료구조 정의 (예: 딕셔너리 기반 또는 TTL 캐시). 동시성 고려.
#   - upsert(prediction_msg): 역직렬화된 fdc.prediction dict 를 캐시에 반영.
#     · wafer_id 기준 최신값으로 덮어쓰기 (ts 비교).
#   - get(wafer_id) -> dict | None: collector 가 조인 시 호출. 없으면 None.
#     · None 반환 시 정책은 collector/오케스트레이터에서 처리 (★③ 결측정책).
#   - (선택) TTL/용량 상한 → 매직넘버 금지, params.yaml 키로.
#
# [규칙]
#   - 역직렬화 실패 메시지는 스킵 + 로그 (6-2). 단, 실제 구독 루프가 consumer 에
#     있으면 그쪽 책임. 이 파일은 이미 dict 화된 입력을 가정할 수 있음(계약 확정 후).
#   - 미래정보 누수 금지: 예측 캐시에 C65 실측 타겟을 섞지 않는다 (1-3).
#   - print 금지 → logging.
# =============================================================================
