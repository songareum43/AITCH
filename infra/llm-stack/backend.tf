# LLM(GPU) 스택의 tfstate — 앱 스택과 **버킷은 같고 key 가 다르다**.
#
#   state key                            applier   대상
#   ─────────────────────────────────────────────────────────────────────────
#   tfstate/app-stack.tfstate            C 단독    ../app-stack (앱 인프라)
#   tfstate/llm-stack.tfstate            C 단독    이 디렉토리 (GPU · vLLM)
#   tfstate/llm-ec2-experiment.tfstate   PM 단독   src/agent_service/infra/llm-ec2-experiment
#                                                  ↑ **구 실험 스택 — 시연까지 이게 운영본이다**
#
# ⚠️ **지금 살아 있는 GPU 노드는 구 스택(llm-ec2-experiment)이 소유한다.**
#    이 스택은 아직 apply 하지 않았다. 순서를 지키지 않으면 GPU 노드가 2대 뜨고
#    시간당 요금이 두 배가 된다($1.86/h × 2). 그래서 `main.tf` 에 **구 노드가 기본 VPC 에
#    살아 있으면 apply 를 거부**하는 precondition 을 걸어 두었다.
#
#    이설 순서:
#      1. 구 폴더에서  .\scripts\llm_power.ps1 -Down      (구 노드 destroy · 장부 정리)
#      2. 이 폴더에서  .\scripts\llm_stack.ps1 -Up        (~20분 · 우리 VPC · 사설 IP)
#      3. 구 폴더·구 스크립트 삭제 + 참조 갱신
#
# 잠금(lock) 없음 — 규칙은 **state key 단위**다(PR #155). 상세는
# src/agent_service/infra/llm-ec2-experiment/backend.tf 머리말.
terraform {
  backend "s3" {
    bucket  = "aitch-agent-service"
    key     = "tfstate/llm-stack.tfstate"
    region  = "ap-northeast-2"
    encrypt = true
  }
}
