# ---- 앱이 실제로 쓰는 값 ------------------------------------------------------
output "private_ip" {
  description = <<-EOT
    사설 IP — **이 스택이 존재하는 이유다.**
    구 스택은 퍼블릭 IP 로 붙어서 재기동마다 주소가 바뀌었고(8/5 전건 폴백 2회),
    그걸 메우려고 `sync_llm_endpoint.ps1` 이 있었다. 사설 IP 는 stop/start 에
    유지되므로 **갱신이라는 작업 자체가 사라진다**(설계 §4-①).
  EOT
  value       = aws_instance.llm.private_ip
}

output "vllm_base_url" {
  description = "앱 `.env` 의 AGENT_LLM_BASE_URL 에 그대로 넣는 값 (사설 IP 기준)."
  value       = "http://${aws_instance.llm.private_ip}:${var.vllm_port}"
}

output "max_model_len" {
  description = <<-EOT
    앱 `.env` 의 AGENT_LLM_MAX_MODEL_LEN 과 **반드시 같아야 하는 값**.
    어긋나면 프롬프트 예산을 오인해 recipe 가 전건 폴백한다(설계 §4 ⑬ — 8192 로 사고 3건).
    값이 두 곳에서 나오지 않게 여기를 단일 소스로 쓴다.
  EOT
  value       = var.vllm_max_model_len
}

# ---- 운용 --------------------------------------------------------------------
output "instance_id" {
  description = "SSM 접속·전원 제어 대상. `scripts/llm_stack.ps1` 이 이 값으로 찾는다(태그 조회 불요)."
  value       = aws_instance.llm.id
}

output "public_ip" {
  description = <<-EOT
    퍼블릭 IP — **앱은 이 값을 쓰지 않는다.** 노트북에서 직접 재는 평가 라운드
    (`run_round.ps1`)용이고, 재기동마다 바뀐다. 앱 배선에 쓰면 구 스택의 사고가 그대로 재발한다.
  EOT
  value       = aws_instance.llm.public_ip
}

output "vllm_probe_command" {
  description = "서빙 준비 확인 (노트북에서 — 퍼블릭 IP 경유)."
  value       = "curl -s http://${aws_instance.llm.public_ip}:${var.vllm_port}/v1/models"
}

output "ssm_command" {
  description = "노드 접속 (키페어 불요)."
  value       = "aws ssm start-session --target ${aws_instance.llm.id} --region ${var.region}"
}

output "bootstrap_log_hint" {
  description = "부팅 진행 확인 — apply 완료 ≠ 서빙 준비(GPU 적재가 8~9분 더 걸린다)."
  value       = "SSM 접속 후: sudo tail -f /var/log/llm-bootstrap.log"
}

output "purchase_mode" {
  description = "온디맨드(기본) / 스팟. 스팟은 측정 중 회수돼 라운드가 통째로 무효가 된 사고가 3회 있었다."
  value       = var.use_spot ? "spot" : "on-demand"
}

output "next_steps" {
  description = "apply 직후 사람이 할 일."
  value       = <<-EOT
    1. 서빙 준비 대기      ~20분 (부팅 + S3 가중치 복원 + GPU 적재)
                           .\scripts\llm_stack.ps1 -Status   로 확인
    2. 앱 .env 갱신        AGENT_LLM_BASE_URL   = http://${aws_instance.llm.private_ip}:${var.vllm_port}
                           AGENT_LLM_MAX_MODEL_LEN = ${var.vllm_max_model_len}
                           ⚠️ 앱 노드 안의 /opt/aitch/.env 다 (노트북 .env 아님)
    3. 앱 컨테이너 재기동   .env 는 프로세스 시작 시 읽힌다
                           .\scripts\app_stack.ps1 -Ssm  ->  docker compose restart
    4. 왕복 1회            앱 노드에서 curl http://${aws_instance.llm.private_ip}:${var.vllm_port}/v1/models
    ⚠️ 끝나면 끈다 — GPU 는 방치가 제일 비싸다: .\scripts\llm_stack.ps1 -Off
  EOT
}
