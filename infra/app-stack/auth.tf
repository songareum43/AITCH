# ============================================================================
# Cognito — 승인 실명화 (설계 §1 인증 · §7 B4)
#
# 왜 Hosted UI 가 아니라 SDK 직접 인증(InitiateAuth)인가:
#   Hosted UI 는 redirect 와 HTTPS 도메인을 요구한다. 그런데 우리 모델은 "공개 엔드포인트를
#   두지 않는다"(원칙 2) — 공인 도메인도 TLS 도 없다. SDK 방식이면 화면 모달에서 바로
#   토큰을 받아 오므로 **도메인 없이** 성립하고, 그래서 두 원칙이 공존한다.
#
# 승인 게이트와의 관계: 로그인 결과가 `approver`·`approver_role` 실값이 된다.
# 미로그인이면 **조회는 되고 승인만 잠긴다** — 헌법 1-1 의 사람 승인을 화면에서 실명화하는
# 것이지, 승인 경로를 새로 만드는 것이 아니다.
# ============================================================================

resource "aws_cognito_user_pool" "main" {
  count = var.enable_auth ? 1 : 0

  name = "${var.name}-users"

  # 데모 계정은 관리자가 만들어 배포한다 — 발표장에서 아무나 가입하면 안 된다.
  admin_create_user_config {
    allow_admin_create_user_only = true
  }

  password_policy {
    minimum_length    = 12
    require_lowercase = true
    require_uppercase = true
    require_numbers   = true
    require_symbols   = true
  }

  # 승인자 역할. 게이트웨이가 JWT 클레임에서 읽어 `approver_role` 로 승계한다
  # (engineer / pm / admin — 설계 §4-A′ 역할 매핑).
  schema {
    name                     = "role"
    attribute_data_type      = "String"
    mutable                  = true
    developer_only_attribute = false
    required                 = false

    string_attribute_constraints {
      min_length = 1
      max_length = 32
    }
  }

  tags = { Name = "${var.name}-users" }
}

resource "aws_cognito_user_pool_client" "app" {
  count = var.enable_auth ? 1 : 0

  name         = "${var.name}-frontend"
  user_pool_id = aws_cognito_user_pool.main[0].id

  # ⚠️ **secret 없는 public client** 여야 한다(설계 §7 B4). 프론트는 브라우저에서 도는
  #    정적 자산이라 secret 을 숨길 곳이 없고, secret 이 있으면 InitiateAuth 가
  #    SECRET_HASH 를 요구해 SDK 플로우가 그 자리에서 막힌다.
  generate_secret = false

  # USER_PASSWORD_AUTH 를 **명시적으로** 켠다. 기본값이 아니라서, 안 켜면 화면이
  # NotAuthorizedException 을 받는데 메시지가 자격증명 오류처럼 보인다.
  explicit_auth_flows = [
    "ALLOW_USER_PASSWORD_AUTH",
    "ALLOW_REFRESH_TOKEN_AUTH",
  ]

  # 발표 한 세션(수십 분) 동안 재로그인이 없게. 최소 단위가 시간이라 1로 둔다.
  access_token_validity  = 1
  id_token_validity      = 1
  refresh_token_validity = 1

  token_validity_units {
    access_token  = "hours"
    id_token      = "hours"
    refresh_token = "days"
  }

  read_attributes  = ["email", "custom:role"]
  write_attributes = ["email"]
}

# ---- 데모 계정 ---------------------------------------------------------------
# 비밀번호는 SSM SecureString 에만 둔다(ssm.tf) — tfvars 에 적지 않는다.
resource "aws_cognito_user" "demo" {
  for_each = var.enable_auth ? { for u in var.auth_demo_users : u.username => u } : {}

  user_pool_id = aws_cognito_user_pool.main[0].id
  username     = each.key

  attributes = {
    "custom:role" = each.value.role
  }

  # 임시 비밀번호 대신 영구 비밀번호 — 발표 중 "새 비밀번호를 설정하세요" 화면이 뜨면
  # 그 자리에서 데모가 멈춘다.
  password       = random_password.demo_user[each.key].result
  message_action = "SUPPRESS" # 초대 메일 없음(이메일 미검증 계정)

  lifecycle {
    # 콘솔에서 비밀번호를 바꿔도 Terraform 이 되돌리지 않게.
    ignore_changes = [password]
  }
}
