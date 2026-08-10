# 앱 인프라의 tfstate — GPU 노드(`../src/agent_service/infra/llm-ec2-experiment`)와 **버킷은 같고 key 가 다르다**.
#
# key 를 나누는 이유(2026-08-09 · 규칙 원문 = `../src/agent_service/infra/llm-ec2-experiment/backend.tf` 머리말):
#   - S3 backend 에 잠금이 없어 **같은 장부를 두 사람이 동시에 만지면** 갈라진다.
#     그래서 규칙을 사람이 아니라 **state key 단위**로 걸었다 — key 가 다르면 교차 위험 자체가
#     없고, key 당 applier 를 한 명으로 묶으면 안전 성질이 그대로 선다.
#   - 이 key 의 applier = **C 단독**. GPU 노드 key 는 종전대로 PM 단독(시연 기간 ~8/13).
#
# ⚠️ `terraform destroy` 는 **이 디렉토리 안에서만** 돌린다. 디렉토리를 나눈 것이 곧
#    오폭 방지 장치다 — 합쳐 뒀다면 앱 스택을 지우는 명령이 리허설용 vLLM 노드까지
#    사정권에 넣었을 것이고, 그 노드는 재생성에 ~20분이 걸린다.
terraform {
  backend "s3" {
    bucket  = "aitch-agent-service" # 운영 버킷 (GPU 노드와 동일)
    key     = "tfstate/app-stack.tfstate"
    region  = "ap-northeast-2"
    encrypt = true
  }
}
