# ============================================================================
# 보안 그룹 — PM `revenue_network` 모듈의 **SG 페어링** 패턴을 옮겨온다.
#
# 원설계(lambda SG ↔ aurora 5432 하나)와 달라지는 점: 트래픽이 아웃바운드 중심이 아니라
# **내부 east-west 중심**이라 페어링 포트가 여럿이다(5432 · 8000 · 9092 · 6333).
# 다만 앱 컨테이너 10종이 **한 노드 안에서** 통신하므로 실제로 SG 를 건너는 것은
# ⓐ 앱→RDS(5432) ⓑ 앱→GPU 노드 vLLM(8000) 둘뿐이다. (설계 §5 표)
# ============================================================================

# ---- 앱 노드 ----------------------------------------------------------------
resource "aws_security_group" "app" {
  name        = "${var.name}-app-sg"
  description = "AITCH app node: nginx from team IPs, egress all"
  vpc_id      = aws_vpc.main.id

  tags = { Name = "${var.name}-app-sg" }
}

# 진입은 nginx 하나 (설계 원칙 2). 80 만 열고 443 은 인증서가 생기면 그때.
resource "aws_vpc_security_group_ingress_rule" "app_http" {
  for_each = toset(var.allowed_cidrs)

  security_group_id = aws_security_group.app.id
  description       = "nginx (React static + /api proxy)"
  cidr_ipv4         = each.value
  from_port         = 80
  to_port           = 80
  ip_protocol       = "tcp"
}

resource "aws_vpc_security_group_ingress_rule" "app_ssh" {
  for_each = var.key_pair_name == null ? toset([]) : toset(var.allowed_cidrs)

  security_group_id = aws_security_group.app.id
  description       = "SSH (SSM 이 정상 경로 — 키페어를 준 경우에만 열린다)"
  cidr_ipv4         = each.value
  from_port         = 22
  to_port           = 22
  ip_protocol       = "tcp"
}

# 인프라의 날 디버깅용 직결 포트. nginx 를 건너뛰고 게이트웨이·Vite 에 직접 붙는다.
# 스모크가 끝나면 `expose_direct_ports = false` 로 되돌린다.
locals {
  direct_ports = var.expose_direct_ports ? {
    gateway = 8000
    vite    = 5173
  } : {}

  # SG 규칙은 리소스 1개 = 규칙 1개라, (포트 × CIDR) 조합을 평면화해야 한다.
  direct_port_rules = merge([
    for label, port in local.direct_ports : {
      for cidr in var.allowed_cidrs : "${label}-${cidr}" => { port = port, cidr = cidr }
    }
  ]...)
}

resource "aws_vpc_security_group_ingress_rule" "app_direct" {
  for_each = local.direct_port_rules

  security_group_id = aws_security_group.app.id
  description       = "debug direct port (expose_direct_ports)"
  cidr_ipv4         = each.value.cidr
  from_port         = each.value.port
  to_port           = each.value.port
  ip_protocol       = "tcp"
}

resource "aws_vpc_security_group_egress_rule" "app_all" {
  security_group_id = aws_security_group.app.id
  description       = "all outbound (S3 tar · hf_cache · docker pull)"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}

# ---- RDS --------------------------------------------------------------------
# 5432 를 **앱 SG 에서만** 받는다. CIDR 이 아니라 SG 참조라, 앱 노드를 재생성해 IP 가
# 바뀌어도 규칙을 고칠 일이 없다.
resource "aws_security_group" "rds" {
  name        = "${var.name}-rds-sg"
  description = "AITCH RDS: 5432 from app SG only"
  vpc_id      = aws_vpc.main.id

  tags = { Name = "${var.name}-rds-sg" }
}

resource "aws_vpc_security_group_ingress_rule" "rds_from_app" {
  security_group_id            = aws_security_group.rds.id
  description                  = "PostgreSQL from app node"
  referenced_security_group_id = aws_security_group.app.id
  from_port                    = 5432
  to_port                      = 5432
  ip_protocol                  = "tcp"
}

# ---- GPU 노드(vLLM) 자리 ------------------------------------------------------
# ⚠️ 이 SG 는 **여기서 만들고, 붙이는 것은 GPU 스택**이다(`../src/agent_service/infra/llm-ec2-experiment`,
#    PM 단독 applier). GPU 노드가 이 VPC 로 이설될 때 `outputs.tf` 의 id 를 받아 쓰면
#    앱 노드가 **사설 IP 로** vLLM 에 붙는다 — IP 갱신(`sync_llm_endpoint.ps1`) 자체가
#    배포 경로에서 사라지는 지점이다(설계 §4-① · §6 스텝2 부수효과).
#    SG 는 만들어 두어도 과금이 없으므로 먼저 준비해 둔다.
resource "aws_security_group" "llm" {
  name        = "${var.name}-llm-sg"
  description = "AITCH GPU node (vLLM): 8000 from app SG + team IPs"
  vpc_id      = aws_vpc.main.id

  tags = { Name = "${var.name}-llm-sg" }
}

resource "aws_vpc_security_group_ingress_rule" "llm_from_app" {
  security_group_id            = aws_security_group.llm.id
  description                  = "vLLM OpenAI API from app node (private IP)"
  referenced_security_group_id = aws_security_group.app.id
  from_port                    = 8000
  to_port                      = 8000
  ip_protocol                  = "tcp"
}

# 노트북에서 직접 재는 평가 라운드(run_round.ps1)가 있으므로 팀 IP 도 남긴다.
resource "aws_vpc_security_group_ingress_rule" "llm_from_team" {
  for_each = toset(var.allowed_cidrs)

  security_group_id = aws_security_group.llm.id
  description       = "vLLM OpenAI API from team laptop (평가 라운드)"
  cidr_ipv4         = each.value
  from_port         = 8000
  to_port           = 8000
  ip_protocol       = "tcp"
}

resource "aws_vpc_security_group_egress_rule" "llm_all" {
  security_group_id = aws_security_group.llm.id
  description       = "all outbound (S3 가중치 복원 · HF)"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}

# ---- Interface 엔드포인트용 ---------------------------------------------------
# enable_interface_endpoints=false 여도 SG 자체는 만들어 둔다(무과금). 켜는 날
# SG 부터 만들 필요가 없게.
resource "aws_security_group" "endpoint" {
  name        = "${var.name}-endpoint-sg"
  description = "AITCH interface VPC endpoints: 443 from VPC"
  vpc_id      = aws_vpc.main.id

  tags = { Name = "${var.name}-endpoint-sg" }
}

resource "aws_vpc_security_group_ingress_rule" "endpoint_https" {
  security_group_id = aws_security_group.endpoint.id
  description       = "HTTPS from within VPC"
  cidr_ipv4         = var.vpc_cidr
  from_port         = 443
  to_port           = 443
  ip_protocol       = "tcp"
}
