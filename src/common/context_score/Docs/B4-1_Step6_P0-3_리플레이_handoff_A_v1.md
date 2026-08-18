# P0-3 리플레이 실행 handoff — B → A

> 작성: 팀원 B(송아름) · 2026-07-30 · 대상: 팀원 A(민지)
> 목적: **P0-3 라벨 데이터셋 생성**(시나리오 리플레이 → `joined` 덤프 + 라벨)을 A가 실행할 수 있도록,
> B쪽 준비 완료 사항 + 실행 설정 + 요청을 한 장으로 정리.
> 근거: 카탈로그 `B4-1_Step6_테스트케이스_카탈로그_v1.md` P0-3·§8 · 채점기 `analysis/step6/scorer.py`

---

## 0. 한 줄

**B 덤프는 준비 끝(①).** A는 아래 설정으로 **시뮬레이터 + B 컨슈머 + A-PRED 컨슈머**를 단일로 띄우고,
`SPC_JOINED_DUMP_PATH` 만 걸면 재채점용 `joined` JSONL이 쌓인다. **딱 하나 부탁**: `sim_events`에
`duration_wafers`(또는 시나리오 YAML)만 얹어달라.

---

## 1. B가 끝낸 것 — ① 덤프에 라이브 판정 캡처 (blocker 해소)

리플레이는 길어서(≈13.7h) **끝난 뒤 붙일 수 없는 값**이 있다. `score`는 오프라인 재현되지만,
`verdict`(is_crazy — 런타임 `y_cache` P99 의존)·`alert_ids`(런타임 채번·Phase 억제)는 **사후 복구 불가**.
→ `alert_seam.py`가 리플레이 중 이 값들을 덤프에 **함께 캡처**하도록 완료했다.

- 위치: `src/agent_b_spc/alert_seam.py` (`_dump_record`, `collect()` 끝에서 1회)
- **flat 스키마** — 모드 A(`rescore.load_joined`)·모드 B(`replay.py`)가 **무변경**으로 소비 (추가 키 무시)

---

## 2. 덤프 스키마 (JSONL — 1줄 = wafer 1건)

```jsonc
{
  // ── joined 필드 (기존) ──
  "wafer_id": "C64_10231",
  "chamber_id": "SIM_CH_3",
  "recipe_id": "C6_0",
  "ts": "2026-07-28T01:00:00+00:00",
  "violations": [ { "rule_id": "N1", "sensor_id": "C11", ... } ],   // Nelson 위반 dict 전체
  "tttm": { "score": 2.13, "top_gap_sensor": "C11", ... } | null,
  "prediction": { "predicted_c65": 1500.0, "anomaly_score": 0.15,
                  "shap_top3": ["C11"], "phase": ..., "p95_threshold": ... } | null,
  "is_transient": false,
  "is_qual": false,
  "chamber_wafer_index": 231,        // ★ 답안지(sim_events.injected_at_wafer_index) 조인 키

  // ── ① 라이브 판정 (신규) ──
  "score": 26,                       // 비-qual만 int(v0 라이브 점수) · qual = null
  "verdict": { "pred_hit": true, "predicted_c65": 9999.0, "threshold": 1572.0, ... } | null,  // crazy면 dict
  "alert_ids": ["ALERT-20260728-CH3-0007"],   // 발행 alert_id (dry-run도 채번) · 미발행·qual = []
  "skip_reason": null                // "is_qual" | null
}
```

- **`chamber_wafer_index`** = 리플레이 시작부터의 챔버별 통산 순번(1-based). 답안지 조인 키니 절대 필요.
- **`score`=null·`skip_reason`="is_qual"** = Qual wafer. 채점을 **안** 한다(라이브 기여도 로그 오염 방지).
  단 덤프엔 **남는다** — Qual 억제 검증(T4)의 모집단.
- **`alert_ids`=[]** = 미발행(Phase 0 억제 / 게이트 무관 — B는 위반 전건 발행이나 억제 시 빈 배열).

---

## 3. 리플레이 실행 설정 (A)

### ② 덤프 켜는 법
- 환경변수 **`SPC_JOINED_DUMP_PATH=<파일경로>`** 설정 후 B 컨슈머 실행.
  - 미설정이면 **완전 no-op** (라이브 무영향).
  - JSONL append. 덤프 실패는 **흡수 + warning만** → 알람 경로 안 막음.

### ③ 리플레이 구성
| 항목 | 값 | 이유 |
|---|---|---|
| `publish_enabled` | **false** | 조립·적재만(dry-run). 실제 `fdc.alert` 발행 안 함 (카탈로그 §8-4) |
| **A-PRED 컨슈머** | **반드시 동반** | B가 `fdc.prediction` 자동 소비·조인 배선 완료(Step3b). 없으면 `prediction` 전량 null → **AE·pred 축 0 반쪽 데이터** |
| 컨슈머 수 | **단일** | `alert_id` 채번 = `spc_violations` max+1 이라 스케일아웃 비안전 (카탈로그 §8-5) |
| 데이터셋 | 시나리오 7종 + **무이벤트 정상 30일** + T7 변형 4종 | P0-3 ⓐⓑ + T7 강도 스윕 |

시나리오: `src/simulator/scenarios/` (`drift_c11`·`hard_fault_spike_c31`·`oscillation_c62`·
`multi_chamber_common_c17`·`alarm_storm_ch2`·`qual_loud_ch4` + `qual_quiet_ch1`).

### 환경 전제 (리플레이 전 켜져 있어야)
- **DB 실행 + `control_limits` 시딩** (4챔버×45그룹 — B 완료됨, `seed_control_limits`)
- **Kafka 브로커** 실행 (P0-3는 라이브 리플레이)

---

## 4. 🙏 A에게 요청 — 1개

**`sim_events`에 `duration_wafers`(또는 종료 wafer index)를 넣어주세요.**

- 채점기(`scorer.load_sim_events`)가 injected/grace/post 창을 계산하려면 주입 **지속 길이**가 필요하다.
  없으면 drift·shift·oscillation 시나리오는 **spike(duration=1)로 오판** → 채점 불가.
- **대안 OK**: `sim_events`를 못 고치면 **시나리오 YAML을 같이 넘겨주세요.** `scorer.load_sim_events(...,
  scenarios={scenario_id: yaml_dict})`로 `duration_wafers`를 YAML에서 보충한다.

---

## 5. 스코프 참고 (blocker 아님 — 예상된 것, 카탈로그 §8-1)

- **anomaly는 A3-3(실 AE 값) 전까지 dummy(0.01~0.15)** → crazy anomaly arm·AE 축 e6은 실효 전.
- `pred_weight: null` → pred 축도 v0에서 0.
- 즉 **이번 데이터셋 = SPC·TTTM 축 완전 + pred-ready**(덤프가 `predicted_c65` 실값을 잡아두므로 나중에
  pred 축 켤 때(T21) **재리플레이 불필요**). AE 실축 검증(T8·T12·T13 일부·G5ⓐ)은 A3-3 이후 별도.

---

## 6. 체크리스트 (A 실행 순서)

- [ ] DB 실행 + `control_limits` 시딩 확인 (B 완료 — 상태만 확인)
- [ ] Kafka 브로커 실행
- [ ] `sim_events`에 `duration_wafers` 추가 **또는** 시나리오 YAML 확보
- [ ] `publish_enabled: false` 확인
- [ ] `SPC_JOINED_DUMP_PATH=<경로>` 설정
- [ ] **A-PRED 컨슈머 + B 컨슈머 + 시뮬레이터** 단일로 기동 (시나리오 7종 → 정상 30일 → T7 4종)
- [ ] 덤프 JSONL 생성 확인 (한 줄 = wafer 1건, 위 §2 스키마)
- [ ] → `analysis/step6/rescore.py`(모드 A)·`scorer.py`로 재채점·채점
