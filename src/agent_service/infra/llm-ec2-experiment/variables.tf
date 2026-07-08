variable "region" {
  description = "AWS 리전 (서울)"
  type        = string
  default     = "ap-northeast-2"
}

variable "name" {
  description = "리소스 이름 접두사"
  type        = string
  default     = "aitch-llm-lab"
}

# 단일 소스: src/agent_service/config/deploy.yaml (D20 instance / D21·D22 quantization).
# 여기 기본값은 deploy.yaml 값을 미러링한다 — deploy.yaml 변경 시 함께 갱신할 것.
variable "instance_type" {
  # deploy.yaml D20 selected=g5.xlarge(A10G 24GB, 비용우선) — 벤치는 Qwen-8B 임베딩도 단독이면 g5에 적재됨.
  # 조건부 g6e.xlarge(48GB): D7 임베딩이 Qwen3-8B로 확정되고 LLM과 "동시" 적재해야 할 때만. g4dn(16GB)은 제외.
  description = "GPU 인스턴스 타입 (deploy.yaml D20). g5.xlarge(24GB, 기본) / g6e.xlarge(48GB, Qwen-8B 동시)"
  type        = string
  default     = "g5.xlarge"

  validation {
    condition     = contains(["g5.xlarge", "g6e.xlarge"], var.instance_type)
    error_message = "deploy.yaml D20 후보(g5.xlarge / g6e.xlarge)만 허용. 변경하려면 deploy.yaml부터 갱신."
  }
}

variable "model_quantization" {
  # deploy.yaml D22: Ollama 경로는 GGUF Q4_K_M. (vLLM 경로 AWQ/FP8는 이 실험 밖 — 프로덕션 서빙)
  description = "S3에 올릴 GGUF 양자화 (deploy.yaml D22, Ollama 경로). 문서·검증용."
  type        = string
  default     = "q4_k_m"
}

variable "spot_max_price" {
  description = "스팟 시간당 최대 가격(USD). null이면 온디맨드 가격을 상한으로 사용."
  type        = string
  default     = null
}

variable "root_volume_size" {
  description = "루트 EBS 크기(GB). 모델 다운로드 공간 포함. 종료 시 삭제됨(stateless)."
  type        = number
  default     = 100
}

# ---- 모델 소스 (S3) --------------------------------------------------------
variable "model_s3_bucket" {
  description = "모델이 저장된 기존 S3 버킷 이름. create_model_bucket=true면 이 이름으로 새로 생성."
  type        = string
}

variable "model_s3_prefix" {
  description = "버킷 내 모델 프리픽스(폴더). 부팅 시 이 경로를 로컬로 sync."
  type        = string
  default     = "models/"
}

variable "create_model_bucket" {
  description = "true면 TF가 모델 버킷을 생성(force_destroy=true — destroy 시 함께 삭제). false면 기존 버킷 참조(destroy가 모델을 지우지 않음)."
  type        = bool
  default     = false
}

variable "ollama_model_name" {
  description = "Ollama에 등록할 모델 이름. S3 프리픽스에 Modelfile이 있으면 그것으로, 없으면 *.gguf로 자동 생성."
  type        = string
  default     = "custom-llm"
}

# ---- 접근 제어 -------------------------------------------------------------
variable "key_pair_name" {
  description = "SSH 접속용 기존 EC2 키페어 이름. null이면 SSH 접속 불가(SSM만)."
  type        = string
  default     = null
}

variable "allowed_cidr" {
  description = "SSH(22)/Ollama(11434) 접근 허용 CIDR. 반드시 본인 IP로 좁힐 것(예: 1.2.3.4/32)."
  type        = string
}

variable "expose_ollama_port" {
  description = "true면 11434를 allowed_cidr에 개방. false면 SSH 터널/SSM으로만 접근."
  type        = bool
  default     = true
}

# ---- 임베딩 비교 실험 (같은 GPU 박스에서 LLM과 병행) --------------------------
# LLM(Ollama)과 별개 워크로드: Python 하네스(compare_embed_models.py)로 벡터 생성·채점.
# enable_embedding=true면 부팅 시 venv+FlagEmbedding/ST 설치 + 코드/KB 번들을 S3에서 sync.
# 실행은 온디맨드: SSM 접속 후 `run_embedding.sh`. 결과는 results_s3_prefix로 업로드.
variable "enable_embedding" {
  description = "true면 임베딩 실험 환경까지 설치(LLM과 같은 박스). g5(24GB)면 8B 단독 가능·30B와 동시는 g6e(48GB)."
  type        = bool
  default     = false
}

variable "embedding_bundle_s3_key" {
  description = "코드+KB 번들(tar.gz)의 S3 키 (model_s3_bucket 안). make_bundle.sh 로 업로드."
  type        = string
  default     = "bundles/agent_service_embed.tar.gz"
}

variable "results_s3_prefix" {
  description = "임베딩 실험 결과(리포트·json) 업로드 S3 프리픽스. 이 프리픽스에만 write 권한 부여."
  type        = string
  default     = "results/"
}

variable "embedding_models" {
  description = "비교 대상 (compare_embed_models.py --models, 쉼표 구분)."
  type        = string
  default     = "bge_m3_hybrid,bge_m3_dense,korpatent,qwen3"
}

variable "embedding_qwen_id" {
  description = "Qwen3 임베딩 모델 id (--qwen-id). 24GB면 8B 단독 가능."
  type        = string
  default     = "Qwen/Qwen3-Embedding-8B"
}
