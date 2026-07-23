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
    LEAN85_AE_MODE             dummy(기본) — drift/anomaly 임시값 (A3-3 AE 연동 전, TODO)
    LEAN85_PUBLISH_LOW_CONFIDENCE  0(기본) | 1 — 🆕 계약 필드 §2-2 승인 후 1로 (승인 전 로그만)

주의:
- SHAP-Nelson 독립 채널 (헌법 3-3): SHAP 순위에 룰 개입 금지. spc_flags는 별도 병렬 필드(A3-2 TODO).
- 센서명은 C코드 사용, 표시명은 config/sensor_map.yaml 단일 소스 (헌법 6-4).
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
AE_MODE = os.environ.get("LEAN85_AE_MODE", "dummy")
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
        """XGB native pred_contribs → **센서 집계 피처만** 센서 단위 합산 상위 3.
        메타/파생(is_high_regime·days_since_last_pm·C33·hour 등)은 제외 — shap_top3는
        물리 센서 전용 (B안, 2026-07-21 결정). SHAP-Nelson 독립: 룰 개입 없음 (헌법 3-3)."""
        import xgboost as xgb
        booster = self.model.get_booster()
        dm = xgb.DMatrix(table[self.lean], feature_names=list(self.lean))
        contribs = booster.predict(dm, pred_contribs=True)[0][:-1]  # 마지막 = bias 제외
        by_sensor = defaultdict(float)
        for feat, c in zip(self.lean, contribs):
            if feat not in self.sensor_cols:          # 메타/파생 제외 — 센서 집계 컬럼만 (B안)
                continue
            by_sensor[lp.sensor_of(feat)] += float(c)
        top = sorted(by_sensor.items(), key=lambda kv: abs(kv[1]), reverse=True)[:3]
        return [{"sensor": s, "name": SENSOR_MAP.get(s, s), "contribution": round(c, 4)}
                for s, c in top]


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


def build_message(wafer_id: str, meta: dict, pred: dict) -> dict:
    """fdc.prediction 페이로드 (API Contract §2 — 변경 금지 필드 준수)."""
    msg = {
        "wafer_id": wafer_id,
        "chamber_id": meta.get("chamber_id"),
        "predicted_c65": pred["pred_c65"],
        # TODO(A3-3): AE 연동 후 실값 — 그 전까지 기존 더미 유지 (소비자 B 다운스트림 보존, 계획 §7)
        "drift_score": round(random.uniform(0.1, 0.4), 2),
        "anomaly_score": round(random.uniform(0.01, 0.15), 2),
        "shap_top3": pred["shap_top3"],
        "spc_flags": [],   # TODO(A3-2): Nelson 병렬 채널 — SHAP 독립 (헌법 3-3)
        "is_qual": bool(meta.get("is_qual", False)),
        # 🆕 계약 §2-2 추가 필드 — 예측 출처 추적(4-1). lot_id·recipe_id는 wafer_id 종속이라
        #   이벤트에 싣지 않고 wafer 마스터 조인으로 해석(현업 정규화 — 2026-07-23 결정).
        "model_version": pred.get("model_version"),
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
    }
    if PUBLISH_LOW_CONF:               # 🆕 필드 — 계약 §2-2 승인 후에만 발행
        msg["low_confidence"] = pred["low_confidence"]
    return msg


def flush_wafer(wafer_id: str, predictor, producer) -> None:
    """완료 wafer 예측·발행. 실패 시 더미 폴백(발행 유지 — 파이프라인 생존, 헌법 6-2 정신)."""
    rows = wafer_buffer.pop(wafer_id, [])
    meta = chamber_meta.pop(wafer_id, {})
    if not rows:
        return
    mode = "lean85"
    try:
        if predictor is None:
            raise RuntimeError("PREDICTION_MODE=dummy 또는 모델 미로드")
        pred = predictor.predict_wafer(rows_to_trace(wafer_id, rows))
    except Exception as e:
        mode = "dummy_fallback"
        log.warning("lean-85 추론 실패 → 더미 폴백 (wafer=%s): %s", wafer_id, e)
        pred = dummy_prediction(rows)

    msg = build_message(wafer_id, meta, pred)
    producer.produce(TOPIC_OUT, key=wafer_id.encode(),
                     value=json.dumps(msg, ensure_ascii=False).encode())
    producer.poll(0)
    lc = pred["low_confidence"]
    log.info("🤖 [%s] %s | rows=%d | C65=%.1f%s → %s", mode, wafer_id, len(rows),
             msg["predicted_c65"],
             " | low_confidence=1 (레짐-온셋 — 참고용)" if lc else "", TOPIC_OUT)


def handle_message(data: dict, predictor, producer) -> None:
    """fdc.raw 1건 처리: 버퍼링 + 같은 chamber에서 wafer 교체 감지 시 이전 wafer flush."""
    wafer_id, chamber = data["wafer_id"], data["chamber_id"]
    prev = chamber_current.get(chamber)
    if prev is not None and prev != wafer_id:
        flush_wafer(prev, predictor, producer)     # 이전 wafer 완료로 간주
    chamber_current[chamber] = wafer_id
    chamber_meta.setdefault(wafer_id, {"chamber_id": chamber,
                                       "is_qual": data.get("is_qual", False)})
    wafer_buffer[wafer_id].append({
        "step": data["step"], "sensors": data["sensors"],
        "lot_id": data.get("lot_id"), "recipe_id": data.get("recipe_id"),
        "timestamp": data["timestamp"], "src_ts": data.get("src_ts"),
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


def _shutdown(signum, frame):
    """SIGINT/SIGTERM graceful shutdown (헌법 6-2)."""
    global running
    log.info("종료 신호 수신(%s) — 잔여 버퍼 %d wafer는 미완이라 폐기", signum, len(wafer_buffer))
    running = False


def main():
    predictor = _init_predictor()
    if TIME_SOURCE == "wall_clock":
        log.warning("TIME_SOURCE=wall_clock — 데모 압축시간에선 시간 피처(days_since_last_pm 등) "
                    "왜곡 가능. 원본 C40 소스(src_ts)는 §6-2 회의 결정 대기.")

    consumer = Consumer({"bootstrap.servers": KAFKA_BOOTSTRAP, "group.id": CONSUMER_GROUP,
                         "auto.offset.reset": "earliest"})
    producer = Producer({"bootstrap.servers": KAFKA_BOOTSTRAP})
    consumer.subscribe([TOPIC_IN])
    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    log.info("🎧 구독 시작: %s (그룹: %s, mode=%s)", TOPIC_IN, CONSUMER_GROUP,
             "lean85" if predictor else "dummy")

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
                handle_message(data, predictor, producer)
            except Exception as e:
                log.warning("메시지 스킵 (역직렬화/처리 실패): %s", e)
    finally:
        consumer.close()
        producer.flush()
        log.info("종료 완료")


if __name__ == "__main__":
    main()
