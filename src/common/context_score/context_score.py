# =============================================================================
# context_score.py   —  [담당: 공동]  Step4  · 얇은 오케스트레이터
# =============================================================================
# 역할: joined 를 받아 네 축 서브함수를 dispatch 하고 combine 으로 합친 뒤
#       후처리(clip·할인)를 거쳐 최종 context_score(float)를 반환한다.
#
# [의사코드]  (계획서 §1)
#   context_score(joined):
#       s1 = score_spc(joined["violations"], cfg)      # B
#       s2 = score_tttm(joined["tttm"], cfg)           # B
#       s3 = score_ae(joined["prediction"], cfg)       # A
#       s4 = score_pred(joined["prediction"], cfg)     # A
#       raw = combine([s1, s2, s3, s4], cfg)           # 공동
#       return postprocess(raw, joined)                # clip0~100 · C42 ×0.5
#
# [후처리 규칙]  (계획서 §2 다이어그램)
#   - clip 0~100 : 최종 점수 범위 클램프.
#   - C42 ×0.5   : joined["is_transient"](과도 플래그) True 면 m1 기여 ×0.5 할인.
#
# [★④ 주입식 stub 뼈대]  (계획서 §5 ★④)
#   B 가 주입식 stub 골격으로 초안을 잡는다. A 의 두 축은 placeholder
#   (예: `lambda _: 0.0`)로 꽂아두고, A 가 score_ae/score_pred 를 채우면
#   dispatch 대상만 교체. → 축 함수는 float 반환 순수 함수로 통일 (§4-②).
#
# [규칙]
#   - 데이터 누수 금지 (1-3). 매직넘버(clip 상·하한, 할인계수) → params.yaml.
#   - 공동 파일. 축 dispatch 순서/후처리 변경은 A·B 합의.
#   - docstring 필수. print 금지 → logging.
#   - 계측 훅은 instrumentation.py 를 통해 contribution_log 로 남긴다.
# =============================================================================
