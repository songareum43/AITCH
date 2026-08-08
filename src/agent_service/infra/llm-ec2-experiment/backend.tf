# tfstate 를 S3 에 둔다 (2026-08-02, PR #90) — "장부 공유" 문제의 정석 해법.
#
# 왜 깃 커밋이 아니라 백엔드인가:
#   - tfstate 에는 hf_token 같은 민감값이 **평문**으로 남는다 (variables 의 sensitive 는
#     출력 가림용일 뿐, state 암호화가 아니다).
#   - 낡은 사본으로 apply 하면 장부 밖 리소스(유령 EC2 = 과금)가 생긴다. 장부는 한 곳이어야 한다.
#
# 이사 절차:
#   - 기존 로컬 상태 보유자(1회): terraform init -migrate-state
#   - 신규 참여자: terraform init  (그 다음 terraform.tfvars 작성 — README 참고)
#   - 순서 주의: 보유자의 -migrate-state 가 끝나기 전에 다른 머신에서 apply 금지.
#
# ⚠️ 잠금(lock) 없음 — 동시 apply 금지. 시연 기간(~8/13) apply/destroy 는 PM 단독 원칙.
#    (S3 native lock 은 TF 1.10+ use_lockfile — 팀 버전 하한이 1.5 라 넣지 않았다)
terraform {
  backend "s3" {
    bucket  = "aitch-agent-service"                  # 운영 버킷 (tfvars.example 의 그 버킷)
    key     = "tfstate/llm-ec2-experiment.tfstate"
    region  = "ap-northeast-2"
    encrypt = true
  }
}
