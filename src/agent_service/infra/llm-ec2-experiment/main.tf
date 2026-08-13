data "aws_caller_identity" "current" {}

# ---- 네트워크: 기본 VPC/서브넷 재사용 (stateless 실험 — 전용 VPC 불필요) -----
data "aws_vpc" "default" {
  default = true
}

# 선택한 인스턴스 타입이 실제 제공되는 AZ (g6e 등은 일부 AZ에만 있음 — ap-northeast-2d 미지원)
data "aws_ec2_instance_type_offerings" "supported" {
  filter {
    name   = "instance-type"
    values = [var.instance_type]
  }
  location_type = "availability-zone"
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
  # 타입 미지원 AZ(예: g6e의 2d) 서브넷 제외 → RunInstances Unsupported 방지
  filter {
    name   = "availability-zone"
    values = data.aws_ec2_instance_type_offerings.supported.locations
  }
}

# ---- AMI: Deep Learning Base OSS Nvidia Driver GPU AMI (Ubuntu 22.04) -------
# NVIDIA 드라이버/CUDA/Docker/awscli 프리로드 → 부팅 후 바로 GPU 사용 가능.
data "aws_ami" "dl_gpu" {
  most_recent = true
  owners      = ["amazon"]

  filter {
    name   = "name"
    values = ["Deep Learning Base OSS Nvidia Driver GPU AMI (Ubuntu 22.04)*"]
  }

  filter {
    name   = "architecture"
    values = ["x86_64"]
  }
}

# ---- (옵션) 모델 버킷을 TF가 생성 ------------------------------------------
resource "aws_s3_bucket" "model" {
  count         = var.create_model_bucket ? 1 : 0
  bucket        = var.model_s3_bucket
  force_destroy = true # destroy 한 방에 함께 삭제
}

locals {
  model_bucket_name = var.model_s3_bucket
  model_bucket_arn  = "arn:aws:s3:::${var.model_s3_bucket}"
  model_s3_uri      = "s3://${var.model_s3_bucket}/${var.model_s3_prefix}"
}

# ---- IAM: S3 읽기 + SSM 세션 매니저 ----------------------------------------
data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "instance" {
  name               = "${var.name}-role"
  assume_role_policy = data.aws_iam_policy_document.assume.json
}

data "aws_iam_policy_document" "s3_read" {
  statement {
    sid       = "ListModelBucket"
    actions   = ["s3:ListBucket"]
    resources = [local.model_bucket_arn]
  }
  statement {
    sid       = "GetModelObjects"
    actions   = ["s3:GetObject"]
    resources = ["${local.model_bucket_arn}/*"]
  }
}

resource "aws_iam_role_policy" "s3_read" {
  name   = "${var.name}-s3-read"
  role   = aws_iam_role.instance.id
  policy = data.aws_iam_policy_document.s3_read.json
}

# 임베딩 실험 결과 업로드용 write (results 프리픽스로만 한정)
data "aws_iam_policy_document" "s3_write_results" {
  count = var.enable_embedding ? 1 : 0
  statement {
    sid     = "PutExperimentResults"
    actions = ["s3:PutObject"]
    resources = [
      "${local.model_bucket_arn}/${var.results_s3_prefix}*",
      "${local.model_bucket_arn}/hf_cache/*", # 임베딩 모델 HF 캐시 적재(다음 부팅 가속)
    ]
  }
}

resource "aws_iam_role_policy" "s3_write_results" {
  count  = var.enable_embedding ? 1 : 0
  name   = "${var.name}-s3-write-results"
  role   = aws_iam_role.instance.id
  policy = data.aws_iam_policy_document.s3_write_results[0].json
}

# LLM 가중치 S3 스테이징 read/write (2026-07-20)
# enable_embedding 게이트와 **무관**하다 — 임베딩을 안 켜도 LLM 서빙은 하기 때문.
# vLLM 경로(vllm|both)일 때만 부여해 최소 권한을 지킨다.
data "aws_iam_policy_document" "s3_llm_cache" {
  count = var.serving_engine == "ollama" ? 0 : 1
  statement {
    sid       = "ListLlmCache"
    actions   = ["s3:ListBucket"]
    resources = [local.model_bucket_arn]
    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["${var.llm_cache_s3_prefix}*"]
    }
  }
  statement {
    sid = "ReadWriteLlmCache"
    # Get/Put 둘 다 필요: 복원(①)과 스테이징 업로드(③).
    # Delete 는 주지 않는다 — 부팅 스크립트가 캐시를 지울 이유가 없고, 실수로 지우면 20GB 재다운로드.
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = ["${local.model_bucket_arn}/${var.llm_cache_s3_prefix}*"]
  }
}

resource "aws_iam_role_policy" "s3_llm_cache" {
  count  = var.serving_engine == "ollama" ? 0 : 1
  name   = "${var.name}-s3-llm-cache"
  role   = aws_iam_role.instance.id
  policy = data.aws_iam_policy_document.s3_llm_cache[0].json
}

# SSM 접속(키페어 없이도 접속·디버깅 가능)
resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.instance.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "instance" {
  name = "${var.name}-profile"
  role = aws_iam_role.instance.name
}

# ---- 보안 그룹 -------------------------------------------------------------
resource "aws_security_group" "instance" {
  name        = "${var.name}-sg"
  description = "LLM lab: SSH + Ollama/vLLM, restricted to allowed_cidrs"
  vpc_id      = data.aws_vpc.default.id

  dynamic "ingress" {
    for_each = var.key_pair_name == null ? [] : [1]
    content {
      description = "SSH"
      from_port   = 22
      to_port     = 22
      protocol    = "tcp"
      cidr_blocks = var.allowed_cidrs
    }
  }

  dynamic "ingress" {
    for_each = var.expose_ollama_port ? [1] : []
    content {
      description = "Ollama API"
      from_port   = 11434
      to_port     = 11434
      protocol    = "tcp"
      cidr_blocks = var.allowed_cidrs
    }
  }

  # vLLM OpenAI 호환 API (serving_engine = vllm | both). Ollama와 동일하게 인증이 없으므로
  # allowed_cidrs(개인 IP/32 목록) 밖으로 열지 말 것.
  dynamic "ingress" {
    for_each = (var.expose_vllm_port && var.serving_engine != "ollama") ? [1] : []
    content {
      description = "vLLM OpenAI API"
      from_port   = var.vllm_port
      to_port     = var.vllm_port
      protocol    = "tcp"
      cidr_blocks = var.allowed_cidrs
    }
  }

  egress {
    description = "all outbound"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# ---- 부팅 스크립트 ---------------------------------------------------------
locals {
  user_data = templatefile("${path.module}/user_data.sh.tftpl", {
    region       = var.region
    model_s3_uri = local.model_s3_uri
    ollama_model = var.ollama_model_name
    quantization = var.model_quantization
    # vLLM 경로 (serving_engine = vllm | both) — C4-3 / D21 검증
    serving_engine     = var.serving_engine
    vllm_model         = var.vllm_model
    vllm_port          = var.vllm_port
    vllm_max_model_len = var.vllm_max_model_len
    hf_token           = var.hf_token == null ? "" : var.hf_token
    # 임베딩 실험 (enable_embedding=false면 부팅 스크립트에서 스킵)
    enable_embedding = var.enable_embedding
    bundle_s3_uri    = "s3://${var.model_s3_bucket}/${var.embedding_bundle_s3_key}"
    results_s3_uri   = "s3://${var.model_s3_bucket}/${var.results_s3_prefix}"
    embed_models     = var.embedding_models
    embed_qwen_id    = var.embedding_qwen_id
    hf_cache_s3_uri  = "s3://${var.model_s3_bucket}/hf_cache/" # 임베딩 모델 HF 캐시(bge-m3 등)
    # LLM 가중치 S3 스테이징 (2026-07-20) — 부팅 시 ①S3 → ②HF → ③S3 업로드(self-healing).
    # 임베딩 캐시(hf_cache/)와 **프리픽스를 분리**한다: 임베딩은 bge-m3 고정이고 LLM 은 모델을
    # 갈아끼우므로(3.0→3.6 등) 수명주기·정리 주기가 다르다.
    llm_cache_s3_uri = "s3://${var.model_s3_bucket}/${var.llm_cache_s3_prefix}"
  })
}

# ---- GPU 스팟 인스턴스 -----------------------------------------------------
resource "aws_instance" "llm" {
  ami                    = data.aws_ami.dl_gpu.id
  instance_type          = var.instance_type
  subnet_id              = data.aws_subnets.default.ids[0]
  vpc_security_group_ids = [aws_security_group.instance.id]
  iam_instance_profile   = aws_iam_instance_profile.instance.name
  key_name               = var.key_pair_name

  user_data_replace_on_change = true
  user_data                   = local.user_data

  # 스팟 요청: one-time(persistent 아님) → 종료 시 잔여 요청 없음 → 깔끔한 destroy
  #
  # ⚠️ 기본은 온디맨드다(use_spot=false) — 이 블록 자체가 사라진다.
  #   2026-07-21 실측: 평가 라운드(약 20분) 도중 Server.SpotInstanceTermination 으로
  #   회수되어 마지막 4건이 통째로 날아갔다. 시세($0.678)는 상한($1.86, 온디맨드가)의
  #   1/3 이었으므로 가격 축출이 아니라 **용량 회수**다 — 우리가 통제할 수 없다.
  #   2026-07-30 에 같은 회수가 2회 더 나서 기본을 온디맨드로 뒤집었다(구 기본=스팟).
  #   부팅이 stateless(가중치 S3)라 스팟도 안전하긴 하지만, 회수되면 **결과가 버려지는** 것이
  #   문제고 재측정 비용이 차액(+$0.4/회)보다 크다.
  #   비용 우선 장시간 대기에서만 스팟으로: terraform apply -var use_spot=true
  dynamic "instance_market_options" {
    for_each = var.use_spot ? [1] : []
    content {
      market_type = "spot"
      spot_options {
        spot_instance_type             = "one-time"
        instance_interruption_behavior = "terminate"
        max_price                      = var.spot_max_price
      }
    }
  }

  # stateless: 루트 볼륨만, 종료 시 삭제
  root_block_device {
    volume_size           = var.root_volume_size
    volume_type           = "gp3"
    delete_on_termination = true
  }

  # 메타데이터 v2 강제(보안)
  metadata_options {
    http_tokens   = "required"
    http_endpoint = "enabled"
  }

  tags = {
    Name = var.name
  }
}
