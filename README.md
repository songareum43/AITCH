# AITCH (AI + ETCH) 🚀

> **"FDC가 감지하고, SPC/TTTM이 분석하며, AI Agent가 Recipe·실력치·정비 조치안을 근거와 함께 제안하고, 엔지니어의 승인으로 루프가 닫힌다."**

**AITCH(에이치)**는 반도체 **Etch(식각) 공정**의 FDC Trace 데이터를 기반으로 한 **Human-in-the-Loop 능동형 제조 AI 플랫폼**입니다. AI가 단독으로 위험한 제어를 내리는 것이 아니라, 이상의 성격을 판별하고 근거를 수집해 엔지니어의 승인으로 조치까지 연결합니다. 현업의 R2R은 자동으로 돌지만, AITCH는 **설명 가능한 근거(SHAP·RAG) + 승인 게이트**로 감사 추적을 확보하는 것이 차별점입니다.

📄 **마스터 기획서**: `docs/능동형_제조_AI_플랫폼_기획서_v4.5.md` · **팀 온보딩**: `docs/서비스_전체흐름_팀브리핑_v1.md`

---

## 🌟 무엇을 하는가 — 5대 Pipeline + 모델 갱신 루프 3종

**예측(A) → 감지(B) → 분석(C) → 판단(E) → 보정·조치(D)**

1. **Pipeline A · 예측**: wafer 단위 C65(fail bit count) 실시간 예측 (LightGBM + SHAP Top-3) + Autoencoder anomaly/drift score
2. **Pipeline B · 감지**: 챔버 건전성 추적, PM 전후 분포 변화 조기 탐지
3. **Pipeline C · Smart SPC**: Nelson Rules N1~N8 판정 + TTTM(동일 공정 챔버 분포 비교, fleet median) → 단일 경보 채널 `fdc.alert`
4. **Pipeline D · R2R & 보정 Controller**: ① **Recipe R2R**(SHAP+Process KB 튜닝안 → 승인 → 적용 → 검증), ② 실력치 재설정(rolling mean±3σ), ③ wafer HOLD → SCRAP/RELEASE Disposition
5. **Pipeline E · RAG Agent**: 4종 지식베이스 검색 → 옵션 리포트 3종(Recipe/실력치/정비) 병렬 생성 → **Supervisor 4지선다** 판정 → Approval Brief

**모델 갱신 루프 3종**: ⓪ Model R2R — PM Cycle 내 Residual Bias 자동 보정(상한+기록) / ① LightGBM — Cycle 종료 시 sliding window 자동 재학습 + champion-challenger 배포 게이트 / ② Autoencoder — Qual 검증 + 엔지니어 승인 후 재학습

---

## 🏗️ 아키텍처 한눈에

```
[시뮬레이터]  실데이터 리플레이 x 가상 챔버 4대 (장비 1대=4PM) + 시나리오 주입
    |
    | fdc.raw (Kafka) -- A. B 병렬 구독
    +-------------------------+
    v                         v
[A. 추론 파이프라인]        [B. SPC 엔진]
 LightGBM + AE  --------->  Nelson + TTTM + Context Score
                fdc.prediction (drift score 합류)
                              |
                              | fdc.alert (유일 경보 채널)
                              v
                    [Incident 병합 (PM 백엔드)]
                              v
        [C. 통합 Agent -- 리포트 3종 병렬 + Supervisor 4지선다]
                              v
[LangGraph 승인 게이트]  승인 / 수정 / 반려 / 에스컬레이션 (Incident당 동시 pending 1건)
    |
    | fdc.correction (correction_type = limit | recipe)
    +---------------------+----------------------+
    v                     v                      v
 B: 관리 한계 갱신     시뮬레이터: Recipe 반영    정비 + Disposition
                                                 v
                              Qual 검증 -> AE 재학습 + 실력치 재산정
```

Stack: **Kafka**(6 토픽 + fdc.actual 초안) · **PostgreSQL**(17 테이블) · **Qdrant**(RAG, payload 필터) · **LangGraph**(승인 상태머신) · **React + FastAPI**(대시보드) · **MLflow**

---

## 👥 팀 (4인)

| 담당 | 역할 |
|---|---|
| **PM/PO 윤준호** | 시뮬레이터, LangGraph 승인 인프라, Incident 백엔드, React 대시보드, 문서/계약 |
| **팀원 A 김민지** | 추론 파이프라인(LightGBM+AE), Model R2R, CT 2종, Qual 취합 |
| **팀원 B 송아름** | Nelson/TTTM/Context Score, 실력치 엔진(재산정+한계 갱신) |
| **팀원 C 신은비** | RAG KB 5타입(Qdrant 3컬렉션 + PG 이력), 통합 Agent(리포트 3종), Supervisor 판단 로직 |

---

## 📂 저장소 구조

```
├── CLAUDE.md               # 프로젝트 헌법 — 모든 코드 리뷰 기준 (필독)
├── CLAUDE.local.md.example # 개인 설정 템플릿 (복사해서 사용, git 미추적)
├── db/init.sql             # PostgreSQL 스키마 17 테이블
├── docker-compose.yml      # Kafka·PostgreSQL·Qdrant
├── docs/                   # 설계 문서 (아래 문서 지도)
│   └── adr/                # 아키텍처 결정(ADR) + 트러블슈팅(TSR) 기록
├── models/v1/              # 초기 모델 (덮어쓰기 금지 — 버전 디렉토리)
└── src/
    ├── simulator/          # [PM] 리플레이 + 시나리오 주입 + recipe 적용
    ├── agent_a_mlops/      # [A] 추론·Model R2R·CT
    ├── agent_b_spc/        # [B] Nelson·TTTM·실력치 엔진
    └── agent_service/      # [C] 통합 Agent (리포트 3종 + Supervisor)
```

### 문서 지도

| 궁금한 것 | 문서 |
|---|---|
| 전체 설계·근거 | `docs/능동형_제조_AI_플랫폼_기획서_v4.5.md` |
| **PM 사이클 세계관 (단일 소스 🔒)** | `docs/사이클_정의_v1.md` — 시뮬·CT·R2R·실력치·Qual 공유 |
| 모듈 입출력 JSON 계약 | `docs/API_Contract_명세서.md` |
| 컬럼 의미 (C11이 뭐야?) | `docs/데이터_사전_v1.md` |
| DB/네이밍 규칙 | `db/init.sql` + `docs/DB_네이밍_컨벤션_v1.md` |
| 역할과 일정 | `docs/팀_RnR_정의서_v4.md` · `docs/일정_v5_task단위.md` |
| 화면 정의 (S0~S11) | `docs/프론트_화면_정의서_v1.md` |
| 시뮬레이터 스펙 | `docs/시뮬레이터_스펙_v1.md` |
| 파라미터 합의 | `docs/config_파라미터_합의안_v1.md` |

---

## 🚀 시작하기

```bash
# 1. 인프라 기동 (Kafka + PostgreSQL + Qdrant)
docker compose up -d

# 2. 개인 설정 (선택)
cp CLAUDE.local.md.example CLAUDE.local.md

# 3. 각자 파트 개발 — API Contract의 JSON만 믿고 병렬 개발
#    (통합 전에는 더미 .json으로 개발 가능)
```

## 🔀 협업 규칙 (요약 — 전문은 CLAUDE.md)

- **브랜치**: `feat/* → PR(1인 리뷰+CI) → dev → 릴리스 PR(전원 승인) → main`. main·dev 직접 push 금지
- **절대 규칙**: Recipe·실력치·정비·Disposition은 승인 필수 (예외: 정기 리캘리브레이션·Model R2R — 상한 내+기록 자동) / 데이터 누수 금지(C65 feature 사용 금지, Wafer ID 그룹 분할) / `fdc.alert` 단일 경보 채널 / 센서는 C코드 그대로(`C11`) / `sim_events` 조회 금지(답안지)
- **30분 이상 디버깅 → `docs/adr/`에 TSR 작성** · 실수 발견 → CLAUDE.md 7장에 한 줄 추가

## 🤖 AI 자동 리뷰 & SDD

모든 PR은 CodeRabbit + Claude가 CLAUDE.md(헌법)를 기준으로 자동 리뷰합니다. 헌법 1장(불변 원칙) 위반은 즉시 차단됩니다. 여기에 더해 **pytest 유닛 게이트**(`.github/workflows/tests.yml`)가 임포트·로직 회귀를 차단합니다 (실 인프라 필요 테스트는 로컬/Level 2 — 2026-07-21 신설).

---

*SK hynix · M&T Data Science · ASAC DE 2기 · 발표 2026-08-13 (일정 v5) · 문서 기준 v4.5*
