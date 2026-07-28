"""
[Team A - MLOps] 실시간 C65 예측 파이프라인 — lean-85 실연동 (PR②)

기능:
1. `fdc.raw` 토픽에서 Row(3초 샘플) 단위 데이터를 실시간 수신
2. wafer_id 단위 버퍼링 → 같은 chamber에서 다음 wafer 등장 시 이전 wafer 완료로 간주(flush)
3. 완료 wafer의 트레이스를 lean-85 피처 테이블로 변환 (`lean85_pipeline.build_wafer_table` 재사용
   — 피처 정의 단일 소스, consumer 재구현 금지: 계획 §3-2)
4. models/c65_predictor 최신 lean-85(XGB json + manifest)로 C65 예측 + SHAP 기여도(native pred_contribs)
5. `fdc.prediction` 발행 (API Contract §2 준수)

운영 스위치(.env — 시연 안전망, 계획 §3-2 ①):
    PREDICTION_MODE            lean85(기본) | dummy — 모델 로드 실패 시 자동 dummy 폴백
    LEAN85_MODEL_DIR           모델 stamp 폴더 직접 지정 (기본: params.yaml model_search_glob 최신)
    LEAN85_PM_LOG              운영 pm_log.json 경로 (기본: find_file 탐색) — §6-2 확정 전 임시
    LEAN85_TIME_SOURCE         wall_clock(기본) | src_ts — C40 시간 소스 (fdc.raw에 C40 부재: §6-2 안건)
    LEAN85_AE_MODE             dummy(기본) | live — live면 ae_v3 실추론(drift/anomaly 실값). 로드 실패 시 더미 폴백 (A3-3)
    AE_BUNDLE_DIR              AE 번들 폴더 직접 지정 (기본: params.yaml anomaly_ae.bundle_search_glob 최신)
    AE_PUBLISH_EXT             0(기본) | 1 — 🆕 AE 확장 필드(ae_raw·ae_top_channels 등) 계약 §2-2 승인 후 발행
    LEAN85_PUBLISH_LOW_CONFIDENCE  0(기본) | 1 — 🆕 계약 필드 §2-2 승인 후 1로 (승인 전 로그만)

주의:
- SHAP-Nelson 독립 채널 (헌법 3-3): SHAP 순위에 룰 개입 금지. spc_flags는 별도 병렬 필드(A3-2 TODO).
- 센서명은 C코드 사용, 표시명은 config/sensor_map.yaml 단일 소스 (헌법 6-4).
- **shap_top3 정렬은 발행 측(A)이 보장**한다 — `|contribution|` 내림차순 상위 3
  (`shap_contract.normalize_shap_top3`, 계약 §2). 소비자는 재정렬 금지·순서 그대로 신뢰.
  ⚠️ `contribution` 은 부호가 있어 **raw 값으로 재정렬하면 순서가 달라진다.**
"""

import json
import logging
import os
import random
import signal
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from confluent_kafka import Consumer, Producer

sys.path.insert(0, str(Path(__file__).resolve().parent / "lean85"))
import lean85_pipeline as lp  # noqa: E402  (피처·모델 단일 소스)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shap_contract import (  # noqa: E402  (발행 정렬 계약 — 순수·stdlib 전용)
    SHAP_TOP_N, normalize_shap_top3,
)

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s │ %(levelname)-7s │ [Team A] %(message)s")
log = logging.getLogger("mlops-consumer")

# ── 설정 (헌법 6-1: 하드코딩 금지 — 인프라 값은 .env) ──────────────────
KAFKA_BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
TOPIC_IN = "fdc.raw"
TOPIC_OUT = "fdc.prediction"
CONSUMER_GROUP = "consumer-group-prediction"

PREDICTION_MODE = os.environ.get("PREDICTION_MODE", "lean85")
MODEL_DIR = os.environ.get("LEAN85_MODEL_DIR", "")
PM_LOG_PATH = os.environ.get("LEAN85_PM_LOG", "")
TIME_SOURCE = os.environ.get("LEAN85_TIME_SOURCE", "wall_clock")
AE_MODE = os.environ.get("LEAN85_AE_MODE", "dummy")            # dummy | live (A3-3 실연동)
AE_BUNDLE_DIR = os.environ.get("AE_BUNDLE_DIR", "")
AE_PUBLISH_EXT = os.environ.get("AE_PUBLISH_EXT", "0") == "1"   # AE 확장 필드 발행 게이트 (계약 §2-2 승인 후)
PUBLISH_LOW_CONF = os.environ.get("LEAN85_PUBLISH_LOW_CONFIDENCE", "0") == "1"

REPO_ROOT = Path(__file__).resolve().parents[2]
SENSOR_MAP_PATH = REPO_ROOT / "config" / "sensor_map.yaml"

running = True          # graceful shutdown 플래그 (헌법 6-2)
wafer_buffer = defaultdict(list)      # wafer_id → rows
chamber_current = {}                  # chamber_id → 현재 진행 중 wafer_id
chamber_meta = {}                     # wafer_id → {chamber_id, is_qual, ...}


def _load_sensor_map() -> dict:
    """C코드 → 표시명 매핑 로드 (표시 계층 단일 소스 — 헌법 6-4). 실패 시 빈 dict."""
    try:
        import yaml
        with open(SENSOR_MAP_PATH, encoding="utf-8") as f:
            return {str(k): str(v) for k, v in (yaml.safe_load(f) or {}).items()}
    except Exception as e:
        log.warning("sensor_map.yaml 로드 실패 → C코드 그대로 표시: %s", e)
        return {}


SENSOR_MAP = _load_sensor_map()


class Lean85Predictor:
    """lean-85 모델 래퍼 — 로드·추론·SHAP top3. 로드 실패 시 사용 불가(None 반환)."""

    def __init__(self, model_dir: str):
        self.model, self.mani = lp.load_model(model_dir)
        self.lean, _, _ = lp.load_frozen()
        assert self.mani["features_n"] == len(self.lean) == 85, "모델-피처 스펙 불일치"
        # SHAP 센서 전용(B안, 2026-07-21): 센서 집계 컬럼(Cxx_stat_stepN)만 — 메타/파생 제외
        self.sensor_cols = set(lp._lean_sensor_cols(self.lean)[0])
        self.model_version = Path(model_dir).name   # 재학습 stamp 폴더명 = 버전 추적 단위 (헌법 4-1·계약 §2-2)
        self.pm_log = Path(PM_LOG_PATH) if PM_LOG_PATH else lp.find_file("pm_log.json")
        log.info("lean-85 로드: %s (학습 %s, 피처 %d) | pm_log=%s",
                 model_dir, self.mani["created_at_local"][:10], len(self.lean), self.pm_log)

    def predict_wafer(self, trace: pd.DataFrame) -> dict:
        """wafer 1장 트레이스 → {pred_c65, low_confidence, shap_top3}."""
        table = lp.build_wafer_table(trace, self.pm_log, self.lean)
        out = lp.predict_lean85(self.model, table, self.lean)
        shap_top3 = self._shap_top3(table)
        return {"pred_c65": round(float(out["pred_C65"].iloc[0]), 2),
                "low_confidence": int(out["low_confidence"].iloc[0]),
                "shap_top3": shap_top3,
                "model_version": self.model_version}

    def _shap_top3(self, table: pd.DataFrame) -> list:
        """XGB native pred_contribs → **센서 집계 피처만** 센서 단위 합산 상위 N.
        메타/파생(is_high_regime·days_since_last_pm·C33·hour 등)은 제외 — shap_top3는
        물리 센서 전용 (B안, 2026-07-21 결정). SHAP-Nelson 독립: 룰 개입 없음 (헌법 3-3).

        정렬·절단은 `normalize_shap_top3`(계약 §2 — |contribution| 내림차순 상위 N)에
        위임한다. **반올림 후 정렬**이라 발행되는 `contribution` 값과 순서가 정확히
        일치한다(소비자가 값으로 순서를 검증할 수 있음)."""
        import xgboost as xgb
        booster = self.model.get_booster()
        dm = xgb.DMatrix(table[self.lean], feature_names=list(self.lean))
        contribs = booster.predict(dm, pred_contribs=True)[0][:-1]  # 마지막 = bias 제외
        by_sensor = defaultdict(float)
        for feat, c in zip(self.lean, contribs):
            if feat not in self.sensor_cols:          # 메타/파생 제외 — 센서 집계 컬럼만 (B안)
                continue
            by_sensor[lp.sensor_of(feat)] += float(c)
        ranked = [{"sensor": s, "name": SENSOR_MAP.get(s, s), "contribution": round(c, 4)}
                  for s, c in by_sensor.items()]
        return normalize_shap_top3(ranked)          # 정렬 규칙 단일 소스 (계약 §2)


class AEPredictor:
    """ae_v3 AE 래퍼 — 번들 로드 + wafer 스코어링(anomaly·drift). 로드 실패 시 None.

    per-chamber 드리프트 EWMA 상태는 AEModel 인스턴스가 보유 — 이 래퍼는 프로세스
    수명 동안 단일 인스턴스로 유지돼야 한다(챔버별 drift 연속성 — 계획 §4 D-2).
    AE는 직접 알람권 없음 — fdc.prediction 발행만 (헌법 1-2).
    """

    def __init__(self, bundle_dir: str):
        # 지연 import (torch 의존 — 기동 안전망: 실패 시 상위에서 더미 폴백)
        sys.path.insert(0, str(Path(__file__).resolve().parent / "Autoencoder"))
        from ae_pipeline.infer import AEModel
        self.ae = AEModel.from_bundle(bundle_dir)
        self.bundle_version = Path(bundle_dir).name
        log.info("AE 번들 로드: %s (model=%s, calib=%s)", bundle_dir,
                 self.ae.model_version, self.ae.calib_version)

    def score_wafer(self, trace_ae: pd.DataFrame) -> dict:
        """wafer 1장 트레이스 → AE 출력 레코드(ae_score·ae_drift_score·ae_raw·...).

        빈 트레이스(파싱 0건)면 {} 반환 → 상위에서 더미 폴백.
        """
        if trace_ae.empty:
            return {}
        recs = self.ae.score_wafers(trace_ae, chamber_col="C24")
        return recs[0] if recs else {}


def rows_to_trace(wafer_id: str, rows: list) -> pd.DataFrame:
    """fdc.raw 버퍼 → lean85_pipeline이 요구하는 트레이스 스키마 [C64,C20,C6,C7,C33,C40,센서…].

    C40(원본 타임스탬프)은 스트림에 없음(§6-2 안건) — TIME_SOURCE 스위치:
      · src_ts     : 시뮬레이터가 원본 시각 필드를 추가한 경우 (계약 §2-2 후)
      · wall_clock : 수신 timestamp 사용 (데모 압축시간에선 시간 피처 왜곡 가능 — 경고)
    """
    recs = []
    for r in rows:
        rec = dict(r["sensors"])                       # C33 포함 (message_builder 보장)
        rec["C64"] = wafer_id
        rec["C20"] = r.get("lot_id", "LOT_UNKNOWN")
        rec["C6"] = r.get("recipe_id", "C6_0")
        rec["C7"] = r.get("step")
        if TIME_SOURCE == "src_ts" and r.get("src_ts"):
            ts = pd.Timestamp(r["src_ts"])
        else:
            ts = pd.Timestamp(r["timestamp"]).tz_localize(None) \
                if pd.Timestamp(r["timestamp"]).tzinfo else pd.Timestamp(r["timestamp"])
        rec["C40"] = ts.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]  # FMT 정합 (밀리초 3자리)
        recs.append(rec)
    return pd.DataFrame(recs)


def rows_to_trace_ae(wafer_id: str, meta: dict, rows: list) -> pd.DataFrame:
    """fdc.raw 버퍼 → ae_pipeline 트레이스 스키마 [C64,C7,C42,C46,C10,C24 + 물리센서].

    lean-85 rows_to_trace와 별개 (AE는 C42·C46·C24가 추가로 필요 — 계획 §2-3 매핑):
      · C64 ← wafer_id · C7 ← step · C42 ← stabilization_flag · C46 ← seq_in_step
      · C10 ← 수신 timestamp (정렬 전용 — AE는 시간 피처 없음) · C24 ← chamber_id
    C24는 원본이 상수라 fdc.raw에서 드롭됨 → 가상 챔버(SIM_CH_N)를 DriftTracker 키로.
    C42(stabilization_flag) 결측 row는 마스크 판정 불능 → 스킵+로그 (헌법 6-2 준용, §5-6).
    """
    chamber = meta.get("chamber_id", "default")
    recs, skipped = [], 0
    for r in rows:
        if r.get("stabilization_flag") is None:      # C42 결측 → 정착/과도 마스크 불능
            skipped += 1
            continue
        rec = dict(r["sensors"])                     # 물리센서 C코드 (C33 포함)
        rec["C64"] = wafer_id
        rec["C7"] = r.get("step")
        rec["C42"] = int(r["stabilization_flag"])
        rec["C46"] = r.get("seq_in_step")
        rec["C24"] = chamber
        ts = pd.Timestamp(r["timestamp"])
        rec["C10"] = ts.tz_localize(None) if ts.tzinfo else ts   # 정렬용 tz-naive
        recs.append(rec)
    if skipped:
        log.warning("AE trace: C42 결측 %d row 스킵 (wafer=%s)", skipped, wafer_id)
    return pd.DataFrame(recs)


def dummy_prediction(rows: list) -> dict:
    """더미 폴백 (시연 안전망 — 계획 §3-2 ①). 기존 mock 로직 유지."""
    df = pd.DataFrame([{"step": r.get("step"), **r["sensors"]} for r in rows])
    s4 = df[df["step"] == 4]
    base = 100.0 + (s4["C17"].mean() * 0.5 if not s4.empty and "C17" in s4 else 0.0)
    return {"pred_c65": round(base + random.uniform(-10.0, 10.0), 2),
            "low_confidence": 0,
            "model_version": "dummy",              # 더미 폴백 식별 (실모델 아님)
            "shap_top3": [
                {"sensor": "C17", "name": SENSOR_MAP.get("C17", "C17"), "contribution": 0.4},
                {"sensor": "C12", "name": SENSOR_MAP.get("C12", "C12"), "contribution": 0.2},
                {"sensor": "C61", "name": SENSOR_MAP.get("C61", "C61"), "contribution": 0.15}]}


def build_message(wafer_id: str, meta: dict, pred: dict, ae_rec: dict | None = None) -> dict:
    """fdc.prediction 페이로드 (API Contract §2 — 변경 금지 필드 준수).

    drift_score·anomaly_score는 ae_rec(실값) 있으면 실값, 없으면 더미 폴백(안전망).
    1단계는 기존 필드에 주입(스키마 불변). AE 확장 필드는 AE_PUBLISH_EXT 승인 후에만 발행.

    **shap_top3 정렬 보장**: 여기가 발행 페이로드 조립의 단일 길목이라, 어떤 산출
    경로(실모델·더미 폴백·향후 추가분)를 거쳤든 `normalize_shap_top3` 를 통과한다.
    소비자(B publisher → `fdc.alert.prediction_context`)는 **재정렬 없이 순서를 그대로
    신뢰**하면 된다 — 재정렬은 캐시 원본의 SHAP 순위를 건드릴 위험을 만든다(헌법 3-3).
    """
    if ae_rec:                          # AE 실값 (A3-3 실연동 — TODO 해소)
        drift_score = round(float(ae_rec["ae_drift_score"]), 4)
        anomaly_score = round(float(ae_rec["ae_score"]), 4)
    else:                               # 더미 폴백 (AE 미가동/실패 — 파이프라인 생존)
        drift_score = round(random.uniform(0.1, 0.4), 2)
        anomaly_score = round(random.uniform(0.01, 0.15), 2)
    msg = {
        "wafer_id": wafer_id,
        "chamber_id": meta.get("chamber_id"),
        "predicted_c65": pred["pred_c65"],
        "drift_score": drift_score,       # ae_drift_score [0,1] (EWMA) — 실값(live) 또는 더미
        "anomaly_score": anomaly_score,   # ae_score [0,1] (0.2=Qual 임계) — 실값(live) 또는 더미
        # 정렬 보장 단일 지점 — |contribution| 내림차순 상위 N (shap_contract, 계약 §2)
        "shap_top3": normalize_shap_top3(pred.get("shap_top3")),
        "spc_flags": [],   # TODO(A3-2): Nelson 병렬 채널 — SHAP 독립 (헌법 3-3)
        "is_qual": bool(meta.get("is_qual", False)),
        # 🆕 계약 §2-2 추가 필드 — 예측 출처 추적(4-1). lot_id·recipe_id는 wafer_id 종속이라
        #   이벤트에 싣지 않고 wafer 마스터 조인으로 해석(현업 정규화 — 2026-07-23 결정).
        "model_version": pred.get("model_version"),
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
    }
    if PUBLISH_LOW_CONF:               # 🆕 필드 — 계약 §2-2 승인 후에만 발행
        msg["low_confidence"] = pred["low_confidence"]
    if AE_PUBLISH_EXT and ae_rec:      # 🆕 AE 확장 필드 (2단계 — 계약 §2-2 승인 후에만 발행)
        msg["ae_raw"] = round(float(ae_rec["ae_raw"]), 4)
        msg["ae_top_channels"] = ae_rec.get("ae_top_channels")
        msg["ae_model_version"] = ae_rec.get("ae_model_version")
        msg["ae_calib_version"] = ae_rec.get("ae_calib_version")
        msg["transient_context"] = ae_rec.get("transient_context")
    return msg


def flush_wafer(wafer_id: str, predictor, ae_predictor, producer) -> None:
    """완료 wafer 예측·발행. lean-85·AE 각각 독립 폴백(한쪽 실패가 다른쪽을 죽이지 않음 — 헌법 6-2)."""
    rows = wafer_buffer.pop(wafer_id, [])
    meta = chamber_meta.pop(wafer_id, {})
    if not rows:
        return
    # ── lean-85 C65 예측 (독립 폴백) ──
    mode = "lean85"
    try:
        if predictor is None:
            raise RuntimeError("PREDICTION_MODE=dummy 또는 모델 미로드")
        pred = predictor.predict_wafer(rows_to_trace(wafer_id, rows))
    except Exception as e:
        mode = "dummy_fallback"
        log.warning("lean-85 추론 실패 → 더미 폴백 (wafer=%s): %s", wafer_id, e)
        pred = dummy_prediction(rows)

    # ── AE drift/anomaly 스코어링 (독립 폴백 — lean-85와 무관) ──
    ae_rec, ae_mode = None, "dummy"
    if ae_predictor is not None:
        try:
            ae_rec = ae_predictor.score_wafer(rows_to_trace_ae(wafer_id, meta, rows))
            ae_mode = "live" if ae_rec else "dummy(빈trace)"
        except Exception as e:
            log.warning("AE 스코어링 실패 → drift/anomaly 더미 폴백 (wafer=%s): %s", wafer_id, e)
            ae_rec = None

    msg = build_message(wafer_id, meta, pred, ae_rec)
    producer.produce(TOPIC_OUT, key=wafer_id.encode(),
                     value=json.dumps(msg, ensure_ascii=False).encode())
    producer.poll(0)
    lc = pred["low_confidence"]
    log.info("🤖 [%s] %s | rows=%d | C65=%.1f | ae=%.3f drift=%.3f (%s)%s → %s",
             mode, wafer_id, len(rows), msg["predicted_c65"],
             msg["anomaly_score"], msg["drift_score"], ae_mode,
             " | low_confidence=1 (레짐-온셋 — 참고용)" if lc else "", TOPIC_OUT)


def handle_message(data: dict, predictor, ae_predictor, producer) -> None:
    """fdc.raw 1건 처리: 버퍼링 + 같은 chamber에서 wafer 교체 감지 시 이전 wafer flush."""
    wafer_id, chamber = data["wafer_id"], data["chamber_id"]
    prev = chamber_current.get(chamber)
    if prev is not None and prev != wafer_id:
        flush_wafer(prev, predictor, ae_predictor, producer)     # 이전 wafer 완료로 간주
    chamber_current[chamber] = wafer_id
    chamber_meta.setdefault(wafer_id, {"chamber_id": chamber,
                                       "is_qual": data.get("is_qual", False)})
    wafer_buffer[wafer_id].append({
        "step": data["step"], "sensors": data["sensors"],
        "lot_id": data.get("lot_id"), "recipe_id": data.get("recipe_id"),
        "timestamp": data["timestamp"], "src_ts": data.get("src_ts"),
        "seq_in_step": data.get("seq_in_step"),               # AE: C46 (dedup 가드·정렬)
        "stabilization_flag": data.get("stabilization_flag"),  # AE: C42 (정착/과도 마스크)
    })


def _resolve_model_dir() -> str:
    """lean-85 stamp 폴더 경로 해석 (헌법 6-4: 경로 하드코딩 금지).
    우선순위: env LEAN85_MODEL_DIR > params.yaml[lean85].model_search_glob > 기본 glob.
    타입-우선 구조(헌법 4-1, 2026-07-21): models/c65_predictor/<version>/lean85_<stamp>/ 중 최신."""
    if MODEL_DIR:
        return MODEL_DIR
    glob_pat = "models/c65_predictor/*/lean85_*"
    try:
        import yaml
        with open(REPO_ROOT / "config" / "params.yaml", encoding="utf-8") as f:
            g = ((yaml.safe_load(f) or {}).get("lean85") or {}).get("model_search_glob")
        if g:
            glob_pat = g
    except Exception as e:
        log.warning("params.yaml model_search_glob 로드 실패 → 기본 glob 사용: %s", e)
    matches = sorted(REPO_ROOT.glob(glob_pat))
    if not matches:
        raise FileNotFoundError(f"모델 stamp 폴더 없음 (glob={glob_pat})")
    return str(matches[-1])


def _init_predictor():
    """PREDICTION_MODE·모델 경로 해석 → Lean85Predictor 또는 None(더미)."""
    if PREDICTION_MODE != "lean85":
        log.warning("PREDICTION_MODE=%s → 더미 예측으로 기동", PREDICTION_MODE)
        return None
    try:
        return Lean85Predictor(_resolve_model_dir())
    except Exception as e:
        log.error("모델 로드 실패 → 더미 폴백 기동: %s", e)
        return None


def _resolve_ae_bundle() -> str:
    """AE 번들 폴더 경로 해석 (헌법 6-4: 경로 하드코딩 금지).
    우선순위: env AE_BUNDLE_DIR > params.yaml[anomaly_ae].bundle_search_glob > 기본 glob.
    타입-우선 구조(헌법 4-1): models/anomaly_ae/ae_* 중 최신."""
    if AE_BUNDLE_DIR:
        return AE_BUNDLE_DIR
    glob_pat = "models/anomaly_ae/ae_*"
    try:
        import yaml
        with open(REPO_ROOT / "config" / "params.yaml", encoding="utf-8") as f:
            g = ((yaml.safe_load(f) or {}).get("anomaly_ae") or {}).get("bundle_search_glob")
        if g:
            glob_pat = g
    except Exception as e:
        log.warning("params.yaml anomaly_ae.bundle_search_glob 로드 실패 → 기본 glob 사용: %s", e)
    matches = sorted(REPO_ROOT.glob(glob_pat))
    if not matches:
        raise FileNotFoundError(f"AE 번들 폴더 없음 (glob={glob_pat})")
    return str(matches[-1])


def _init_ae_predictor():
    """LEAN85_AE_MODE·번들 경로 해석 → AEPredictor 또는 None(더미 drift/anomaly).
    로드 실패해도 기동은 계속 (더미 폴백 — 시연 안전망, 계획 §3-2 ①)."""
    if AE_MODE != "live":
        log.info("LEAN85_AE_MODE=%s → drift/anomaly 더미값 (AE 미가동)", AE_MODE)
        return None
    try:
        return AEPredictor(_resolve_ae_bundle())
    except Exception as e:
        log.error("AE 번들 로드 실패 → drift/anomaly 더미 폴백 기동: %s", e)
        return None


def _shutdown(signum, frame):
    """SIGINT/SIGTERM graceful shutdown (헌법 6-2)."""
    global running
    log.info("종료 신호 수신(%s) — 잔여 버퍼 %d wafer는 미완이라 폐기", signum, len(wafer_buffer))
    running = False


def main():
    predictor = _init_predictor()
    ae_predictor = _init_ae_predictor()
    if TIME_SOURCE == "wall_clock":
        log.warning("TIME_SOURCE=wall_clock — 데모 압축시간에선 시간 피처(days_since_last_pm 등) "
                    "왜곡 가능. 원본 C40 소스(src_ts)는 §6-2 회의 결정 대기.")

    consumer = Consumer({"bootstrap.servers": KAFKA_BOOTSTRAP, "group.id": CONSUMER_GROUP,
                         "auto.offset.reset": "earliest"})
    producer = Producer({"bootstrap.servers": KAFKA_BOOTSTRAP})
    consumer.subscribe([TOPIC_IN])
    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    log.info("🎧 구독 시작: %s (그룹: %s, C65=%s, AE=%s)", TOPIC_IN, CONSUMER_GROUP,
             "lean85" if predictor else "dummy", "live" if ae_predictor else "dummy")

    try:
        while running:
            msg = consumer.poll(1.0)
            if msg is None:
                continue
            if msg.error():
                log.error("Kafka 에러: %s", msg.error())
                continue
            try:                                    # 역직렬화 실패 = 스킵 + 로그 (헌법 6-2)
                data = json.loads(msg.value().decode("utf-8"))
                handle_message(data, predictor, ae_predictor, producer)
            except Exception as e:
                log.warning("메시지 스킵 (역직렬화/처리 실패): %s", e)
    finally:
        consumer.close()
        producer.flush()
        log.info("종료 완료")


if __name__ == "__main__":
    main()
