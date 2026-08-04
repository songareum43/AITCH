# sync_llm_endpoint.ps1 — terraform output 의 LLM 주소를 repo 루트 .env 에 주입한다.
#
# 왜: EC2 를 destroy/apply 하면 퍼블릭 IP 가 매번 바뀐다(stateless 설계·스팟 중단 시에도).
#     주소는 "적어두는 값"이 아니라 terraform 이 아는 **파생값**이므로, 손으로 옮기지 말고 뽑아 쓴다.
#     (고정 주소가 필요해지면 Elastic IP/Route53 을 검토 — 놀 때도 과금되므로 지금 패턴엔 과함)
#
# 사용:
#   cd src/agent_service/infra/llm-ec2-experiment
#   terraform apply            # 엔드포인트 기동 (serving_engine="vllm")
#   ./sync_llm_endpoint.ps1    # .env 의 AGENT_LLM_BASE_URL 갱신
#   ./sync_llm_endpoint.ps1 -Local   # 로컬 Ollama(http://localhost:11434) 로 되돌리기
#
# 끝나면: terraform destroy  (GPU 방치 = 비용)

param(
    [switch]$Local  # 로컬 Ollama 로 되돌린다 (EC2 destroy 후 개발 계속할 때)
)

$ErrorActionPreference = "Stop"
$InfraDir = $PSScriptRoot
$RepoRoot = (Resolve-Path (Join-Path $InfraDir "..\..\..\..")).Path
$EnvFile  = Join-Path $RepoRoot ".env"
$EnvSample = Join-Path $RepoRoot ".env.example"

# --- 주소 결정 -----------------------------------------------------------------
if ($Local) {
    $endpoint = "http://localhost:11434"
    $mode = "ollama"
    Write-Output "로컬 Ollama 로 설정: $endpoint"
} else {
    Push-Location $InfraDir
    try {
        $endpoint = (terraform output -raw vllm_endpoint 2>$null)
    } finally {
        Pop-Location
    }
    if (-not $endpoint -or $endpoint -like "(*") {
        Write-Error "vllm_endpoint 를 못 읽었다. terraform apply 가 됐는지, serving_engine 이 vllm|both 인지 확인. (현재값: '$endpoint')" -ErrorAction Continue
        exit 1   # ↓ 아래 가드와 같은 이유 — 종료를 $ErrorActionPreference 에 맡기지 않는다
    }
    # 🔴 호스트 자리가 빈 주소를 잡는다 — "http://:8000" (2026-08-03 신설)
    #
    #   인스턴스가 stopped 면 공인 IP 가 사라진다. 그 상태에서 state 를 refresh 하면
    #   output 이 "http://:8000" 이 되는데, 위 가드는 **빈 문자열만** 보므로 통과한다.
    #   그대로 .env 에 들어가면 "엔드포인트가 왜 안 붙지" 로 한참 헤맨다 — 낡은 IP 는 최소한
    #   접속 실패로 티가 나지만 빈 호스트는 더 조용하다.
    #
    #   그리고 애초에 **stop/start 뒤에는 이 스크립트를 쓰면 안 된다**: terraform output 은
    #   부팅 시점 값에 멈춰 있어 재시작으로 바뀐 IP 를 모른다(README 「소등」 절).
    #   그 경우의 정답은 scripts\llm_power.ps1 -On 이며, describe-instances 로 직조회한다.
    if ($endpoint -match "^https?://:") {
        Write-Error @"
vllm_endpoint 의 호스트가 비어 있다 (현재값: '$endpoint').
인스턴스가 stopped 이거나 state 가 그 시점으로 refresh 된 상태다.

  · 재시작해서 쓰려면 : .\scripts\llm_power.ps1 -On   (새 IP 를 직조회해 .env 갱신)
  · 새로 만들려면     : terraform apply  후 이 스크립트

stop/start 뒤에는 이 스크립트를 쓰지 않는다 — terraform output 이 낡은 IP 를 준다.
"@ -ErrorAction Continue
        # 🔴 가드는 스스로 끝낸다 — 종료를 $ErrorActionPreference 에 맡기지 않는다 (PM 지적, 2026-08-04)
        #
        #   19행의 `$ErrorActionPreference = "Stop"` 덕에 지금은 Write-Error 만으로도 실제로
        #   멈춘다(PS 5.1 실측: 뒤 문장 미실행·exit code 1). 그래서 .env 가 덮여 쓰이지는 않았다.
        #   그럼에도 exit 를 붙이는 이유는 **가드의 생사가 파일 맨 위의 전역 변수 한 줄에
        #   달려 있으면 안 되기 때문**이다 — 누가 EAP 를 지우거나 try/catch 로 감싸는 순간
        #   Write-Error 는 조용한 로그 한 줄로 강등되고, 가드가 걸린 채로 아래 .env 쓰기까지
        #   그대로 흘러간다. 에러가 안 나서 모르는 종류의 사고다.
        #   `-ErrorAction Continue` + `exit 1` 조합이면 EAP 값과 무관하게 동작·종료코드가 같다.
        exit 1
    }
    $mode = "api"
    Write-Output "vLLM 엔드포인트: $endpoint"
}

# 방어: /v1 이 붙어 오면 떼어낸다 — 앱이 base_url 에 /v1/chat/completions 를 붙이므로 중복되면 404.
if ($endpoint -match "/v1/?$") {
    $endpoint = $endpoint -replace "/v1/?$", ""
    Write-Output "  (끝의 /v1 제거 → $endpoint)"
}

# --- .env 준비 -----------------------------------------------------------------
if (-not (Test-Path $EnvFile)) {
    Copy-Item $EnvSample $EnvFile
    Write-Output ".env 없어서 .env.example 복사해 생성했다: $EnvFile"
}

# --- 키 갱신(있으면 교체, 없으면 추가) ------------------------------------------
function Set-EnvKey([string[]]$lines, [string]$key, [string]$value) {
    $hit = $false
    $out = foreach ($l in $lines) {
        if ($l -match "^\s*$key\s*=") { $hit = $true; "$key=$value" } else { $l }
    }
    if (-not $hit) { $out = $out + "$key=$value" }
    return $out
}

$lines = Get-Content $EnvFile
$lines = Set-EnvKey $lines "AGENT_LLM_BASE_URL" $endpoint
$lines = Set-EnvKey $lines "AGENT_LLM_MODE" $mode
# ⚠️ Set-Content -Encoding utf8 은 PowerShell 5.1 에서 **BOM 을 붙인다**.
#    python-dotenv 는 BOM 이 붙은 첫 줄의 키를 못 읽어 .env 를 통째로 무시하고,
#    그 결과 AGENT_LLM_BASE_URL 이 None 이 되어 "엔드포인트 미설정" 으로 죽는다
#    (2026-07-20 EC2 첫 연결에서 실측 — 원인 파악에 시간을 썼다).
#    BOM 없는 UTF-8 로 직접 쓴다.
[System.IO.File]::WriteAllLines(
    (Resolve-Path $EnvFile).Path,
    $lines,
    (New-Object System.Text.UTF8Encoding($false))
)

Write-Output ""
Write-Output "완료 — .env 갱신:"
Write-Output "  AGENT_LLM_BASE_URL=$endpoint"
Write-Output "  AGENT_LLM_MODE=$mode"
if (-not $Local) {
    Write-Output ""
    Write-Output "준비 확인(모델 로딩에 수 분): curl -s $endpoint/v1/models"
    Write-Output "끝나면 반드시: terraform destroy"
}
