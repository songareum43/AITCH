# ============================================================================
# 앱 노드 — EC2 1대에 docker compose 전부 (설계 §1 컴퓨트)
#
# "EC2 1대" 가 타협이 아니라 정합인 이유: 팹 FDC 서버가 물리적으로 한 곳이고
# (mainframe 당 HSMS 소켓 1개 — SEMI E5/E30/E37), 게이트웨이가 시뮬을 subprocess 로
# 기동하는 현 구조라 분리하려면 리팩터링이 먼저다.
# ============================================================================

data "aws_caller_identity" "current" {}

# 선택한 타입이 실제 제공되는 AZ 만 쓴다 — RunInstances Unsupported 를 apply 에서 만나지 않게.
# (GPU 스택에서 g6e 가 ap-northeast-2d 에 없어 겪은 것과 같은 함정)
data "aws_ec2_instance_type_offerings" "app" {
  filter {
    name   = "instance-type"
    values = [var.app_instance_type]
  }
  location_type = "availability-zone"
}

# Amazon Linux 2023 — dnf 로 docker 가 바로 오고, SSM 에이전트가 프리로드다.
data "aws_ami" "al2023" {
  most_recent = true
  owners      = ["amazon"]

  filter {
    name   = "name"
    values = ["al2023-ami-2023.*-kernel-6.1-x86_64"]
  }

  filter {
    name   = "architecture"
    values = ["x86_64"]
  }
}

locals {
  bundle_bucket_arn = "arn:aws:s3:::${var.bundle_s3_bucket}"

  # 타입이 제공되는 AZ 중 첫 번째 퍼블릭 서브넷.
  app_subnet_ids = [
    for s in aws_subnet.public :
    s.id if contains(data.aws_ec2_instance_type_offerings.app.locations, s.availability_zone)
  ]
}

# ---- IAM --------------------------------------------------------------------
data "aws_iam_policy_document" "assume_ec2" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "app" {
  name               = "${var.name}-role"
  assume_role_policy = data.aws_iam_policy_document.assume_ec2.json
}

# 부팅이 읽어야 하는 것 — S3 tar(리포+데이터+모델) · hf_cache(임베딩 가중치 4.7GB).
# 쓰기는 주지 않는다: 인스턴스에는 상태를 남기지 않는다는 원칙(`../src/agent_service/infra/llm-ec2-experiment/README.md`).
data "aws_iam_policy_document" "app_s3_read" {
  statement {
    sid       = "ListBundleBucket"
    actions   = ["s3:ListBucket"]
    resources = [local.bundle_bucket_arn]
  }
  statement {
    sid       = "GetBundleObjects"
    actions   = ["s3:GetObject"]
    resources = ["${local.bundle_bucket_arn}/*"]
  }
}

resource "aws_iam_role_policy" "app_s3_read" {
  name   = "${var.name}-s3-read"
  role   = aws_iam_role.app.id
  policy = data.aws_iam_policy_document.app_s3_read.json
}

# 시크릿은 tfstate 가 아니라 SSM 에서 온다(설계 §7 A3). 이 접두 아래만 읽는다.
data "aws_iam_policy_document" "app_ssm_read" {
  statement {
    sid     = "ReadAppParameters"
    actions = ["ssm:GetParameter", "ssm:GetParameters", "ssm:GetParametersByPath"]
    resources = [
      "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter${local.ssm_prefix}",
      "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter${local.ssm_prefix}/*",
    ]
  }
}

resource "aws_iam_role_policy" "app_ssm_read" {
  name   = "${var.name}-ssm-read"
  role   = aws_iam_role.app.id
  policy = data.aws_iam_policy_document.app_ssm_read.json
}

# SSM Session Manager — 키페어 없이 접속·디버깅. 발표장에서 SSH 키를 찾지 않아도 된다.
resource "aws_iam_role_policy_attachment" "app_ssm_core" {
  role       = aws_iam_role.app.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "app" {
  name = "${var.name}-profile"
  role = aws_iam_role.app.name
}

# ---- 부팅 스크립트 -----------------------------------------------------------
locals {
  user_data = templatefile("${path.module}/user_data.sh.tftpl", {
    region          = var.region
    ssm_prefix      = local.ssm_prefix
    bundle_s3_uri   = var.bundle_s3_key == "" ? "" : "s3://${var.bundle_s3_bucket}/${var.bundle_s3_key}"
    hf_cache_s3_uri = "s3://${var.bundle_s3_bucket}/${var.hf_cache_s3_prefix}"
  })
}

# ---- 인스턴스 ---------------------------------------------------------------
resource "aws_instance" "app" {
  ami                    = data.aws_ami.al2023.id
  instance_type          = var.app_instance_type
  subnet_id              = local.app_subnet_ids[0]
  vpc_security_group_ids = [aws_security_group.app.id]
  iam_instance_profile   = aws_iam_instance_profile.app.name
  key_name               = var.key_pair_name

  # 부팅 스크립트가 바뀌면 인스턴스를 다시 만든다. 안 그러면 "고쳤는데 그대로" 가 된다
  # (기존 인스턴스는 user_data 를 한 번만 실행한다).
  user_data_replace_on_change = true
  user_data                   = local.user_data

  root_block_device {
    volume_size           = var.app_root_volume_size
    volume_type           = "gp3"
    delete_on_termination = true
  }

  metadata_options {
    http_tokens   = "required" # IMDSv2 강제
    http_endpoint = "enabled"
  }

  tags = { Name = var.name }
}

# EIP — "필요할 때만 켠다" 운용이면 재기동마다 퍼블릭 IP 가 바뀐다(설계 §7 B5).
# vLLM IP 변동 사고의 앱 노드판이라, 붙여서 고정한다(연결돼 있는 동안 무료).
resource "aws_eip" "app" {
  domain   = "vpc"
  instance = aws_instance.app.id

  tags = { Name = "${var.name}-eip" }

  depends_on = [aws_internet_gateway.main]
}
