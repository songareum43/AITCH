# ============================================================================
# llm_power.ps1 - AITCH LLM EC2 (vLLM) power switch with identical resume.
#
# Background (2026-08-02):
#   - i-00e4aaf50405b3633 (g6e.xlarge, ON-DEMAND, ap-northeast-2) costs ~$1.86/h
#     while running. Audience event is 8/13 - no reason to idle overnight.
#   - stop/start KEEPS the root EBS volume: model weights (/opt/hf-cache),
#     docker image and /usr/local/bin/use_vllm.sh all survive. Only the public
#     IP changes (no EIP). So resume == same box, IF we
#       (a) make the vllm container auto-start (docker --restart unless-stopped;
#           user_data runs on FIRST boot only and the container had no policy),
#       (b) rewrite .env AGENT_LLM_BASE_URL with the new IP.
#     This script does both. -Off also sets the restart policy BEFORE stopping,
#     so the very next boot comes up even if SSM is slow.
#   - Cost while stopped: root EBS only (200GB gp3, ~$18/month). No instance charge.
#
# WARNING:
#   - 'terraform output' shows the BOOT-TIME ip -> stale after stop/start.
#     Do NOT run sync_llm_endpoint.ps1 after a restart; use -Status here.
#   - 'terraform destroy' is a different operation (deletes EBS too). Not here.
#
# Usage (from repo root):
#   .\scripts\llm_power.ps1 -Off       # stop now, wait until stopped
#   .\scripts\llm_power.ps1 -On        # start + new IP -> .env + ensure vllm + wait READY
#   .\scripts\llm_power.ps1 -Status    # state / ip / .env / vllm probe
#
# After -On says READY: restart the C-AGENT window (S11: stop -> start) so
# agent_service re-reads AGENT_LLM_BASE_URL from .env.
# ============================================================================

param(
  [switch]$On,
  [switch]$Off,
  [switch]$Status,
  [int]$MaxWaitMinutes = 15
)

$ErrorActionPreference = 'Continue'

$InstanceId = 'i-00e4aaf50405b3633'
$Region     = 'ap-northeast-2'
$Port       = 8000
$EnvKey     = 'AGENT_LLM_BASE_URL'
$RepoRoot   = Split-Path -Parent $PSScriptRoot
$EnvPath    = Join-Path $RepoRoot '.env'

if (-not (Get-Command aws -ErrorAction SilentlyContinue)) {
  Write-Host 'ERROR: aws cli not found in PATH.'
  exit 1
}

$picked = @()
if ($On)     { $picked += 'On' }
if ($Off)    { $picked += 'Off' }
if ($Status) { $picked += 'Status' }
if ($picked.Count -ne 1) {
  Write-Host 'Pick exactly one: -On | -Off | -Status'
  exit 1
}

function Get-InstanceField([string]$Query) {
  $v = aws ec2 describe-instances --instance-ids $InstanceId --region $Region --query $Query --output text 2>$null
  if ($LASTEXITCODE -ne 0) { return $null }
  if ($null -eq $v -or $v -eq 'None' -or [string]::IsNullOrWhiteSpace([string]$v)) { return $null }
  return ([string]$v).Trim()
}

function Get-EnvLine {
  if (-not (Test-Path $EnvPath)) { return $null }
  foreach ($l in [System.IO.File]::ReadAllLines($EnvPath)) {
    if ($l.StartsWith($EnvKey + '=')) { return $l }
  }
  return $null
}

function Set-EnvKeyValue([string]$Value) {
  $lines = @()
  if (Test-Path $EnvPath) { $lines = [System.IO.File]::ReadAllLines($EnvPath) }
  $found = $false
  $out = New-Object System.Collections.Generic.List[string]
  foreach ($l in $lines) {
    if ($l.StartsWith($EnvKey + '=')) { $out.Add($EnvKey + '=' + $Value); $found = $true }
    else { $out.Add($l) }
  }
  if (-not $found) { $out.Add($EnvKey + '=' + $Value) }
  $enc = New-Object System.Text.UTF8Encoding($false)     # BOM-less (dotenv safety)
  [System.IO.File]::WriteAllLines($EnvPath, $out.ToArray(), $enc)
}

function Test-Vllm([string]$Ip) {
  try {
    $r = Invoke-RestMethod -Uri ('http://' + $Ip + ':' + $Port + '/v1/models') -TimeoutSec 5
    if ($r.data -and $r.data.Count -ge 1) { return [string]$r.data[0].id }
    return $null
  } catch { return $null }
}

# Run shell commands on the box via SSM (json via temp file - quoting safety).
function Invoke-SsmCommands([string[]]$Commands, [string]$Label) {
  $ping = $null
  for ($i = 0; $i -lt 24; $i++) {
    $ping = aws ssm describe-instance-information --filters ('Key=InstanceIds,Values=' + $InstanceId) --region $Region --query 'InstanceInformationList[0].PingStatus' --output text 2>$null
    if ($ping -eq 'Online') { break }
    if ($i -eq 0) { Write-Host ('[' + $Label + '] waiting for SSM agent...') }
    Start-Sleep -Seconds 10
  }
  if ($ping -ne 'Online') {
    Write-Host ('[' + $Label + '] WARN: SSM agent not online - step skipped.')
    return $false
  }
  $tmp = Join-Path $env:TEMP 'llm_power_ssm.json'
  $json = @{ commands = $Commands } | ConvertTo-Json -Compress
  [System.IO.File]::WriteAllLines($tmp, @($json), (New-Object System.Text.UTF8Encoding($false)))
  $cmdId = aws ssm send-command --instance-ids $InstanceId --region $Region --document-name 'AWS-RunShellScript' --parameters ('file://' + $tmp) --query 'Command.CommandId' --output text
  if ($LASTEXITCODE -ne 0 -or -not $cmdId) {
    Write-Host ('[' + $Label + '] WARN: SSM send-command failed.')
    return $false
  }
  aws ssm wait command-executed --command-id $cmdId --instance-id $InstanceId --region $Region 2>$null
  $st = aws ssm get-command-invocation --command-id $cmdId --instance-id $InstanceId --region $Region --query 'Status' --output text 2>$null
  Write-Host ('[' + $Label + '] SSM result: ' + $st)
  return ($st -eq 'Success')
}

# Idempotent: add --restart unless-stopped to use_vllm.sh (future manual runs
# keep the policy) and set it on the existing container.
$DurableFixCmds = @(
  "grep -q 'restart unless-stopped' /usr/local/bin/use_vllm.sh 2>/dev/null || sed -i 's/docker run -d --name vllm/docker run -d --name vllm --restart unless-stopped/' /usr/local/bin/use_vllm.sh || true",
  "docker update --restart unless-stopped vllm || true"
)

# ---------------------------------------------------------------- OFF -------
if ($Off) {
  $state = Get-InstanceField 'Reservations[0].Instances[0].State.Name'
  Write-Host ('[off] current state: ' + $state)
  if ($state -eq 'stopped') { Write-Host '[off] already stopped.'; exit 0 }
  if ($state -eq 'running') {
    $null = Invoke-SsmCommands $DurableFixCmds 'off'   # make next boot self-starting
  }
  aws ec2 stop-instances --instance-ids $InstanceId --region $Region --output text | Out-Null
  if ($LASTEXITCODE -ne 0) { Write-Host '[off] stop-instances failed (see error above).'; exit 1 }
  Write-Host '[off] stopping... (usually 1-3 min)'
  aws ec2 wait instance-stopped --instance-ids $InstanceId --region $Region
  if ($LASTEXITCODE -ne 0) { Write-Host '[off] wait failed - check the EC2 console.'; exit 1 }
  Write-Host '[off] STOPPED. Hourly charge ended; EBS (weights cache) kept (200GB gp3, ~$18/mo).'
  Write-Host '[off] resume later: .\scripts\llm_power.ps1 -On'
  exit 0
}

# ---------------------------------------------------------------- ON --------
if ($On) {
  $state = Get-InstanceField 'Reservations[0].Instances[0].State.Name'
  Write-Host ('[on] current state: ' + $state)
  if ($state -ne 'running') {
    aws ec2 start-instances --instance-ids $InstanceId --region $Region --output text | Out-Null
    if ($LASTEXITCODE -ne 0) {
      Write-Host '[on] start-instances failed. If state was "stopping", wait a minute and rerun.'
      exit 1
    }
    Write-Host '[on] starting...'
    aws ec2 wait instance-running --instance-ids $InstanceId --region $Region
    if ($LASTEXITCODE -ne 0) { Write-Host '[on] wait instance-running failed.'; exit 1 }
  }

  $ip = $null
  for ($i = 0; $i -lt 12 -and -not $ip; $i++) {
    $ip = Get-InstanceField 'Reservations[0].Instances[0].PublicIpAddress'
    if (-not $ip) { Start-Sleep -Seconds 5 }
  }
  if (-not $ip) { Write-Host '[on] no public ip after 60s - check the EC2 console.'; exit 1 }
  Write-Host ('[on] public ip: ' + $ip)

  Set-EnvKeyValue ('http://' + $ip + ':' + $Port)
  Write-Host ('[on] .env updated -> ' + (Get-EnvLine))

  # Belt and braces: even with the restart policy, ensure the container is up.
  # 'systemctl stop ollama' mirrors use_vllm.sh (no-op on vllm-only boxes).
  $ensure = @('systemctl stop ollama 2>/dev/null || true') + $DurableFixCmds + @(
    'docker start vllm || /usr/local/bin/use_vllm.sh',
    'docker update --restart unless-stopped vllm || true'
  )
  $null = Invoke-SsmCommands $ensure 'on'

  Write-Host ('[on] waiting for vLLM model load (usually 3-8 min, max ' + $MaxWaitMinutes + ' min)...')
  $deadline = (Get-Date).AddMinutes($MaxWaitMinutes)
  $model = $null
  while (-not $model -and (Get-Date) -lt $deadline) {
    $model = Test-Vllm $ip
    if (-not $model) { Write-Host -NoNewline '.'; Start-Sleep -Seconds 15 }
  }
  Write-Host ''
  if ($model) {
    Write-Host ('[on] READY - model: ' + $model)
    Write-Host ('[on] endpoint: http://' + $ip + ':' + $Port + '  (.env already updated)')
    Write-Host '[on] NEXT: restart the C-AGENT window (S11 stop -> start) to pick up the new .env.'
    exit 0
  }
  Write-Host '[on] NOT READY within the wait window.'
  Write-Host ('[on] inspect: aws ssm start-session --target ' + $InstanceId + ' --region ' + $Region)
  Write-Host '[on]   then : sudo docker logs --tail 50 vllm'
  Write-Host '[on] if only THIS machine times out: your public IP may differ from the'
  Write-Host '[on]   security group allowed_cidrs (terraform var) - check SG inbound 8000.'
  exit 1
}

# ---------------------------------------------------------------- STATUS ----
if ($Status) {
  $state   = Get-InstanceField 'Reservations[0].Instances[0].State.Name'
  $ip      = Get-InstanceField 'Reservations[0].Instances[0].PublicIpAddress'
  $envLine = Get-EnvLine
  Write-Host ('instance : ' + $state + '  (' + $InstanceId + ', ' + $Region + ')')
  if ($ip) { Write-Host ('public ip: ' + $ip) } else { Write-Host 'public ip: -' }
  if ($envLine) { Write-Host ('.env     : ' + $envLine) } else { Write-Host '.env     : (key missing)' }
  if ($state -eq 'running' -and $ip) {
    $model = Test-Vllm $ip
    if ($model) { Write-Host ('vllm     : UP - ' + $model) }
    else        { Write-Host 'vllm     : DOWN or still loading (probe failed)' }
    if ($envLine -and ($envLine -ne ($EnvKey + '=http://' + $ip + ':' + $Port))) {
      Write-Host 'WARN     : .env does not match the current ip - run -On before using the agent.'
    }
  }
  exit 0
}
