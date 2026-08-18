# B4-1 Context Score — 알람 종합 파이프라인 (멘토 브리핑)

> **한 줄 요약** — 웨이퍼 한 장에서 나온 여러 이상 신호(관리도 위반·플릿 이탈·이상탐지·예측)를
> **하나의 점수(0~100)로 종합**하고, 억제·조립을 거쳐 표준 경보 `fdc.alert`로 발행하는 파이프라인.
> 여기에 관리 기준선을 **자동으로 재산정**하는 정기 리캘리(Step 7)까지 뼈대를 완성했습니다.

---

## 1. 전체 그림

```mermaid
flowchart TD
    RAW["fdc.raw<br/>(센서 스트림)"] --> CONS["spc_consumer<br/>Nelson·TTTM 판정"]
    CONS -->|"6-튜플<br/>(wafer·chamber·ts·violations·tttm·recipe)"| SEAM

    subgraph SEAM["alert_seam — 라이브 배선"]
        direction TB
        S1["① collector.build_joined<br/>3채널 wafer_id 조인"]
        S2["② enrichment<br/>예측에 phase·p95 주입"]
        S3["③ context_score<br/>4축 → 소독 → 할인 → clip"]
        S4["④ int(round)<br/>정수화 단일 지점"]
        S5["⑤ is_crazy<br/>B9 극단 판정"]
        S6["⑥ publisher.process<br/>억제→채번→적재→조립→발행"]
        S1 --> S2 --> S3 --> S4 --> S5 --> S6
    end

    SEAM --> ALERT["fdc.alert<br/>(C·PM 구독 → 승인 워크플로)"]
    SEAM --> DB["spc_violations<br/>(DB 적재)"]

    CONS -.정기 리캘리.-> RECALC["Step 7<br/>관리선 자동 재산정"]
    RECALC -.->|"내부 리로드"| CONS
```

**핵심 원칙**: 점수 **계산**(context_score)과 **발행**(publisher)은 분리된다 — 점수를 한 번 산출하면
publisher는 재계산하지 않고 그대로 운반한다(**passenger**). DB와 경보의 점수가 항상 일치.

---

## 2. 점수는 어떻게 종합되나 (4축 → 합산 → clip)

```mermaid
flowchart LR
    J["joined<br/>이벤트"] --> SPC["score_spc<br/>(Nelson 위반)"]
    J --> TTTM["score_tttm<br/>(플릿 이탈)"]
    J --> AE["score_ae<br/>(이상탐지)"]
    J --> PRED["score_pred<br/>(예측 상단)<br/>※ v0 비활성"]
    SPC --> C["combine<br/>(합산)"]
    TTTM --> C
    AE --> C
    PRED --> C
    C --> D{"과도<br/>C42?"}
    D -->|"예"| DISC["×0.5 할인"]
    D -->|"아니오"| CLIP
    DISC --> CLIP["clip [0,100]"]
    CLIP --> SCORE["context_score<br/>(0~100)"]
```

| 축 | 신호 | 상태 |
|---|---|---|
| `spc` | 관리도(Nelson) 위반 | ✅ 활성 |
| `tttm` | fleet median 대비 이탈 | ✅ 활성 |
| `ae` | AE 이상 점수 | ✅ 활성 |
| `pred` | 예측 C65가 상단(P95) 초과 | ⏳ **Step 6에서 가중치 확정 후 활성** |

> **점화 과도(C42) 할인**: 점화 초기 신호는 신뢰도가 낮아 기여를 절반으로 깎는다.

---

## 3. 두 갈래 경보 (publisher가 나누는 길)

```mermaid
flowchart TD
    P["process()"] --> G{"Phase 0?<br/>(신규 챔버 초기화)"}
    G -->|"예"| SKIP0["억제 — 적재·발행 0"]
    G -->|"아니오"| B{"무엇이 걸렸나?"}
    B -->|"Nelson 위반"| N["채번 → spc_violations INSERT<br/>→ AlertModel 조립 → 발행"]
    B -->|"crazy (B9)"| C["별도 채번 → B9 마커 INSERT<br/>→ 봉투 조립 → 발행"]
    B -->|"위반 0 ∧ crazy 0<br/>(TTTM 단독)"| SKIP["skip"]
```

- **crazy 마커**: `rule_id=B9` · `sensor=C65`(가상) · `severity=CRITICAL` — 예측/이상값이 극단으로 튄 웨이퍼
- 같은 웨이퍼에 Nelson + crazy면 **경보 2건**(합치지 않음) → 하류 grouper가 crazy를 별도 incident로 분리
- **발행 스위치 기본 off** = dry-run: 조립·적재는 하되 Kafka 발행만 막아 라이브 안전

---

## 4. 관리선 자동 재산정 — 정기 리캘리 (Step 7)

> 헌법 1-1이 예외로 허용한 **무이상 정기 리캘리브레이션**을 라이브로 구동. 그동안 관리 기준선은
> 승인 경로로만 바뀌었고, 정기 자동 재산정은 **한 번도 돌지 않았다** — 그 배선을 완성.

```mermaid
flowchart TD
    W["매 wafer"] --> CNT["트리거 카운터 +1<br/>(챔버별 500 텀블링·스태거)"]
    CNT --> FIRE{"임계 도달?"}
    FIRE -->|"아니오"| W
    FIRE -->|"예"| GATE{"무이상 게이팅 3종<br/>NORMAL · PROPOSED없음 · incident없음"}
    GATE -->|"막힘"| WARN["skip<br/>(장기 봉쇄면 WARNING)"]
    GATE -->|"통과"| RECOMP["recompute_group<br/>(최근 조용 wafer로 재산정)"]
    RECOMP --> DEC{"이동 폭?"}
    DEC -->|"상한 내"| AUTO["자동 적용<br/>control_limits 새 버전 + 리로드"]
    DEC -->|"상한 초과"| PROP["PROPOSED 기록<br/>(승인 대기) + shadow 채점"]
    DEC -->|"미미"| NOCHG["변화 없음"]
```

- **자동 적용**(상한 내): 승인 없이 적용 가능 — 헌법 1-1 예외(상한 이내 + `trigger_type='periodic'` 이력)
- **PROPOSED**(상한 초과): 관리선 **안 바꾸고** 기록만 → 엔지니어 승인 후에야 적용 (HITL)
- **Step 7b — shadow 채점**: PROPOSED 건에 *"이 재설정 시 지난 30장 기준 오탐 N% 감소"*를 붙여 승인 근거 제공

---

## 5. 핵심 설계 결정

| 결정 | 이유 |
|---|---|
| **passenger 점수** | 점수는 한 번만 계산·운반만 → DB·alert 값 일치 보장 |
| **Phase 0 억제** | 신규 챔버 초기 구간은 신뢰 불가 → 적재·발행 둘 다 skip |
| **발행 스위치 off (dry-run)** | 배선 완료 후에도 라이브 무영향 (send만 막고 조립·적재는 수행) |
| **int 변환 단일 지점** | 계약(`context_score` int 0~100)을 seam 한 곳에서만 맞춤 |
| **crazy 별도 경보** | 극단값을 Nelson과 섞지 않아 grouper가 분리 가능 |
| **SHAP 독립 채널** | 룰이 SHAP 순위를 안 건드림 · Nelson은 `spc_flags`로 병렬 제공 (헌법 3-3) |
| **정기 리캘리 전용 헬퍼** | 오프셋 커밋·fleet median 붕괴 등 라이브 사고를 구조적으로 방어 |

---

## 6. 검증 현황

```mermaid
flowchart LR
    U["순수 단위<br/>(sqlite·mock)"] --> V["실 Postgres 통합<br/>(채번 SQL·실 스키마)"]
    V --> E["라이브 관통<br/>(트리거→recompute→DB 변경)"]
    E --> OK["전체 798 passed"]
```

- **TDD** (RED→GREEN) — 각 위험 실패 모드를 테스트로 박음 (오프셋 삼킴·재시도 폭주·fleet 붕괴 등)
- **실 DB 라이브 관통**: 조용 wafer를 흘려 정기 리캘리가 **실제로 발동해 `control_limits`를 바꾸는 것** 확인
- **C 계약 정합**: 발행 산출을 소비자(C)의 실제 `AlertModel`로 파싱 검증
- 전체 **agent_b_spc 798 passed** · dev 병합 충돌 0

---

## 7. 현재 상태 · 다음

| 단계 | 상태 |
|---|---|
| B4-1 (collector·오케스트레이터·publisher·seam·E2E) | ✅ 완료 |
| Step 7 (정기 리캘리 트리거·게이팅·리로드·baseline) | ✅ 완료 |
| Step 7b (shadow 채점) | ✅ 완료 |
| **PR → dev** | ✅ 올림 (리뷰 대기) |
| **Step 6 (배점 튜닝·검증·pred 축 활성화)** | ⏳ 다음 단계 (A와 공동) |

> **뼈대는 다 잡혔습니다.** Step 6는 이 위에서 **배점을 실측 데이터로 튜닝**하고 `pred` 축을 켜는
> 검증·고도화 단계입니다.
