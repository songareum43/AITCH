# run_round.ps1 — 평가 라운드 1회를 처음부터 끝까지 (도커 → GPU → 측정 → 정리)
#
# 왜 있나 (2026-07-22):
#   라운드7·7b 를 도커가 꺼진 채로 돌렸다. 실행은 끝까지 '성공'했지만 Qdrant 가 없어
#   근거 카드가 세 도구 모두 0장이 됐고, 판정 정확도까지 함께 무너졌다. 그런데 로그에는
#   아무 에러도 없어서 '측정 불가'를 '나쁜 성적'으로 읽고 하루를 잃었다.
#   순서를 기억에 맡기지 않기 위해 스크립트로 고정한다.
#
# 사용:
#   ./run_round.ps1 -Tag round8                  # 스팟(기본) — 끝나면 자동 destroy
#   ./run_round.ps1 -Tag round8 -OnDemand        # 온디맨드 (G 온디맨드 쿼터 승인 후에만)
#   ./run_round.ps1 -Tag round8 -KeepServer      # 연속 측정 — 서버 유지(요금 주의)
#   ./run_round.ps1 -Tag round8 -Resume          # 중단분 이어서
#
# ⚠ 이 파일은 UTF-8 **with BOM** 으로 저장한다 — PowerShell 5.1 은 BOM 이 없으면
#   cp949 로 읽어 한글이 깨진다 (CLAUDE.md §7).

[CmdletBinding()]
param(
  [Parameter(Mandatory)][string]$Tag,
  [switch]$OnDemand,
  [switch]$KeepServer,
  [switch]$Resume,
  [int]$Concurrency = 2,
  [int]$BootTimeoutSec = 900
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path "$PSScriptRoot\..\..\..").Path
$TfDir    = Join-Path $RepoRoot "src\agent_service\infra\llm-ec2-experiment"

function Step($n, $msg) { Write-Host "`n[$n] $msg" -ForegroundColor Cyan }
function Ok($msg)       { Write-Host "    OK — $msg" -ForegroundColor Green }
function Die($msg)      { Write-Host "    실패 — $msg" -ForegroundColor Red; exit 1 }

# --- 1. 데이터 계층 (이게 오늘의 교훈) --------------------------------------
Step 1 "도커 — Postgres · Qdrant"
Push-Location $RepoRoot
docker compose up -d postgres qdrant | Out-Null
if ($LASTEXITCODE -ne 0) { Pop-Location; Die "docker compose 실패" }

$deadline = (Get-Date).AddSeconds(90)
do {
  Start-Sleep -Seconds 3
  try   { $cols = (Invoke-RestMethod "http://localhost:6333/collections" -TimeoutSec 5).result.collections.name }
  catch { $cols = $null }
} while (-not $cols -and (Get-Date) -lt $deadline)

if (-not $cols) { Pop-Location; Die "Qdrant 가 안 뜬다 — docker compose logs qdrant" }
Ok "Qdrant 컬렉션 $($cols.Count)종: $($cols -join ', ')"
Pop-Location

# --- 2. GPU 인스턴스 ---------------------------------------------------------
Step 2 "Terraform — GPU 인스턴스"
Push-Location $TfDir
if ($OnDemand) {
  Write-Host "    구매 모드: 온디맨드 (회수 없음 · 약 +`$0.4/회)"
  terraform apply -var use_spot=false -auto-approve | Out-Null
} else {
  Write-Host "    구매 모드: 스팟 (기본 · 언제든 회수 가능)"
  terraform apply -auto-approve | Out-Null
}
if ($LASTEXITCODE -ne 0) {
  Pop-Location
  Die "terraform apply 실패. VcpuLimitExceeded 라면 G 온디맨드 쿼터(L-DB2E81BA)가 0이다 — -OnDemand 를 빼고 스팟으로 돌려라."
}
$ip = (terraform output -raw public_ip)
Ok "인스턴스 $ip ($(terraform output -raw purchase_mode))"

# --- 3. .env 갱신 (IP 는 매번 바뀐다) ----------------------------------------
Step 3 ".env 엔드포인트 동기화"
& "$TfDir\sync_llm_endpoint.ps1" | Out-Null
Ok "AGENT_LLM_BASE_URL → http://${ip}:8000"

# --- 4. vLLM 기동 대기 -------------------------------------------------------
Step 4 "vLLM 기동 대기 (가중치 S3 복원 + 로드)"
$deadline = (Get-Date).AddSeconds($BootTimeoutSec)
$ready = $false
do {
  Start-Sleep -Seconds 15
  try {
    $m = Invoke-RestMethod "http://${ip}:8000/v1/models" -TimeoutSec 8
    if ($m.data) { $ready = $true }
  } catch { }
} while (-not $ready -and (Get-Date) -lt $deadline)
Pop-Location
if (-not $ready) { Die "vLLM 이 $BootTimeoutSec 초 안에 안 떴다 — SSM 으로 /var/log/llm-bootstrap.log 확인" }
Ok "모델 $($m.data[0].id) · max_model_len $($m.data[0].max_model_len)"

# --- 5. 측정 ------------------------------------------------------------------
Step 5 "평가 라운드 실행 — tag=$Tag"
Push-Location $RepoRoot
$env:PYTHONIOENCODING = "utf-8"
$evalArgs = @("-m", "src.agent_service.eval_supervisor", "--real", "--tag", $Tag, "--concurrency", $Concurrency)
if ($Resume) { $evalArgs += "--resume" }
python @evalArgs      # eval 자체 preflight(LLM+Qdrant+PG)가 한 번 더 검문한다
$evalExit = $LASTEXITCODE
Pop-Location

# --- 6. 정리 ------------------------------------------------------------------
Step 6 "정리"
if ($KeepServer) {
  Write-Host "    서버 유지 (-KeepServer). 끝나면 반드시:" -ForegroundColor Yellow
  Write-Host "      cd $TfDir; terraform destroy" -ForegroundColor Yellow
} else {
  Push-Location $TfDir
  terraform destroy -auto-approve | Out-Null
  & "$TfDir\sync_llm_endpoint.ps1" -Local | Out-Null
  Pop-Location
  Ok "GPU 정리 완료 · .env 로컬 복귀"
}

Write-Host "`n결과: src/agent_service/notes/eval/supervisor_results_$Tag.jsonl" -ForegroundColor Cyan
Write-Host "보기: notes/jsonl_viewer.html 에 드롭"
exit $evalExit
