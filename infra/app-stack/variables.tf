# ---- 공통 -------------------------------------------------------------------
variable "region" {
  description = "AWS 리전. GPU 노드(vLLM)와 **같은 리전**이어야 사설 IP 로 붙는다."
  type        = string
  default     = "ap-northeast-2"
}

variable "name" {
  description = "리소스 이름 접두사."
  type        = string
  default     = "aitch-app"
}

# ---- 네트워크 ---------------------------------------------------------------
variable "vpc_cidr" {
  description = "앱 VPC CIDR. 기본 VPC(172.31/16)와 겹치지 않게 잡는다 — GPU 노드 이설 전까지 둘이 공존한다."
  type        = string
  default     = "10.20.0.0/16"
}

variable "azs" {
  description = <<-EOT
    사용할 AZ 2개. 앱 노드는 1대뿐이라 AZ 이중화가 목적이 아니다 —
    **RDS 서브넷 그룹이 서로 다른 AZ 2개를 요구**해서 2개다(Multi-AZ 를 켜지 않아도 요건이다).
  EOT
  type        = list(string)
  default     = ["ap-northeast-2a", "ap-northeast-2c"]

  validation {
    condition     = length(var.azs) == 2
    error_message = "azs 는 정확히 2개 — RDS 서브넷 그룹 요건이고, 늘려도 쓰는 곳이 없다."
  }
}

variable "public_subnet_cidrs" {
  description = "퍼블릭 서브넷(앱 EC2 · GPU 노드 이설 자리) CIDR 2개 — azs 와 같은 순서."
  type        = list(string)
  default     = ["10.20.0.0/24", "10.20.1.0/24"]
}

variable "private_subnet_cidrs" {
  description = "프라이빗 서브넷(RDS 전용) CIDR 2개 — azs 와 같은 순서. NAT 가 없어 아웃바운드 없음."
  type        = list(string)
  default     = ["10.20.10.0/24", "10.20.11.0/24"]
}

variable "enable_interface_endpoints" {
  description = <<-EOT
    SSM 계열 Interface VPC 엔드포인트(ssm·ssmmessages·ec2messages) 생성 여부. **기본 false.**

    설계 §1 이 "S3·ECR 은 VPC 엔드포인트" 라고 적은 것은 **앱 노드가 프라이빗일 때**의 그림이다.
    지금 앱 노드는 **퍼블릭 서브넷 + EIP** 라 IGW 로 아웃바운드가 이미 열려 있고, 그 상태에서
    Interface 엔드포인트는 기능을 하나도 더 주지 않으면서 **ENI 당 시간과금**만 붙는다
    (3종 × 2AZ = ENI 6개 ≈ $60/월). S3 는 Gateway 엔드포인트라 **무료**이므로 그것만 항상 켠다.

    앱 노드를 프라이빗으로 내리는 날 이 값을 true 로 바꾸면 된다 — 설계 원칙 5
    ("전환은 변수로 준비한다")의 실행분.
  EOT
  type        = bool
  default     = false
}

# ---- 접근 제어 ---------------------------------------------------------------
variable "allowed_cidrs" {
  description = <<-EOT
    화면(nginx 80/443)·SSH 접근 허용 CIDR **목록**. 반드시 개인/팀 IP 를 /32 로.
    발표 당일 발표장 IP 를 여기에 추가한다(런북 §0).
  EOT
  type        = list(string)

  validation {
    condition     = length(var.allowed_cidrs) > 0
    error_message = "allowed_cidrs 는 최소 1개 필요하다(비우면 접근 경로가 SSM 뿐)."
  }

  # 설계 원칙 2 "공개 엔드포인트를 두지 않는다". 화면에는 인증이 없거나(AUTH_ENABLED=false)
  # 데모 계정뿐이므로 전세계 개방은 실수로도 못 하게 막는다.
  validation {
    condition     = !contains(var.allowed_cidrs, "0.0.0.0/0")
    error_message = "0.0.0.0/0 금지 — 설계 원칙 2(공개 엔드포인트 없음). 화면은 팀 IP 로만 연다."
  }
}

variable "key_pair_name" {
  description = "SSH 접속용 기존 EC2 키페어 이름. null 이면 SSM Session Manager 로만 접속."
  type        = string
  default     = null
}

variable "expose_direct_ports" {
  description = <<-EOT
    true 면 게이트웨이(8000)·Vite(5173)를 allowed_cidrs 에 직접 연다.
    정상 경로는 nginx(80) 하나지만(설계 원칙 2), **인프라의 날 디버깅에서 nginx 를 건너뛰고
    붙어야 하는 순간**이 반드시 온다. 스모크가 끝나면 false 로 되돌린다.
  EOT
  type        = bool
  default     = false
}

# ---- 앱 노드 ----------------------------------------------------------------
variable "app_instance_type" {
  description = <<-EOT
    앱 노드 인스턴스 타입. 기본 c7i.2xlarge(8vCPU/16GB) — 설계 §7 A1 확정값.

    산정 근거는 **실팹 유량이 아니라 데모 배속**이다: 69일을 ~14분에 압축해 초당 200+ 메시지가
    흐르고, 그 위에서 torch 2본(a-pred·c-agent 임베딩)·Kafka·PG·Qdrant·시뮬이 동시에 돈다.
    "초당 4건" 으로 산정하면 50배를 빗나간다.

    ⚠️ 스모크 실측 뒤 다운사이즈는 이 변수 하나 — apply 5분이다.
    ⚠️ 바꾸면 `scripts/app_stack.ps1` 의 $RateEc2 도 같이 고칠 것. 안 고치면 `-Status` 가
       **틀린 금액을 확신 있게** 찍는다 — 틀렸다는 신호가 없는 종류다.
  EOT
  type        = string
  default     = "c7i.2xlarge"
}

variable "app_root_volume_size" {
  description = <<-EOT
    앱 노드 루트 EBS(GB). 기본 60 — 설계 §4 ⑧ 확정값.
    내역: 데이터 전체 수 GB + 컨테이너 이미지 ~10GB + Kafka 로그 + 여유.
    리허설에서 디스크 풀(0.1GB 사태)을 겪은 자리라 넉넉히 잡는다.
  EOT
  type        = number
  default     = 60
}

variable "bundle_s3_bucket" {
  description = "리포+데이터+모델 tar 를 올려둘 버킷(설계 §7 A2 — git 이 아니라 S3 경유). 모델·hf_cache 도 같은 버킷."
  type        = string
  default     = "aitch-agent-service"
}

variable "bundle_s3_key" {
  description = "S3 tar 키. 부팅 시 이 파일을 받아 /opt/aitch 에 푼다. 비우면 부팅이 tar 단계를 건너뛴다."
  type        = string
  default     = "bundles/aitch-app-stack.tar.gz"
}

variable "hf_cache_s3_prefix" {
  description = <<-EOT
    임베딩 가중치(bge-m3 4.7GB) S3 프리픽스.

    ⚠️ **이 한 줄이 조용히 사라지는 자리다** (설계 §4 ⑩ · C 리뷰 8/07). 가중치는 리포에 없어서
    A2 의 S3 tar 에 **안 들어간다.** 없어도 컨테이너는 정상 기동하고 예외도 안 나며,
    **근거 0장 Brief 가 무중단으로 생성**된다 — 스텝 4 의 KB 왕복(`kb_hits ≠ 0`)이
    유일한 검출 수단이라 부팅 스크립트에도 실패 로그를 남긴다.
  EOT
  type        = string
  default     = "hf_cache/"
}

# ---- RDS --------------------------------------------------------------------
variable "enable_rds" {
  description = "RDS PostgreSQL 생성 여부. false 면 PG 도 노드 안 컨테이너로(로컬과 동일 구성)."
  type        = bool
  default     = true
}

variable "db_instance_class" {
  description = "RDS 인스턴스 클래스. 기본 db.t4g.medium(설계 §4-B) — 쓰기량이 적어 Aurora·Multi-AZ 는 과잉."
  type        = string
  default     = "db.t4g.medium"
}

variable "db_engine_version" {
  description = "PostgreSQL 메이저 버전. 로컬 compose 의 postgres 이미지와 맞춘다(스키마·SQL 방언 차이 방지)."
  type        = string
  default     = "16"
}

variable "db_allocated_storage" {
  description = "RDS 스토리지(GB). 판정·감사만 담아 작다 — raw 트레이스는 DB 에 안 쌓는다(설계 §4-B Timescale 스코프 외)."
  type        = number
  default     = 20
}

variable "db_name" {
  description = "초기 데이터베이스 이름. 로컬과 같은 이름을 써야 DSN 을 한 곳만 바꾸면 된다."
  type        = string
  default     = "fdc_platform"
}

variable "db_username" {
  description = "RDS 마스터 사용자. 로컬과 동일하게 두어 시딩 스크립트를 그대로 쓴다."
  type        = string
  default     = "fdc_admin"
}

variable "db_backup_retention_days" {
  description = <<-EOT
    자동 백업 보존일. 0 이 아니어야 스냅샷·PITR 이 산다.
    정본(승인 이력·감사·관리선·체크포인터)이 여기 살고 **소실 시 복구가 불가능**하다 —
    설계 §0 원칙 1 이 RDS 를 고른 이유 자체다.
  EOT
  type        = number
  default     = 1
}

variable "db_skip_final_snapshot" {
  description = <<-EOT
    destroy 시 최종 스냅샷 생략 여부. **기본 false = 스냅샷을 뜬다.**
    「만들고 → 확인하고 → 지운다」 로 짧게 끊는 운용이라 destroy 가 잦은데,
    그때마다 정본이 흔적 없이 사라지면 안 된다(설계 C급 방어 문구 "종료 후 스냅샷 뜨고 삭제").
    스모크 반복처럼 버려도 되는 회차에서만 true 로.
  EOT
  type        = bool
  default     = false
}

# ---- 인증 (Cognito) ----------------------------------------------------------
variable "enable_auth" {
  description = <<-EOT
    Cognito 사용자 풀 생성 여부. 승인 실명화(`approver`·`approver_role` 실값)용.

    ⚠️ 리소스를 만드는 것과 앱이 그걸 쓰는 것은 별개다 — 앱 쪽 스위치는 `.env` 의
    `AUTH_ENABLED` 이고, 미로그인 시 **조회는 되고 승인만 잠긴다**(설계 §1 인증).
  EOT
  type        = bool
  default     = false
}

variable "auth_demo_users" {
  description = <<-EOT
    생성할 데모 계정 목록. `role` 은 게이트웨이가 `approver_role` 로 승계한다.
    비밀번호는 Terraform 이 임의 생성해 SSM SecureString 에 넣는다(tfvars 에 적지 않는다).
  EOT
  type = list(object({
    username = string
    role     = string
  }))
  default = []
}

# ---- 미구현 게이트 (설계 원칙 5 — "전환은 변수로 준비한다") ---------------------
variable "enable_msk" {
  description = <<-EOT
    **항상 false.** Kafka 는 무볼륨 컨테이너로 운용하기로 확정됐다(설계 §1 스트림 —
    "휘발 운용 = 정본 아님 → 관리형을 살 이유 없음"). 자리를 남겨두는 이유는 규모가
    요구할 때의 치환 지점을 코드에 표시해 두기 위해서다.

    ⚠️ true 로 두면 apply 가 **명시적으로 실패**한다. 미구현을 조용히 넘기면
    "켰다고 믿는데 아무 일도 안 일어난" 형태가 되기 때문이다.
  EOT
  type        = bool
  default     = false

  validation {
    condition     = var.enable_msk == false
    error_message = "enable_msk 는 미구현 게이트다(설계 §1 — MSK 철회). true 가 필요하면 설계부터 되돌릴 것."
  }
}

variable "enable_alb" {
  description = <<-EOT
    **항상 false.** 진입은 nginx 하나뿐이고 ALB 는 분산 대상이 없다(설계 §1 진입).
    `enable_msk` 와 같은 성격의 표식 — true 는 apply 를 실패시킨다.
  EOT
  type        = bool
  default     = false

  validation {
    condition     = var.enable_alb == false
    error_message = "enable_alb 는 미구현 게이트다(설계 §1 — ALB 는 분산 대상이 없어 제외)."
  }
}
