# ============================================================================
# SSM Parameter Store — 시크릿 전달 경로 (설계 §7 A3)
#
# RDS 자격증명·Cognito 클라이언트 ID 를 어떻게 EC2 의 `.env` 로 넣나?
#   - tfstate 에 평문으로 남기면 IAM 위생 기준에 어긋난다(state 는 S3 에 있고 팀이 읽는다).
#   - Secrets Manager 는 파라미터당 월 $0.40. SSM SecureString 은 **무료**(Standard).
# → Terraform 이 SSM 에 쓰고, EC2 부팅이 인스턴스 롤로 조회해 `.env` 를 만든다.
#
# ⚠️ `random_password` 와 SecureString 값은 **그래도 tfstate 에 남는다** — Terraform 의
#    구조적 성질이라 피할 수 없다. 그래서 backend 가 `encrypt = true` 이고, 버킷 접근이
#    곧 시크릿 접근이라는 전제로 운용한다. 발표 후 폐기하는 데모 자격증명이다.
# ============================================================================

locals {
  ssm_prefix = "/aitch/app-stack"
}

# ---- DB 자격증명 -------------------------------------------------------------
resource "random_password" "db" {
  count = var.enable_rds ? 1 : 0

  length = 24
  # RDS 마스터 비밀번호는 `/ @ " 스페이스` 를 금지한다. special 을 끄지 않고
  # override_special 로 좁히는 이유 = 문자 종류를 유지해야 강도가 남는다.
  override_special = "!#$%&*()-_=+[]{}<>:?"
}

resource "aws_ssm_parameter" "database_url" {
  count = var.enable_rds ? 1 : 0

  name        = "${local.ssm_prefix}/database_url"
  description = "앱 컨테이너 DSN (AGENT_PG_DSN · DATABASE_URL 공용)"
  type        = "SecureString"
  value = format(
    "postgresql://%s:%s@%s:%d/%s",
    var.db_username,
    urlencode(random_password.db[0].result),
    aws_db_instance.main[0].address,
    aws_db_instance.main[0].port,
    var.db_name,
  )

  tags = { Name = "${var.name}-database-url" }
}

# ---- Cognito -----------------------------------------------------------------
# 클라이언트 ID 는 비밀이 아니지만(공개 클라이언트), 앱이 값을 **한 곳에서** 읽게 하려고
# 같은 접두에 둔다. 값이 두 군데 있으면 어긋나는 날이 온다.
resource "aws_ssm_parameter" "cognito_user_pool_id" {
  count = var.enable_auth ? 1 : 0

  name  = "${local.ssm_prefix}/cognito_user_pool_id"
  type  = "String"
  value = aws_cognito_user_pool.main[0].id

  tags = { Name = "${var.name}-cognito-user-pool-id" }
}

resource "aws_ssm_parameter" "cognito_client_id" {
  count = var.enable_auth ? 1 : 0

  name  = "${local.ssm_prefix}/cognito_client_id"
  type  = "String"
  value = aws_cognito_user_pool_client.app[0].id

  tags = { Name = "${var.name}-cognito-client-id" }
}

# 데모 계정 비밀번호 — tfvars 에 적지 않고 Terraform 이 만들어 SSM 에만 둔다.
# 발표자는 `aws ssm get-parameter --with-decryption` 으로 그 자리에서 꺼내 쓴다.
resource "random_password" "demo_user" {
  for_each = var.enable_auth ? { for u in var.auth_demo_users : u.username => u } : {}

  length           = 16
  override_special = "!#$%&*()-_=+"
  min_upper        = 1
  min_lower        = 1
  min_numeric      = 1
  min_special      = 1
}

resource "aws_ssm_parameter" "demo_user_password" {
  for_each = var.enable_auth ? { for u in var.auth_demo_users : u.username => u } : {}

  name        = "${local.ssm_prefix}/demo_users/${each.key}"
  description = "Cognito 데모 계정 비밀번호 (role=${each.value.role})"
  type        = "SecureString"
  value       = random_password.demo_user[each.key].result

  tags = { Name = "${var.name}-demo-user-${each.key}" }
}
