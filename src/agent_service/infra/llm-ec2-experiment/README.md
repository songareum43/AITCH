# LLM 실험용 GPU EC2 (Terraform)

로컬 LLM을 올려 실험하기 위한 **일회성/stateless** GPU 인스턴스 (기본 온디맨드 · 스팟 선택 가능).
모델은 S3에 두고 부팅 시 받아오며, **Ollama / vLLM** 으로 서빙한다. `terraform destroy` 한 번으로 전부 정리된다.
며칠 연속 쓰는 기간의 끄고 켜기는 destroy 가 아니라 **「소등」 절**(stop/start)로 한다.

---

## ⚡ 요약 — 이것만 보면 된다

> 실행 위치는 항상 `src/agent_service/infra/llm-ec2-experiment` 다. PowerShell 기준.

### 최초 실행 시 (이 레포를 처음 받은 사람 · 1회)

```powershell
cd src\agent_service\infra\llm-ec2-experiment

# 1) 내 IP 확인 — allowed_cidrs 에 넣을 값
(Invoke-RestMethod https://checkip.amazonaws.com).Trim()

# 2) tfvars 작성 — allowed_cidrs 에 "<위에서 나온 IP>/32" 를 추가한다
copy terraform.tfvars.example terraform.tfvars
notepad terraform.tfvars

# 3) AWS 자격증명 (한 번만)
aws configure                       # ap-northeast-2

terraform init
```

### 일반 실행 시 (매번)

```powershell
cd src\agent_service\infra\llm-ec2-experiment

# IP 가 바뀌었으면 tfvars 의 allowed_cidrs 갱신 (유동 IP — 안 붙으면 여기부터 확인)
(Invoke-RestMethod https://checkip.amazonaws.com).Trim()

terraform apply                     # 1~2분. 기본 온디맨드 — 비용 우선이면 -var use_spot=true
.\sync_llm_endpoint.ps1             # .env 의 AGENT_LLM_BASE_URL 갱신 (필수)

# 서빙 준비까지 약 20분 — 준비됐는지 확인
curl.exe -s "$($env:AGENT_LLM_BASE_URL)/v1/models"

# ─── 끝나면 반드시 (GPU 방치 = $1.86/h) ───
#   며칠 내 다시 쓴다 → 소등(아래 절): 레포 루트에서  .\scripts\llm_power.ps1 -Off
#   실험 완전 종료   → 철수:
.\teardown_llm.ps1                  # destroy + .env 로컬 복귀 (idempotent)
```

### 며칠 연속 쓰는 기간 — destroy 대신 「소등」 (2026-08-02 도입)

발표(8/13)까지처럼 같은 박스를 며칠 계속 쓸 때는 매번 destroy→apply(재부트스트랩 ~20분)를
반복하지 않는다. **stop 은 루트 EBS 를 보존**하므로(가중치 캐시 `/opt/hf-cache` · docker 이미지 ·
`use_vllm.sh` 전부 잔존) **재개 = 같은 박스**이고, 서빙 준비도 3~8분이면 끝난다.

> 실행 위치: **레포 루트** (terraform 불필요 — aws cli 만 쓴다)

```powershell
.\scripts\llm_power.ps1 -Off      # 소등: 재시작 정책을 SSM 으로 심고 -> stop (과금 종료)
.\scripts\llm_power.ps1 -On       # 재개: start -> 새 IP .env 반영 -> vLLM 기동 보장 -> READY 폴링
.\scripts\llm_power.ps1 -Status   # 상태: 인스턴스 · IP · .env 일치 · /v1/models 프로브
```

| 알아둘 것 | |
|---|---|
| **`-On` 후 c-agent 재기동** | `.env` 는 프로세스 시작 시 읽힌다 — S11 정지→시작 (다른 서비스는 무관) |
| **재시작 후 `terraform output` 은 낡은 IP** | 그 값을 읽는 `sync_llm_endpoint.ps1` 도 **stop/start 후에는 금지** — `-On` 이 `describe-instances` 직조회로 `.env` 를 갱신한다 |
| **스크립트가 필요한 이유** | vLLM 은 systemd 가 아니라 docker 컨테이너인데 재시작 정책 없이 떠 있었다 → 맨손 stop/start 는 Exited 로 남는다. 템플릿에는 `--restart unless-stopped` 반영(2026-08-02, 새 apply 부터), 기존 박스에는 `-Off`/`-On` 이 SSM 으로 심는다(멱등) |
| **stopped 비용** | 인스턴스 과금 0 · EBS 만 잔존(200GB gp3 ≈ **$18/월**). 실험 자체가 끝나면 그때는 teardown |

**완전 소등 — 종료↔재생성 (비용 0원)**

stopped 의 EBS(월 $18)마저 끊으려면 destroy 한다. 부팅이 전자동(S3 가중치 복원 → vLLM 자동
기동)이라 재생성도 원커맨드다. 단 **tfstate S3 백엔드 이사(아래 절)가 끝난 뒤에만** 사용.

```powershell
.\scripts\llm_power.ps1 -Down     # terraform destroy (teardown_llm.ps1 위임) — 비용 0원
.\scripts\llm_power.ps1 -Up       # 재생성: IP 사전점검 → apply → .env 동기화 → READY (~20분)
```

기준: **몇 시간 휴식 = `-Off`/`-On`**(재개 3~8분, EBS 하루 ~$0.6) · **며칠 공백 = `-Down`/`-Up`**(0원, ~20분).

**진행 로그를 보려면:**

```powershell
aws ssm start-session --target (terraform output -raw instance_id) --region ap-northeast-2
#   sudo tail -f /var/log/llm-bootstrap.log
```

### ⚠️ 놓치기 쉬운 것 6개

| | |
|---|---|
| `sync_llm_endpoint.ps1` **필수** | IP 가 매번 바뀐다. 안 돌리면 `.env` 가 죽은 주소를 가리켜 LLM 호출이 전부 실패한다 |
| **서빙까지 20분** | `apply` 완료 ≠ 서빙 준비. bootstrap 후 GPU 적재가 8~9분 더 걸린다. 리허설·측정 시각을 역산할 것 |
| **`.env` 의 `AGENT_LLM_MAX_MODEL_LEN` 과 서버값 일치** | 어긋나면 프롬프트 예산을 오인해 재시도가 붙는다(2026-07-29 실측 max 43.8→27.0초). 확인: `curl -s "$($env:AGENT_LLM_BASE_URL)/v1/models"` 의 `max_model_len` ↔ `.env` 값 ↔ tfvars `vllm_max_model_len`(기본 **12288**) |
| **스팟은 언제든 회수** | 측정 중 끊기면 그 때문이다. **기본이 온디맨드로 바뀌었으니**(2026-07-31) 굳이 `-var use_spot=true` 를 주지 말 것 |
| **stop/start 재개는 `-On` 으로만** | 재시작하면 IP 가 바뀌는데 `terraform output` 은 부팅 시점 값에 멈춰 있다. `sync_llm_endpoint.ps1` 대신 `.\scripts\llm_power.ps1 -On` (.env 갱신 + 기동 보장 + READY 대기) — 「소등」 절 |
| **동시 apply 금지** | tfstate 는 S3 백엔드 공유인데 **잠금이 없다**. 두 머신이 동시에 만지면 장부가 갈라진다 — 규칙은 **state key 단위**(2026-08-09 개정)이고, **이 디렉토리(GPU 노드)의 apply/destroy 는 종전대로 시연 기간 PM 단독** |

---

## tfstate 공유 — S3 백엔드 (2026-08-02)

tfstate 는 **깃에 올리지 않는다**: state 에는 hf_token 같은 민감값이 평문으로 남고, 낡은 사본으로
apply 하면 장부 밖 유령 리소스(과금)가 생긴다. 대신 `backend.tf` 가 상태를 운영 버킷
`s3://aitch-agent-service/tfstate/llm-ec2-experiment.tfstate` 에 둔다 — 팀원 누구든 자기 자리에서
apply/destroy 할 수 있고 장부는 한 곳이다.

- **기존 로컬 상태 보유자 (1회)**: `terraform init -migrate-state` — 로컬 tfstate 가 S3 로 이사.
- **신규 참여자**: `terraform init` → `terraform.tfvars` 작성(example 참고). 현 운영값:
  `instance_type="g6e.xlarge"` · `serving_engine="vllm"` · `root_volume_size=200` ·
  `allowed_cidrs=[본인 IP/32, 같이 쓰는 팀원 IP/32]`.
- ⚠️ **잠금(lock) 없음** — 지켜야 할 성질은 *"같은 장부를 두 사람이 동시에 만지지 않는 것"* 이라,
  규칙을 **state key 단위**로 건다 *(2026-08-09 개정 · 인프라 스텝 2 — 상세는 `backend.tf` 머리말)*.
  key 가 다르면 장부가 달라 교차 위험 자체가 없고, key 당 applier 를 한 명으로 묶으면 끝이다.

  | state key | applier | 대상 |
  |---|---|---|
  | `tfstate/llm-ec2-experiment.tfstate` | **PM 단독** (시연 기간 ~8/13) | 이 디렉토리 (GPU 노드 · vLLM) |
  | `tfstate/app-stack.tfstate` | **C 단독** | 레포 루트 `infra/app-stack` (앱 인프라) |

  즉 **이 디렉토리의 apply/destroy 는 종전과 똑같이 PM 단독**이다 — 바뀐 것은 "앱 인프라가
  이 규칙에 딸려 오지 않는다"는 것뿐.

  > 앱 스택이 **레포 루트**에 있는 이유 = RDS 에 정본(승인 이력·감사)이 들어가고 VPC·EC2 에
  > 전 파트 서비스가 뜨는 **팀 공용 자원**이라 한 사람 디렉토리 밑에 두지 않는다
  > (2026-08-09 이관 · #143). **이 GPU 스택도 시연 후 `infra/` 로 합칠 예정**이다 —
  > 지금 옮기지 않는 이유는 리허설이 매일 쓰는 도구고 경로가 ~15곳에 물려 있어서다.
- 보유자의 이사가 끝나기 전에 다른 머신에서 `terraform apply`/`-Up`/`-Down` 금지(장부 두 개 → 유령 리소스).

## 구성

| 항목 | 값 |
|---|---|
| 리전 | `ap-northeast-2` (서울) |
| 인스턴스 | GPU **온디맨드**(기본) / 스팟 선택(`-var use_spot=true`) — `variables.tf` 기본 `g5.xlarge`(A10G 24GB) · **현 운영값 `g6e.xlarge`**(L40S 48GB, `terraform.tfvars`). 스팟 선택 시 `one-time` 요청 |
| AMI | Deep Learning Base OSS Nvidia Driver GPU AMI (Ubuntu 22.04) — 드라이버·CUDA·Docker·awscli 프리로드 |
| 스토리지 | 루트 gp3만, `delete_on_termination=true` (stateless). 현 운영 `root_volume_size = 200` |
| 모델 | Ollama: S3 `/opt/models` sync 또는 레지스트리 pull · vLLM: HF 다운로드(`/opt/hf-cache`) |
| 서빙 | `serving_engine` = **ollama**(`:11434`) / **vllm**(`:8000`) / **both**. **현 운영값 `vllm`** |
| 접속 | SSM Session Manager(키페어 불필요) + 선택적 SSH |

> ⚠️ **기본값(`variables.tf`)과 현 운영값(`terraform.tfvars`)이 다르다.** 표의 "기본"은 변수 선언값이고,
> 실제로 뜨는 조합은 tfvars 다 — `g6e.xlarge` + `serving_engine=vllm` + AWQ 모델.
> 남의 환경에서 `tfvars` 없이 `apply` 하면 **g5 + Ollama** 로 떠서 우리 실측과 다른 서버가 된다.
> `terraform.tfvars.example` 을 복사해 시작할 것.

## 서빙 엔진 선택 (`serving_engine`) — C4-3 / D21 검증

| 값 | 동작 |
|---|---|
| `ollama` (변수 기본) | 기존 경로. Ollama만 설치·기동 |
| **`vllm`** (현 운영) | vLLM(공식 Docker)만 기동. `vllm_model` 기본 = **`QuantTrio/Qwen3.6-35B-A3B-AWQ`** · `vllm_max_model_len` = **12288** |
| `both` | 둘 다 설치 + **가중치 사전 다운로드**. 부팅은 Ollama, `sudo use_vllm.sh` 로 전환 |

> **`both` 가 순차 전환인 이유**: L40S 48GB 에 35B 가중치 + Ollama Q4(~20GB) **동시 적재 불가**.
> 같은 박스·같은 GPU 에서 **순차 측정**해야 공정한 비교가 된다.
> (AWQ 4bit 는 가중치 ≈20GB 지만 KV캐시까지 합쳐 **실측 40GB** 사용 — tfvars 주석)

```bash
# 엔진 전환 (SSM 접속 후)
sudo use_vllm.sh     # Ollama 중지 → vLLM 기동 (가중치는 부팅 때 캐시됨 → 즉시)
sudo use_ollama.sh   # vLLM 중지 → Ollama 기동

# 비교 측정 (노트북에서 두 엔드포인트로)
python -m src.agent_service.benchmarks.compare_serving_engines \
  --vllm-url http://<ip>:8000 --storm-size 8 --report bench.md
```

- 🔄 **FP8/AWQ — 권고가 뒤집혔다 (2026-07-20 실측)**: `g6e`(L40S, Ada)가 FP8 HW 를 지원하므로 처음엔 공식 FP8 을 권했으나, **단일 L40S 에서 KV캐시 OOM** 이 나 `QuantTrio/…-AWQ`(4bit)로 확정했다(params `llm.vllm_model` D9-b). `g5`(A10G)는 애초에 FP8 불가라 AWQ 가 유일 경로다. **지금은 g6e·g5 모두 AWQ 를 쓴다.**
- **`vllm_max_model_len`(12288)은 `.env` 의 `AGENT_LLM_MAX_MODEL_LEN` 과 반드시 같아야 한다.** 프롬프트 예산 = `max_model_len − 출력토큰` 이라 어긋나면 예산을 오인해 재시도가 붙는다. 앱은 `.env` 값이 없으면 **예산 검사를 건너뛰고 1회 경고**한다(조용한 기본값 없음 — PR #69).
- **guided_json**(D13)은 요청 단위 파라미터라 서버는 기본 기동으로 충분하다.

인스턴스에는 상태를 남기지 않는다. 모델·설정은 전부 S3(모델)와 TF(인프라)가 소스.

## 사전 준비

1. Terraform ≥ 1.5, AWS 자격증명(`aws configure` 또는 env var).
2. 모델을 S3에 업로드. Ollama가 읽을 형태 중 하나:
   - `Modelfile` + `*.gguf` (권장) → 부팅 시 `ollama create`
   - `*.gguf` 만 → 자동 `Modelfile.auto` 생성 후 create
   - 둘 다 없으면 `ollama pull <ollama_model_name>` 시도
   ```bash
   aws s3 cp ./my-model.gguf s3://aitch-agent-service/models/
   aws s3 cp ./Modelfile     s3://aitch-agent-service/models/
   ```

## 사용

```bash
cd src/agent_service/infra/llm-ec2-experiment
cp terraform.tfvars.example terraform.tfvars   # 값 채우기 (버킷, allowed_cidrs=[본인IP/32, ...])

terraform init
terraform plan
terraform apply

./sync_llm_endpoint.ps1        # ★ .env 의 AGENT_LLM_BASE_URL 갱신 — 빠뜨리면 죽은 주소를 가리킨다

# 부팅(모델 다운로드 + GPU 적재)은 **약 20분**. 로그 확인:
aws ssm start-session --target $(terraform output -raw instance_id) --region ap-northeast-2
#   sudo tail -f /var/log/llm-bootstrap.log

# 준비되면 테스트:
terraform output -raw test_command | bash
```

> `apply` 가 끝나도 서빙은 아직이다 — bootstrap 완료 후 GPU 적재가 8~9분 더 걸린다(부팅 타임아웃 1800초).
> `/v1/models` 가 응답하면 준비 완료다.

## 스팟 / 온디맨드 전환 (`use_spot`)

**기본은 온디맨드다** (2026-07-31 변경 — 구 기본은 스팟). 스팟은 AWS가 노는 용량을
빌려주는 것이라, 정가(온디맨드) 수요가 생기면 **이유 없이 2분 예고 후 회수**된다.
부팅이 stateless(가중치는 S3)라 죽어도 다시 뜨지만, **회수 시점의 측정 결과가 버려지는 것**이
문제이고 재측정 비용이 차액(+$0.4/회)보다 크다.

```bash
terraform apply                          # 기본 — 온디맨드(회수 없음)
terraform apply -var use_spot=true       # 비용 우선 — 스팟(회수 위험)

terraform output purchase_mode           # 지금 어느 모드인지 확인
```

> **G 온디맨드 vCPU 쿼터**(`L-DB2E81BA`, ap-northeast-2)는 **2026-07-22 증설 승인 완료 = 8**.
> `g5.xlarge`·`g6e.xlarge` 가 4 vCPU 이므로 **동시 1대**까지 뜬다. 2대를 띄우려 하면
> `VcpuLimitExceeded` 가 난다 — 남의 인스턴스가 떠 있는지 먼저 확인할 것.
> 확인: `aws service-quotas get-service-quota --service-code ec2 --quota-code L-DB2E81BA --region ap-northeast-2`

| | 스팟 | 온디맨드 |
|---|---|---|
| g6e.xlarge 시간당 | 약 $0.68 | 약 $1.86 |
| 20분 측정 1회 | 약 $0.23 | 약 $0.62 |
| 회수 | **언제든** | 없음 |

> **2026-07-21 실측** — 평가 라운드6 도중 `Server.SpotInstanceTermination` 으로 회수되어
> 마지막 4건이 전부 tool fallback 으로 기록됐다. 당시 시세($0.678)는 상한($1.86 = 온디맨드가)의
> 1/3 이었으므로 **가격 축출이 아니라 용량 회수**이고, 우리가 통제할 수 있는 변수가 아니다.
> 회수 자체를 막는 방법은 온디맨드뿐이다 (`persistent` 스팟은 재기동만 해줄 뿐,
> 새 IP + 부트스트랩 수 분이라 측정이 끊기는 건 동일).
>
> 러너 쪽 방어는 별도로 들어가 있다 — `eval_supervisor` 는 실측 시작 전 `/v1/models` 를
> 확인하고 죽어 있으면 시작하지 않으며(`_preflight`), 중단된 라운드는 `--resume` 으로 잇는다.

## 임베딩 비교 실험 (같은 박스에서 LLM과 병행)

LLM(Ollama)과 **별개 워크로드**다 — Python 하네스(`compare_embed_models.py`)로 bge-m3·KORPatent·Qwen3를 벡터 생성·채점(hit@K·MRR·속도). 같은 GPU 박스에 환경만 얹어두고 온디맨드로 돌린다.

**VRAM (비용 고려)**: 벤치는 **g5(24GB)로 충분** — Qwen-8B 임베딩도 단독이면 16GB라 g5에 적재됨.
`g6e`(48GB)는 **오직 Qwen3-8B 임베딩을 채택 + LLM 30B와 동시 적재**할 때만 필요. 임베딩이 bge-m3/KORPatent(~1GB)면 LLM과 g5 동시도 OK → **Qwen 부적합 판정 시 g5로 운영(비용↓)**.

```bash
# 1) 코드+KB 번들을 S3에 올린다 (EC2가 GitHub 없이 받도록). apply 전에 1회.
./make_bundle.sh aitch-agent-service     # → s3://.../bundles/agent_service_embed.tar.gz

# 2) terraform.tfvars 에 enable_embedding=true (+ 필요시 instance_type="g6e.xlarge") 후 apply
terraform apply

# 3) 부팅 완료 후(venv+deps 설치 수 분) SSM 접속해 실행
aws ssm start-session --target $(terraform output -raw instance_id) --region ap-northeast-2
#   sudo run_embedding.sh                                   # tfvars 기본 모델셋
#   sudo run_embedding.sh "bge_m3_hybrid,korpatent" ""      # 일부만
#   sudo run_embedding.sh "qwen3" "Qwen/Qwen3-Embedding-8B" # Qwen만

# 4) 결과는 S3(results/)에 업로드됨: model_compare_report.md (정확도·속도·오답 예시) + results.json
```

- 모델은 부팅/실행 시 **HuggingFace에서 직접 다운로드**(bge-m3 2GB·Qwen3-8B 16GB). 반복 실험이면 S3 캐싱을 별도로 붙이는 게 빠름.
- IAM은 `results/` 프리픽스에만 **write**를 받고(결과 업로드), 나머지는 read-only 유지.

## 정리 (깔끔한 destroy)

```powershell
./teardown_llm.ps1     # 권장 — destroy + .env 를 로컬 Ollama 로 복귀 (idempotent)
```
`terraform destroy` 만 하면 `.env` 의 `AGENT_LLM_BASE_URL` 이 **죽은 EC2 IP를 계속 가리킨다**.
다음 실행이 거기로 붙어 실패하므로, 정리는 헬퍼로 한다(이미 내려가 있으면 조용히 끝난다).

> **며칠 내 다시 쓸 거면 destroy 가 아니라 소등이다** — `.\scripts\llm_power.ps1 -Off` (「소등」 절).
> teardown 은 EBS·가중치 캐시까지 지우는 **완전 철수**용.

- 스팟(`use_spot=true`) 요청은 `one-time` + `terminate` → 잔여 요청/좀비 인스턴스 없음.
- 루트 EBS는 종료 시 삭제, 별도 볼륨 없음.
- IAM 역할/프로필/SG 전부 TF 소유 → 함께 삭제.
- **모델 S3 버킷은 기본적으로 삭제하지 않는다**(기존 버킷 참조). TF가 만들게 하려면 `create_model_bucket=true`(이 경우 `force_destroy`로 destroy 시 버킷·모델 함께 삭제됨 — 주의).

## 비용 메모
- **기본 온디맨드**라 스팟 대비 시간당 약 +$0.3~1.2 (인스턴스 타입별). 20분 라운드 1회 기준 **약 +$0.4**.
  회수로 라운드를 다시 도는 비용이 이보다 커서 기본을 뒤집었다(2026-07-31).
- **stopped(소등) 비용 = EBS 뿐**: 200GB gp3 ≈ **$18/월**(≈$0.025/h) — 운영 g6e $1.86/h 의 약 1/74.
  발표 기간(≤8/13)의 밤·유휴 시간은 destroy 가 아니라 소등으로 넘긴다(재개 3~8분).
- **완전 소등(`-Down`) = 0원** — 인스턴스·EBS 모두 삭제. 재생성 `-Up` ~20분(부팅 전자동).
  가중치는 S3 `llm_cache/` 에 있어 HF 재다운로드 없음.
- 비용이 우선인 장시간 대기에는 `-var use_spot=true`. 단 중단 시 인스턴스가 사라지고 재적용하면 IP가 바뀐다(stateless 설계라 복구 자체는 안전).
- 실험이 끝나면 반드시 `destroy` 또는 콘솔에서 종료. 방치 시 GPU 인스턴스는 비용이 크다.

## 보안
- `allowed_cidrs`는 **개인 IP/32 목록**이다. 둘 이상이 같은 박스에 붙어야 하면(예: 본인 + PM 테스트)
  한 줄씩 추가한다. `0.0.0.0/0`은 변수 validation 이 거부한다 — Ollama·vLLM 은 인증이 없다.
- 유동 IP라 **띄울 때마다 확인**할 것: `(Invoke-RestMethod https://checkip.amazonaws.com).Trim()`.
  IP가 바뀌면 접속만 안 될 뿐 인스턴스는 살아서 과금되므로, "안 붙는다" 싶으면 여기부터 본다.
- IMDSv2 강제, IAM은 해당 버킷 read-only + SSM 최소 권한.
