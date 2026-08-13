# infra — AWS 스택 지도

> **쉬운 말 요약**: 우리는 AWS 에 **서로 다른 두 덩어리**를 띄운다. 하나는 LLM 이 도는 GPU 서버,
> 하나는 나머지 앱 전부가 도는 서버다. 둘은 **장부(state)도 폴더도 다르고, 누르는 사람도 다르다** —
> 섞으면 한쪽을 지우려다 다른 쪽까지 지운다. 이 문서는 *"지금 뭘 하려는데 어느 명령이지"* 를
> 한 장으로 찾는 자리다.

---

## 두 스택

| | `infra/llm-stack/` 🆕 | `infra/app-stack/` |
|---|---|---|
| **무엇** | GPU EC2 + vLLM (LLM 서빙) | 앱 전부 (EC2 1대에 docker compose) + RDS + VPC |
| **state key** | `tfstate/llm-stack.tfstate` | `tfstate/app-stack.tfstate` |
| **applier** | **C 단독** | **C 단독** |
| **상태** | 🆕 **작성 완료 · 미 apply** (구 스택이 아직 운영본) | 작성 완료 · 미 apply |
| **운전대** | `scripts/llm_stack.ps1` | `scripts/app_stack.ps1` |
| **비용 성격** | 껐다 켜는 물건 (GPU 시간당 비쌈) | **띄워두면 계속** 나감 (특히 RDS) |
| **끄면 잃는 것** | 없음 — 가중치가 S3 에서 복원된다 | `-Down` 이면 **RDS 내용**(최종 스냅샷은 남음) |
| **상세** | [llm-stack/README.md](llm-stack/README.md) | [app-stack/README.md](app-stack/README.md) |

🔴 **왜 나눠 뒀나** — S3 백엔드에 잠금이 없어서 **같은 장부를 두 사람이 동시에 만지면 갈라진다.**
그래서 규칙을 사람이 아니라 **state key 단위**로 걸었다(PR #155). key 가 다르면 교차 위험 자체가
없고, 폴더가 다르므로 `destroy` 오폭도 **구조로** 막힌다 — 합쳐 뒀다면 앱 스택을 지우는 명령이
리허설용 vLLM 노드까지 사정권에 넣었을 것이고, 그 노드는 재생성에 **~20분** 걸린다.
규칙 원문 = `src/agent_service/infra/llm-ec2-experiment/backend.tf` 머리말.

### ⚠️ 폴더가 둘로 갈려 있다 — 과도기다

앱 스택은 **레포 루트 `infra/`** 로 옮겼다(2026-08-09). RDS 에 승인 이력·감사 같은 **정본**이
들어가고 VPC·EC2 에 전 파트 서비스가 뜨는데, 그게 한 사람 디렉토리(`src/agent_service/`) 밑에
있으면 **소유 라벨이 실제와 어긋나기** 때문이다 (헌법 3-1 이 7/31 에 `src/gateway/`·`frontend/`·
`db/` 를 표에 등재한 것과 같은 사유 — *"미등재라 소유가 불명했다"*).

GPU 스택(`llm-ec2-experiment`)은 **아직 옮기지 않았다.** 그쪽은 C 의 실험 도구로 시작한 것이
맞고(임베딩 벤치·LLM 3종 비교), 지금 리허설이 매일 쓰는 중이며, 경로가 `.env.example`·
`params.yaml`·`deploy.yaml`·`naming.yaml`·`config.py` 등 **~15곳**에 물려 있고 자체 스크립트가
*"4단계 상위"* 로 레포 루트를 역산한다(`make_bundle.sh:13`) — 깊이가 바뀌면 깨진다.
**시연이 끝나면 여기로 합친다.**

📌 **헌법 3-1 에 `infra/` 행이 아직 없다 — PM 승인 대기 중이다.** 승인 전까지 소유는
*"작성·운용 C / 자원은 팀 공용이라 PM 리뷰 필수"* 로 운용한다.

---

## 명령 한 장 — 전부 **레포 루트에서** 친다

### 앱 스택 — `scripts\app_stack.ps1`

| 명령 | 무엇 | 상태를 바꾸나 | 비용 |
|---|---|---|---|
| `-Plan` | init + validate + plan | ❌ 안 바꿈 | 0 |
| `-Up` | 생성 (apply) | ✅ | 🔴 **여기서부터 과금** |
| `-Off` | EC2·RDS **정지** (데이터 보존) | ✅ | 스토리지만 ~$8/월 |
| `-On` | 다시 켬 + **`compose up -d` 까지** | ✅ | ~$14/일 |
| `-Sync` | 새 코드 번들만 노드에 내려받기 + **restart** | ✅(노드) | 변화 없음 |
| `-Status` | 뭐가 떠 있나 · 전원 · 지금까지 얼마 | ❌ | — |
| `-Down` | 삭제 (destroy) | ✅ | 0 으로 복귀 |
| `-Ssm` | 노드 접속 (SSH 대신) | ❌ | — |
| `-Log` | 부팅 로그 실시간 | ❌ | — |

보조 스위치: `-Yes`(확인 생략) · `-SkipIpCheck` · `-AllowEmptyBundle` · `-SkipCompose`

### 코드 배송 — `scripts\make_app_bundle.ps1`

| 명령 | 무엇 |
|---|---|
| `-DryRun` | 번들만 만들어 보고 **업로드 안 함** (뭐가 실릴지 확인) |
| (없음) | 만들어서 S3 업로드 |
| `-Ref <브랜치>` | 기본 `upstream/dev`. 내 브랜치를 말려면 `-Ref HEAD` |

### GPU 노드 — `scripts\llm_stack.ps1`

| 명령 | 무엇 | 남는 비용 |
|---|---|---|
| `-Plan` | validate + plan | 0 |
| `-Up` | 생성 (서빙까지 ~20분) | 🔴 ~$1.86/h |
| `-Off` / `-On` | 정지 / 재개 (**사설 IP 유지 → `.env` 수정 불요**) | ~$18/월 (EBS) |
| `-Status` | 전원 · IP · 서빙 프로브 · 지금까지 얼마 | — |
| `-Down` | 삭제 (가중치는 S3 → 잃는 것 없음) | 0 |
| `-Ssm` / `-Log` | 접속 / 부팅 로그 | — |

> 🔴 **구 스택 `scripts/llm_power.ps1` + `src/agent_service/infra/llm-ec2-experiment/` 가
> 아직 살아 있고, 지금 도는 GPU 는 그쪽 것**이다. 이설 전까지 둘을 섞지 말 것 —
> 상세·순서는 [llm-stack/README.md](llm-stack/README.md).

---

## 시나리오 → 명령

| 하려는 것 | 명령 |
|---|---|
| **앱을 처음부터 띄운다** | `app_stack -Plan` → `make_app_bundle` → `app_stack -Up` → `-Log` → `-Ssm`(시딩·기동) |
| **앱을 잠깐 끈다** (하룻밤~이틀) | `app_stack -Off` |
| **앱을 다시 켠다** | `app_stack -On` |
| **앱을 완전히 정리한다** | `app_stack -Down` |
| **코드만 바꿨다** | `make_app_bundle` → `app_stack -Sync` |
| **인프라 설정을 바꿨다** | `terraform.tfvars` 수정 → `app_stack -Plan` → `-Up` |
| **LLM 을 켠다/끈다** | 이설 전: `llm_power -On`/`-Off` · **이설 후: `llm_stack -On`/`-Off`** |
| **지금 얼마 나가고 있나** | `app_stack -Status` · `llm_stack -Status`(+ 이설 전이면 `llm_power -Status`) |
| **뭔가 안 돈다** | `app_stack -Log`(부팅) · `-Ssm`(들어가기) |

⚠️ **`-Off` 와 `-Down` 을 고르는 기준은 비용이 아니라 「복구 비용」이다.** `-Off` 는 데이터가 살아
있어 몇 분이면 돌아오지만, `-Down` 은 RDS 내용이 사라져 **다음에 DB·KB 시딩을 처음부터 다시**
해야 한다. 며칠 공백이 아니면 `-Off`.

---

## 명령이 도는 곳이 둘이다

| | 어디서 | 무엇 |
|---|---|---|
| 🖥️ **내 노트북** (PowerShell) | 여기 | `app_stack.ps1` · `llm_stack.ps1` · `make_app_bundle.ps1` (+ 구 `llm_power.ps1`) |
| ☁️ **EC2 노드 안** (Linux) | `-Ssm` 으로 들어간 뒤 | `docker compose` · `aitch-seed-db` — **앱은 여기서 돈다** |

☁️ 쪽에 들어가면 **첫 줄은 `sudo su - ec2-user`** 다. SSM 은 `ssm-user` 로 붙는데 그 계정은
docker 그룹도 `/opt/aitch` 소유자도 아니라, 바로 치면 permission denied 가 난다.

---

## 설계 근거는 어디에

| 무엇 | 어디 |
|---|---|
| 구성 확정·실행 순서·레드팀 | [`docs/인프라_설계_확정_2026-08-06.md`](../docs/인프라_설계_확정_2026-08-06.md) (정본) |
| 검토 이력·3-Tier 로드맵·실팹 층 | [`docs/AWS_인프라_설계_v1_2026-08-06.md`](../docs/AWS_인프라_설계_v1_2026-08-06.md) |
| applier 규칙 원문 | [`backend.tf`](../src/agent_service/infra/llm-ec2-experiment/backend.tf) 머리말 |
