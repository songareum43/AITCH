# B4-1 Step 7 — 정기 리캘리 라이브 트리거 · 스펙 / 플랜

| 항목 | 내용 |
|---|---|
| **태스크** | 정기 리캘리브레이션 **라이브 트리거 배선** (순수 코어 `recompute_group`·`recalc_writer`는 B4-3 완료) |
| **성격** | 중량 · 단독(B 소유 4파일) · **스펙 확정·구현 대기**. Step 5 무관 독립 경로라 병행 착수 가능 |
| **경계 밖** | 재산정 산식(B4-3) · 승인 UI/게이트(PM) · Phase 2 재수립(B6-3-b) · collector·publisher 체인(Step 3~5) · **shadow 채점 첨부(→ Step 7b)** |
| **전제** | `fdc.raw` 표본 → `control_limits` 갱신의 **독립 경로** — collector/publisher 체인과 무관. *(2026-07-29: Step 4공통·Step 5·5b·M4 배선 **구현 완료**. 원 문언 "미구현이어도 착수 가능"은 독립성 서술이었고 현재는 전제 자체가 해소됨)* |
| **참조** | `CLAUDE.md` · `config/params.yaml` · `notes/B_로드맵_진행상황.md`(동반 ⓐⓑ) · **`_Step7_크로스파트_갭_2026-07-28.md`**(G3 전이 전수 근거 \+ X1·X2·X5·X6) · **`B4-1_Step7b_shadow채점_첨부_스펙플랜.md`**(분리분) |
| **작성** | 팀원 B(송아름) · 2026-07-28 · 상태: **스펙 확정(v2.3) · 착수 가능** — 착수 전 확정 3건 해소 (개정 이력 하단) |

---

## 0. 결정 요약 (현재 정본)

> 스펙 확정·**구현 미착수**. D1~D6 전부 구현 앵커 확정, dev 머지(B6-3-e·Step5b) 반영 완료.
> **v2.2(2026-07-29)**: P6-1(lifecycle 종결) 반영 — **G3 술어는 그대로, 근거만 교체**(부속 §1-4).
> **v2.3(2026-07-29)**: **착수 전 확정 3건 해소 → 착수 가능** (아래 [v2.3] 항목 · D1·D3·D6-a-2·§11). 상태 바뀌면 이 줄을 고침.

- **[스코프] ✅ 착수 가능** — 정기 리캘리 라이브 배선 6종(트리거·게이팅·표본수급·엔진호출·커밋리로드·무이상게이팅). 순수 코어(`recompute_group`·`recalc_writer`)는 B4-3 완료. 별도 브랜치 `feat/agent-b-periodic-recalc-trigger` 예정.
- **[v2.3 착수 전 확정 3건]** ① **P17 해소**: `recalc_interval_wafers` 로드 주체 = **consumer 직접 로드**(기존 `_load_params_dict` 재사용 — purge 캐던스 선례 동형 · `RecalcConfig` 불변 = 코어 순수성 유지, D1). ② **§11-1 해소**: TTTM baseline 맵 = **startup 1회 풀빌드 + `reload_limits` 전 경로 동반 재빌드** — 승인 직후 `pop(gk)`는 등가 fallback으로 유지(D6-a-2). ③ **D3 해소**: `seasoning_quiet` = **`EstablishConfig` 필드 추가**(기존 키 `seasoning_exclude_wafers` 재사용 · 신규 키 0).
- **[D1] 트리거 = 챔버별 500장 텀블링** — `_process_wafer` 카운터, 인메모리·무영속(재시작 리셋 수용), PM 감지 시 카운터도 0 리셋. config 신규 키 0.
- **[D2] 무이상 게이팅 3종**(전부 충족 시 발동) — G1 `Phase.NORMAL` · G2 그룹 `PROPOSED` 미결 없음 · G3 `incidents.lifecycle NOT IN (closed,actioned)`(PM read-only). 장기 봉쇄는 WARNING만(자동 해소 금지·1-1). **[v2.2] `actioned` 제외 근거 교체**(P6-1로 영구 차단 해소 → 순간 상태·fail-safe) \+ **`verifying` 차단이 신규 쟁점**(조치 효과 관측 창 — SQL 변경은 없음).
- **[D3] 표본 수급 = `_post_pm` 단일화 + 조용 `_recalc_buf` 신규** — B6-3-e `_drive_provisional` 위에 배선(요란 `_backward`는 무변경). `setdefault` 필수·PM 시 `pop`. **[dev 머지 반영 재설계]**
- **[D4] 실행 = 챔버 단위 단일 트랜잭션 + 전용 헬퍼**(`_maybe_periodic_recalc`) — `_process_wafer` 인라인 금지(`return`이 오프셋 커밋을 삼킴).
- **[D5] `fdc.correction` 미발행 — 내부 리로드만** — B는 구독자, 헌법 1-1 ⓑ는 이력 기록(`AUTO_APPLIED`·`periodic`)으로 충족. 리로드 실패 시 `_reload_pending`(매 wafer 재시도 금지).
- **[D6] TTTM `periodic` 오염 차단 + 카운터 스태거** — baseline 쌍 주입(레짐 수립 행 σ_ref 추종)·승인 시 `pop(gk)` 무효화·`is_reset_point` flush 판별·챔버 스태거(fleet median 붕괴 방지).
- **[크로스파트]** G3는 코드 대조로 해소(read-only). ✅ **Incident 종결 경로 = P6-1로 해소**(X6 종결). ⏳ **PM**: `PROPOSED` 표출·폴링 UI(X5) · `limit_corrections.incident_id` 미세팅(X2) · `src/common` 소유 등재 · **y_thresholds TEMP 블록 PR 혼입 주의** · **[신규 X7]** `verify_close_sec` 변경 시 Step 7 게이팅 봉쇄 영향 공유.

---

## 1. 배경

`recompute_group`(B4-3)은 순수 코어로 완성돼 있으나 **호출하는 라이브 경로가 없다**. 즉 관리 기준선은 승인 경로로만 바뀌고, 헌법 1-1이 예외로 허용한 **정기 자동 리캘리브레이션이 한 번도 돌지 않는다**.

Step 7이 만드는 것: ① 트리거 ② 표본 수급 ③ 엔진 호출 ④ 3분기 집행 ⑤ 커밋·리로드 ⑥ 무이상 게이팅.

여기에 로드맵이 지정한 **동반 항목 2건**이 붙는다 — ⓐ `record_proposed` 중복 가드·무이상 게이팅(→ D2) ⓑ `control_limits_loader` 노출 \+ reference 리로드(→ D6). ⓑ의 "현재 미배선이라 무해"는 뒤집으면 **"배선하면 유해"** 이므로 같은 PR에서 처리한다.

---

## 2. 스코프

**포함** — 챔버별 텀블링 트리거 \+ 무이상 게이팅 3종 · 표본 버퍼 \+ A7 조용 seasoning 제외 · `recompute_group` 호출·3분기·챔버 단위 트랜잭션·커밋 후 리로드 · TTTM `periodic` 오염 차단 2건 · `_post_pm` 카운터 단일화

**제외** — `fdc.correction` 발행(D5) · 승인 요청 생성·Incident 전환·승인 UI(PM) · 재산정 산식·상한값(B4-3 확정분) · Phase 2 재수립(B6-3-b) · **shadow 채점(Step 7b)**

---

## 3. 확정 결정 — 구현 앵커

### D1. 트리거 = 챔버별 wafer 500장 텀블링

`_process_wafer`에서 챔버별 카운터 \+1 → `limit_engine.recalc_interval_wafers`(500) 도달 시 발동 → **0으로 리셋**. **config 신규 키 0**(주석이 이미 이 자리를 예약).

- 카운터는 **인메모리·무영속**(B6-3-c 결정2 ⓓ 선례). 재시작 리셋 수용.
- **[v2.3] 임계 로드 주체 = consumer 직접.** `__init__`의 기존 `_load_params_dict()` 결과에서 `limit_engine.recalc_interval_wafers`를 로드(`self._recalc_interval`, int) — `prediction_cache_purge_interval_sec` 캐던스 로드(`:243-244`)와 동형. **`RecalcConfig`에 넣지 않는다**: 트리거 주기는 consumer 캐던스이지 재산정 산식 파라미터가 아니고, 코어가 "로드만 하고 안 쓰는 필드"를 갖는 혼입을 피한다(P17 해소 · §9 P1 주석 갱신과 세트). `_recalc_buf`의 `maxlen`은 기존 `establish_cfg.rolling_window_n` 재사용(추가 로드 0). ⚠️ 카운터를 `_drive_provisional` 안에 두므로 **provisional 미주입·`pm_count` None 구성에선 트리거가 돌지 않는다** — 운영 `main`은 항상 주입이라 실해 없음, 순수 테스트 구성만 유의.
- **표본 충분 가드 없음** — 카운터·버퍼가 락스텝으로 채워지고, 그룹별 결측은 엔진 `min_group_n`(30)이 `no_change(small_sample)`로 처리.
- 🔴 **PM 감지 시 카운터도 0으로 리셋.** D3가 PM에서 버퍼를 clear하므로, 카운터만 살아 있으면 **20장 버퍼로 500 도달·발동**한다. 리셋 지점 = `_drive_provisional` PM 분기(`spc_consumer.py:499-504`, B6-3-e 후 — `_backward` 재생성·`_post_pm=0` 옆).
- 🔴 **카운터 증가 위치 = `_process_wafer` 조기 반환(`:449`, B6-3-e 후) 이전.** 뒤에 두면 무위반·무예측 wafer가 빠지는데 **정기 리캘리가 노리는 무이상 구간이 정확히 그 케이스**라 트리거가 사실상 안 돈다. *(단 현 `:449` 조기반환은 `_has_prediction` 우회 포함 — Step5b B9. 카운터는 그보다 앞 `_drive_provisional`(`:486`, 매 wafer 무조건)에 두면 안전.)*
- **챔버별 스태거**(D6-c).

### D2. 무이상 게이팅 3종 (전부 충족해야 발동)

| # | 조건 | 소스 | 단위 |
|---|---|---|---|
| G1 | `get_phase(chamber) is Phase.NORMAL` | 기존 `spc_consumer.get_phase()` | 챔버 |
| G2 | 그룹에 `limit_corrections.status='PROPOSED'` 미결 행 없음 | B 소유 | **그룹** |
| G3 | `incidents.lifecycle NOT IN ('closed','actioned')` 인 행 없음 | PM 소유 **read-only** | 챔버 |

- G3는 챔버당 1쿼리. G2는 챔버 진입 시 `WHERE chamber_id=:ch AND status='PROPOSED'` **1쿼리**로 모아 조회(`idx_limit_corrections_key` 선행 컬럼 = `chamber_id`).
- 🔴 **G3에서 `actioned`를 제외한다 — 단 근거가 v2.2에서 교체됐다.** ~~"`actioned` 출구가 없어 승인 성공 챔버가 영구 차단된다"~~ → **P6-1(PM)이 `actioned → verifying → closed` 종결 경로를 완성**해 영구 차단은 해소됐다(`approval_graph.py:418` + grouper sweep). **현행 근거**: `actioned`는 발행 완료와 함께 `verifying`으로 넘어가는 **순간 상태**라 게이팅 대상이 아니다. 다만 발행 후 크래시 시 여기 멈출 수 있어 **fail-safe로 제외를 유지**한다. 블랙리스트(`NOT IN`)라 새 상태는 fail-closed. *(전이 전수·현행 근거 = 부속 §1-4)*
  - ⚠️ **옛 근거를 남기지 말 것.** "출구가 없어서"로 적어두면 P6-1을 본 다음 사람이 "이제 출구 생겼으니 되돌리자"는 **잘못된 정정**을 한다.
- 🔴 **`verifying`은 차단 대상이다(신규 — P6-1 이전엔 없던 상태).** 조치 효과 **관측 창**이라, 이 구간에 정기 리캘리로 관리 기준선을 흔들면 관측이 오염된다. `NOT IN ('closed','actioned')` 술어가 `verifying`을 자동으로 차단하므로 SQL 변경은 없다.
  - **봉쇄 기간**: `incident.verify_close_sec` = 600s(잠정·데모 배속. 실물 환산 ≈ 11,220s, **튜닝 대상**) · grouper sweep 15s 주기. 리캘리 주기(500 wafer ≈ 2.2일) ≫ 관측 창이라 **현 설정에서 실질 봉쇄는 거의 없다**. PM이 이 값을 크게 올리면 지연이 생긴다 — 부속 §2 **X7**로 전달 등재.
- **[v2.3] 로컬 트리 P6-1 미머지 재확인(2026-07-29)** — 본 repo에는 `verifying` 세터·grouper sweep·`verify_close_sec` 키가 **아직 없다**(`actioned` 세팅 `approval_graph.py:352`는 존재). 부속 헤더 경고("p6-1 머지 전에는 §1-1이 여전히 사실")의 상태다. **술어는 머지 전(§1-1 근거)/후(§1-4 근거) 어느 쪽에서도 동일하게 올바르므로 구현 진행 무방** — 단 G3 구현 주석은 두 상태를 모두 커버해 쓰고, X7·봉쇄 기간 서술은 머지 후 실효 항목으로 표기한다.
- **G2 범위 주의** — `_try_phase2_proposal`이 요란 PM 1회에 **최대 45그룹 PROPOSED**를 만들고 G2를 조회하지 않는다. 따라서 ⓐ G2는 **Step 7 자기 경로의 중복만** 막고 ⓑ 승인 UI 미배선 시 **챔버 전체가 봉쇄**될 수 있다(부속 §2 X5).
- **장기 봉쇄·방치 가드(관측 전용)**: G2/G3로 skip할 때 경과일이 임계 초과면 **WARNING 1건**. **자동 해소 금지**(헌법 1-1). 임계는 모듈 상단 상수.

### D3. 표본 수급 — `_post_pm` 단일화(요란은 B6-3-e 完) \+ 조용 `_recalc_buf` 신규 · **[2026-07-28 dev 머지 반영 재설계]**

> **B6-3-e 반영**: `_drive_provisional`(`spc_consumer.py:486`)가 **이미 존재** — non-NORMAL 분기에서 `_post_pm` 증가(`:510`)·컷오프 `_settled_cutoff(settled_at)`(`:511`, 조기 정착)·`_backward.setdefault`(`:512`)까지 구현됨. **단 `_post_pm` 증가·dedup이 아직 `if get_phase is not NORMAL:` 안**(요란 전용, `:507`)이라, Step7이 ① phase 밖으로 빼 단일화 + ② **NORMAL(조용) 분기 신규** + ③ PM 리셋에 `_recalc_buf.pop` 추가. (구 D3 의사코드는 옛 구조 기준 → 폐기, 아래로 대체.)

**변경 (B6-3-e `_drive_provisional` 위에):**

```python
signal = self.provisional.on_wafer(chamber, wafer_id, points)
# ① dedup+_post_pm 증가를 phase 밖으로 — "PM 이후 n번째 wafer" 단일화 (구 :507 요란 가드 제거)
if wafer_id != self._last_wafer.get(chamber):
    self._last_wafer[chamber] = wafer_id
    self._post_pm[chamber] = self._post_pm.get(chamber, 0) + 1
    if points:                                            # 감시 밖 wafer(빈 points) 슬롯 방지 — return 금지(아래 signal 처리 계속)
        if self.provisional.get_phase(chamber) is not Phase.NORMAL:      # 요란 → 정착 backward(B6-3-e 기존·바이트 동일)
            if self._post_pm[chamber] > self._settled_cutoff(chamber):
                self._backward.setdefault(chamber, deque(maxlen=N)).append(
                    WaferSample(post_pm_count=self._post_pm[chamber],
                                values={p.group_key: p.value for p in points}))
        else:                                                            # ② 조용/정상 → 정기 리캘리 backward(Step7 신규)
            if self._post_pm[chamber] > self._seasoning_quiet:           # 10
                self._recalc_buf.setdefault(chamber, deque(maxlen=N)).append(
                    {p.group_key: p.value for p in points})
# (signal·_phase2_pending 처리는 B6-3-e 기존 그대로 이어짐)
```

- 🔴 **`return` 금지(신규 주의).** B6-3-e flow는 counter 블록 **뒤**에 `signal`·`_try_phase2_proposal` 처리가 있다(`:516-521`). 빈 `points`는 **버퍼만 skip**(전체 `return` 하면 Phase2 제안 경로가 죽는다). 구 D3의 `if not points: return`은 옛 구조 잔재 → **폐기.**
- 🔴 **`setdefault` 필수.** restore 재시작 시 `_recalc_buf` 빈 dict — `KeyError` → blanket try 삼킴 → `_commit` 미실행 → 오프셋 미커밋 → 대량 리플레이. B6-3-e가 `_backward`엔 이미 적용, `_recalc_buf`도 동일 규약.
- **신규 상태(1줄)**: `__init__`에 `self._recalc_buf: dict[str, deque] = {}`(빈 dict·setdefault로만). **PM 리셋 지점(`:502-503`, `_backward` 재생성·`_post_pm=0` 옆)에 `self._recalc_buf.pop(chamber, None)` 추가**(옛 레짐 표본 폐기).
- **`_seasoning_quiet`(10) 확보 — [v2.3 확정] `EstablishConfig`에 `seasoning_quiet` 필드 추가**(로드 키 = 기존 `limit_engine.seasoning_exclude_wafers` 재사용 · **신규 키 0**). 근거: ⓐ `seasoning_loud`와 A7 조용/요란 **쌍**이라 같은 dataclass 응집이 자연스럽고, ⓑ D3 버퍼 코드가 이미 `establish_cfg.rolling_window_n`을 참조하므로 접근 경로가 한 곳으로 통일되며, ⓒ `self.provisional.cfg` 내부 결합(기각 대안 — None 가드 필요·B6-3 내부 구조 의존)을 피한다. `ProvisionalConfig.seasoning_quiet`(`provisional_mode.py` — 같은 키 로드)는 자기 용도로 유지 — 중복 로드지만 단일 소스는 params 키라 정합. `establish_cfg=None` 구성(provisional 미주입)은 D1 주의대로 트리거 자체가 안 도는 구성이라 D3 적재도 자연 skip.
- **`_post_pm` 단일화 무회귀 근거**: 요란 분기(`_backward`)는 그대로 유지 + PM 사이클상 non-NORMAL 진입 전 `_post_pm`은 PM에서 0 리셋되므로, backward 적재 시점의 `_post_pm` 값은 B6-3-e와 동일(NORMAL 카운트가 섞이지 않음). → **b계열 회귀 안전.**
- **A7 조용 seasoning 라이브 미집행 현황(불변)** — `on_qual_verdict('quiet')`의 `boundary` 저장이 dead store(집행점이 PHASE_1 가드 안, quiet는 NORMAL로 빠짐). 배치(`initial_limits.py`)는 이미 집행 → "라이브에서 안 함"이 정확. **Step7 `_recalc_buf`가 라이브 집행처.** (line 번호는 B6-3-e 리팩터로 이동 — 착수 시 재grep.)
- **부수 입력** — `resolution`: `load_resolutions(meta)` startup 1회, 조회 키 = chamber 제외 `group_key[1:]`. `reset_ref`: 그룹당 `correction_history.reset_ref` → D6 baseline 맵 **재사용**.

### D4. 실행 단위 = 챔버 단위 단일 트랜잭션 \+ 전용 헬퍼

```python
def _maybe_periodic_recalc(self, chamber: str) -> None:
    try:                                          # 게이팅 조회부터 전부 이 안에
        if not self._gate_ok(chamber):            # G1·G2·G3
            return
        any_auto = False
        with self.engine.begin() as conn:         # 45그룹 원자적
            for gk in chamber_groups:
                ...
                if proposal.decision == "auto_applied":
                    apply_auto(conn, proposal); any_auto = True
    except Exception:
        logger.exception("정기 리캘리 실패 — skip(오프셋·SPC·alert 무영향)")
        return
    if any_auto:
        self._reload_after_commit()
```

- 🔴 **반드시 전용 헬퍼로 추출한다.** `_process_wafer`에 인라인하면 `return`이 `collector`(`:455`)·`_persist_tttm`(`:460`)을 스킵하는데 **예외는 안 새서 `_commit`은 정상 실행 → 오프셋 커밋**. 리캘리 실패가 그 wafer의 alert를 조용히 삼킨다.
- 🔴 **게이팅·`reset_ref`·`resolution` 조회도 try 안.** 밖이면 예외가 `_flush` blanket try로 올라가 오프셋 미커밋.
- `_try_phase2_proposal`·`_run_firm_followup`과 동일 패턴(SAVEPOINT 중첩 검증됨).

### D5. `fdc.correction` 발행 안 함 — 내부 리로드만

계약 §0에서 **B는 구독자**이고(`API_Contract_명세서.md:64`), 알릴 상대가 자기 자신이며, 헌법 1-1 ⓑ 요건은 **"이력 기록"이지 발행이 아니다**(`apply_auto`가 `AUTO_APPLIED`·`periodic` 행으로 충족).

```python
_RELOAD_RETRY_MIN_SEC = 30.0                      # 모듈 상단 상수

def _reload_after_commit(self) -> None:
    try:
        limits, _ = control_limits_loader.load(self.engine)
        self.reload_limits(limits)
        self._reload_pending = False
    except Exception:
        self._reload_pending = True
        self._last_reload_try_at = self.clock()
        logger.exception("커밋 성공·리로드 실패 — DB=신규/메모리=구버전. 재시도 예약")
```

- 위험한 건 `reload_limits`(속성 대입)가 아니라 **그 앞의 `load()` DB read**다. B5-1a는 오프셋 보류로 자가 치유되지만 **Step 7은 그 경로가 없다** → `_reload_pending`.
- 🔴 **매 wafer 재시도 금지.** 엔진에 `pool_pre_ping`·`connect_timeout`이 없어(`seed_control_limits.py:159`) DB 다운 시 wafer마다 TCP 타임아웃까지 블로킹 → **Kafka 리밸런스**. 최소 간격 게이트는 `_purge_interval_sec` 캐던스 선례와 동형(`self.clock` = monotonic).

### D6. TTTM `periodic` 오염 차단 \+ 카운터 스태거

> **계보**: B4-2 §9 ①의 이행이다. 원 배정은 **B4-3**이었으나 누락됐고(당시 활성 행 = v1이라 무해), **`periodic`이 실제로 도는 Step 7이 그 전제를 깬다.**

#### D6-a. `center_ref`·`σ_ref`를 쌍으로 주입

`_reverse_rule`의 앵커와 `sigma_ref()`가 **활성 행을 라이브로 읽어** periodic auto를 따라간다. B4-2 **결정 1**이 *"score 분모 = 레짐 수립 행의 σ (**정기 recalc·provisional 추종 안 함**)"* 라 못 박았으므로, 이는 범위 확대가 아니라 **원 설계 이행**이다.

```python
self._baseline: dict[tuple, dict] = {}          # 🔴 __init__ 필수 (없으면 startup AttributeError)

def set_baseline(self, m): self._baseline = m   # {gk: {center, sigma_ref, limit_version}}

def sigma_ref(self, gk):
    ref = self._baseline.get(gk)
    return ref["sigma_ref"] if ref else <기존 활성 행 계산>      # fallback = 현행 동작
```

맵은 Step 7이 이미 조회하는 `reset_ref` 결과를 모아 주입(**추가 쿼리 0**). `reset_ref`는 `initial v1` \+ 최신 리셋(`qual`/`incident`/`APPROVED_APPLIED`)이라 `periodic`·`provisional`에 안 흔들린다.

- 🔴 **`reference_id`도 함께 옮긴다.** `B4-2:178`이 이를 "σ_ref 출처 `limit_version`"으로 정의하는데 현 구현은 활성 행을 싣는다(`tttm_engine.py:242`) → σ_ref만 바꾸면 **분모와 무관한 버전이 `tttm_comparisons`에 기록**(조용한 오참조). `correction_history` 쿼리 2개에 `limit_version` 컬럼 추가 \+ `resolve_reset_ref` 3키화 필요(**추가 쿼리는 0**).
- **등가성은 "오늘 등가"** — 활성 행 == 레짐 수립 행인 현재만 동일. `σ_ref ≤ EPS` skip 가드의 판정 대상이 레짐 행으로 **이동**한다.

#### D6-a-2. baseline 맵 무효화 — `pop(gk)`

승인 적용(`_handle_correction`)이 Step 7 주기와 무관하게 리셋 지점을 만들므로, 무효화하지 않으면 **최대 500장 동안 옛 baseline으로 판정(오탐)**.

```python
self._tttm_baseline.pop(group_key, None)     # reload_limits 직후, 적용된 그룹만
```

- 🔴 **전체 `clear()` 금지.** 승인은 보통 1~3그룹인데 clear는 45×4를 날려, 나머지가 **periodic으로 밀린 활성 행**을 fallback으로 쓰게 된다 — D6-a가 막으려던 바로 그것.
- `_run_firm_followup`에는 넣지 않는다(`control_limits`를 안 쓰고, firm 적용은 앞선 `_handle_correction`이 이미 pop).
- **[v2.2] 선례 참고 — 무효화 훅이 이미 하나 있다.** B4-1 M4가 같은 성격의 훅을 `_run_firm_followup`에 넣었다: 재수립으로 `y_thresholds`가 갱신되면 `y_cache.invalidate(chamber)`(`spc_consumer.py` firm 후속 분기, `getattr` 가드로 미주입=no-op). **대상이 다르다** — 그쪽은 y_thresholds(P99/P95) 캐시, 이쪽은 TTTM baseline 맵. 구현 시 **두 무효화가 같은 이벤트(재수립·승인 적용)에 걸리는지 나란히 확인**할 것. 패턴(`getattr` 가드 + 챔버 단위 무효화)도 그대로 따르면 된다.
- **[v2.3] 맵 구축·재빌드 시점 확정(§11-1 해소)** — **startup 1회 풀빌드 + `reload_limits`가 불리는 모든 경로(B5-1a 승인 적용 · D5 periodic 리로드 · firm 후속)에서 전량 재빌드**(`reset_ref` 일괄 조회 — 리로드는 드문 이벤트라 부담 미미). `pop(gk)`는 승인 직후 즉시 일관성용으로 **유지**: pop~재빌드 사이 fallback = 새 활성 행 = **새 레짐 수립 행이라 등가**(오염 창 0). 이후 periodic auto가 그 그룹 활성 행을 바꿔도 **그 커밋의 D5 리로드가 재빌드를 겸하므로** "pop 구멍을 fallback이 periodic 행으로 따라가는" 재오염 경로가 구조적으로 닫힌다. 발동 시에만 채우는 안(기각)은 게이팅에 종속돼 그룹별 σ_ref 소스가 갈림 — B4-2 결정 1 준수가 복불복이 된다.

#### D6-b. `feed` window flush에서 자동 적용분 제외

`limit_version` 변경 시 `st.window.clear()`(20장) → `min_fill`(10)까지 판정 유예. **정기 리캘리는 같은 운전점에서 자만 다시 잰 것**이라 옛 점이 유효하다(Nelson은 같은 자리에서 "버퍼 유지").

- 🔴 **판별식은 `trigger_type`이 아니라 `is_reset_point`.** `apply_approved`가 `trigger_type`을 승계하므로(`approval_apply.py:160`) "상한 초과 **승인된** periodic"까지 flush를 건너뛰는 역방향 오류가 난다. *(v2.2 정정: 구 표기 `recalc_writer.py:110`은 오기 — `apply_approved`는 `approval_apply.py:71` 정의·승계는 `:160`)*
- 🔴 **술어는 ⓐ\+ⓑ 둘 다.** `reset_ref`는 2-소스 병합이고, `initial` v1 행은 `limit_corrections`에 대응 행이 아예 없어(`seed_control_limits.py:101`) ⓑ만 쓰면 **`False`로 평가**된다.

```sql
EXISTS (SELECT 1 FROM limit_corrections lc
         WHERE <gk 5컬럼 일치> AND lc.limit_version_after = cl.limit_version
           AND (lc.trigger_type IN ('qual','incident') OR lc.status = 'APPROVED_APPLIED'))
OR (cl.trigger_type = 'initial' AND cl.limit_version = 'v1')     AS is_reset_point
```

`EXISTS`를 쓴다 — JOIN이면 fan-out 시 `control_limits_loader.py:53`이 마지막 행으로 **조용히 덮어쓴다**(ORDER BY 없음).

#### D6-c. 챔버 카운터 스태거 — **첫 임계만 지연**

4챔버가 동시에 500을 찍으면 같은 그룹이 동시 auto → window 동시 flush → `members < MIN_FLEET_CHAMBERS(2)` → **fleet median 붕괴**.

```python
chambers = sorted({gk[0] for gk in self.limits})            # DB 유래·하드코딩 없음
stagger  = chambers.index(ch) * (interval // max(len(chambers), 1))
threshold = interval + stagger if not self._first_fire_done[ch] else interval
```

첫 발동 = 500·625·750·875장. 🔴 **오프셋을 카운터 초기값으로 주면 안 된다** — SIM_CH_4가 125장에서 발동해 **D1의 락스텝 근거가 깨진다.** `.index()`는 `ch` 부재 시 `ValueError`이므로 total function으로 감쌀 것.

---

## 4. 구현 흐름 (라이브 무영향 → 영향)

| 단계 | 내용 | 라이브 영향 | 파일 |
|---|---|---|---|
| **S1** | 순수 조각 — resolution 로더, baseline 맵 빌더, 스태거 계산 | 없음 | 신규 헬퍼 |
| **S2** | `load()`에 `is_reset_point` 파생 플래그(`EXISTS`, ⓐ\+ⓑ) | 없음(소비자 0) | `control_limits_loader.py` |
| **S3** | `set_baseline()` \+ `sigma_ref()`·`_reverse_rule` 맵 경유 \+ `feed` flush 조건 \+ `reference_id` | 없음(맵 비면 현행 동일) | `tttm_engine.py` |
| **S4** | `reset_ref` 반환 3키화(`limit_version` 추가) | 없음(additive) | `correction_history.py` |
| **S5** | `_post_pm` 단일화 \+ 버퍼 적재 | **있음** ⚠️ 최대 위험 | `spc_consumer.py` |
| **S6** | 트리거·게이팅 3종·분기·트랜잭션·리로드·baseline 주입·`pop(gk)` | **있음** — 기능 점등 | `spc_consumer.py` |

**kill switch**: `SPC_PERIODIC_RECALC_ENABLED` env(기본 `true`, `SPC_REQUALIFIED_LIVE` 선례). 비상 차단·실험 통제용이며 상시 off를 전제하지 않는다.

---

## 5. 계약 정합 · config

**계약 변경 0** — `fdc.correction`·`fdc.alert` 미발행/미변경 · `control_limits`·`limit_corrections` **스키마 무변경** · `incidents` **read-only**.

**사용 키 (전부 기존, 신규 0)**: `recalc_interval_wafers`(500·D1) · `rolling_window_n`(500·D3) · `seasoning_exclude_wafers`(10·D3) · `reset_delta_max_sigma`(0.5) · `reset_cum_max_sigma_per_cycle`(1.0) · `recalc_deadband_k_se`(2) · `spc.min_group_n`(30)

**모듈 상수**(판정 미개입 관측·방어 임계에 한함): G2·G3 경과일, `_RELOAD_RETRY_MIN_SEC`

---

## 6. 테스트 플랜

### 6-1. 회귀 기준선 (필수 — S5·S3 전후 대조)

| 대상 | 기준선 |
|---|---|
| b계열(establish·provisional·shadow) | **93 passed** (py3.12 실측 2026-07-29) — `_post_pm` → `WaferSample.post_pm_count` → `select_establishment_sample` 필터로 파급. ※ 착수 직전 재측정할 것(수치가 다르면 그 값이 기준선) |
| TTTM 계열 | 현행 전량 |
| `control_limits_loader` 소비자(nelson·tttm·recalc·provisional) | additive 확인 |

> ⚠️ **Python 3.11 이상에서 채점.** 3.10은 Nelson `fromisoformat` "Z" 아티팩트로 대량 실패(코드 무관).

### 6-2. 신규 테스트

**D1** 499/500/1000장 텀블링 · 발동 후 0 리셋 · **PM 시 카운터 리셋**(480에서 PM → 20장 발동 없음) · 스태거 첫 발동 500·625·750·875 \+ **전부 버퍼 500 full** · 게이팅 skip 시에도 카운터 리셋

**D2** G1 3상태 skip / NORMAL 통과 · G2 그룹 단위 skip(같은 챔버 타 그룹 진행) · **G3 `actioned`·`closed` 통과** / `open`·`analyzing`·`pending`·`reopened` skip / 행 없으면 통과 · 장기 가드 WARNING 1건·상태 변경 0

**D3** NORMAL에서도 `_post_pm` 증가 · 조용 복귀 후 1~10장 미적재·11장부터 적재 · **요란 `_backward` 기존과 동일**(회귀) · 재전달 dedup · **`setdefault` 경로 KeyError 0**(restore 재시작) · 빈 `points` 슬롯 미소모 · PM 시 버퍼 pop

**D4** 30번째 그룹 예외 → 앞 29개 롤백 · 발동 전체 예외 → 로그만, **오프셋 커밋·`_persist_tttm`·collector 정상** · 게이팅 쿼리 실패 시에도 오프셋 정상

**D5** auto ≥1 → `reload_limits` 1회 · 전부 no_change → 미호출 · **`with` 밖 호출 검증**(트랜잭션 중 0회) · 커밋 실패 → 미호출 · `load()` 실패 → `_reload_pending` \+ 최소 간격 후 재시도 · Kafka producer 호출 0

**D6** 맵 주입 후 `_reverse_rule`·`sigma_ref()` 맵 값 사용 / 미주입 fallback · **등가성**(활성 행 = 레짐 행일 때 score·rollup·reverse 동일) · `periodic`\+`AUTO_APPLIED` → window 유지 / **`periodic`\+`APPROVED_APPLIED` → flush**(핵심) / `initial` v1 → flush · `pm_count` 증가는 여전히 flush · `pop(gk)` 후 그 그룹만 fallback · loader 술어가 `reset_ref` ⓑ와 동일 결과

**통합** 4챔버 × 1,500 wafer → 챔버당 3회 발동·동시 발동 0·`_fleet_median` 붕괴 0 · auto 후 Nelson이 새 관리선으로 판정

---

## 7. 헌법 체크

| 조항 | 판정 |
|---|---|
| **1-1 자동 예외** | ✅ ⓐ 상한(`recalc_engine.py:156-168`, 값은 config) ⓑ `trigger_type='periodic'` 이력(같은 트랜잭션). **승인 없이 관리선을 바꾸는 코드 0** — `record_proposed`는 `control_limits` 미접촉 |
| **1-1 승인 경로** | ⚠️ **조건부·B 경계 밖.** `_INSERT_CORRECTION`에 `incident_id`가 없고 `approval_records.incident_id`는 NOT NULL(`db/init.sql:246`) → **상태머신 구조적 진입 불가.** B 보증은 "승인 없이는 적용 안 됨"까지. 🟡 헌법 1-1·1-4가 승인을 **Incident 전제**로 설계 → **비-Incident 조치안 경로 부재 = PM 결정 필요** |
| **1-2 / 1-3 / 2-1 / 2-2 / 3-2 / 3-3 / 6-2** | ✅ alert 미발행 · C65 미사용 · 계약·스키마 무변경 · SHAP 무관 · 기존 루프·격리 유지 |
| **1-4** | ⚠️ **미충족 의존**(N/A 아님). 🟡 PM이 `limit_corrections` 폴링 UI를 만들면 Phase 2의 45 PROPOSED가 **"동시 pending 1건"과 충돌** |
| **3-1** | ✅ 코드 4파일 전부 B 소유. `incidents`·`orchestrator`는 read-only. 🔺 **§9 P14가 PM 소유 `docs/` 수정 → PM 승인 별도** |
| **4-1 정신 / 6-4** | ✅ DEACTIVATE → 새 버전 INSERT, 덮어쓰기 0 |
| **4-3** | ✅ §9 P-목록이 이행 목록 |
| **6-1** | ✅ config 신규 키 0 · `print` 0. ⚠️ 6-4는 "매직 넘버는 전부 params.yaml"이라 더 강함 → **판정 미개입 관측·방어 임계에 한해** 모듈 상수(선례 `tttm_engine.py:33-37`) |
| **6-4** | ✅ 신규 식별자 전수 합치(`is_reset_point` 불리언 `is_*` 등) · 센서 C코드 · 채번 B 유지 |

---

## 8. 분리 요약

**B 확정** — D1~D6 전부. G3 크로스파트는 코드 대조로 해소(read-only).

**외부 대기 (진행 무관)**

| 대상 | 항목 |
|---|---|
| PM | `limit_corrections` PROPOSED **표출·폴링 경로**(부속 §2 X5) — B는 기록까지가 설계 경계. ⚠️ 45개 PROPOSED ↔ 헌법 1-4 충돌 주의 |
| PM | **Incident lifecycle 종결 경로 부재**(`actioned` 출구 0·`verifying` 미구현) → `docs/adr/ADR-0001-…` 권고(부속 §2 X6) |
| PM | Dashboard용 `limit_corrections`·`control_limits` 조회 엔드포인트 미구현 — D5의 "테이블 read로 완비" 논거가 현재 미구현 전제 |
| PM | `db/init.sql:376-399` `y_thresholds` **TEMP 블록** PR 혼입 주의 |
| PM | 헌법 3-1 `src/common` 소유 등재 |

**이월** — 카운터 영속화(B7-1) · **G4 게이팅**(진행 중 edge 에피소드 skip — 에피소드 open 비율 미실측, 리캘리 상시 굶을 위험) · **Step 7b(shadow 채점)**

---

## 9. 파급 문서 갱신 (구현 PR과 함께)

| 구획 | 항목 |
|---|---|
| **① PR 대상** | **P1** `params.yaml:32` A9 주석("코어 미사용·B5-1" → Step 7 소비) · **P2** loader docstring 6키→7키 · **P3** `on_qual_verdict` 주석("실제 제외는 b" → **Step 7**, 배치 소비처는 유지) · **P4** B6-3-c(`_post_pm` 가드 밖) · **P7** B4-2 §9 ①(이행처 B4-3→Step 7) · **P8** B4-2 §48·§71·결정1(공급원 = 주입 맵) · **P8b** B4-2 **§3-5**(`:128-132`·`:225`·`:286` — `trigger_type` 축 → `is_reset_point`) · **P9** B5-1a(`_tttm_baseline.pop(gk)`) · **P10** B6-3-c(`_try_phase2_proposal` ↔ G2 상호작용) · **P11** 로드맵(동반 ⓐ=G2가 자기 경로만 / ⓑ=`is_reset_point`) · **P15** `README.md:302,306` · **P16** B4-3 설계`:215` · **P17** B4-3 플랜`:60`(로드 주체 = **consumer 직접**으로 확정 — v2.3 ①, `RecalcConfig` 불변) · **P18** 역할분담`:138`("미배선이라 무해" 소멸) · **P19** **헌법 7장 방지규칙**(아래) |
| **② PM 승인** | **P14** `docs/config_파라미터_합의안_v1.md` **A6** — "미탐 0건" stale(코드는 오탐 단일 기준) |
| **③ 리포 외** | **P12** `CLAUDE.local.md`(git 미추적) · **P13** 핸드오프(저장소 부재) |

> ⚠️ P11 대상 `notes/B_로드맵_진행상황.md`는 현재 **git 미추적** — PR 전 `git add`.

**P19 — 헌법 7장 방지 규칙 (의무, 당사자 1인 승인 머지 가능)**

- ❌ 설계 문서·docstring의 상태값 열거를 근거로 SQL 술어 작성 → ✅ **`SET`/`UPDATE` 실제 코드 지점을 grep해 대조 후 작성**
- ❌ best-effort 실패 처리를 호출자 함수에 인라인 → ✅ **전용 헬퍼로 추출**(`return`이 후속 부수효과를 삼키는데 예외는 안 나서 오프셋은 커밋됨)

---

## 10. Git · PR (헌법 5장)

현 브랜치 `feat/common-contextscore`는 **2026-07-28 dev 머지·Step5b 커밋 완료**(동기 상태). Step 7 코드는 전부 `src/agent_b_spc/`이므로 **별도 브랜치로 분리**해 리뷰 가능한 단위로 만든다.

| 항목 | 값 |
|---|---|
| 브랜치 | **`feat/agent-b-periodic-recalc-trigger`** (신규) → 대상 **`dev`** |
| PR 분할 | **PR-1 = S1~S4**(additive·라이브 무영향) / **PR-2 = S5~S6**(점등) |
| 제목 | `[팀원B] 정기 리캘리브레이션 라이브 트리거 배선` |
| 커밋 | `feat: 정기 리캘리 트리거·무이상 게이팅 3종` · `fix: TTTM periodic baseline 오염 차단` · `docs: Step 7 파급 문서 현행화` |
| 리뷰 | 1인 \+ CI. **P14는 PM 승인 별도** |

**PR 전 체크** — `y_thresholds` TEMP 블록 diff 미포함 · `notes/` `git add` · §9 ① 구획 전부(특히 P19) · b계열 **93 passed**(3.11\+) · 30분\+ 디버깅 시 **TSR**(헌법 8장, S5 유력)

---

## 11. 열린 항목 (착수 전 확정) — **[v2.3] 전부 해소**

1. ✅ **baseline 맵 구축 시점 — 확정(v2.3)**: startup 1회 풀빌드(`main`, loader.load 직후 · S1 순수 빌더) \+ `reload_limits` 전 경로 동반 재빌드. 상세·재오염 폐쇄 근거 = **D6-a-2 [v2.3]**. (기각: 발동 시 지연 구축 — 게이팅 종속으로 그룹별 σ_ref 소스가 갈려 결정 1 준수가 복불복.)
2. ✅ 스태거 계산 시점 — **startup 1회 고정 확정**(`.index()` `ValueError`를 startup에서 조기 노출).
3. ✅ `recalc_interval_wafers` 로드 주체 · `seasoning_quiet` 확보 경로 — **D1·D3 [v2.3]으로 확정.**

---

## 개정 이력

> 덧붙이기는 여기에만.

- **2026-07-28 (v1~v1.7)**: 초안 + 검증 4라운드 반영.
- **2026-07-28 (v2.0)**: **실행 문서로 압축** — 검토 근거·기각 기록은 부속으로 분리, D6 shadow 채점은 **Step 7b로 분리**.
- **2026-07-28 (v2.1)**: **dev 머지(B6-3-e·Step5b) 반영** — D3 재설계(`_drive_provisional` 이미 존재·`_post_pm` 요란 가드 안·컷오프 `_settled_cutoff` → 조용 `_recalc_buf` 분기 신규+단일화). D1 line 갱신(:447→:449·:490-494→:499-504). 검증 line(collector :455·persist :460·init.sql :246)·§6-1 기준선 77→**93 passed**·§10 git 상태. 여전히 정확: approval_graph :352·control_limits_loader :53·tttm :242·seed_control :159(dev 머지 미변경). 이동만: provisional_mode :139/:219·tttm 상수 :34-38→:33-37. 유효: y_thresholds TEMP(`init.sql:376`)·`recalc_interval_wafers` 미로드(P17).
- **2026-07-29**: **템플릿(`_스펙플랜_템플릿_v1`) 3단 구조로 재편** — §0 결정 요약(정본) 신설, 개정 이력 하단 분리, 메타 테이블 정리(성격 행 추가·개정/v2.1 행 → 개정 이력 이동). 본문 D1~D6·부속 무변경.
- **2026-07-29 (v2.2)**: **P6-1(Incident lifecycle 종결) 반영 · 코드 재대조.** ⓐ **D2 G3 근거 교체** — PM이 `actioned → verifying → closed`를 완성(`approval_graph.py:418` + grouper sweep)해 "출구 없음·영구 차단" 근거가 소멸. **술어(`NOT IN (closed,actioned)`)는 유지**, 근거는 "순간 상태 + 크래시 fail-safe"로 교체(옛 근거 잔존 시 잘못된 되돌림 위험 — 명시). ⓑ **`verifying` 차단 신규 명문화** — 조치 효과 관측 창 오염 방지. 봉쇄 기간 실측(`verify_close_sec` 600s·sweep 15s·리캘리 500 wafer)으로 현 설정 무영향 확인, 튜닝 시 영향 → 부속 **X7** 신설. ⓒ **D6-b 앵커 오기 정정** — `apply_approved`는 `recalc_writer.py:110`이 아니라 **`approval_apply.py:71`(승계 `:160`)**. ⓓ **§6-1 기준선 97→93 passed**(py3.12 실측) + 착수 직전 재측정 지시. ⓔ **D6-a-2에 M4 선례 추가** — `y_cache.invalidate` 훅과 나란히 확인(대상 다름: y_thresholds 캐시 vs TTTM baseline). ⓕ 전제 행 현행화(Step 4공통·5·5b·M4 구현 완료). **재검증**: `spc_consumer` 앵커(:449·:455·:460·:486·:499-504·:510)·`approval_graph:352`·`control_limits_loader:53`·`tttm_engine:242`·`init.sql:246/:376` **전부 유효**. `recompute_group` 라이브 호출 **여전히 0건**·`_recalc_buf`/`is_reset_point`/`set_baseline` **미존재**(D1~D6 전제 불변).
- **2026-07-29 (v2.3)**: **착수 전 확정 3건 해소 — "구현 대기" → "착수 가능" 전환.** ① **P17**: `recalc_interval_wafers` 로드 주체 = consumer 직접(`_load_params_dict` 재사용 · purge 캐던스 선례 동형 — `RecalcConfig` 불변·코어 순수성 유지. 기각: RecalcConfig 필드 추가 = 코어가 로드만 하고 안 쓰는 캐던스 키 혼입 / 신규 dataclass = 필드 1개에 과잉). ② **§11-1**: TTTM baseline 맵 = startup 1회 풀빌드 \+ `reload_limits` 전 경로(B5-1a 승인·D5 periodic·firm 후속) 동반 재빌드 — `pop(gk)`~재빌드 사이 fallback=새 레짐 행(등가)이라 오염 창 0, periodic 재오염 경로 구조적 폐쇄(D6-a-2 [v2.3]). ③ **D3**: `seasoning_quiet` = `EstablishConfig` 필드 추가(기존 키 `seasoning_exclude_wafers` 재사용·신규 키 0. 기각: `provisional.cfg` 내부 결합 / consumer 직접 로드 = 도메인 파라미터를 캐던스 취급). \+ **D2에 로컬 P6-1 미머지 재확인 주석**(verifying 세터·sweep·`verify_close_sec` 부재 — 술어는 양 상태 동일·구현 무방) · D1에 provisional 미주입 구성 주의 · 문서 위치 `spec/_archive` → `Docs/` 복귀(_archive README 취지 = Step 4·5·5b 승계분 한정, Step 7 계열은 미구현 현역 문서라 오배치. 부속 갭 문서·7b 동반 이동).
