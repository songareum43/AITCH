# teardown_llm.ps1 — LLM GPU 인스턴스를 내리고 .env 를 로컬로 되돌린다 (측정 세션 종료용).
#
# 왜: -KeepServer 로 여러 라운드를 돌린 뒤 "이제 다 끝났다"를 원클릭으로. keep-alive 의
#     유일한 위험은 깜빡하고 안 내려서 GPU 가 계속 과금되는 것 — 종료 명령을 기억에 안 맡긴다.
#
# 사용 (측정 다 끝나고):
#   cd src/agent_service/infra/llm-ec2-experiment
#   ./teardown_llm.ps1
#
# 안전:
#   - 이미 내려가 있으면(state 비어 있으면) 아무것도 안 하고 조용히 끝난다(idempotent).
#   - destroy 후 .env 를 로컬 Ollama 로 되돌려 다음 실행이 죽은 EC2 를 안 가리키게 한다.

[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
Push-Location $here
try {
  $state = terraform state list 2>$null
  if (-not $state) {
    Write-Host "이미 내려가 있음 — 할 일 없음 (terraform state 비어 있음)" -ForegroundColor Green
  } else {
    Write-Host "GPU 인스턴스 destroy 중..." -ForegroundColor Cyan
    terraform destroy -auto-approve | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "terraform destroy 실패 — 수동 확인: terraform state list" }
    Write-Host "  OK — destroy 완료" -ForegroundColor Green
  }
  & "$here\sync_llm_endpoint.ps1" -Local | Out-Null
  Write-Host "  OK — .env 로컬(Ollama) 복귀" -ForegroundColor Green
}
finally {
  Pop-Location
}
