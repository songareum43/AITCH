# B4-1 Step 5b — B9 crazy wafer 판정·발행 · 스펙·플랜

| 항목 | 내용 |
| --- | --- |
| **태스크** | `publisher.py` 내 **B9 crazy wafer 판정 → 마커 발행 → spc_violations 적재** + 챔버별 `y_thresholds.p99` read seam 신설 |
| **성격** | 경량 스펙·플랜(합본). **B 독립 슬라이스** — context_score 주입·A 사인오프 무관 |
| **경계 밖** | Step5 억제·게이트 · orchestrator/combine(Step4) · **HOLD/disposition/승인(downstream=오케스트레이터)** · anomaly 실 AE 값(A3-3) · 연속 2장 Incident 경로(PM) |
| **전제** | `joined["prediction"]`에 `predicted_c65`·`anomaly_score`·`shap_top3` 정규화 완료(collector, 구현됨). `publisher.py`=STUB. fdc.alert 단일 채널(1-2), alert_id 채번=B(6-4) |
| **참조** | config_파라미터_합의안(B9)·Context_Score_알람_게이트_설계·기획서 v4.5(wafer 라우팅)·`_carryover_Step5_반영대상`·db/init.sql(y_thresholds·spc_violations·wafer_dispositions)·alert.py(계약) |
| **작성** | 팀원 B(송아름) · 2026-07-27 · 상태: 초안 (2026-07-28 PM 답장 반영 — §2-B incident_type 해소·마커 무변경) |

---

## 0. 배경

B9 crazy = 예측이 극단인 wafer **1장(spot)**을 SPC 게이트(context_score≥31)와 무관하게 즉시 낚아채 **자동 HOLD → 승인 스크랩**으로 보내는 빠른 경로. 근거: 미탐(스크랩 누락, Etch rework 불가) 비용 > 오탐(HOLD 후 RELEASE). 1장 spot=crazy(본 슬라이스), **연속 2장 이상=Incident 경로**(PM, 경계 밖).

---

## 1. 스코프

**포함(이번)**: ① crazy 판정(OR 2-arm) · ② `y_thresholds.p99` read seam 신설 · ③ 마커 alert 조립·발행(`build_crazy_violation`) · ④ spc_violations 적재 · ⑤ `prediction_context.anomaly_score` 신규 발행.

**제외**: HOLD/`wafer_dispositions`/승인(downstream) · 억제 게이트(Step5) · 실 AE 값(A3-3).

---

## 2. 확정 결정 (구현 앵커)

### 2-A. B 확정 — 독립 진행

**D1. predicted_c65 arm**
- 임계 = 챔버×레시피 **`y_thresholds.p99`**(is_active) · 없으면 `config crazy_wafer.predicted_c65_threshold`(**1572**) fallback.
- 판정: `predicted_c65 > 임계`.
- `recipe_id` 확보 (리뷰②): **seam(consumer)이 wafer raw row `C6`에서 추출해 주입 → `joined` 최상위 승계**(1순위, violations 의존 폐기). *crazy-only(위반 0건) wafer도 recipe 확보 → 챔버별 P99 정타*. 확보 실패 시에만 1572 fallback.
- read seam: `(chamber, recipe) → p99` 조회 + **캐싱(로컬 dict 무효화 + 짧은 TTL backstop 5~10분)** · 재수립(`write_y_threshold`) 시 무효화 · `is_active` 1건 선택 · **TEMP 테이블(B6-3-b, 로컬) 의존 — 정식 승격 시 read seam 새 스키마 점검**. TTL 사유(리뷰①): 단일 consumer라 분산 stale 아님 — **out-of-consumer 재수립(정기 recalc·재Qual)·재시작** 대비(prediction_cache TTL 선례).

**D2. anomaly arm**
- 컷 = `spc.crazy_wafer.anomaly_score_multiplier`(3.0) × `ct.ae_anomaly_threshold`(C6=0.2) = **0.6**. 매직넘버 아님(두 config 곱, 6-1) — C6 재튜닝 시 자동 추종. *(구현 대조: ae_anomaly_threshold 실소속은 `ct` 섹션 — 기존 "qual." 표기는 stale, 2026-07-27 정정)*
- 판정: `anomaly_score > 0.6`. **`_anomaly_is_crazy(anomaly_score, cfg)` 헬퍼로 격리**.
- **arm on**: 현 라이브 anomaly=dummy(0.01~0.15)라 0.6 미도달 → 오발동 구조적 불가. **실동작은 A3-3(실 AE) 이후**.
- 스케일 전제: `anomaly_score = ae_score`([0,1] calib, `infer.py` 확인). → 2-B(A).

**판정 결합** = D1 **OR** D2. **total 함수**: prediction None·비수치면 해당 arm False, raise 금지. · **⚠️ 도달 보장(리뷰2): crazy 판정은 collector 하류라, seam early-return(`if not violations and not tttm_obj: return`, spc_consumer.py:443)에 막히면 진성 crazy(위반·tttm 0)가 판정 전 드롭 → 예측 존재 시 collector 태우도록 seam 수정(§7 step1)**.

**D4. 마커 alert 조립 — `build_crazy_violation()` 격리**
- 합성 Violation 1건: `rule_id="B9"` · `severity="CRITICAL"`(→ **auto-inhibit B8 → HOLD**, `auto_inhibit_severity=critical`. Agent 즉시가동은 별개=context_score≥31 — **crazy-only는 Agent 미가동·HOLD만·사람 판정**, 설계 게이트3중화② critical 우회는 본 슬라이스 미채택) · `sensor="C65"`(**종류 마커** — sensor_map 미등록→이름 unknown 허용, validator C코드 통과) · `description`=걸린 arm 서술 · `limit_version`=y_thresholds `threshold_version`(or 'v1') · **`window="settled"`(alert.py Violation 필수 — 누락 시 C ValidationError·리뷰2)**.
- `current_value`·`control_limit_upper`·`limit_version` = **대표 arm 우선(리뷰③): 둘 다 충족 시 무조건 predicted arm의 (값·상한·`limit_version`=y_thresholds `threshold_version`) 기준, anomaly는 `description` 텍스트로만**. anomaly-only면 (anomaly_score, 0.6)·`limit_version`=센티넬 'v1'(anomaly arm은 버전 테이블 없음). `control_limit_lower`=**0.0 float 센티넬**(비Optional float라 `null` 금지 — null이면 C 파싱 ValidationError→alert 폐기·리뷰2).
- `prediction_context`: `predicted_c65`·`shap_top3`·**`anomaly_score`(신규 발행)**. ⚠️ **`anomaly_score`는 C `PredictionContext`에 필드 추가 전까진 no-op**(`extra="ignore"`로 파싱 시 폐기 — 무해하나 실효는 C 스키마 merge 후·§2-B C·리뷰2).
- `context_score` = orchestrator 계산값(우회지만 첨부·추적성) — **alert.py `int`(0~100)라 int 캐스팅**(§4).
- `alert_id`: `ALERT-<YYYYMMDD>-<CHAMBER>-<SEQ>` 채번(B, 6-4). ⚠️ **정정(리뷰2): `spc_violations.alert_id`는 UNIQUE 아님**(중복 행 그냥 쌓임) — 멱등 UNIQUE는 downstream `incident_alerts.alert_id`에만 존재. 따라서 **SEQ는 자체적으로 재시작-안전**(로컬 카운터 금지 — DB 일자내 max+1 or timestamp)해야 하고 DB 안전장치에 기대지 말 것. 채번 규칙은 **Step5 publisher 공통(전 알람)이라 Step5 확정·5b 승계**, B 기존 `correction_id` 헬퍼 재사용.
- **봉투 전체 조립은 §4** — `violations`=[이 합성 Violation] + `tttm`(필수·스텁) + `prediction_context` + `context_score`(int).
- **격리 목적**: PM 4번(1급 필드 전환) 시 이 함수만 스왑.

**적재. spc_violations INSERT**
- 전 건 기록(설계 "전 건 spc_violations 기록"). rule_id=B9·sensor_id=C65·severity=CRITICAL·current_value·control_limit_upper·context_score·description·alert_id.
- **INSERT를 fdc.alert 발행보다 먼저·독립 try**(carryover Step5 원칙) → 발행 실패해도 기록 보전.

### 2-B. 외부 대기 — 분리(B 진행 안 막음)

- **(PM-1·2, downstream) — 해소(2026-07-28 PM 답장):** spot crazy `wafer_dispositions` 생성(`incident_id` NOT NULL 충족)·auto-HOLD 라우팅 주체. **B 코드 아님 — 발행까지가 B**.
  - ⚠️ **HOLD+스크랩 승인 충돌 확인**: grouper가 모든 alert를 incident로 묶고 `approval_graph.open_pending`이 **incident당 PENDING 1건**(헌법 1-4)을 강제해, crazy의 HOLD(disposition)와 스크랩 승인이 *같은 incident*에 물려 두 번째가 막힘. **PM 해소책 = `incidents.incident_type` 컬럼 추가 + grouper가 crazy를 별도 incident로 분리** (orchestrator·`init.sql` = PM 소관, 3-1·3-2).
  - **🔑 B 결론: incident_type은 grouper가 `rule_id="B9"`에서 파생** → **fdc.alert 계약(변경금지 5필드) 무변경 · 마커 형태 그대로 · `build_crazy_violation` 설계 불변**. B 코드·계약 손댈 것 없음(내 마커가 이미 grouper `alert_max_severity`의 입력이라 신호 충분).
- **(PM-4, 형태) — 확정: 마커 (PM 답장 도착 2026-07-28 → step4~6 언블록).** trigger_signal/1급 필드 대신 **합성 Violation 마커** 채택(crazy-only→HOLD만·Agent 미가동이라 게이트 변경 불요). `build_crazy_violation()` 격리로 후일 스왑 대비. inhibit(억제집행)은 그간 이 마커 형태 회신 대기로 보류였고(로컬 `is_crazy` detect만 WIP, 발행·억제는 스텁), **회신 도착으로 착수 가능**.
- **(C, 통보·스키마)** ① crazy 마커 형태 인지(`rule_id=B9`·`sensor=C65` — Nelson 룰로 오해 금지) · ② `PredictionContext.anomaly_score` 필드 추가(**보냄 확정** — `enforce_scrap_guard` 언블록) + API_Contract §3 doc-sync. **critical 게이트 우회 요청 없음**(crazy-only Agent 미가동 채택).
- **(A, 통지 대기 — 확인 요청 아님)** `anomaly_score=ae_score[0,1]` = 코드상 설계 확인됨. **A3-3 실값 전환 통지로 자동 확정**, 실동작 A3-3 이후.

### 2-C. 이월 → 후속

anomaly 컷 0.6 실측 ROC 재조정(A3-3 후) · PM P99.9 상향 제안(오발동 실측 후) · 연속 2장 Incident 경로(PM `incident_grouper`).

---

## 3. 구현 — crazy 판정 (의사코드)

```python
def is_crazy(prediction, chamber_id, recipe_id, cfg, y_cache):
    if prediction is None:
        return None
    pc = prediction.get("predicted_c65")
    an = prediction.get("anomaly_score")
    thr = y_cache.p99(chamber_id, recipe_id) or cfg.crazy_predicted_c65_threshold   # 1572 fallback
    pred_hit = _num(pc) and pc > thr
    an_hit   = _anomaly_is_crazy(an, cfg)          # _num(an) and an > cfg.anomaly_mult * cfg.ae_anomaly_threshold (=0.6)
    if not (pred_hit or an_hit):
        return None
    return CrazyVerdict(pred_hit, an_hit, pc, an, thr)   # arm·값·컷 담아 build_crazy_violation로
```
- `_num`: int/float·비-bool 검증(비수치→False, raise 금지 = total).
- `_anomaly_is_crazy`는 컷 계산을 이 헬퍼에만 가둠(형태 변경 국소화).

## 4. 구현 — `build_crazy_violation()`
- 입력: `CrazyVerdict` + wafer/chamber/ts + **tttm_obj** + context_score + shap_top3 + alert_id.
- 출력: **`AlertModel` 봉투 전체(리뷰2)** — `violations`=[합성 Violation(2-A D4 규약: `window="settled"`·`control_limit_lower`=0.0 float)] + `prediction_context`(predicted_c65·shap_top3·anomaly_score) + **`tttm`(alert.py 필수 — 결측 시 최소 스텁)** + **`context_score`=int 캐스팅**(alert.py `int` 0~100) + `suspect_window`(Optional).
- ⚠️ **필수 필드 누락 시 C가 alert 통째 폐기** — window·control_limit_lower(float)·tttm·context_score(int)·shap_top3 반드시 채움.
- **격리**: PM-4 스왑 지점. 마커↔1급필드 전환이 여기 안에서만.

## 5. 구현 — `y_thresholds` read seam (신설)
- `read_y_threshold(src, chamber, recipe) -> p99|None`(is_active 1건). 현재 `write_y_threshold`만 존재 → read 신설.
- 캐싱: **로컬 dict 무효화 + 짧은 TTL backstop(리뷰①)**. 재수립 시 무효화.
- `recipe_id`는 **seam이 wafer row `C6`에서 주입 → `joined` 최상위 승계(리뷰②)** — 확보 실패일 때만 1572 fallback. (collector/seam 변경 = Step3·Step4 §2-B A-2와 정합)
- 배선: consumer 주입 or publisher 내부 로더(캐시 소유 위치는 구현 시 확정).

---

## 6. 테스트 플랜 (단위)
- **predicted arm**: pc>P99→crazy · pc≤P99→None · y_thresholds 없음→1572 fallback 경로 · recipe 결측→fallback.
- **anomaly arm**: an>0.6→crazy · dummy 0.15→None · 컷=multiplier×C6 계산 확인.
- **OR**: 한쪽만 걸려도 crazy · description arm 표기 · 둘 다 걸림 처리.
- **total**: prediction None·비수치→None(무크래시).
- **마커**: Violation rule_id=B9·sensor=C65·severity=CRITICAL·(current,limit)=arm(값,컷) · prediction_context.anomaly_score 존재.
- **봉투 계약(리뷰2)**: `window='settled'`·`control_limit_lower`=0.0(float)·`tttm` 스텁·`context_score` int·`shap_top3` 결측 처리 → `AlertModel` 파싱 통과(C ValidationError 없음).
- **spc_violations**: INSERT 필드 · **발행 前 독립 try**(발행 예외에도 기록 보전).
- **read seam**: is_active 선택 · 캐시 무효화 · recipe 결측 fallback.

## 7. 플랜 — 진행 순서
1. **collector/seam `recipe_id` 승계 + early-return 우회(리뷰2)** — `build_joined`에 recipe_id 인자 + seam이 `C6`에서 주입(joined 최상위). Step3-4·Step4 스펙 동기(4-3). *(read seam이 recipe_id 사용 → 선행)* · **seam early-return(`if not violations and not tttm_obj: return`, spc_consumer.py:443) 우회 — 예측 존재 wafer는 crazy 판정 도달 보장**.
2. `y_thresholds` read seam(read + 캐시).
3. `is_crazy` 판정(2-arm · `_anomaly_is_crazy` · total).
4. `build_crazy_violation()`(**AlertModel 봉투 전체** · 마커 · prediction_context anomaly_score).
5. spc_violations 적재(발행 前 독립 try).
6. fdc.alert 발행 배선.
7. 단위 테스트 → 자체리뷰 → 서브에이전트 코드대조.
8. 대기 seam 채우기(PM-1·2 / C 통보·anomaly_score 스키마·doc / A 통지).

*구현 배관(참고): `publisher.py`=STUB → alert_id 채번=`recalc_writer` SEQ 패턴(일자내 max+1·재시작안전) 재사용 · spc_violations INSERT=`write_y_threshold` conn 패턴 · fdc.alert producer 배선=Step5 공통 골격 신설(현재 mock_alert_publisher만).*

## 8. 헌법 체크
- **1-1**: HOLD/스크랩=downstream 승인. publisher는 발행·기록만(한계선 변경 없음). ✅
- **1-2**: fdc.alert 단일 채널로만 발행, Agent 직접 호출 없음. ✅
- **1-3**: predicted_c65는 예측 **출력(라벨)** 발행 — feature 사용 아님. ✅
- **2-1**: fdc.alert 계약 — 변경금지 필드(wafer_id·chamber_id·rule_id·severity·context_score) 유지. `anomaly_score`=additive 신규 필드(**소비자 C 리뷰 필요**), `rule_id="B9"`=기존 필드 값 확장(스키마 불변). ◐
- **3-1**: `src/common` publisher(B). 미등재 이월(non-blocking). ✅
- **3-3**: crazy 마커(B9)는 Nelson 룰 아닌 예측 신호를 `violations[]`에 실음(채널 혼입). **PM-4=마커 확정**(crazy-only→HOLD만이라 Agent 채널 무관) — trigger_signal 분리는 후일 필요 시. ◐
- **6-1**: 컷·임계=params(1572·3.0·0.2). ⚠️ **신규 리터럴 `"B9"`·`"C65"`·`"settled"`·`0.0`·`'v1'`은 모듈 상수화 필요**(인라인 매직 금지). docstring·logging(print 금지). ◐
- **6-2**: consumer 배선측 graceful(Step5 seam). ✅
- **6-4**: snake_case · sensor C코드 · alert_id 채번=B. ✅

## 9. 분리 요약
| 구분 | 항목 |
| --- | --- |
| **B 확정 (2-A)** | y_thresholds P99 read seam(무효화+TTL) · predicted arm(P99+1572 fallback·recipe=seam joined 승계) · anomaly arm(컷 0.6=3.0×C6·헬퍼·arm on) · OR·total · 마커 Violation(B9·C65·CRITICAL·window·lower float·build_crazy_violation 격리) · AlertModel 봉투(tttm·context_score int) · prediction_context anomaly_score 발행(C 스키마 전 no-op) · spc_violations(발행前 독립 try) |
| **외부 대기 (2-B)** | PM-1·2(spot disposition·HOLD 라우팅=downstream) · PM-4(1급필드 vs 마커) · C(anomaly_score 스키마·doc-sync) · A(ae_score[0,1] 통지·A3-3 후 실동작) |
| **이월 (2-C)** | anomaly 컷 ROC 재조정 · P99.9 상향 · 연속 2장 Incident |
