# ---- 앱 노드 ----------------------------------------------------------------
output "app_public_ip" {
  description = "앱 노드 EIP. 화면 주소 = http://<이 값>/ (nginx). 재기동해도 안 바뀐다."
  value       = aws_eip.app.public_ip
}

output "app_private_ip" {
  description = "앱 노드 사설 IP. GPU 노드에서 앱을 부를 일이 생기면 이 주소."
  value       = aws_instance.app.private_ip
}

output "app_instance_id" {
  description = "SSM 접속용: aws ssm start-session --target <이 값> --region ap-northeast-2"
  value       = aws_instance.app.id
}

output "app_url" {
  description = "발표에서 여는 주소."
  value       = "http://${aws_eip.app.public_ip}/"
}

# ---- GPU 노드 이설용 (`../src/agent_service/infra/llm-ec2-experiment` 가 받아 쓴다) ---------------------
# ⚠️ state 가 다르므로 자동으로 넘어가지 않는다. GPU 스택을 이 VPC 로 옮길 때
#    tfvars 에 값을 옮겨 적거나 `terraform_remote_state` 로 읽는다.
#    applier 가 다르다는 점(PM 단독)도 그대로다 — `backend.tf` 머리말 참조.
output "vpc_id" {
  description = "앱 VPC id — GPU 노드 이설 대상."
  value       = aws_vpc.main.id
}

output "public_subnet_ids" {
  description = "퍼블릭 서브넷 id 목록 — GPU 노드는 앱 노드와 **같은 AZ** 를 고르는 편이 낫다(AZ 간 전송요금)."
  value       = aws_subnet.public[*].id
}

output "app_subnet_id" {
  description = "앱 노드가 실제로 뜬 서브넷 id. GPU 노드를 같은 AZ 에 두려면 이 값."
  value       = aws_instance.app.subnet_id
}

output "llm_security_group_id" {
  description = "GPU 노드(vLLM)용 SG id. 앱 SG 에서 8000 을 이미 허용해 뒀다."
  value       = aws_security_group.llm.id
}

output "app_security_group_id" {
  description = "앱 노드 SG id."
  value       = aws_security_group.app.id
}

# ---- RDS --------------------------------------------------------------------
output "db_instance_id" {
  description = "RDS 식별자. 소등(`app_stack.ps1 -Off`)이 이 값으로 stop/start 한다."
  value       = var.enable_rds ? aws_db_instance.main[0].identifier : null
}

output "db_endpoint" {
  description = "RDS 엔드포인트(host:port). 프라이빗이라 노트북에서 직접은 안 닿는다 — 앱 노드나 SSM 터널 경유."
  value       = var.enable_rds ? aws_db_instance.main[0].endpoint : null
}

output "db_ssm_parameter" {
  description = <<-EOT
    DSN 이 들어 있는 SSM 파라미터 이름. 값은 출력하지 않는다 —
    꺼낼 때: aws ssm get-parameter --with-decryption --name <이 값> --query Parameter.Value --output text
  EOT
  value       = var.enable_rds ? aws_ssm_parameter.database_url[0].name : null
}

# ---- Cognito ----------------------------------------------------------------
output "cognito_user_pool_id" {
  description = "Cognito 사용자 풀 id (enable_auth=false 면 null)."
  value       = var.enable_auth ? aws_cognito_user_pool.main[0].id : null
}

output "cognito_client_id" {
  description = "프론트가 쓰는 public client id (secret 없음)."
  value       = var.enable_auth ? aws_cognito_user_pool_client.app[0].id : null
}

output "demo_user_ssm_parameters" {
  description = "데모 계정 비밀번호가 든 SSM 파라미터 이름들. 값은 --with-decryption 으로 그 자리에서 꺼낸다."
  value       = [for k, p in aws_ssm_parameter.demo_user_password : p.name]
}

# ---- 운용 -------------------------------------------------------------------
output "next_steps" {
  description = "apply 직후 사람이 할 일 (부팅 스크립트 말미와 같은 목록)."
  value       = <<-EOT
    1. 부팅 로그 확인   aws ssm start-session --target ${aws_instance.app.id} --region ${var.region}
                        sudo tail -f /var/log/aitch-bootstrap.log
    2. .env 에 LLM 값   AGENT_LLM_BASE_URL(GPU 노드 사설 IP) · AGENT_LLM_MAX_MODEL_LEN (⚠️ 12288 미만 금지)
    3. DB 시딩          init.sql → db/migrations/*.sql → 관리선·Qual 스냅샷 · KB
    4. 기동             cd /opt/aitch && docker compose up -d
    5. 파일 채널 왕복 3종  promote · inhibit · KB(kb_hits != 0)
    6. 배속 부하 스모크 + measure_prompt_budget.py
    ⚠️ 확인이 끝나면 지운다 — RDS·EC2 는 띄워두면 계속 나간다.
  EOT
}
