# B4\-1 Step 5 — publisher 억제·조립·발행·적재 · 스펙·플랜

| 항목 | 내용 |
| --- | --- |
| **태스크** | `publisher.py` 내 **생성억제(get\_phase) → fdc.alert 조립·발행 → spc\_violations 적재** \+ 실 Kafka producer 배선(consumer 소유·주입) \+ `mock_alert_publisher` 컷오버 조율 |
| **성격** | 경량 스펙·플랜(합본). **B 소유 슬라이스** — Step4 orchestrator/combine 산출물(`joined`·`context_score`)을 소비하는 집행 계층 |
| **경계 밖** | context\_score **산식**(Step4 orchestrator) · crazy **판정 코어**(5b, 구현·테스트 완료) · HOLD/`wafer_dispositions`/승인(downstream\=오케스트레이터) · Agent **게이트**(C `pipeline.gate_open`) · Incident **병합**(PM) |
| **전제** | collector가 `joined`·`context_score`(int) 산출 후 publisher 호출(seam). `get_phase`(B6\-3 provisional Phase 0\~2 상태머신) 존재. `alert.py` 계약(AlertModel) 고정. alert\_id 채번\=B(6\-4). fdc.alert 단일 채널(1\-2) |
| **참조** | `_carryover_Step5_반영대상.md` · `B4-1_Step4_공통_orchestrator_combine_스펙플랜`(부록 B, 중복 금지) · `B4-1_Step5b_B9_crazy_wafer_스펙플랜` · Context\_Score\_알람\_게이트\_설계\_v1 · 기획서 v4.5 · `alert.py`(AlertModel 계약) · `recalc_writer.py`(SEQ 채번 선례) · db/init.sql(spc\_violations·incident\_alerts) |
| **작성** | 팀원 B(송아름) · 2026\-07\-27 · 상태: 초안 |

* * *

## 0\. 배경

Step 5 \= 감지·판정이 끝난 뒤 **알람을 실제로 내보내는 집행 계층**. 4개 동작: **억제**(생성 자체를 줄임) → **조립**(AlertModel) → **발행**(fdc.alert) → **적재**(spc\_violations). context\_score는 Step4에서 이미 계산돼 주입되므로, Step5는 그 값을 **싣고 나르는 운반 계층**이지 점수를 다시 계산하지 않는다.

**알람 모델 재확인(스텝5 설계 고정)**\:

- **알람 트리거 \= Nelson 위반(or crazy)**. fdc.alert는 **전 건 발행**(감사·기계 소비 채널, 사람을 직접 깨우지 않음).
- **context\_score는 하류 Agent 게이트(≥31)를 여는 값**이지, 알람 발행 여부를 정하지 않는다. 알람은 위반이면 나가고, 점수는 그 위에 실려 하류(C)가 LLM 가동을 결정한다.
- **피로 저감 3층** \= 생성억제(Phase 0·Step5) \+ 호출게이트(≥31·하류 C) \+ Incident 병합(PM). **Step5가 맡는 층 \= 생성억제 \+ 발행**.

* * *

## 1\. 스코프

**포함(이번)**\: ① 생성억제(Phase 0) · ② AlertModel 조립 · ③ fdc.alert 발행(실 producer 배선) · ④ spc\_violations 적재 · ⑤ alert\_id 채번 · ⑥ **5b emit 배선 훅**(`build_crazy_violation`/`publish_crazy_alert` 자리 — 코어는 구현됨, 발행 경로만 공유).

**제외**\: context\_score 산식(Step4) · crazy 판정 코어(5b 완료) · HOLD/승인(downstream) · Agent 게이트(C).

* * *

## 2\. 확정 결정 (D1\~D6 · 구현 앵커)

### D1. 생성억제 — Phase 0 (skip both)

- `get_phase(chamber)`로 현재 Phase 확인. **Phase 0(baseline 미확립) → 적재·발행 둘 다 skip**. baseline 없는 그룹의 알람은 의미가 없어 **기록도 안 쌓는다**(설계 "생성억제" 층).
- **관측**\: per\-chamber **억제 카운터** 증분 \+ **Phase 0→1 전환 시 요약 로그 1건**(챔버·억제 누적건수). **wafer마다 로그는 DEBUG로만**(주기적 heartbeat INFO 없음 — 스팸 금지, 6\-1).
- Phase 1 이후는 정상 조립·발행 경로 진입.

### D2. severity·발행 조건

- **severity \= Nelson 위반 per\-violation 값 그대로 운반**. Step5는 severity를 **계산하지 않는다**(N1\=CRITICAL, N2\~N8\=WARNING은 detection이 이미 부여). severity는 2\-1 변경금지 필드 → 그대로 채움.
- **TTTM \= 별도 채널**(score 축·`tttm_comparisons` 적재는 consumer `_persist_tttm`이 매 wafer 담당). TTTM은 알람 **트리거가 아님**.
- **발행 조건**\: **Nelson 위반 ∪ crazy → 발행**. 위반 없음·**TTTM 단독 → 발행 skip**(TTTM은 이미 tttm\_comparisons에 적재됨, fdc.alert만 안 나감). 기획서 v4.5(Rule 위반 즉시 L3→L4) 정합.

### D3. context\_score 운반 (passenger)

- publisher는 orchestrator를 **호출하지 않는다**. **주입된 int `context_score`를 인자로 받아** ⓐ `AlertModel.context_score`에 첨부(계약 필드), ⓑ `spc_violations.context_score`에 적재.
- publisher 안에 **게이트/재계산/severity 판단 로직 없음** — 값 운반만(승객 태우는 운반차). 게이트는 하류 C(`pipeline.gate_open` \= `context_score >= 31`)가 담당.

### D4. alert\_id 채번

- 포맷 `ALERT-<YYYYMMDD>-<CHAMBER>-<SEQ>`, **SEQ\=4자리 제로패딩(`:04d`)**. SEQ 값 \= `spc_violations`의 **(날짜, 챔버) 내 max\+1** — `recalc_writer._NEXT_SEQ` 선례 재사용(재시작\-안전). **주의**\: `_NEXT_SEQ`는 무패딩 int(`LIM-...-7`) 반환이라 **`:04d` 패딩 어댑터** 필요(계약 포맷 `-\d{4}` 충족).
- **alert\_id는 spc\_violations에서 NOT UNIQUE(설계 의도)** — **1 알람 \= N 위반 행**이 같은 alert\_id 공유. 단일 consumer(단일 스레드)라 채번 경합 없음.
- **멱등성은 하류 `incident_alerts.alert_id`(UNIQUE)가 담당** — Step5는 채번·발행까지, 중복 방지는 downstream.
- **\[확장 주의 · TODO\]** 위 무경합 전제는 **단일 스레드** 한정. **챔버 정렬 파티셔닝**(파티션 키\=chamber\_id → 한 챔버\=한 컨슈머)이면 확장해도 무경합이나, **챔버\-비정렬 스케일링**(wafer 라운드로빈 등)으로 같은 (날짜,챔버)를 2\+ 컨슈머가 동시 처리하면 `max+1` 경합. **실패 형태가 고약**\: `spc_violations.alert_id`는 비유니크라 중복 채번돼도 **IntegrityError 없이 조용히 두 번 적재** → 하류 `incident_alerts`(UNIQUE)가 2번째 거부 → **알람 유실**(`recalc_writer`의 IntegrityError 재시도 안전망은 `correction_id` UNIQUE 제약에 의존 → 여기선 유니크 없어 미작동). **수정 방향**\: alert\_id 포맷은 **하류 파서 규약**(mock `ALERT_ID_RE`·PM incident\_grouper의 SEQ 파싱)이라 순수 UUID는 그 파서 호환을 깸(단, C `alert.py`의 alert\_id엔 pattern 없어 **C 스키마 자체는 UUID도 통과** — "C 파싱 위반"은 아님) → UUID 대신 **(date,chamber)별 DB 시퀀스/원자적 `INSERT...RETURNING`으로 포맷 유지** 리팩토링. → 채번 함수 위 TODO 주석 \+ §8 후속.

### D5. producer 배선 \+ mock 대체

- **producer 소유 \= consumer**. `spc_consumer`가 `KafkaProducer`를 생성·소유하고 **publisher에 주입**. publisher는 받은 producer로 **send만** 한다(생명주기·graceful shutdown \= 6\-2를 consumer 한 곳에서 관리, publisher는 passenger 유지).
- **config \= params.yaml**\: 브로커 주소·`acks`·직렬화(AlertModel→JSON bytes). **토픽명 `fdc.alert`는 2\-1 계약 필드 → 상수/config 고정**. 직렬화는 mock이 쓰는 형태 그대로 맞춰 구독자(C·PM) 파싱 무중단.
- **실 배선은 config 스위치 off 기본**(`spc.publish.enabled: false` 류) — 코드는 넣되 라이브 전환은 스위치로. **mock(`src/simulator/mock_alert_publisher.py`, PM/PO 소유) 컷오버 시점 \= PM 조율 항목**. (mock 자체 계획: "B4\-1 완료 시 영구 오프, 코드 정리 W5" — B가 임의 제거 금지, 이중 발행 방지.)

### D6. 예외 격리 \+ 실패 카운터

- **격리 경계 \= collector 호출 try(꼬리 보전)**. `spc_consumer._process_wafer`의 collector 호출(:452)엔 개별 try가 없다(엔진 feed :425·:429는 개별 격리됨과 대조). **consumer 자체는 outer `_flush` try(:393)로 이미 생존**하나, collector 예외가 그리로 전파되면 **직후 `_persist_tttm`(:453) 스킵 \+ 배치 offset 미커밋 → 대량 리플레이**(carryover 1\-1). 대응: collector 호출을 wafer 1장 단위 try로 감싸 **alert 실패가 기록(`_persist_tttm`)·커밋 꼬리를 못 건드리게** 한다. (참고: 같은 꼬리의 `_drive_provisional`(:438)도 개별 격리 없음 — 별건이나 동일 원칙 적용 권장.)
- **트레이드오프 원칙**(carryover 1\-1): **"SPC 기록·커밋 \= must / alert \= best\-effort \+ 실패 카운터."** 격리로 예외를 삼키는 대신 **per\-chamber 실패 카운터 \+ ERROR 로그 1건**(wafer·chamber·예외 요약)으로 관측.
- **기록 보전**\: **spc\_violations INSERT를 fdc.alert 발행보다 먼저·독립 try**(5b와 맞물림) → 발행이 격리돼 실패해도 **기록은 남는다**("전 건 기록" 원칙 유지).

* * *

## 3\. 구현 흐름 (5단계 순서)

| 단계 | 내용 | 산출 | 라이브 영향 |
| --- | --- | --- | --- |
| **A. 골격** | publisher 진입점·시그니처 확정(`joined`·`context_score` 수신). 억제/조립/발행/적재 4함수 분리 뼈대 | 함수 경계 | 없음(순수) |
| **B. 조립·억제** | D1 생성억제(get\_phase·카운터) \+ D2 발행조건 \+ AlertModel 조립(§5) \+ D3 context\_score 첨부 \+ D4 alert\_id 채번 | dry\-run 조립 | 없음(발행 off) |
| **C. 라이브 배선** | D5 producer(consumer 소유·주입) \+ D6 격리(wafer try·실패 카운터) \+ INSERT 발행前 독립 try. **스위치 off 기본** | 배선 완료 | 스위치 on 시 |
| **D. 5b emit 훅** | 구현된 crazy 코어(`is_crazy`)를 이 발행 경로에 연결 — `build_crazy_violation`/`publish_crazy_alert`가 §5 조립·§C 발행 재사용. **PM\-4(마커↔1급필드)·C(스키마) 회신 후** | 5b 발행 | PM/C 회신 후 |
| **E. 검증** | 단위 테스트(§6) → 자체리뷰 → 서브에이전트 코드대조 → mock 대비 페이로드 정합 | 테스트 green | — |

> **스위치 OFF 시맨틱(D5)**\: `spc.publish.enabled=false` → **Kafka `send()`만 스킵**, AlertModel 조립 \+ `spc_violations` INSERT는 **정상 수행(dry\-run)**. D6 "기록\=must / 발행\=best\-effort"와 일치 → mock 컷오버 전 DB 검증 가능. **D1 Phase 0 억제와 직교**\: Phase 0\=억제 축(적재·발행 둘 다 skip) / 스위치\=producer 라이브 여부 축(발행만 skip). 두 축을 혼동 금지.

> 원칙: **A·B는 라이브 무영향(순수/발행 off)** 으로 먼저 완결 → C에서 스위치·격리 붙이고 → D는 외부 회신 대기 seam. **라이브 전환(스위치 on·mock off)은 C 완료 \+ PM 컷오버 합의 후.**

* * *

## 4\. 라이브 전 사전수정 (carryover 반영)

> A 라이브리뷰(`구조객체화_개정안_v1`) 중 **Step 5 몫**. Step 4 몫(1\-2②·3\-2·2\-4)은 Step4 스펙 부록 B에 반영 완료 — **여기서 중복 금지**.

| \# | 항목 | 파일 | 소유 | 조치 | 우선 |
| --- | --- | --- | --- | --- | --- |
| **1\-1** | collector 호출 예외 미격리 → 체인 예외 시 `_persist_tttm` 스킵 \+ offset 커밋 실패(대량 리플레이) | `spc_consumer._process_wafer` :452 | B | nelson/tttm feed와 동일 개별 try/except 격리(\=D6). 트레이드오프 "기록·커밋\=must / alert\=best\-effort\+실패 카운터". 라이브 검증: :452만 미격리 확인 | **P1** |
| **INSERT격리** | publisher `spc_violations` INSERT가 fdc.alert 발행과 한 묶음이면, 발행 前 예외 시 "전 건 기록" 위반(기록 유실) | `publisher.py`(신규) | B | **INSERT를 발행보다 먼저·독립 try** → "발행 실패해도 기록은 남음"(\=D6 세트, 5b와 맞물림) | **P1** |
| **2\-1** | 예측 도착 vs 조인 타이밍 레이스(조인이 예측보다 먼저일 수 있음) | 아키텍처(A 발행 \+ B `_flush`) | 공동 | **가설·확정결함 아님**. ⓐ collector 예측 hit/miss 카운터부터 달고 리허설 실측 → 결정(measure\-first). ⓑ 유예재시도·ⓒ A 조기발행은 실측 후 | P2 |
| **3\-3** | collector 예측 결측 INFO가 2\-1 레이스와 겹치면 wafer마다 출력 | `collector.py` :95 | B | 2\-1ⓐ 카운터와 세트로 **N건당 1회 요약 or DEBUG 강등** | P3 |

**원칙(A 리뷰 §5)**\: 축 total function 계약 \+ **1\-1 격리를 orchestrator·publisher에도 동일 적용**(LLM/IO 실패가 SPC 기록을 죽이지 않게).

**대상 아님(참고)**\: A 소유 1\-2①·1\-3·2\-3(A 자체 반영) · 통보만 2\-2(config 먼저, 코드 유지) · 문서만 3\-1·3\-4.

* * *

## 5\. AlertModel 조립 상세 (계약 정합)

`alert.py` 필수 필드 기준. **변경금지 필드(2\-1)**\: wafer\_id·chamber\_id·rule\_id·severity·context\_score (**wafer\_id·rule\_id·severity는 하위 객체 위치** — prediction\_context / violations\[\]).

- **AlertModel 최상위 필수**\: `alert_id`(D4) · `timestamp`(**필수·default 없음** — wafer t0 `ts`(joined) 사용, `now()` 아님) · `chamber_id`(패턴 `SIM_CH_1~4`) · `violations` · `tttm` · `context_score` · `prediction_context`. (`suspect_window`·`trigger_signal`\=Optional.) **top\-level에 `wafer_id` 없음** — 넣으면 `extra="ignore"`로 조용히 삭제되니 주의.
- `violations`\: **min\_length\=1**(1건 이상). 각 Violation \= rule\_id·sensor(C코드 validator)·`window`(**필수** transient/settled)·severity·description·current\_value·`limit_version`·control\_limit\_upper/lower. → detection 산출을 그대로 매핑.
- `tttm`\: **계약상 필수** — 하위 필수 필드 **5개**(전부 default 없음): `reference`·`score`·`top_gap_sensor`·`gap_pct`·`reference_suspect`. `tttm_obj` 있으면 그대로 매핑, **None이면 중립 Tttm 스텁을 5필드 전부 채워** 조립: `reference="fleet_median"`·`score=0.0`·`top_gap_sensor=""`·`gap_pct=0.0`·`reference_suspect=False`. **일부만 채우면 ValidationError로 그 웨이퍼 알람이 통째 유실**되므로 5필드 필수. `top_gap_sensor`엔 C코드 validator 없음(`""`/`"N/A"` 통과). 이는 TTTM "판정"이 아니라 **필드 충족**용(발행조건 D2와 무관 — TTTM 단독은 애초 발행 skip).
- `context_score`\: **int 0\~100**(D3 주입값 그대로).
- `prediction_context`\: **`wafer_id`**·predicted\_c65·shap\_top3 필수(\+ 5b에서 `anomaly_score` additive 발행). ← **wafer\_id는 여기 위치**(최상위 아님).
- `suspect_window`\: **Optional** — Nelson 위반이 있을 때만 조립(TTTM 단독·crazy-only는 None/생략). 하위 = `start_wafer`·`end_wafer`·`basis`·**`member_wafers`**(2026-07-28 C 요청 채택, 아래 §5-1). C 계약 `SuspectWindow.member_wafers: Optional[list[str]] = None`(C 선반영) — 없으면 C가 `endpoints_only` 폴백.

### 5\-1. `suspect_window.member_wafers` 조립 (C 요청 채택 · 구현 레시피)

> **배경**\: 구간 끝점(start·end)만으론 사이를 못 채움(번호 결손율 62.4% — 존재하지 않는 wafer 나열됨). **중심 wafer 목록**을 실어 C가 wafer별 개별 disposition을 정확히 처리한다(스크랩 미탐 방지). **채택안: Q1 전 위반 합집합 · Q2 룰 창 기준** (B 회신 2026-07-28).

- **소스(Q2 룰창)**\: 각 Violation의 **`member_wafers`** = 그 룰 창의 wafer\_id(시간순·창 크기만큼). **엔진이 이미 실어줌** — `nelson_engine._make_violation`에 `member_wafers=[bp.wafer_id for bp in win]` **구현 완료(2026-07-28)**. publisher는 **읽기만**.
- **조립(Q1 합집합)**\: alert 1건의 `suspect_window.member_wafers` = **그 alert `violations[]` 전원의 `member_wafers` 합집합**(dedup). 룰마다 창 크기가 달라(N1=1·N3=6·N7=15) 합집합이 최대 커버 → HOLD 최대·미탐 최소.
- **정렬**\: **wafer 번호(=시간) 오름차순**. ⚠️ **문자열 정렬 금지** — `"C64_1013" < "C64_995"`로 역전됨. **접미 숫자를 파싱해 numeric 정렬**(`key=lambda w: int(w.rsplit("_", 1)[-1])`, 포맷 변동 대비 파싱 실패 시 원문 tail-fallback).
- **범위 파생**\: `start_wafer` = 정렬 합집합의 **첫**, `end_wafer` = **마지막**(= 합집합 min·max, 범위-목록 정합). 기존 두 필드는 **유지**(하위호환) — 값만 합집합 기준으로 재산출.
- **`basis`**\: 사람 읽는 서술 문자열(예 `"N3 추세 시작점 소급"`)로 유지 — **실제 범위 정본은 `member_wafers`**. 대표 룰(최고 severity·최장 창 등) 서술을 담되 판정에는 안 씀.
- **레시피(의사코드)**\:
  ```
  members = sorted({w for v in violations for w in v.get("member_wafers", [])}, key=_wafer_seq)
  if members:
      suspect_window = {"start_wafer": members[0], "end_wafer": members[-1],
                        "member_wafers": members, "basis": <대표 룰 서술>}
  # members 비면 suspect_window 생략(Optional)
  ```
- **경계**\: 엔진=룰창 노출(완료) / **publisher=합집합·정렬·범위파생**(이번 §5-1). 15장 넘는 소급(rule 창 밖 추세)은 별도 태스크(회신 Q2 — 필요 시).

* * *

## 6\. 테스트 플랜 (단위)

- **생성억제(D1)**\: Phase 0 → 적재·발행 둘 다 skip · 억제 카운터 증분 · Phase 0→1 전환 요약 로그 1건 · Phase 1\+ 정상 발행.
- **발행조건(D2)**\: Nelson 위반 → 발행 · crazy → 발행 · 위반없음/TTTM단독 → skip · TTTM 적재는 별도(consumer) 유지.
- **context\_score(D3)**\: 주입 int → AlertModel·spc\_violations 양쪽 동일 값 첨부 · publisher 내 재계산 없음.
- **alert\_id(D4)**\: (날짜,챔버) max\+1 SEQ · 1 알람 N 위반 행이 같은 alert\_id 공유 · 재시작 후 이어채번.
- **배선(D5)**\: producer 주입(mock producer로 send 호출 검증) · 스위치 off → 발행 skip·조립까지만 · 토픽\=fdc.alert 고정.
- **격리(D6)**\: collector/publisher 예외 → 그 wafer만 버림·consumer 생존 · 실패 카운터 증분·ERROR 로그 1건 · **INSERT는 발행 前 독립 try라 발행 예외에도 기록 보전**.
- **조립(§5)**\: 필수 필드 충족 · tttm None → 중립 기본값 · violations min\_length\=1.
- **suspect\_window(§5\-1)**\: 여러 위반 member\_wafers **합집합·dedup** · **numeric 정렬**(`C64_995`<`C64_1013`, 문자열 역전 방지) · start/end = 합집합 min/max · member 비면 suspect\_window 생략 · 엔진 산출 `member_wafers` 그대로 읽기(재계산 없음).
- **mock 정합**\: 산출 페이로드가 mock\_alert\_publisher 형태와 구조 동일(구독자 무중단).

* * *

## 7\. 헌법 체크

- **1\-1**\: publisher는 발행·적재만, 한계선(control limit) 변경 없음. HOLD/스크랩\=downstream 승인. ✅
- **1\-2**\: fdc.alert 단일 채널로만 발행, Agent 직접 호출 없음. ✅
- **1\-3**\: predicted\_c65는 예측 **출력** 발행(feature 아님). ✅
- **1\-4**\: Step5는 위반 **전 건 발행**만 — Incident 병합·승인요청 생성은 downstream(orchestrator). "알람 1건마다 승인 요청" 코드 아님. ✅
- **2\-1**\: 변경금지 필드(wafer\_id·chamber\_id·rule\_id·severity·context\_score) 보존 · 토픽명 `fdc.alert` 고정. ✅
- **2\-2**\: `prediction_context.anomaly_score`는 additive 신규 필드 → **소비자(C) 리뷰 \+ API\_Contract doc\-sync** 필요(외부대기). ✅(절차 준수)
- **3\-1**\: publisher·collector가 `src/common/context_score`(B4\-1 공동영역)에 위치 — **헌법 3\-1 소유권 표 미등재**(CLAUDE.md에 src/common 언급 0건 확인). 구현은 역할분담 문서로 커버되나 **PM 등재 확인 권장**. ⚠
- **4\-3**\: 스위치·TTL 등 신규 config·스키마 승격 시 doc\-sync 동반. ✅
- **6\-1**\: 억제창·SEQ·컷·스위치 \= params.yaml, 매직넘버 없음 · print 금지→logging. ✅
- **6\-2**\: producer graceful shutdown·직렬화 실패 skip \= consumer 배선측. ✅
- **6\-4**\: snake\_case · sensor C코드 · alert\_id 포맷/채번\=B(PREFIX ALERT). ✅

**정합성 주의 (spec은 실제 코드 기준 — 아래는 문서측 괴리)**

- **\[PM\] 헌법 2\-1 fdc.alert 구독자 목록**이 "C, D"만 명시하나, 실제 `orchestrator/incident_grouper.py:276`가 fdc.alert를 구독(incident\_alerts 생성). D4 멱등성은 실제 코드와 정합하나 **헌법 2\-1 표 갱신은 PM 몫**.
- **\[B\] `spc_violations.context_score`는 DB FLOAT**, AlertModel은 계약상 **int(0\~100)** — int→FLOAT 저장은 무손실(문제 아님, 참고).
- **\[표기\]** §4 항목번호(1\-1·2\-1·3\-3 등)는 **A 라이브리뷰 항목번호**이지 헌법 조항 아님(§7 헌법 조항과 구분).

* * *

## 8\. 분리 요약

| 구분 | 항목 |
| --- | --- |
| **B 확정 (D1\~D6)** | 생성억제 Phase 0(skip both·카운터·전환로그) · severity 운반\+발행조건(위반∪crazy) · context\_score passenger 운반 · alert\_id (날짜,챔버)max\+1(비유니크 설계) · producer consumer소유·주입\+스위치 off(send만 skip·DB 적재는 dry\-run) · wafer 단위 격리\+실패 카운터\+INSERT 발행前 독립 try |
| **라이브 전 사전수정 (§4)** | 1\-1 collector 격리(P1) · INSERT격리(P1) · 2\-1 예측 miss 카운터 measure\-first(P2·공동) · 3\-3 결측 로그 요약(P3) |
| **외부 대기** | PM(mock 컷오버 시점·이중발행 방지) · PM\-4(5b 마커↔1급필드) · C(prediction\_context.anomaly\_score 스키마·doc\-sync) · A(ae\_score 실값 통지·A3\-3 후 5b 실동작) |
| **이월 → 후속** | 2\-1 유예재시도·A 조기발행(실측 후) · 발행 스위치 on·mock off 컷오버(PM 합의 후) · **alert\_id 멀티프로세스 확장 시 (date,chamber) DB 시퀀스 리팩토링(계약 포맷 유지·UUID 아님, TODO)** |
