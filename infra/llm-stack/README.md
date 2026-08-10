# LLM 스택 (GPU + vLLM) — 인프라 스텝 2

> **쉬운 말 요약**: LLM(리포트를 쓰는 모델)이 도는 **GPU 서버 1대**를 만드는 설계도다.
> 지금 쓰고 있는 GPU 서버가 이미 하나 있는데, 그건 **엉뚱한 네트워크(기본 VPC)** 에 떠 있어서
> 앱이 매번 바뀌는 공인 주소로 불러야 했다 — 8/5 에 그것 때문에 LLM 호출이 통째로 두 번 실패했다.
> 이 스택은 **앱과 같은 네트워크**에 GPU 를 넣어서, 앱이 **안 바뀌는 사설 주소**로 부르게 한다.
> 주소를 갱신하는 작업 자체가 사라진다.

---

## 🔴 아직 apply 하지 않았다 — 지금 살아 있는 GPU 는 **구 스택** 것이다

| | 구 스택 (운영 중) | 이 스택 (신규) |
|---|---|---|
| 폴더 | `src/agent_service/infra/llm-ec2-experiment/` | `infra/llm-stack/` |
| state key | `tfstate/llm-ec2-experiment.tfstate` | `tfstate/llm-stack.tfstate` |
| applier | **PM 단독** (시연 기간) | **C 단독** |
| 러너 | `scripts/llm_power.ps1` | `scripts/llm_stack.ps1` |
| 네트워크 | **기본 VPC** — 앱이 공인 IP 로 붙는다 | **앱 VPC** — 앱이 사설 IP 로 붙는다 |
| 인스턴스 태그 | `aitch-llm-lab` | `aitch-llm` |

**이설(cutover) 순서 — 1번을 건너뛰면 GPU 가 2대가 된다:**

```powershell
.\scripts\llm_power.ps1 -Down      # 1. 구 노드 destroy (구 폴더 · PM)
.\scripts\llm_stack.ps1  -Up       # 2. 새 노드 apply  (~20분)
#                                    3. 구 폴더·구 스크립트 삭제 + 참조 갱신
```

⚠️ **2대가 떠도 에러는 안 난다 — 청구서로만 드러난다**($1.86/h × 2). 그래서 두 겹으로 막았다:
`main.tf` 의 `precondition`(구 노드가 기본 VPC 에 있으면 apply 거부) + `llm_stack.ps1` 의
사전 확인(어느 명령으로 푸는지까지 알려준다). **실측 확인 완료** — 구 노드
`i-00e4aaf50405b3633` 를 실제로 잡고 거부한다.

---

## 왜 새로 만들었나 (구 스택과의 차이)

| | 구 스택 | 이 스택 | 왜 |
|---|---|---|---|
| **VPC** | 기본 VPC (하드코딩) | **앱 VPC** (변수, 기본값 없음) | 사설 IP 로 붙기 위해. 기본값을 안 두는 이유 = 값이 없으면 **그 자리에서 실패**해야 한다. 조용히 기본 VPC 로 폴백하면 "떴는데 앱이 못 붙는" 형태가 되고 그건 apply 성공 뒤에야 드러난다 |
| **SG** | 자기가 만든다 | **앱 스택 것을 받아 쓴다** | 앱↔GPU 페어링이 어느 쪽 규칙으로 도는지 헷갈리지 않게 |
| **출력** | `public_ip` 만 | **`private_ip`·`vllm_base_url`·`max_model_len`** | 앱 `.env` 가 그대로 쓰는 값들 |
| **이름** | `aitch-llm-lab` (실험 시절) | `aitch-llm` | 접두가 같으면 IAM 역할·SG 이름이 **충돌**해 공존 기간에 apply 가 깨진다 |
| **실험 잔재** | `make_bundle.sh`·`stage_bge_m3_to_s3.sh`·`sync_llm_endpoint.ps1` | **안 가져왔다** | 임베딩 비교 실험용이고, `sync_llm_endpoint` 는 사설 IP 로 존재 이유가 사라진다 |

> 📌 **설계 §6 스텝2 ⓒ 에서 한 가지 벗어난다.** 거기엔 *"태그 `aitch-llm-lab` 을 유지하라"*
> 고 적혀 있는데, **그 이유가 `llm_power.ps1` 이 tfstate 가 아니라 태그로 인스턴스를 찾기
> 때문**이었다. 이 스택은 전용 러너를 쓰고 그 러너는 `terraform output` 으로 찾으므로 근거가
> 사라졌고, 오히려 **태그가 같으면 구 스크립트가 새 노드를 정지·삭제할 수 있어** 다르게 뒀다.
> 근거가 사라진 제약이라 판단했는데, 다르게 보시면 되돌린다.

---

## 쓰는 법

**레포 루트에서** 친다.

```powershell
# 최초 1회 — 앱 스택에서 값 3개를 받아 tfvars 를 만든다
cd infra\app-stack
terraform output -raw vpc_id
terraform output -raw app_subnet_id            # 앱 노드와 같은 AZ
terraform output -raw llm_security_group_id
cd ..\..
copy infra\llm-stack\terraform.tfvars.example infra\llm-stack\terraform.tfvars
notepad infra\llm-stack\terraform.tfvars

.\scripts\llm_stack.ps1 -Plan      # validate + plan      ← 비용 0
.\scripts\llm_stack.ps1 -Up        # apply                ← 🔴 과금 · 서빙까지 ~20분
.\scripts\llm_stack.ps1 -Status    # 전원 + 서빙 프로브 + 지금까지 얼마
.\scripts\llm_stack.ps1 -Off       # 정지 (EBS 만 ~$18/월 · 사설 IP 유지)
.\scripts\llm_stack.ps1 -On        # 재개 (3~8분 · .env 수정 불요)
.\scripts\llm_stack.ps1 -Down      # 삭제 (0원 · 가중치는 S3 에 있어 잃는 것 없음)
.\scripts\llm_stack.ps1 -Ssm       # 노드 접속
.\scripts\llm_stack.ps1 -Log       # 부팅 로그
```

### `-Off` 와 `-Down` 의 기준

| | 남는 비용 | 되살리기 | 언제 |
|---|---|---|---|
| **`-Off`/`-On`** | ~$18/월 (루트 EBS 200GB) | **3~8분** · **사설 IP 그대로** | 몇 시간~하루 |
| **`-Down`/`-Up`** | 0원 | **~20분** (S3 가중치 복원 + GPU 적재) | 며칠 공백 |

**`-Off`/`-On` 은 앱 `.env` 를 안 건드려도 된다** — 사설 IP 가 stop/start 에 유지되기 때문이다.
구 스택에서 매번 `sync_llm_endpoint.ps1` 을 돌려야 했던 이유가 여기서 사라진다.

---

## ⚠️ 놓치기 쉬운 것

| | |
|---|---|
| **`apply` 완료 ≠ 서빙 준비** | 부팅 후 S3 가중치 복원 + GPU 적재에 8~9분이 더 걸린다. `-Up`/`-On` 이 `/v1/models` 를 폴링해 READY 를 기다린다 |
| **`AGENT_LLM_MAX_MODEL_LEN` 하한 12288** | 8192 로 내리면 recipe 프롬프트(실측 6,327~6,805 + 출력 2,048)가 안 들어가 **전건 폴백**이다. 사고 3건이 전부 이 값이었고 vLLM 400 응답에 원인이 안 적힌다 (설계 §4 ⑬) |
| **`.env` 는 앱 노드 것** | 고쳐야 하는 건 `/opt/aitch/.env`(앱 노드 안)이지 노트북 `.env` 가 아니다 |
| **퍼블릭 IP 를 앱 배선에 쓰지 말 것** | 재기동마다 바뀐다. 그건 노트북에서 직접 재는 평가 라운드용이다 |
| **GPU 방치가 제일 비싸다** | ~$1.86/h. 측정 안 할 땐 `-Off` |

---

## 남은 정리 (시연 후)

- 구 폴더 `src/agent_service/infra/llm-ec2-experiment/` 삭제 + `llm_power.ps1` 삭제
- 그 경로를 참조하는 **~15곳** 갱신 — `.env.example`·`params.yaml`·`deploy.yaml`·
  `naming.yaml`·`config.py`·`factory.py`·`measure_prompt_budget.py`·문서 4종
- 임베딩 실험 관련 변수(`enable_embedding`·`embedding_*`)가 아직 남아 있다.
  `user_data.sh.tftpl` 이 그 분기를 쓰고 있어 이번엔 손대지 않았다 — 실험이 끝나면 같이 정리
