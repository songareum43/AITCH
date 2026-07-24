# =============================================================================
# axes/score_tttm.py   —  [담당: B]  Step4  · TTTM 축 순수 서브함수
# =============================================================================
# 역할: TTTM chamber_rollup 을 받아 TTTM 기여 점수(float)를 산출한다.
#
# [입력]  joined["tttm"]  — chamber_rollup dict
#          {score, top_gap_sensor, reference_suspect, ...}  (계획서 §4-①)
#
# [점수 구성 요소]  (계획서 §2 다이어그램 주석)
#   - score 가점              : rollup score 를 기여로 반영
#   - reference_suspect 감점  : 기준(reference) 의심 시 신뢰도 하향
#
# [시그니처 원칙]  (계획서 §4-②)
#   def score_tttm(tttm: dict, cfg) -> float   # 순수·부작용 0
#
# [규칙]
#   - 이탈 판정 상세는 Docs/TTTM_이탈판정_정리_v1.md 준수.
#   - 가점·감점 계수 등 매직넘버 금지 → params.yaml.
#   - 센서 C코드 원칙 (6-4). docstring 필수. print 금지 → logging.
# =============================================================================
