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
# ⚠️ 잠금(lock) 없음 — 지켜야 할 성질은 **같은 장부를 두 사람이 동시에 만지지 않는 것**이다.
#    (S3 native lock 은 TF 1.10+ use_lockfile — 팀 버전 하한이 1.5 라 넣지 않았다)
#
#    그래서 규칙은 사람이 아니라 **state key 단위**로 건다 (2026-08-09 개정 · 인프라 스텝 2).
#    key 가 다르면 장부가 다르므로 교차 위험 자체가 없다 — key 당 applier 를 한 명으로
#    묶는 것이 규칙의 전부이고, "PM 단독" 은 목적이 아니라 한 명으로 묶는 방법이었다.
#
#      state key                            applier          대상
#      ─────────────────────────────────────────────────────────────────────────
#      tfstate/llm-ec2-experiment.tfstate   PM 단독 (~8/13)  이 디렉토리 (GPU 노드 · vLLM)
#      tfstate/app-stack.tfstate            C 단독           <레포루트>/infra/app-stack
#
#    ⚠️ **이 디렉토리의 apply/destroy 는 종전대로 PM 단독**이다. 여기가 리허설이 쓰는
#       vLLM 노드라, 잘못 destroy 하면 재생성 ~20분 동안 측정·리허설이 통째로 멈춘다.
#       앱 인프라는 디렉토리가 아예 다르므로(레포 루트 `infra/app-stack`) 오폭이 구조로 막힌다.
#       ※ 앱 스택이 레포 루트에 있는 이유 = 팀 공용 자원이라(2026-08-09 이관, #143).
#         이 GPU 스택도 시연 후 `infra/` 로 합칠 예정이다.
terraform {
  backend "s3" {
    bucket  = "aitch-agent-service" # 운영 버킷 (tfvars.example 의 그 버킷)
    key     = "tfstate/llm-ec2-experiment.tfstate"
    region  = "ap-northeast-2"
    encrypt = true
  }
}
