# ============================================================================
# 네트워크 — 퍼블릭(앱 EC2 · GPU 노드 이설 자리) + 프라이빗(RDS 전용) · NAT 없음
#
# NAT 를 두지 않는 이유: 프라이빗 서브넷에는 RDS 만 산다. RDS 는 아웃바운드가 필요 없고,
# 앱 노드는 퍼블릭이라 IGW 로 나간다 — NAT($32/월)가 하는 일이 없다.
# (설계 §1 네트워크 · §5 "Tier 0 에 이 모듈은 과설계")
# ============================================================================

resource "aws_vpc" "main" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true # RDS 엔드포인트 이름 해석에 필요

  tags = { Name = "${var.name}-vpc" }
}

resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id
  tags   = { Name = "${var.name}-igw" }
}

# ---- 퍼블릭 서브넷 ----------------------------------------------------------
# 앱 EC2 가 여기 산다. GPU 노드도 이설되면 이 서브넷으로 들어와 **같은 VPC 사설 IP** 로
# 붙는다 — 8/5 vLLM IP 변동 사고 2회의 구조적 해결(설계 §4-①).
resource "aws_subnet" "public" {
  count = length(var.azs)

  vpc_id                  = aws_vpc.main.id
  cidr_block              = var.public_subnet_cidrs[count.index]
  availability_zone       = var.azs[count.index]
  map_public_ip_on_launch = true

  tags = { Name = "${var.name}-public-${var.azs[count.index]}" }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }

  tags = { Name = "${var.name}-public-rt" }
}

resource "aws_route_table_association" "public" {
  count = length(aws_subnet.public)

  subnet_id      = aws_subnet.public[count.index].id
  route_table_id = aws_route_table.public.id
}

# ---- 프라이빗 서브넷 (RDS 전용) ---------------------------------------------
# AZ 2개인 것은 가용성 때문이 아니라 **RDS 서브넷 그룹의 요건**이다.
# Multi-AZ 를 켜지 않아도 서로 다른 AZ 2개를 요구한다.
resource "aws_subnet" "private" {
  count = length(var.azs)

  vpc_id            = aws_vpc.main.id
  cidr_block        = var.private_subnet_cidrs[count.index]
  availability_zone = var.azs[count.index]

  tags = { Name = "${var.name}-private-${var.azs[count.index]}" }
}

# 기본 라우트가 없는 라우트 테이블 = 인터넷 경로 없음. VPC 내부 통신만.
resource "aws_route_table" "private" {
  vpc_id = aws_vpc.main.id
  tags   = { Name = "${var.name}-private-rt" }
}

resource "aws_route_table_association" "private" {
  count = length(aws_subnet.private)

  subnet_id      = aws_subnet.private[count.index].id
  route_table_id = aws_route_table.private.id
}

# ---- VPC 엔드포인트 ---------------------------------------------------------
# S3 Gateway 엔드포인트는 **무료**다(ENI 없음 · 시간과금 없음). 부팅 스크립트가 S3 tar 와
# hf_cache 4.7GB 를 받는데, 이 경로가 IGW 를 안 타면 데이터 전송 요금도 줄고 SG 도 단순해진다.
resource "aws_vpc_endpoint" "s3" {
  vpc_id            = aws_vpc.main.id
  service_name      = "com.amazonaws.${var.region}.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [aws_route_table.public.id, aws_route_table.private.id]

  tags = { Name = "${var.name}-s3-endpoint" }
}

# SSM 계열 Interface 엔드포인트 — 기본 false.
# 앱 노드가 퍼블릭 서브넷 + EIP 인 동안에는 하는 일이 없으면서 ENI 당 과금만 붙는다
# (자세한 근거는 variables.tf `enable_interface_endpoints` 설명).
locals {
  interface_endpoint_services = var.enable_interface_endpoints ? [
    "ssm", "ssmmessages", "ec2messages",
  ] : []
}

resource "aws_vpc_endpoint" "interface" {
  for_each = toset(local.interface_endpoint_services)

  vpc_id              = aws_vpc.main.id
  service_name        = "com.amazonaws.${var.region}.${each.value}"
  vpc_endpoint_type   = "Interface"
  subnet_ids          = aws_subnet.public[*].id
  security_group_ids  = [aws_security_group.endpoint.id]
  private_dns_enabled = true

  tags = { Name = "${var.name}-${each.value}-endpoint" }
}
