variable "region" {
  description = "AWS 리전 (서울)"
  type        = string
  default     = "ap-northeast-2"
}

variable "name" {
  # 구 스택(llm-ec2-experiment)은 "aitch-llm-lab" 을 쓴다. 이설 기간에 둘이 잠시
  # 공존하므로 접두를 **다르게** 둔다 — 같으면 IAM 역할·SG 이름이 충돌해 apply 가 깨진다.
  description = "리소스 이름 접두사. 구 스택과 달라야 한다(공존 기간 충돌 방지)."
  type        = string
  default     = "aitch-llm"
}

variable "instance_name_tag" {
  # 설계 §6 스텝2 ⓒ 는 태그 `aitch-llm-lab` 유지를 권했는데, 그 **이유가
  # `llm_power.ps1` 이 tfstate 가 아니라 태그로 인스턴스를 찾기 때문**이었다.
  # 이 스택은 전용 러너(`scripts/llm_stack.ps1`)를 쓰고 그 러너는 terraform output
  # 으로 찾으므로 근거가 사라졌고, 오히려 **태그가 같으면 구 스크립트가 새 노드를
  # 정지·삭제할 수 있어** 다르게 둔다. 구 노드를 지우기 전까지 둘을 갈라놓는 장치다.
  description = "인스턴스 Name 태그. 구 스택(aitch-llm-lab)과 달라야 크로스 조작이 막힌다."
  type        = string
  default     = "aitch-llm"
}

# ---- 네트워크 (앱 스택이 만든 VPC 에 들어간다) --------------------------------
# 기본값을 두지 않는다. 값이 없으면 apply 가 **그 자리에서 실패**한다 —
# 구 스택처럼 기본 VPC 로 조용히 폴백하면 "떴는데 앱이 사설 IP 로 못 붙는" 형태가 된다.
variable "vpc_id" {
  description = "앱 스택 VPC id (`terraform output -raw vpc_id` in ../app-stack)."
  type        = string
}

variable "subnet_id" {
  description = <<-EOT
    GPU 노드를 띄울 퍼블릭 서브넷 id. **앱 노드와 같은 AZ 를 쓴다**
    (`terraform output -raw app_subnet_id` in ../app-stack) — AZ 가 다르면 앱↔vLLM
    왕복마다 AZ 간 데이터 전송요금이 붙고 지연도 는다.
  EOT
  type        = string
}

variable "security_group_ids" {
  description = <<-EOT
    붙일 SG 목록. 앱 스택이 만들어 둔 것을 그대로 쓴다
    (`terraform output -raw llm_security_group_id` in ../app-stack) —
    거기에 "앱 SG 에서 오는 8000" 이 이미 열려 있다.
  EOT
  type        = list(string)

  validation {
    condition     = length(var.security_group_ids) > 0
    error_message = "security_group_ids 는 최소 1개 — 비우면 아무도 vLLM 에 못 붙는다."
  }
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
  # deploy.yaml D22: Ollama 경로는 GGUF Q4_K_M. vLLM 경로(FP8/AWQ)는 아래 serving_engine 참조.
  description = "S3에 올릴 GGUF 양자화 (deploy.yaml D22, Ollama 경로). 문서·검증용."
  type        = string
  default     = "q4_k_m"
}

# ---- 서빙 엔진 선택 (C4-3 / D21 검증: Ollama vs vLLM 비교) --------------------
# both = 둘 다 설치하되 스위치 스크립트로 하나씩 기동. 48GB VRAM에 FP8 35B + Ollama Q4 20B
# 동시 적재 불가(합 55GB) → 순차 비교. 같은 박스/GPU라 공정 비교.
variable "serving_engine" {
  description = "서빙 엔진: ollama(기본·하위호환) | vllm | both(비교 실험)."
  type        = string
  default     = "ollama"

  validation {
    condition     = contains(["ollama", "vllm", "both"], var.serving_engine)
    error_message = "serving_engine 은 ollama | vllm | both 중 하나."
  }
}

variable "vllm_model" {
  # D9=qwen3.6(2026-07-14 3파전 확정). 기본 = AWQ 4bit (deploy.yaml quantization.vllm=awq_4bit).
  #
  # ⚠️ 2026-07-16 실측: 공식 FP8("Qwen/Qwen3.6-35B-A3B-FP8")은 **단일 L40S(48GB)에서 OOM**.
  #    가중치 35GB 적재 후 KV 캐시(initialize_kv_cache_tensors)에서 1GB 못 잡고 죽는다
  #    (torch.OutOfMemoryError — 가용 44.39GiB 중 여유 1GB). "Ada는 FP8 HW지원"만 보고 고르면 실패.
  #    → AWQ 4bit(~20GB)면 KV 캐시로 ~24GB가 남아 여유. deploy.yaml 원래 기본값이 옳았다.
  #    FP8 을 쓰려면 더 큰 GPU 또는 멀티 GPU(tensor-parallel)가 필요.
  description = "vLLM 서빙 모델 (HF repo). 기본 = AWQ 4bit — L40S 단일 GPU 에서 FP8 은 KV 캐시 OOM."
  type        = string
  default     = "QuantTrio/Qwen3.6-35B-A3B-AWQ"
}

variable "vllm_port" {
  description = "vLLM OpenAI 호환 포트 (/v1/chat/completions)."
  type        = number
  default     = 8000
}

variable "expose_vllm_port" {
  description = "true면 vllm_port 를 allowed_cidrs 에 개방(하네스가 노트북에서 접근). false면 SSM/SSH만."
  type        = bool
  default     = true
}

variable "vllm_max_model_len" {
  # 모델 기본 컨텍스트가 262k라 KV 캐시가 VRAM을 잠식 → 실험은 짧게 제한(리포트 입출력엔 충분).
  #
  # 8192 → 12288 (2026-07-28). 구 8192 는 recipe tool 프롬프트가 못 들어가 **400 Bad Request**로
  # 100% fallback 된 사고 3건의 원인이었다 (07-21 recipe 18/25 · 07-23 fewshot2 41/41 ·
  # 07-28 round9 42/42 — 전부 EC2 켜고 전건 돌린 뒤 발견. 400 응답에 원인이 없어 "LLM 실패"로 보였다).
  #   토크나이저 실측 (scripts/measure_prompt_budget.py):
  #     limit 3,876~4,255 ✅ · maintenance 4,923~5,395 ✅ · **recipe 6,327~6,805 🔴**
  #     필요 최소 = 6,805(프롬프트) + 2,048(출력 예약) = 8,853 → 8192 로는 불가
  #   12288 = 여유 +3,435 토큰(프롬프트 50% 증가까지 버팀). 16384 도 가능하나 KV 캐시를 덜 먹는 쪽.
  #   메모리: vLLM 은 gpu-memory-utilization(0.90)까지 KV 풀을 미리 채우므로 max_model_len 상향이
  #   총 사용량을 늘리는 게 아니라 **한 시퀀스가 풀에 들어가는지**만 본다. g6e.xlarge(L40S 48GB) ·
  #   AWQ 4bit 35B(~20GB) → KV 풀 ~23GB, concurrency 2 라 여유. OOM 이면 부팅이 실패해 즉시 드러난다.
  #   ⚠️ 이 값을 바꾸면 `.env` 의 AGENT_LLM_MAX_MODEL_LEN 도 같이 맞춘다 —
  #      app/llm/client.py 가 그 값으로 400 을 **사전 경고**한다.
  description = "vLLM --max-model-len. 실험용 제한값 (VRAM 여유 확보)."
  type        = number
  default     = 12288
}

variable "hf_token" {
  description = "HuggingFace 토큰(선택). 다운로드 레이트리밋/게이트 회피용. null이면 미설정."
  type        = string
  default     = null
  sensitive   = true
}

variable "use_spot" {
  description = <<-EOT
    false(기본) = 온디맨드, true = 스팟.
    스팟은 AWS가 노는 용량을 빌려주는 것이라 정가 수요가 생기면 2분 예고 후 회수된다.
    부팅이 stateless(가중치 S3)라 원래는 스팟을 기본으로 뒀으나, 회수로 평가 라운드가
    통째로 무효가 되는 사고가 반복돼(2026-07-21 라운드6 · 07-30 2회) 기본을 뒤집었다.
    비용 차이는 20분 라운드 1회 기준 약 +$0.4 로, 라운드를 다시 도는 비용보다 싸다.
    비용이 우선인 장시간 대기용으로만: terraform apply -var use_spot=true

    ※ G 온디맨드 vCPU 쿼터(L-DB2E81BA, ap-northeast-2)는 2026-07-22 증설 승인 완료(=8).
      g5/g6e.xlarge 가 4 vCPU 이므로 동시 1대까지 뜬다(2대는 쿼터 초과).
  EOT
  type        = bool
  default     = false
}

variable "spot_max_price" {
  description = "스팟 시간당 최대 가격(USD). null이면 온디맨드 가격을 상한으로 사용. use_spot=false면 무시."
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

variable "allowed_cidrs" {
  description = <<-EOT
    SSH(22)/Ollama(11434)/vLLM(8000) 접근 허용 CIDR **목록**. 반드시 개인 IP/32 로 좁힐 것.
    목록인 이유: 같은 박스를 둘 이상이 붙어야 할 때가 있다(예: 본인 + PM 테스트).
    예: ["1.2.3.4/32", "5.6.7.8/32"]
  EOT
  type        = list(string)

  validation {
    condition     = length(var.allowed_cidrs) > 0
    error_message = "allowed_cidrs 는 최소 1개 필요하다(비우면 접근 경로가 SSM 뿐)."
  }

  # 서빙 포트에는 인증이 없다. 전세계 개방은 실수로도 못 하게 막는다.
  validation {
    condition     = !contains(var.allowed_cidrs, "0.0.0.0/0")
    error_message = "0.0.0.0/0 금지 — Ollama·vLLM 은 인증이 없다(README 보안)."
  }
}

variable "expose_ollama_port" {
  description = "true면 11434를 allowed_cidrs에 개방. false면 SSH 터널/SSM으로만 접근."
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

variable "llm_cache_s3_prefix" {
  description = <<-EOT
    LLM 가중치 S3 스테이징 프리픽스 (2026-07-20).
    부팅 시 ①이 프리픽스에서 복원 → 없으면 ②HF 다운로드 → ③여기에 업로드(self-healing).
    HF 20GB 재다운로드(~10분)와 외부 장애 노출을 없앤다 — 발표 리허설·E2E 안정성 목적.
    임베딩 캐시(hf_cache/)와 분리: LLM 은 모델을 교체하므로 정리 주기가 다르다.
  EOT
  type        = string
  default     = "llm_cache/"
}
