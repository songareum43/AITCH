# B4-1 Step 4 공통 — orchestrator·combine·instrumentation 스켈레톤 · 스펙·플랜

| 항목 | 내용 |
| --- | --- |
| **태스크** | B4-1 Step 4 **공동** 슬라이스 — `context_score.py`(오케스트레이터) · `combine.py`(결합기) · `instrumentation.py`(계측) 스켈레톤 |
| **성격** | 경량 · **공동**(B·A). 협업 방식(§2-B A-3)은 A와 재논의 중 — 문서는 방식 무관하게 인터페이스·스켈레톤만 고정 |
| **경계 밖** | score_spc/tttm(B·완료) · score_ae(A·stub)/score_pred(A·완료) · collector·prediction_cache·config(완료) · Step 5 publish/억제/B9 · Step 6 combine 가중치·grouping·correlation |
| **전제** | 축 `(input, cfg)->float` 순수·결측 0.0 준수. **combine dict 시그니처(D1)는 공동 변경 → A 사인오프 후 착수** |
| **참조** | `B4-1_Step3-4_collector_score_스펙플랜.md`(joined 스키마 정본) · `ContextScore_요소_그룹핑_v1.md`(m1·배점) · 스텁 헤더 |
| **작성** | 팀원 B(송아름) · 2026-07-26 · 상태: 초안 (개정 이력 하단) |

---

## 0. 결정 요약 (현재 정본)

> 읽는 사람은 여기만 봐도 현재 상태를 안다. 상태 바뀌면 이 줄을 고침.

- **[D1] combine 시그니처 = `dict`** — `combine(scores: dict[str,float], cfg) -> float`(키 `spc·tttm·ae·pred`). 🔴 **블로커 · ⏳ A 사인오프 대기**(현 스텁=`list`).
- **[D2] 역할 분리** — 후처리(할인·clip)=**orchestrator** / combine=**결합 전담**. ✅ 확정.
- **[D3] combine v0 = `naive_sum`** — `sum(scores.values())`. combine-level 가중치 없음(가중은 축 내부). grouped_2stage=Step 6. ✅ 확정.
- **[D4] m1 과도 할인 = combine 前 `scores` dict에 ×0.5** — 현재 **(a) 전 키**. ⏳ 범위 (a)/(b) A 확정(§2-B A-1, 국소 전환).
- **[D5] pred 축 v0 = 비활성** — `pred_weight=null`→0. 배선(dispatch+prediction 주입) 완비, 활성은 config 값만. ✅ 확정(값=A-2).
- **[D6] orchestrator 반환 = `float`** — contribution_log는 side-channel, `_log_contribution` **try/except 격리**(로그 실패가 score 반환 안 막음). ✅ 확정.
- **[D7] contribution_log = 축 단위** — `wafer_id·chamber_id·ts·s_spc·s_tttm·s_ae·s_pred·raw_combined·final·is_transient·prediction_present`. element(e1~e5)=Step 6. ✅ 확정.
- **[D8] pure orchestrator + seam enrichment** — `context_score(joined,cfg)`는 순수. seam(Step 5)이 `phase`·`p95_threshold`를 `joined["prediction"]`에 채워 넘김(**pred None이면 skip**). collector 무변경. ✅ 확정.
- **[D9] 엣지 방어** — 축 산출값 `_safe()`(NaN·Inf·None→0.0·값 소독 전용) 후 combine · `joined` 접근은 `.get()` · 축 내부 예외는 **total function 계약**(§2-A). ✅ 확정.
- **현 코드 상태**: `context_score.py`·`combine.py`·`instrumentation.py` **3파일 모두 스텁**(미구현). A와 **D1(dict)·A-3(협업 방식)** 정해지면 §3 의사코드대로 착수.
- **recipe_id 승계**: ✅ 구현 완료(`build_joined` — 스키마 정본 Step3-4 §4). pred 활성 시 p95 조회에 사용.

---

## 1. 스코프

- **포함(이번)**: `context_score.py`(dispatch + 후처리) · `combine.py`(naive_sum·dict) · `instrumentation.py`(contribution_log 축단위) + 단위 테스트.
- **제외(경계 밖)**: 헤더 표 참조. 축 실구현(score_ae=A) · Step 5 publish/억제 · Step 6 combine 튜닝.

---

## 2. 배경 · 설계 · 근거 (본문 — 유지 대상)

> **왜** 이렇게 정했나 + **뭘 안 했나(기각 대안)**. 재질문 방지 자산 → 삭제 금지. stale은 §0에서 관리.

**전체 흐름**: collector가 만든 `joined` → 네 축(spc·tttm·ae·pred) dispatch → `combine` 합산 → 후처리(할인·clip) → 최종 `context_score`(float).

### 2-A. 확정 결정 (근거 · 기각 대안)

- **D1. dict 계약** — combine이 `dict{"spc","tttm","ae","pred"}` 수신. **근거**: 인덱스 순서 침묵오류 제거 + grouping·할인의 이름 접근. **기각**: `list`(현 스텁) — 순서 실수 위험. ⚠️ 공동 파일 계약이라 combine.py "시그니처 변경 A·B 합의" → **A 사인오프 후 확정**(B가 선반영·제안).
- **D2. 후처리 위치 = orchestrator** — combine은 결합만, 할인·clip은 orchestrator. **근거**: combine 2단계(grouped_2stage) 교체 시 후처리가 안 딸려가게 분리.
- **D3. naive_sum** — `sum(values)`. **근거**: v0은 단순·검증 쉬움. combine-level 가중치 없음(가중은 축 내부). grouped_2stage(가중치·grouping)=Step 6, **안쪽만 교체·키·축 불변**.
- **D4. m1 할인 = combine 前** `_apply_transient_discount(scores, is_transient, cfg)`가 지정 키에 ×`transient_discount`(0.5). **근거**: naive_sum이 선형이라 **(a) 전 키 ×0.5 ≡ 합산 후 ×0.5**(그룹핑 문서 "합산 후 전역"과 동일 결과). **(a)↔(b) 전환 = 대상 키 집합만 교체**(호출지점·시그니처 불변 = 진짜 국소). 현재 (a). **주의**: Step 6 비선형 결합이면 할인 위치 재검토(§2-C).
- **D5. pred v0 off** — `pred_weight=null`→score_pred 0. **근거**: B 확정 전 기여 0(기획서 §3.2). 배선은 완비 → 활성=config 값만.
- **D6. 반환 float + 로그 격리** — `_log_contribution` 내부 try/except. **근거**: 로그(side-channel) 실패가 score 반환을 막으면 안 됨(설계 결정·품질 6-1). *(6-2는 Kafka consumer 조항이라 여기 인용 안 함.)*
- **D8. pure orchestrator + seam enrichment** — `phase`·`p95_threshold`는 seam(Step 5 배선)이 `joined["prediction"]` dict에 채워 넘김. **근거**: score_pred가 prediction dict에서 읽도록 설계됨(`score_pred.py:16-17` "주입·계약 필드 아님") → 이 위치가 정합. collector `_normalize_prediction`의 `_PREDICTION_KEY_MAP`은 **화이트리스트**라 주입키(phase·p95)를 통과 못 시킴 → 반드시 `build_joined()` **이후** `joined["prediction"]`에 주입. **기각**: passthrough(맵 확장) — collector 변경 + 계약 경계(A필드 only) 오염이라 비채택. ⚠️ **pred None이면 enrichment skip**(NoneType 대입 크래시 방지).
- **D9. 엣지 방어** — 축 산출값 `_safe()`(NaN·Inf·None→0.0, **값 소독 전용**) 후 combine. 입력 `joined`는 `.get()`(결측 무크래시). ⚠️ `_safe`는 **반환값만** 소독 — 축이 **예외**(KeyError 등)를 던지는 경우는 못 막음(아래 total 계약이 1차 방어).

### 축 함수 total function 계약

축 4종(spc·tttm·ae·pred)은 **"어떤 입력에도 raise하지 않고 float 반환"**을 계약으로 하고 단위 테스트로 강제한다. `_safe`(반환값 소독)가 못 막는 축 **내부** 예외(KeyError 등)의 **1차 방어**이며, 최후 방어(seam try/except)는 Step 5(seam 예외격리)에서 별도 적용. *(B축 하드닝 이행: score_spc 키 가드·rule_id dedup + B3 비-dict/비수치 가드 = 개정 이력 참조.)*

### 2-B. 크로스파트 대기 (분리 — 스켈레톤 안 막음)

- **(A-1) m1 할인 범위 최종** — (a) 전체 vs (b) SPC·AE만. 현재 (a). 전환 = `_apply_transient_discount` **대상 키 집합만** 교체(국소).
- **(A-2) pred 축 파라미터 값 + p95 경로** — `pred_weight`·`pred_p95_scale`·`pred_w_cap`(null)=B 확정, 적용=score_pred 내부. v0 off라 **v0 블로커 아님**. ✅ **선결이던 p95 recipe 경로는 해결** — `joined` 최상위 `recipe_id` 승계 구현 완료(`build_joined`, 스키마 정본 Step3-4 §4). 활성 시 그대로 사용.
- **(A-3) 협업 방식 + 정본 collapse — A와 재논의 중.** ⓐ 각자 `_소유.py`→병합 vs **ⓑ B가 정본 스켈레톤(stub) 먼저 머지 → A는 score_ae stub만 교체(권고)**. 어느 쪽이든 인터페이스(2-A) 선고정 전제.

### 2-C. 이월 → Step 6

combine `grouped_2stage`(가중치·grouping·dict 키 활용 — **비선형이면 D4 할인 위치 재검토**) · element(e1~e5) 계측 · axis 상관 검증 · 로그 async/queue.

---

## 3. 구현 (의사코드 · 파일 맵)

### 3-1. orchestrator (`context_score.py`) — pure

```python
def context_score(joined, cfg) -> float:
    pred = joined.get("prediction")                      # 계약명 + phase·p95(seam enrichment, D8) or None
    scores = {
        "spc":  _safe(score_spc(joined.get("violations") or [], cfg)),   # None 방어 (D9)
        "tttm": _safe(score_tttm(joined.get("tttm"), cfg)),
        "ae":   _safe(score_ae(pred, cfg)),                              # v0 stub → 0
        "pred": _safe(score_pred(pred, cfg)),                            # pred_weight null → 0
    }
    scores = _apply_transient_discount(scores, joined.get("is_transient", False), cfg)  # (a) 전 키 — combine 前 (D4)
    raw = combine(scores, cfg)                                          # naive_sum(dict) (D1·D3)
    score = _clip(raw, 0.0, 100.0)                                     # 0~100(구조적 범위)
    _log_contribution(joined, scores, raw, score)                      # 내부 try/except 격리 (D6)
    return score
```

- **`_apply_transient_discount(scores, is_transient, cfg)`** — is_transient면 대상 키에 ×`cfg.transient_discount`(0.5). (a)=전 키·(b)=`spc`·`ae`. combine 前·scores dict 대상.
- **`_safe(x)`** — NaN/Inf/None → 0.0(값 소독 전용).
- **seam enrichment (D8)** — Step 5 배선에서 consumer가 `pred is not None`일 때만 `pred["phase"]=get_phase(chamber)`·`pred["p95_threshold"]=y_cache[chamber,recipe]` 채움. pred None이면 skip. y_thresholds 캐싱(재수립 때만 갱신).
- **`_log_contribution`** — instrumentation 호출을 try/except로 감쌈. 실패 시 warning만, score 반환 안 막음.

### 3-2. combine (`combine.py`)

- **`combine(scores: dict[str,float], cfg) -> float`** — 1단계 `naive_sum`: `sum(scores.values())`. **후처리 안 함**(할인·clip=orchestrator). 키 `spc·tttm·ae·pred`.
- 시그니처=공동 계약(현 스텁 `list` → A 사인오프 후 dict). 2단계 grouped_2stage(Step 6)는 안쪽만 교체·키/축 불변.

### 3-3. instrumentation (`instrumentation.py`)

- `contribution_log` 축 단위 dump — 필드 D7. element(e1~e5) 확장 여지 스키마에 열어둠.
- 호출 격리(D6): orchestrator `_log_contribution`이 try/except. (부하 크면 async/queue = Step 6.)
- 용도: Step 6 상관분석 입력 + 디버깅.

---

## 4. 테스트 플랜 (단위)

- **combine(dict)** — `naive_sum({"spc":15,"tttm":15,"ae":0,"pred":0})==30` · 키 보존 · 빈 dict→0.
- **dispatch** — 네 축 호출 · score_ae stub 0 · pred null 0.
- **과도 할인(D4)** — is_transient=True → (a)면 전 키·(b)면 spc·ae 키 ×0.5, combine 前 적용 / False→그대로. (대상 키 집합 파라미터 단위.)
- **clip** — 음수→0 · 100초과→100.
- **결측·엣지(D9)** — prediction None→ae·pred 0 · **seam enrichment skip(크래시 없음, D8)** / violations=None·tttm=None→`.get`으로 0 / 축 NaN·Inf→`_safe` 0.
- **로그 격리(D6)** — `_log_contribution` 예외 발생시켜도 score 정상 반환.
- **e2e(fake 축)** — collector `joined`→seam enrichment(pred None 포함)→orchestrator→최종 점수(`test_e2e.py`).

---

## 5. 헌법 체크

- **6-1**: 할인계수·배점 cfg · logging · docstring · `_clip` 0~100(구조 범위). ✅
- **방어적 코딩**: `_safe`·`.get`·seam None skip = 순수함수 방어. **6-2(Kafka consumer graceful·역직렬화 skip)는 컨슈머 루프 조항 → 이 순수 스켈레톤 범위 밖**(컨슈머측=Step 5 seam 적용). ✅
- **1-2**: fdc.alert 발행 안 함(=Step 5). **1-3**: 미래정보 없음. **3-1**: `src/common/` 소유 3-1 **미등재**(이월·non-blocking → PM). ◐
- **내부 계약**: combine 시그니처(list→dict)·prediction enrichment = combine.py "A·B 합의" 로컬 규약 + API_Contract doc-sync(§6). *(헌법 2-2 토픽 계약 아님 — 내부 함수.)*

---

## 6. 크로스파트 요약 (A · C · PM)

> 회의·메시지에 그대로 복사 가능. **A와 D1·A-3만 풀리면 §3대로 착수.**

| 대상 | 항목 | 결정 vs 전달 | 상태 |
| --- | --- | --- | --- |
| **A** | **D1 combine dict 시그니처**(현 스텁 list) | 🔴 공동 결정·블로커 | ⏳ |
| **A** | **A-3 협업 방식**(ⓐ 각자 병합 vs ⓑ B 스켈레톤 먼저) | 공동 결정·블로커 | ⏳ 재논의 중 |
| **A** | A-1 m1 할인 범위 (a 전체 / b SPC·AE) | 공동 결정(국소) | 현재 (a) |
| **A** | [회의] 결합식·**축 출력 스케일·게이트 31 정합**(naive_sum 눈금) | 공동 결정 | 회의 안건 |
| **A** | score_ae 실구현 · pred 값(A-2) | A 이어받음(전달) | pred v0 off |
| **PM** | `src/common/` 소유 3-1 등재(미등재 이월) · doc-sync(prediction enrichment) | 승인/doc-sync | 느긋·비블로킹 |
| **C** | — Step 4 직접 의존 없음(context_score int 0~100 산출까지, C는 Step 5 fdc.alert 소비) | 없음 | - |

---

## 개정 이력

> 덧붙이기는 여기에만.

- **2026-07-26**: 초안 — dict 계약·pure orchestrator·로그 격리·엣지 방어.
- **2026-07-26~27 리뷰 반영**: 리뷰1(dict·pure orchestrator·로그격리·엣지) · 리뷰2(서브에이전트: 할인 pre-combine·dict A사인오프·None seam·`_safe` 값전용·인용 정정) · 리뷰3(A 라이브리뷰 `구조객체화_개정안_v1`: score_spc 가드·로그·2-4 근거 보강).
- **2026-07-27**: 부록 하드닝 2건 **구현 완료** — score_spc 1-2②(위반 dict 키 `.get`+None 가드)·3-2(rule_id warning 최초 1회 dedup). recipe_id 승계 **구현 완료**(build_joined, A-2 p95 경로 선결).
- **2026-07-28**: B3(score_spc 비-dict·score_tttm 비수치 가드)로 total 계약 이행 확장. 부록 B 슬림화·A-2 stale("recipe_id 없음")→"구현 완료" 갱신. **템플릿(`_스펙플랜_템플릿_v1`) 3단 구조로 재편**(정본 요약/본문/개정 이력 분리 — Step 4 회의 대비).
