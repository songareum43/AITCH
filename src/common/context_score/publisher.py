# =============================================================================
# publisher.py   —  [담당: B]  Step5 · Step5b
# =============================================================================
# 역할: 억제(suppression) 집행 후 fdc.alert 를 조립·발행하고, spc_violations 에
#       적재한다. B9 crazy wafer 판정(5b)도 여기서 처리.
#       (계획서 §2 다이어그램 · §3 Step5/5b)
#
# [Step5 흐름]
#   1) 억제 집행: get_phase() 로 현재 Phase 확인 → 억제 규칙 적용.
#   2) alert_id 채번:  포맷 ALERT-<YYYYMMDD>-<CHAMBER>-<SEQ>  (6-4).
#   3) fdc.alert 조립·발행.
#   4) spc_violations INSERT.
#
# [Step5b — B9 crazy wafer]
#   - 챔버별 y_thresholds 를 read (B5-1b) 하여 crazy 판정.
#
# [fdc.alert 토픽 계약]  (CLAUDE.md 2-1)
#   변경 금지 필드: wafer_id, chamber_id, rule_id, severity, context_score
#   → 이 필드명을 그대로 채운다. 이름 변경/삭제 금지.
#
# [단일 토픽 원칙]  (CLAUDE.md 1-2)
#   fdc.alert 는 유일한 이상 경보 채널. Agent 를 직접 호출하는 경로 금지 —
#   반드시 이 토픽으로만 발행. 구독자(C·D)는 fdc.alert 경유로만 트리거된다.
#
# [ID 채번 주체]  (CLAUDE.md 6-4)
#   correction ID 의 채번 주체는 B 엔진. C 리포트/승인 워크플로는 승계만.
#   alert_id 는 여기(B)서 채번.
#
# [규칙]
#   - Producer graceful shutdown·직렬화 실패 처리 (6-2).
#   - 데이터 누수 금지 (1-3). 매직넘버(억제 창·SEQ 규칙) → params.yaml.
#   - AI 가 승인 없이 실력치(control limit)를 직접 변경하는 코드 절대 금지 (1-1).
#     이 파일은 "경보 발행/적재"만 하며 한계선 변경은 하지 않는다.
#   - 센서 C코드 원칙 (6-4). docstring 필수. print 금지 → logging.
# =============================================================================
