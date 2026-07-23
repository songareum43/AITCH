# AE 실연동 구현계획 v1 — Kafka 구동 → `fdc.prediction` 주입 → DB 적재

> 작성: 2026-07-23 · 팀원 A 트랙 (A3-3 후속)
> 대상: `src/agent_a_mlops/Autoencoder/` (ae_v3 최종 확정 번들, REPORT_06_FINAL)
> 목표: consumer의 **더미 drift/anomaly 값을 ae_v3 실값으로 전환**하고, 시뮬레이터 → Kafka → 추론 → `fdc.prediction` → `wafer_predictions` 적재까지 전 구간을 실구동으로 검증한다.
> 선례 문서: `../lean85/lean85_main_머지_계획_v1.md` (lean-85 실연동, PR②)

---

## 0. 범위

**포함**: AE 추론 실연동(consumer 통합) · 모델 번들 정식 배치(헌법 4-1) · 통합 리허설 runbook · 계약/문서 동기(1단계).
**제외(후속)**: CT② 재학습 트리거 연동(Qual 검증+승인 필수 — 헌법 3-3 ②), DriftTracker 상태 영속화, `ae_*` 확장 필드 계약 승인(2단계, §P5).

---

## 1. 현재 상태 (2026-07-23 코드 기준 — 확인 완료)

| 구성요소 | 상태 | 근거 |
|---|---|---|
| 인프라 | ✅ 완비 — Kafka(KRaft)+토픽 6종 자동 생성(kafka-init)+PG(init.sql)+Kafka UI+Qdrant+**prediction-sink 컨테이너** | `docker-compose.yml` |
| C65 예측 | ✅ 실연동 완료 — `consumer.py`가 `fdc.raw` 구독 → lean-85 예측 → `fdc.prediction` 발행 | `consumer.py` (PR②) |
| **AE 값** | ❌ **더미** — `drift_score`·`anomaly_score` = `random.uniform` (`TODO(A3-3)`) | `consumer.py` `build_message()` |
| DB 적재 | ✅ 가동 — sink가 `fdc.prediction`+`fdc.actual` → `wafer_predictions` UPSERT. **AE 부분 병합(COALESCE) 이미 설계됨** | `prediction_sink.py` |
| AE 번들 | ⚠ 부분 — `model_seed42.pt`·`scaler.pkl`·`calib.json`·`feature_spec.json`만 동봉. **`scorer.npz`·`drift.json`·`manifest.json` 없음** | `artifacts/` (ls 확인) |
| 모델 정식 배치 | ❌ 미배치 — `models/anomaly_ae/`는 README만 (배치 규칙 명시됨) | `models/anomaly_ae/README.md` |
| config 키 | ❌ 없음 — `params.yaml`에 AE 번들 경로 키 부재 (`lean85.model_search_glob`만 존재) | `config/params.yaml` |

**핵심 판단**: 인프라·DB 경로는 이미 살아 있다. 남은 일은 ① 번들 완성(P0) → ② 정식 배치(P1) → ③ consumer 실값 전환(P2) → ④ 검증(P3·P4) → ⑤ 계약·문서·PR(P5)뿐이다.

---

## 2. 아키텍처 결정

### 2-1. 통합 방식 = A안 (consumer.py 내 통합) — 확정 근거 있음

wafer flush 시점에 lean-85 예측과 AE 스코어를 **같은 프로세스에서 계산해 메시지 1건으로 발행**한다.

- 근거: `models/anomaly_ae/README.md`가 이미 "consumer 연동: `LEAN85_AE_MODE` … 실값 전환"으로 방향을 명시. consumer에 스위치(`LEAN85_AE_MODE`)와 더미 자리도 준비돼 있음.
- 장점: wafer 버퍼링 로직 재사용(이중 버퍼 없음), 메시지 1건(순서 문제 없음), sink 변경 불요.
- 대안 B안(별도 AE consumer + AE-only 메시지): sink의 wafer_id UPSERT 병합이 이미 지원하므로 언제든 분리 가능. **AE 추론이 C65 경로를 흔드는 문제가 실측되면 그때 분리** (전환 비용 낮음).

### 2-2. 계약 매핑 — 기존 필드에 주입 (1단계는 스키마 변경 없음)

`fdc.prediction` 변경 금지 필드(wafer_id·c65_predicted·**drift_score**·shap_top3)를 유지하고, AE 출력을 기존 필드에 매핑한다.

| ae_v3 출력 (§11-2) | fdc.prediction 필드 | wafer_predictions 컬럼 | 단계 |
|---|---|---|---|
| `ae_drift_score` (EWMA, [0,1]) | `drift_score` | `drift_score` | **1단계 (즉시)** |
| `ae_score` (캘리, [0,1], 0.2=Qual 임계) | `anomaly_score` | `anomaly_score` | **1단계 (즉시)** |
| `ae_raw`·`ae_top_channels`·`ae_model_version`·`ae_calib_version`·`transient_context` | 신규 필드 | ALTER 추가 | 2단계 — **계약 §2-2 절차** (PR 사유 + 소비자 B 리뷰 승인 + 문서 동시 갱신) |

> ⚠ 1단계도 **의미 변경**이다 (더미 난수 → 실분포). 스키마 승인은 불요하지만 소비자 영향 공지는 필수 — §P5-1.

### 2-3. AE 입력 재구성 — `fdc.raw` → ae_pipeline 스키마

`extract_features`(D=83)·`prepare_frame`(dedup 가드 `(C64,C7,C46)`)이 요구하는 컬럼과 소스 매핑:

| AE 요구 컬럼 | fdc.raw 소스 | 비고 |
|---|---|---|
| `C64` | `wafer_id` | 멀티챔버 접미사(`…_CH_3`) **그대로 사용** — wafer 그룹 키라 무해 |
| `C7` | `step` (top-level) | Step4 창 분리 기준 |
| `C42` | `stabilization_flag` (top-level) | 과도/정착 분리 (불가침 5) — 피처 입력은 아님(마스크 전용) |
| `C46` | `seq_in_step` (top-level) | dedup 가드 + 정렬 |
| `C10` | 수신 `timestamp` | **정렬 전용** — AE는 시간 피처가 없어 wall_clock 무해 (lean-85의 §6-2 이슈와 다름) |
| `C24` | `chamber_id` (top-level) | `score_wafers(chamber_col="C24")` + DriftTracker 키 |
| 물리 센서 | `sensors{}` | 정착 연속: C11·C17·C9·C52·C15·C16·C31·C63·C58·C57 / 과도: C18·C27·C32·C61·C62 / 기타: C54·C56·C49·C50·C59·C60 — 전부 sensors에 포함됨 (message_builder DROP 목록과 교차 확인 완료) |

---

## 3. 구현 순서

### P0. 번들 완성 + 오프라인 스모크 *(코드 0줄 — 자산 준비)*

동봉 frozen 번들은 그대로는 못 쓴다. `AEModel.from_bundle()`은 `scorer.npz`와 `drift.json`을 **무조건 로드**하므로 둘 다 먼저 만들어야 한다.

1. **원 학습셋 확보**: `merged_data_v3.parquet` — ⚠ **이 repo `Data/`에 없음** (원 작업 폴더 자산). A 로컬에서 확보해 임시 경로에 둔다 (repo 커밋 금지 — 대용량·원천 데이터).
2. **scorer.npz 재구성** (1회):
   ```bash
   cd src/agent_a_mlops/Autoencoder
   python -m ae_pipeline.infer build-scorer --bundle ./artifacts --data <경로>/merged_data_v3.parquet
   ```
   완료 기준: **VAL 해시 `fa500f3d` 일치** 출력 (불일치면 `--force` 금지 — 데이터 버전부터 확인).
3. **drift.json 생성**: ⚠ **코드 확인 결과 `build-scorer`는 scorer.npz만 생성한다** (README의 "build-scorer 시 생성" 문구와 불일치 — 실제 생성 경로는 retrain뿐). 1회용 유틸 스크립트로 보완:
   - VAL 정상 wafer를 `AEModel`(scorer 재구성 후)로 스코어링 → `calibration.apply_calibration` → `drift.fit_drift_baseline(scores)` → `save_drift(cfg, artifacts/drift.json)`.
   - 완료 기준: `baseline_B0 ≈ 0.130` (ae_config.yaml 기록값과 대조, 오차 소수 셋째 자리 이내).
   - 이 스크립트는 `ae_pipeline/` 옆에 `make_drift.py`로 커밋 (재학습 전까지 재사용) + README 문구 정정.
4. **manifest.json 생성**: ⚠ 동봉 번들에 manifest도 없다 (ls 확인). `build-scorer`는 manifest가 **있을 때만** 갱신하므로 신규 생성 필요 — `make_drift.py`에 함께 구현:
   ```python
   io_bundle.write_manifest("artifacts", {"ae_model_version": "z16_rev3_seg1",
                                          "ae_calib_version": "calib_v1"})
   ```
   (이 두 키는 `from_bundle()`이 읽어 `fdc.prediction` 2단계 필드의 소스가 됨. 순서 중요: **scorer·drift 생성 후** 마지막에 작성 — 해시가 최종 세트를 지문화.)
5. **무결성·스모크**:
   ```bash
   python -m ae_pipeline.infer verify --bundle ./artifacts
   python -m ae_pipeline.infer score --bundle ./artifacts --data <경로>/merged_data_v3.parquet --head 5
   ```
   완료 기준: verify 전 항목 ✅ / score 출력이 REPORT_06 기록 분포와 정합 (정상 wafer ae_score ≪ 0.2).

### P1. 모델 정식 배치 (헌법 4-1 — 타입-우선)

1. 완성된 번들 7파일(`model_seed42.pt`·`scaler.pkl`·`scorer.npz`·`calib.json`·`drift.json`·`feature_spec.json`·`manifest.json`)을 **`models/anomaly_ae/ae_v1/`** 로 복사 (덮어쓰기 금지 — 신규 폴더).
2. `models/CHANGELOG.md` "이상탐지 AE" 섹션 등재: 버전(`z16_rev3_seg1`/`calib_v1`), 날짜, 담당자, 임계(0.2), 사유. `models/anomaly_ae/README.md` 상태를 "미배치 → ae_v1 배치"로 갱신.
3. `config/params.yaml`에 경로 키 추가 (**경로 하드코딩 금지** — 헌법 4-1·6-4. C절=A 권한, config PR 사유 명시):
   ```yaml
   # --- C-3. anomaly AE (A 김민지) — ae_v3 실연동 (AE_실연동_구현계획_v1) ---
   anomaly_ae:
     bundle_search_glob: "models/anomaly_ae/ae_*"   # 최신 버전 폴더 자동 선택 (lean85.model_search_glob 규칙 동일)
   ```
4. 완료 기준: repo 루트에서 `AEModel.from_bundle("models/anomaly_ae/ae_v1")` 로드 성공 + `infer verify` 통과.

### P2. consumer.py 실값 전환 *(본 작업 — 소유: A)*

`consumer.py`에 다음을 추가한다 (lean-85 래퍼 패턴 그대로):

1. **import 경로**: `sys.path.insert(0, …/"Autoencoder")` (lean85 방식과 동일) → `from ae_pipeline.infer import AEModel`.
2. **`AEPredictor` 래퍼 클래스**:
   - `_resolve_ae_bundle()`: env `AE_BUNDLE_DIR` > `params.yaml[anomaly_ae].bundle_search_glob` 최신 (lean-85 `_resolve_model_dir()`와 동일 우선순위).
   - 로드 실패 시 None 반환 → 더미 유지 (시연 안전망 — 기동은 절대 실패하지 않음).
3. **스위치 의미 확장**: `LEAN85_AE_MODE = dummy(기본) | live`. `live`일 때만 실추론. (기존 env 키 재사용 — .env.example에 항목 추가.)
4. **`rows_to_trace_ae(wafer_id, meta, rows)`**: §2-3 매핑대로 DataFrame 재구성. 기존 `rows_to_trace()`와 별도 함수 (lean-85 스키마와 요구 컬럼이 다름 — C42·C46·C24 필요). `handle_message()` 버퍼에 `seq_in_step`·`stabilization_flag` 필드 추가 저장 (버퍼 dict 확장 — 발행 스키마 아님, 계약 무관).
5. **`flush_wafer()` 수정**: lean-85 예측 후 AE 스코어링:
   ```python
   rec = ae.score_wafers(trace_ae, chamber_col="C24")[0]   # wafer 1장
   drift_score, anomaly_score = rec["ae_drift_score"], rec["ae_score"]
   ```
   - **try-except 필수**: AE 실패 시 로그 + 기존 더미 값으로 폴백, C65 발행은 계속 (파이프라인 생존 — 헌법 6-2 정신). lean-85 실패와 **독립적으로** 폴백 (한쪽 실패가 다른 쪽을 죽이지 않게).
6. **`build_message()`**: `drift_score`·`anomaly_score`를 실값으로 교체 (TODO(A3-3) 주석 해소). 2단계 필드는 `PUBLISH_LOW_CONF`와 같은 패턴의 env 게이트(`AE_PUBLISH_EXT=0`)로 미리 구현하되 **승인 전 발행 금지**.
7. **is_qual wafer**: 스코어링 **포함** (Qual 5기준의 `pass_ae_max: 0.2` 판정 재료 — `qual.pass_ae_max`). drift EWMA 갱신 포함 여부는 §4 D-2.
8. **로깅**: flush 로그에 `ae=0.043 drift=0.00 (live)` 형식 추가. `print()` 금지 (헌법 6-1).

완료 기준: 로컬 단독 실행에서 `live` 모드 기동 로그 + wafer 1장 flush 시 실값 발행. docstring 전 함수 유지.

### P3. 단위·패리티 검증

1. **단위 테스트** (`tests/test_ae_consumer.py` 신설):
   - `rows_to_trace_ae`: fdc.raw 모사 rows → 컬럼 존재(C64·C7·C42·C46·C10·C24+센서)·타입 검증.
   - dedup 가드: `(C64,C7,C46)` 중복 rows 주입 → prepare_frame 후 1행.
   - AE 실패 폴백: 번들 경로 오염 시 flush가 죽지 않고 더미로 발행.
2. **패리티 테스트 (핵심)**: 같은 wafer에 대해 ① 원본 parquet → `infer score` CLI ② fdc.raw 재구성 트레이스 → consumer 경로, 두 `ae_score` 대조.
   - ⚠ 시뮬레이터 perturb(챔버 오프셋·노이즈)·scenario 주입이 있으면 값이 달라지는 게 정상 → **`dry_run.py` 또는 replicator/injector를 끈 발행**으로 대조 (오차 허용: scaler 입력 반올림 `round(v,4)` 영향 소수점 수준).
   - 완료 기준: 정상 wafer N=20에서 ae_score 차이가 판정에 무영향 (0.2 임계 기준 동일 판정 100%).

### P4. 통합 리허설 (E2E runbook)

```bash
# ① 인프라
docker compose up -d                       # kafka·kafka-init·postgres·kafka-ui·qdrant·prediction-sink
docker logs fdc-kafka-init                 # "✅ fdc.* 6토픽 준비 완료" 확인
cp .env.example .env                       # (최초 1회) LEAN85_AE_MODE=live 추가

# ② 파이프라인 기동 (호스트, 별도 터미널)
python src/agent_a_mlops/consumer.py       # 기동 로그: lean-85 로드 + AE 번들 로드(live) 확인
python src/simulator/kafka_producer.py --limit 40

# ③ 확인 3종
# Kafka UI(http://localhost:8080) → fdc.prediction: drift_score·anomaly_score 실값(고정 난수 범위 탈피) 확인
docker exec -it fdc-postgres psql -U fdc_admin -d fdc_platform -c \
  "SELECT wafer_id, predicted_c65, drift_score, anomaly_score, is_qual, created_at
     FROM wafer_predictions ORDER BY id DESC LIMIT 10;"
```

시나리오 검증 (완료 기준):

| 시나리오 | 기대 결과 |
|---|---|
| 정상 구간 재생 | `anomaly_score` 대부분 < 0.2, `drift_score ≈ 0` |
| `--scenario` 이상 주입 (scenario_injector) | 주입 챔버의 `anomaly_score` 상승, 지속 주입 시 `drift_score` 상승 — **주입 안 한 챔버는 무반응** (per-chamber 상태 검증) |
| consumer 재기동 | 정상 기동 + ⚠ DriftTracker 리셋(EWMA가 B0에서 재출발) — **알려진 한계**로 로그 경고 1줄 (§5-4) |
| AE 번들 제거 후 기동 | 더미 폴백 기동 + C65 발행 지속 (안전망) |
| sink 확인 | `wafer_predictions`에 실값 적재, `is_qual` wafer 포함 |

### P5. 계약·문서·PR (헌법 준수 마감)

1. **소비자 공지 (1단계 — 스키마 불변이지만 의미 변경)**: B(consumer-group-spc)·Dashboard에 실값 전환 공지 + 스케일 정의 전달:
   - `anomaly_score` = ae_score [0,1], **0.2 = Qual/알람 참조 임계** (`ct.ae_anomaly_threshold`·`qual.pass_ae_max`와 동일값).
   - `drift_score` = ae_drift_score [0,1] (EWMA, 0.2 알람선 정규화).
   - ⚠ **B 설정과 스케일 정합 리뷰 요청**: `spc.drift_score_threshold: 0.7`(B4 — "C6 AE와 별개 신호" 주석), `crazy_wafer.anomaly_score_multiplier: 3.0`(B9)이 실분포 기준으로 여전히 유효한지 — **B 소관이므로 A는 분포 자료만 제공** (params.yaml A절/B절 권한 분리).
2. **문서 동기 (같은 PR — 헌법 4-3)**: `API_Contract_명세서.md` §2에 두 필드의 산출 주석 갱신 / `models/CHANGELOG.md`·`models/anomaly_ae/README.md`(P1에서) / Autoencoder `README.md` drift.json 문구 정정 / 본 계획 문서.
3. **PR 분할·순서** (main·dev 직접 push 금지, feat → dev 1인 리뷰+CI):
   - PR-①: `feat/agent-a-ae-bundle` — P0 유틸(make_drift.py)+P1 배치+CHANGELOG+params.yaml 키. (모델 자산·config)
   - PR-②: `feat/agent-a-ae-live` — P2 consumer+P3 테스트+문서 동기. 제목 `[팀원A] AE 실연동 — fdc.prediction drift/anomaly 실값 전환`.
   - 커밋: `feat: AE 실연동 — drift_score·anomaly_score 실값 전환 (A3-3)`.
4. **2단계 (별도 PR, 소비자 승인 선행)**: `ae_raw`·`ae_top_channels`·`ae_model_version`·`ae_calib_version`·`transient_context` 필드 추가 — 계약 §2-2(B 리뷰 승인+사유) + `wafer_predictions` ALTER(컬럼 추가는 허용, 3-2) + sink COALESCE 확장. Evidence Card(B·C 다운스트림) 재료라 가치 있음 — 승인 회의 안건으로 상정.

---

## 4. 열린 결정 포인트

| # | 결정 | 권고 | 근거 |
|---|---|---|---|
| D-1 | 통합(A안) vs 분리(B안) | **A안** | §2-1 — repo가 이미 방향 명시, 전환 비용 낮음 |
| D-2 | is_qual wafer의 drift EWMA 갱신 포함 여부 | **포함** (스위치 없이 단순하게) | Qual은 정상 기준 wafer — EWMA 연속성 유지. 단 Qual 5장 연속 시 drift 하강 편향 가능 → 리허설에서 실측 후 재론 |
| D-3 | 2단계 확장 필드 시점 | 1단계 머지 후 즉시 안건 상정 | `ae_top_channels`는 C의 Evidence Card 재료 — 늦출 이유 없음, 단 승인 절차 준수 |
| D-4 | 패리티 허용 오차 | 판정 동일성(0.2 기준) 100% | 값 완전 일치는 perturb·반올림 때문에 비현실적 |

## 5. 함정·주의 (이번 조사에서 실측 확인)

1. **`drift.json`·`manifest.json` 생성 경로 부재**: `build-scorer`는 scorer.npz만 만든다 (README 문구와 불일치 — drift는 retrain 경로에서만 생성). manifest도 동봉 안 됨 (build-scorer는 "있으면 갱신"만). P0-3·P0-4 유틸 없으면 `from_bundle()`이 FileNotFoundError로 기동 실패 → 더미 폴백만 돌게 됨. **가장 먼저 밟을 지뢰.**
2. **`merged_data_v3.parquet` repo 부재**: build-scorer가 원 학습셋을 요구 — A 로컬 자산 확보가 P0 선행 조건. VAL 해시 `fa500f3d` 불일치 시 `--force` 금지.
3. **DriftTracker 휘발성**: per-chamber EWMA가 프로세스 메모리에만 존재 — 재기동 시 B0 재출발(드리프트 감지 지연). v1 한계로 문서화+경고 로그, 영속화(예: 주기 스냅샷)는 후속.
4. **버전 동기 (불가침 12)**: scorer.npz를 새로 만들었으니 manifest 해시 갱신 확인 (`build-scorer`가 갱신함). 번들 파일을 **개별 교체 절대 금지** — 세트 단위로만.
5. **wafer 미완 flush**: consumer는 "같은 챔버 다음 wafer 등장"으로 완료 판정 — 마지막 wafer는 flush 안 됨(기존 동작). AE도 동일 제약 상속 (별도 처리 안 함).
6. **C42=None 방어**: `stabilization_flag`가 결측인 row는 마스크 판정 불능 → trace 재구성 시 해당 row 스킵+로그 (역직렬화 스킵 원칙 준용, 헌법 6-2).

## 6. 헌법 준수 체크리스트 (PR 셀프 리뷰용)

- [ ] AE는 **직접 알람권 없음** — `fdc.prediction` 발행만, 알람은 B의 `fdc.alert` 단일 채널 (1-2)
- [ ] C65 미사용·미접근 — AE 입력은 물리신호만 (1-3 / 불가침 1·7)
- [ ] 모델 경로 하드코딩 없음 — params.yaml 키 경유 (4-1·6-4)
- [ ] 새 버전 = 새 폴더 `ae_v1/`, CHANGELOG 등재 (4-1 / 3-3)
- [ ] 재학습 코드 없음 — 이번 PR은 추론 연동만 (CT②는 Qual+승인 필수, 3-3)
- [ ] SHAP 채널 무개입 — shap_top3 로직 변경 없음 (3-3 SHAP 독립)
- [ ] 계약 변경 금지 필드 유지, 신규 필드는 §2-2 승인 후 (2-1·2-2)
- [ ] try-except·스킵+로그·graceful shutdown 유지 (6-2), docstring·logging (6-1)
- [ ] 코드-문서 같은 PR 동기 (4-3)
