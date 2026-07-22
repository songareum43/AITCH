
# 조사 노트 — `fdc.raw` 파티션 키로 인한 웨이퍼 순서 역전 (D0-2 라이브 검증 중 발견)

| 항목 | 내용 |
|---|---|
| **발견 시점** | 2026-07-21 — D0-2(fdc.raw 컨슈머) 라이브 배선 후 시뮬레이터 실데이터 관통 검증 중 |
| **발견자** | 송아름(B) |
| **성격** | 발견 + **PM 소유 코드(`src/simulator/`) 변경 요청** — B 코드로는 해결 불가 |
| **영향 범위** | B(Nelson 판정), A(`agent_a_mlops`도 `fdc.raw` 구독 — 순서 가정 점검 필요) |
| **상태** | ✅ **해결됨 (2026-07-22)** — PM이 `key=chamber_id`로 반영(upstream/dev PR #32). 제안(§5)이 그대로 실현. |

> ⚠️ 이 노트는 B 소유 영역(`src/agent_b_spc/notes/`) 기록이다. 정식 팀 TSR(`docs/adr/`)
> 승격 여부·자리는 PM이 정한다 (헌법 3-1 `docs/` PM 소유 vs 8장 TSR 1인 머지 예외의
> 해석이 걸려 있고, 내용 자체가 PM 소유 컴포넌트 변경 요청이라 어차피 PM 경유).

---

## 1. 증상

시뮬레이터 실데이터로 D0-2 컨슈머를 관통시키자 Nelson 엔진이 정상 웨이퍼를
**"timestamp 역전 — 드롭"** 으로 대량 폐기했다 (80웨이퍼 중 최대 52개, 65%).

Nelson의 드롭 자체는 **올바른 동작**이다 — SPC는 시간순 계약이라 과거 timestamp 점을
버린다(`nelson_engine.feed`, "엄격히 과거(dt < last_dt)인 점만 드롭"). 문제는 **입력이
시간순으로 도착하지 않는다**는 것.

## 2. 근본 원인 — Kafka 파티션 키 (데이터 품질 무관, 구조 문제)

시뮬레이터가 `fdc.raw`를 **`wafer_id`를 파티션 키로** 발행한다:

```
# src/simulator/kafka_producer.py:149
producer.produce(topic=TOPIC_RAW, key=wafer_id.encode("utf-8"), value=...)
```

- Kafka는 **같은 키 → 같은 파티션 → 순서 보장 / 다른 키 → 파티션 간 순서 보장 없음**.
- `wafer_id`는 웨이퍼마다 고유 → **같은 챔버의 연속 웨이퍼가 서로 다른 파티션으로 흩어진다**
  (현재 브로커 `KAFKA_NUM_PARTITIONS=3`).
- 컨슈머가 여러 파티션을 훑을 때 챔버 내 웨이퍼 순서가 뒤집힘 → 뒤늦게 도착한 과거
  웨이퍼가 Nelson에서 드롭.
- **실데이터로 바뀌어도 키가 `wafer_id`인 한 흩어짐은 동일하다** (파티션 배정은 키 해시,
  데이터 진위와 무관).

측정 시 실제로 한 챔버의 웨이퍼들이 파티션 [0,1,2]에 전부 분산됨을 확인.

## 3. 실측 — 소비 방식별 드롭률 (같은 데이터·같은 `wafer_id` 키)

| 시나리오 | 파티션 키 | 드롭률 | flush 수 (웨이퍼 80) |
|---|---|---|---|
| backlog 몰아소비 | `wafer_id` (현행) | **65%** | 142 (웨이퍼 쪼개짐) |
| **실시간 lag≈0 소비** | `wafer_id` (현행) | **0%** | **80 (정확 일치)** |
| backlog 몰아소비 | `chamber_id` (제안) | **0%** | 80 |

- 데이터·키 동일, **소비 방식만** 바꿔 대조 → "몰아서 vs 실시간"이 변수임을 격리.
- 실시간 저지연이면 웨이퍼 A가 다 소비된 뒤 B가 생산돼 뒤섞일 backlog가 없어 → 0%.
- `chamber_id` 키는 **lag과 무관하게** 항상 0% (한 챔버 = 한 파티션 = 순서 보장).

## 4. 언제 재현되나 (backlog가 생기는 모든 경로)

실시간 정상운전에선 안 보이지만 **가려진 것이지 사라진 것이 아니다.** backlog가 생기면 복귀:

1. **컨슈머 재시작** — D0-2의 M1(flush 후 커밋, at-least-once)이 미커밋 웨이퍼를
   재전달 → **재시작마다 backlog 확정 발생**.
2. 리밸런스 · 다운타임 복구 · 처리 지연 catch-up.
3. **데모(8/13) 시나리오 빠른 replay** — 빨리감기 = backlog. 스펙 §10도 "빠른 replay면
   idle tail 미발동" 경고. **실시간 페이스면 안전, 빨리감기면 65%** 로 갈림.

## 5. 제안 — 파티션 키 `wafer_id` → `chamber_id`

- 한 챔버의 모든 웨이퍼가 같은 파티션 → 챔버 내 순서 보장 → **lag 무관 0% 드롭**.
- 도메인 정합: Incident도 `chamber_id` 단위 그룹핑(헌법 1-4)이라 키 축과 일치.
- 병렬성 손해 거의 없음: 챔버 4개 → 파티션 3개에 분산(1개 파티션이 챔버 2개 담당).
- 변경 지점: `kafka_producer.py`의 `key=wafer_id` → `key=chamber_id` (2군데: :133 Qual,
  :149 본 발행). **`src/simulator/`는 PM 소유(헌법 3-1) → PM 작업.**

## 6. B쪽 후속 (파티션 키 확정 후)

- 키가 `chamber_id`로 확정되면 D0-2 커밋(`65d27be`)의 docstring 중 M1/B7-1 서술
  ("`fdc.raw`는 wafer_id 키 파티셔닝이라 per-partition offset 관리 필요") **전제가 바뀌므로
  갱신**. `chamber_id` 키면 챔버=파티션이라 offset 관리가 훨씬 단순해짐.
- A와 `fdc.raw` 순서 가정 교차 점검 (수요일 A sync 안건에 추가 후보).

## 7. 재현 방법 (검증 스크립트)

임시 검증 스크립트는 scratchpad에 있었음(세션 종료 시 소멸). 재현 골자:

1. B3-2 시딩(`python -m src.agent_b_spc.seed_control_limits`) → control_limits 180행/4챔버.
2. 시뮬레이터 발행: `python -m src.simulator.kafka_producer --chambers 4 --limit 80 --delay 0.05`.
3. **backlog 소비** — 발행 후 컨슈머를 earliest로 몰아 소비 → 드롭 65%.
4. **실시간 소비** — fresh 토픽(3파티션) 선생성 → 컨슈머 earliest 기동 → 원 발행 간격대로
   페이싱 재발행(동시 소비) → 드롭 0%.
5. **키 대조** — 4의 재발행 키를 `chamber_id`로 바꾸면 backlog 소비에도 드롭 0%.

드롭 집계 = `nelson_engine` 로거의 "역전" WARNING을 wafer_id 단위로 수집.
