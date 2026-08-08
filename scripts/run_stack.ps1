# run_stack.ps1 - AITCH demo stack launcher (M2, 2026-07-24)
# Usage:  .\scripts\run_stack.ps1
# Brings up: docker infra (kafka/postgres/qdrant/sink + spc-seed/spc-consumer) + app windows.
# NOTE: B-SPC now runs as a compose service (spc-consumer, B6-2) - do NOT also start it here
#       (same consumer group = double-boot, split partitions).
# Operator then only needs the browser (http://localhost:5173) - RUN/approve are buttons.
# NOTE: ASCII-only on purpose (PS 5.1 reads non-BOM UTF-8 as ANSI - see CLAUDE.md sec.7).
# C agent service is commented until LLM env vars are set in .env (AGENT_*).

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "[1/3] docker compose up -d (infra + topics + sink)..."
# --scale agent-service=0 : container path is BROKEN until hf_cache volume is filled
#   (empty volume + HF_HUB_OFFLINE=1 -> zero-evidence Briefs). Worse: container uses the
#   default consumer group while host c-agent uses -demo -> DIFFERENT groups -> both
#   process every alert -> duplicate Briefs. Host c-agent (S11 button) is the working path.
docker compose up -d --scale agent-service=0

$dsn = "postgresql://fdc_admin:fdc_pass_2026@localhost:5432/fdc_platform"

$procs = @(
    # B-SPC removed - runs as compose service spc-consumer (B6-2). See NOTE above.
    # A-PRED / GROUPER removed (2026-08-07, #130 follow-up) - both run as compose services
    #   now (a-pred, grouper). Same rule as B-SPC: starting them here too = 2 consumers in
    #   one group = one works, one silently idles (fdc.alert is single-partition).
    # C-AGENT stays commented - container path exists but hf_cache volume is empty (no KB),
    #   so the host process with local HF cache remains the working path until C wires it.
    @{ T = "GATEWAY";  C = "uvicorn src.gateway.main:app --port 8000" },
    # @{ T = "C-AGENT"; C = "python -m src.agent_service.app.run" },   # enable after AGENT_* env ready
    @{ T = "FRONTEND"; C = "npm run dev"; D = "frontend" }
)

Write-Host "[2/3] launching app windows..."
foreach ($p in $procs) {
    $wd = if ($p.D) { Join-Path $root $p.D } else { $root }
    $cmd = "`$host.UI.RawUI.WindowTitle='$($p.T)'; " +
           "Set-Location '$wd'; " +
           "`$env:DATABASE_URL='$dsn'; " +
           "`$env:KAFKA_BOOTSTRAP='localhost:9092'; " +
           "`$env:LEAN85_AE_MODE='live'; " +
           $p.C
    Start-Process powershell -ArgumentList "-NoExit", "-Command", $cmd | Out-Null
    Start-Sleep -Milliseconds 400
}

Write-Host "[3/3] done. open http://localhost:5173  (S11 RUN -> S3/S4 approve)"
Write-Host "stop: close windows + 'docker compose down' (add -v to reset DB)"
