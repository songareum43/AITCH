# 앱 인프라 (Terraform) — 인프라 스텝 2

> **쉬운 말 요약**: 지금 노트북에서 `docker compose up` 으로 돌리는 서비스 10종을 **AWS 서버
> 한 대에 그대로 옮기기 위한 설계도**다. 서버 1대(EC2)와 데이터베이스 1대(RDS), 그 둘이 사는
> 네트워크, 로그인용 Cognito, 비밀번호를 안전하게 건네줄 SSM 이 전부다. 이 폴더의 파일들은
> **"뭘 만들지 적어둔 것"** 이고, 실제로 만들려면 `terraform apply` 를 눌러야 한다.
> 눌러서 만들면 **돈이 나가기 시작하므로**(RDS·EC2 는 띄워둔 시간만큼 과금) *만들고 →
> 확인하고 → 지운다* 로 짧게 끊는다.

설계 정본 = [`docs/인프라_설계_확정_2026-08-06.md`](../../docs/인프라_설계_확정_2026-08-06.md) (§1 구성표 · §6 실행 순서 · §7 레드팀).

---

## 🔴 먼저 알아야 할 것 3개

| | |
|---|---|
| **applier 는 C 단독** | 이 state key(`tfstate/app-stack.tfstate`)의 `apply`/`destroy` 는 C 가 한다. GPU 노드(`../src/agent_service/infra/llm-ec2-experiment`)는 종전대로 **PM 단독**. 규칙 원문 = 그 폴더 `backend.tf` 머리말. 잠금이 없어서 **같은 장부를 둘이 동시에 만지면 갈라진다** — key 가 다르면 그 위험 자체가 없다 |
| **`destroy` 는 이 폴더 안에서만** | 디렉토리를 나눈 것이 곧 오폭 방지 장치다. 합쳐 뒀다면 앱 스택을 지우는 명령이 리허설용 vLLM 노드까지 사정권에 넣었고, 그 노드는 재생성에 **~20분** 걸린다 |
| **`plan` 은 공짜, `apply` 부터 돈** | `validate`·`plan` 은 상태를 안 바꾸므로 아무나 몇 번이든 돌려도 된다. 만드는 순간부터 RDS(db.t4g.medium)·EC2(c7i.2xlarge)·EIP 가 **떠 있는 동안 계속** 과금된다 |

---

## 🧭 언제 무슨 명령을 쓰나 — 이 절만 봐도 된다

스택은 **세 상태**만 오간다. 상태를 알면 명령이 정해진다.

```
   [없음]  ──── -Up ────▶  [떠있음]  ──── -Off ────▶  [정지]
     ▲          (+번들)       │  ▲                      │
     │                        │  └──────── -On ─────────┘
     └───────── -Down ────────┘

 비용/일     $0                  ~$14                 ~$0.26 (월 ~$8)
 데이터      없음                 살아있음              살아있음
 되살리기    번들+시딩 다시        —                    몇 분
```

**지금 어디인지 모르겠으면 `-Status`.** 상태·전원·지금까지 나간 금액을 다 찍어준다.

### 시나리오별 명령

| 하려는 것 | 명령 | 걸리는 시간 |
|---|---|---|
| **① 완전 처음부터** (아무것도 없음) | 아래 「처음 한 번」 절 | ~20분 + 시딩 |
| **② 잠깐 끈다** (하룻밤~이틀) | `.\scripts\app_stack.ps1 -Off` | 즉시 |
| **③ 다시 켠다** | `-On` (컨테이너 기동까지 알아서 한다) | 5~10분 |
| **④ 며칠 안 쓴다 / 정리** | `-Down` | ~5분 |
| **⑤ 코드만 바뀌었다** (인프라 그대로) | `make_app_bundle.ps1` → `-Sync` (재시작까지 한다) | ~2분 |
| **⑥ 인프라 설정을 바꿨다** (인스턴스 타입 등) | `terraform.tfvars` 수정 → `-Plan` → `-Up` | 경우에 따라 |
| **⑦ 지금 뭐가 떠 있나 / 얼마 나갔나** | `-Status` | 즉시 |
| **⑧ 뭔가 안 돈다** | `-Log`(부팅) · `-Ssm`(직접 들어가기) | — |

⚠️ **②↔④ 를 고르는 기준은 비용이 아니라 「복구 비용」이다.** `-Off` 는 데이터가 살아 있어 몇 분이면
돌아오지만, `-Down` 은 RDS 내용이 사라져(최종 스냅샷은 남음) **다음에 DB·KB 시딩을 처음부터 다시**
해야 한다. 며칠 공백이 아니면 `-Off` 가 맞다.

### ⚠️ 명령이 도는 곳이 **둘**이다 — 섞어 읽지 말 것

| | 어디서 | 무엇 |
|---|---|---|
| 🖥️ **내 노트북** (PowerShell) | 여기 | `app_stack.ps1` · `make_app_bundle.ps1` — AWS API 를 부른다 |
| ☁️ **EC2 노드 안** (Linux 셸) | `-Ssm` 으로 들어간 뒤 | `docker compose` · `psql` · 시딩 — **앱은 여기서 돈다** |

`-Ssm` 은 SSH 대신 쓰는 접속(`aws ssm start-session`)이다. 그걸 치면 **터미널이 노드 안으로
들어가고**, 그다음 줄부터는 리눅스 명령이다. 아래 블록은 🖥️/☁️ 로 갈라 뒀다.

### 처음 한 번 (①)

🖥️ **노트북에서**

```powershell
# 1) 내 IP 를 SG 에 넣는다 — 없으면 배포는 되는데 내 화면만 안 열린다
(Invoke-RestMethod https://checkip.amazonaws.com).Trim()
copy infra\app-stack\terraform.tfvars.example infra\app-stack\terraform.tfvars
notepad infra\app-stack\terraform.tfvars

# 2) 검증 — 비용 0 · 상태 무변경. 몇 번이든 돌려도 된다
.\scripts\app_stack.ps1 -Plan

# 3) 코드 번들을 S3 에 올린다 (안 올리면 4번이 거부한다)
.\scripts\make_app_bundle.ps1 -DryRun     # 뭐가 실릴지 먼저
.\scripts\make_app_bundle.ps1

# 4) 생성 — 🔴 여기서부터 과금
.\scripts\app_stack.ps1 -Up

# 5) 부팅 지켜보기 (docker 설치 + hf_cache 4.7GB + 번들 전개)
.\scripts\app_stack.ps1 -Log

# 6) 노드로 들어간다
.\scripts\app_stack.ps1 -Ssm
```

☁️ **여기서부터 노드 안** (위 `-Ssm` 으로 들어간 셸)

```bash
# 🔴 첫 줄이 이것이어야 한다. SSM 은 ssm-user 로 붙는데 그 계정은 docker 그룹도
#    아니고 /opt/aitch 소유자도 아니라, 바로 치면 docker 가 permission denied 를 낸다.
sudo su - ec2-user

cd /opt/aitch
cat BUNDLE_INFO.txt                 # 어느 커밋이 올라왔는지 확인

# 7) .env 마무리 — DSN 2종은 부팅이 SSM 에서 이미 채웠다. LLM 값만 사람이.
#    ⚠️ AGENT_LLM_MAX_MODEL_LEN 을 12288 미만으로 내리지 말 것 (설계 §4 ⑬)
vi .env                             # AGENT_LLM_BASE_URL(GPU 노드 사설 IP) · AGENT_LLM_MAX_MODEL_LEN

# 8) DB 시딩 — RDS 는 갓 만든 빈 DB다. init.sql 자동 적용 경로가 없다(컨테이너 훅 전용).
#    부팅이 심어둔 도우미가 .env 를 알아서 읽고 init.sql → migrations 순서로 돈다.
sudo aitch-seed-db

# 9) 기동 — 이제서야. compose 가 depends_on 으로 순서를 잡아준다
docker compose up -d
docker compose ps                   # 전부 Up 인지
```

> **8번을 손으로 치면 두 군데서 깨진다** — 그래서 도우미를 심어 뒀다.
> ⓐ `psql "$AGENT_PG_DSN"` 의 그 값은 **`.env` 파일 안**이지 셸 환경변수가 아니라 **빈 문자열로
> 확장**된다. ⓑ **AL2023 에는 `psql` 이 없다**(부팅이 설치를 시도하고, 실패하면 도우미가
> 컨테이너로 폴백한다). 둘 다 인프라의 날에야 드러날 종류였다.

> 🔴 **부팅이 8번 전에 `compose up` 을 하지 않는 이유**가 여기 있다. 첫 부팅 시점의 RDS 는
> **빈 DB** 라, 그때 컨테이너를 띄우면 시딩 안 된 DB 에 붙어 크래시하거나 — 더 나쁘게 —
> 조용히 아무 일도 안 한다. 자동 기동은 편한 게 아니라 **순서가 틀린** 것이다.
> (두 번째 이유는 기동 순서 사고(설계 §4 ⑤)가 부팅 로그 뒤에 묻히는 것.)

> **순서가 3→4 인 이유**: 번들이 없으면 `/opt/aitch` 가 비고, 그래도 **`apply` 는 성공한다.**
> 로그에 ERROR 한 줄이 남을 뿐이라 한참 뒤에 발견하게 되므로 `-Up` 이 아예 거부하게 해뒀다.

### 🔴 `-On` 뒤에는 반드시 `docker compose up -d` — 자동 복귀가 **절반만** 된다

노드를 껐다 켜면 docker 데몬이 다시 뜨는데, **컨테이너마다 정책이 달라서 일부만 살아난다**:

| 서비스 | `restart:` | 노드 재기동 시 |
|---|---|---|
| **kafka · postgres · qdrant** | **키 없음**(기본 `no`) | ❌ 안 뜸 |
| prediction-sink · agent-service · grouper · gateway · frontend | `unless-stopped` | ✅ 뜸 |
| **spc-consumer · a-pred** | `on-failure:3` | ❌ 안 뜸 |

즉 데몬만 살아나면 **앱은 떠 있는데 브로커·DB·Qdrant 가 죽은** 반쪽이 된다. `depends_on` 은
`docker compose up` 의 순서 규칙일 뿐 **데몬 자동 기동에는 걸리지 않는다.** 게다가 gateway·
frontend 가 살아 있어서 **화면은 열린다** — 데이터만 안 흐른다.

✅ **그래서 `-On` 이 직접 `docker compose up -d` 까지 한다** (SSM 경유, 멱등이라 떠 있는 건 두고
죽은 것만 올린다). 사람이 기억해야 하는 단계가 아니다. 일부러 컨테이너를 안 올리려면
`-SkipCompose`.

같은 이유로 **`-Sync` 도 끝나고 `docker compose restart` 를 한다** — 컨테이너가 소스를
마운트하긴 하지만 **안에서 도는 프로세스가 다시 읽지는 않아서**, 안 하면 *"고쳤는데 그대로"* 가
된다.

---

## 쓰는 법 — `scripts\app_stack.ps1` (권장)

`llm_power.ps1` 의 앱 스택판이다. **레포 루트에서** 돌린다.

```powershell
# 최초 1회 — tfvars 만들기 (allowed_cidrs 는 기본값이 없어서 필수다)
(Invoke-RestMethod https://checkip.amazonaws.com).Trim()
copy infra\app-stack\terraform.tfvars.example infra\app-stack\terraform.tfvars
notepad infra\app-stack\terraform.tfvars

.\scripts\app_stack.ps1 -Plan      # init + validate + plan   ← 비용 0 · 상태 무변경
.\scripts\app_stack.ps1 -Up        # apply                    ← 🔴 여기서부터 과금
.\scripts\app_stack.ps1 -Off       # EC2·RDS 정지             ← 과금분만 끈다 (데이터 보존)
.\scripts\app_stack.ps1 -On        # 다시 켠다                 (RDS 먼저 → EC2)
.\scripts\app_stack.ps1 -Sync      # 떠 있는 노드에 새 번들만 다시 내려받기
.\scripts\app_stack.ps1 -Status    # 지금 뭐가 떠 있나 + 얼마 나갔나
.\scripts\app_stack.ps1 -Log       # 부팅 로그 실시간 (SSM)
.\scripts\app_stack.ps1 -Ssm       # 앱 노드에 접속 (SSM — 키페어 불요)
.\scripts\app_stack.ps1 -Down      # destroy                  ← 비용 0 으로 복귀
```

### 끄는 방법이 둘이다 — `llm_power.ps1` 과 같은 2단

| | 무엇을 | 남는 비용 | 되살리기 | 언제 |
|---|---|---|---|---|
| **`-Off` / `-On`** | **과금되는 것만**(EC2·RDS) 정지. VPC·SG·서브넷·엔드포인트·SSM 은 원래 **공짜**라 그대로 둔다 | **~$8/월** (EBS 60GB + RDS 스토리지 20GB + 정지 중 EIP) | **몇 분** · 데이터·URL 그대로 | 하룻밤~이틀 |
| **`-Down` / `-Up`** | 전부 삭제 | **0원** | RDS 내용이 사라진다(최종 스냅샷은 남음) → **시딩 다시** | 며칠 공백 |

🔴 **AWS 가 몰래 하는 것 2개** — 스크립트가 매번 알려주지만 미리 알아둘 것:

- **정지된 RDS 는 7일 뒤 AWS 가 자동으로 켠다.** `-Off` 는 긴 공백의 대안이 아니야 — 그땐 `-Down`.
- **정지된 인스턴스에 붙은 EIP 는 과금된다**(~$0.005/h). EIP 가 공짜인 건 **떠 있을 때뿐**이다.

⚠️ `-On` 은 인스턴스만 켠다 — **컨테이너는 자동으로 안 돌아온다.** `-Ssm` 으로 들어가서
`cd /opt/aitch && docker compose up -d`. (부팅이 `compose up` 을 안 하는 것과 같은 이유 — 기동
순서를 사람이 본다.)

### 🔴 `-Up` 전에 코드 번들이 S3 에 있어야 한다

EC2 는 빈 서버로 뜬다. 우리 컨테이너는 **의존성만 굽고 소스는 `./:/app` 로 마운트**하므로,
`docker-compose.yml` 부터가 리포 안에 있어서 **노드에 리포가 통째로 있어야** 기동이 된다.

private 레포라 `git clone` 을 하려면 EC2 에 GitHub 자격증명을 심어야 한다. 인스턴스 롤에는
S3 read 가 이미 있으니 **tar 로 보내면 자격증명이 하나도 안 는다** — 설계 §7 A2 가 *"전달은 git 이
아니라 S3 경유 tar"* 로 확정한 이유이고, GPU 노드의 `make_bundle.sh` 도 같은 사정이다.

```powershell
.\scripts\make_app_bundle.ps1 -DryRun     # 뭐가 실릴지 먼저 본다 (업로드 안 함)
.\scripts\make_app_bundle.ps1             # 만들어서 S3 에 올린다
```

- **내용물 = `git archive` 가 뽑는 추적 파일 전부.** `.env`·`node_modules`·`.terraform`·tfstate 는
  gitignore 대상이라 **무료로 빠진다** — 별도 제외 목록을 관리하지 않는다. 실측 **46MB**.
- **`hf_cache`(4.7GB)는 여기 없다.** 별도 S3 프리픽스에 있고 부팅이 볼륨으로 직접 받는다.
- **번들은 한 시점의 스냅샷**이다. 기본 `-Ref upstream/dev` 이고, 내 브랜치에 `dev` 로 안 간
  커밋이 있으면 **경고로 알려준다** — 안 그러면 미머지분이 조용히 빠진 채 노드에 올라간다.
- 노드에서 `cat /opt/aitch/BUNDLE_INFO.txt` 하면 **어느 커밋이 떠 있는지** 나온다.

**⚠️ 이미 떠 있는 노드는 새 번들을 스스로 안 받는다.** 부팅 스크립트는 **첫 부팅에 한 번만**
내려받으므로, S3 에 다시 올려도 노드는 옛 코드를 계속 돌린다 — **에러도 안 난다.** 그래서
`-Sync` 가 있다:

```powershell
.\scripts\make_app_bundle.ps1        # 새 번들 업로드
.\scripts\app_stack.ps1 -Sync        # 노드가 다시 받아 전개 + docker compose restart 까지
```

`-Sync` 는 **덮어쓰기(overlay)** 라 **git 에서 지운 파일은 노드에 남는다.** 깨끗한 트리가
필요하면 인스턴스를 교체한다(`terraform apply -replace=aws_instance.app`) — 다만 그러면
`hf_cache` 4.7GB 를 다시 받으므로, 코드 수정에는 `-Sync` 가 맞다.

⚠️ **번들이 없으면 `-Up` 이 거부한다.** 없어도 `apply` 자체는 성공하고 부팅 로그에 ERROR 한 줄이
남을 뿐이라 — *"서버는 떴는데 아무것도 없네"* 를 한참 뒤에 발견하게 된다. 일부러 빈 노드를
띄우려면(쿼터·IAM 스모크) `-AllowEmptyBundle`.

스크립트가 대신 봐 주는 것 5개 — 맨손 `terraform` 으로는 매번 사람이 기억해야 하는 것들이다:

| | |
|---|---|
| **디렉토리 고정** | `$PSScriptRoot` 기준으로 `app-stack` 을 직접 가리키고, 경로 끝이 `app-stack` 이 아니면 **실행을 거부**한다. 어느 폴더에서 치든 GPU 노드는 사정권 밖 |
| **유동 IP 대조** | 지금 내 공인 IP 가 `allowed_cidrs` 에 있는지 본다. 없으면 **배포는 성공하는데 내 화면만 안 열린다** — 경고만 하고 막지는 않는다(`-SkipIpCheck`) |
| **비용을 눈앞에** | `-Up` 은 하루 개산액을 띄우고 `apply` 를 **타이핑**해야 진행한다. `-Status` 는 기동 시각에서 **지금까지 나간 금액**을 계산해 보여준다 |
| **`-Up` 은 plan 을 먼저** | `plan` 이 실패하면 `apply` 로 안 넘어간다 |
| **코드 번들 확인** | 위 절 — 없으면 **거부**한다. 다른 넷은 경고지만 이건 막는다(빈 노드는 에러가 안 나서 늦게 발견된다) |

> `-Yes` 로 확인 절차를 건너뛸 수 있다(스모크 반복용). **평소엔 쓰지 말 것** — 그 확인이 비용을 보는 유일한 자리다.

맨손으로 돌리고 싶으면 `cd infra\app-stack` 후 `terraform init/validate/plan/apply/destroy` 도 그대로 된다. `apply` 가 끝나면 `terraform output next_steps` 가 그다음 할 일을 찍어 준다.

---

## 무엇이 만들어지나

| | 무엇 | 왜 이것인가 (설계 근거) |
|---|---|---|
| **VPC** | 퍼블릭 서브넷 2 (앱 EC2 · GPU 이설 자리) + 프라이빗 2 (RDS 전용) · **NAT 없음** | 프라이빗엔 RDS 만 살고 RDS 는 아웃바운드가 필요 없다 — NAT($32/월)가 할 일이 없다. AZ 2개인 것은 가용성이 아니라 **RDS 서브넷 그룹 요건** |
| **EC2** | `c7i.2xlarge`(8vCPU/16GB) + EIP + gp3 60GB | §7 A1. 산정 기준이 실팹 유량이 아니라 **데모 배속**이다 — 69일을 14분에 압축해 초당 200+ 메시지. EIP 는 §7 B5(재기동마다 IP 가 바뀌는 사고의 앱 노드판) |
| **RDS** | PostgreSQL 단일 · db.t4g.medium · Multi-AZ 없음 · 자동 백업 | §0 원칙 1 — **정본은 PG 하나**(승인 이력·감사·관리선·체크포인터). 잃으면 복구 불가라 앱과 분리. Multi-AZ 는 데모 규모에 과잉 |
| **SG 3종** | app / rds(5432 ← app SG) / llm(8000 ← app SG + 팀 IP) | CIDR 이 아니라 **SG 참조**라 노드를 다시 만들어도 규칙을 고칠 일이 없다 |
| **VPC 엔드포인트** | S3 Gateway (무료) · SSM Interface 3종은 **기본 off** | 앱 노드가 퍼블릭+EIP 인 동안 Interface 엔드포인트는 하는 일 없이 ENI 당 과금만 붙는다(6개 ≈ $60/월). 프라이빗으로 내리는 날 `enable_interface_endpoints=true` |
| **Cognito** | 사용자 풀 + **secret 없는 public client**(USER_PASSWORD_AUTH) | §1 인증 · §7 B4. Hosted UI 는 도메인·HTTPS 를 요구해 "공개 엔드포인트 없음" 모델과 충돌 → SDK 직접 인증 |
| **SSM Parameter** | DSN · Cognito id · 데모 계정 비밀번호(SecureString, 무료) | §7 A3 — 시크릿을 `.env` 에 어떻게 넣나. Secrets Manager 의 무료판 |

**만들지 않는 것**: MSK(`enable_msk`) · ALB(`enable_alb`). 설계에서 철회된 항목이라 **변수만
남겨 두고 `true` 는 apply 를 실패**시킨다 — 미구현을 조용히 넘기면 "켰다고 믿는데 아무 일도
안 일어난" 형태가 되기 때문이다(설계 원칙 5).

---

## ⚠️ 놓치기 쉬운 것

| | |
|---|---|
| **`hf_cache` 4.7GB 는 tar 에 없다** | 임베딩 가중치는 리포에 없고 `s3://aitch-agent-service/hf_cache/` 에 따로 산다. 비어 있어도 **컨테이너는 정상 기동하고 예외도 안 나며 근거 0장 Brief 가 나온다.** 부팅 스크립트가 볼륨 `aitch_hf_cache` 를 채우고 파일 수를 세어 로그에 남기지만, 최종 확인은 스텝 4 의 KB 왕복(`kb_hits != 0`) |
| **부팅이 `compose up` 을 하지 않는다** | 일부러다. 부팅이 알아서 띄우면 기동 순서 사고(§4 ⑤)가 부팅 로그 뒤에 숨는다. 기동은 사람이 스텝 4 에서 |
| **`AGENT_LLM_MAX_MODEL_LEN` 하한 12288** | 8192 로 내리면 recipe 프롬프트(실측 6,327~6,805 + 출력 2,048)가 안 들어가 **전건 폴백**이 된다. 사고 3건이 전부 이 값이었고 vLLM 400 응답에 원인이 안 적힌다(§4 ⑬) |
| **DSN 환경변수가 둘** | `AGENT_PG_DSN` · `DATABASE_URL`. 하나만 주면 나머지가 조용히 localhost 로 붙는다(2026-07-29 실측). 부팅 스크립트가 둘 다 쓴다 |
| **RDS 는 SSL 강제** | `rds.force_ssl=1` 이라 평문 접속이 **연결 단계에서 거부**된다. 붙는 순간 알게 되는 편이 "붙긴 붙는데 평문" 보다 낫다. 연결 문자열 `sslmode` 를 psycopg2·psycopg3 양쪽에서 점검(§7 B2 ⓒ) |
| **`terraform.tfvars` 는 커밋 금지** | IP 가 들어가고 사람마다 다르다. `.gitignore` 등재됨 |

---

## GPU 노드 이설과의 관계

GPU 노드(vLLM)는 지금 **기본 VPC**에 떠 있다. 이 VPC 로 옮기면 앱이 **사설 IP** 로 붙어
`sync_llm_endpoint.ps1` 이 배포 경로에서 사라진다(설계 §4-① · §6 스텝2 부수효과).

- 받아 쓸 값은 `terraform output` 의 `vpc_id` · `app_subnet_id` · `llm_security_group_id`.
  **state 가 다르므로 자동으로 넘어가지 않는다** — tfvars 로 옮겨 적거나 `terraform_remote_state`.
- 이설은 **인스턴스 재생성**이라 ~20분이 든다(모델 가중치가 S3 에서 온다 — 잃는 건 없고 시간만).
- 태그 `Name=aitch-llm-lab` 은 유지한다. `llm_power.ps1` 이 tfstate 가 아니라 태그로 찾는다.
- ⚠️ 그 apply 는 **PM 단독**이다(다른 state key).
