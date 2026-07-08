# -*- coding: utf-8 -*-
"""능동형 제조 AI 플랫폼 v4.5 — FDC 시뮬레이터 (P3-1: 멀티챔버 + 시나리오 주입).

train_data.csv를 Row(3초 샘플) 단위로 리플레이하여 가상 챔버 N대의
`fdc.raw` 스트림을 발행한다.

[P3-1 개정 — 2026-07-07, API Contract v4.4/4.5 정합화]
  - chamber_id = 시뮬레이터가 부여하는 가상 챔버 SIM_CH_1~6
    (구버전의 chamber_id=C6 은 오류 — C6는 Recipe ID)
  - pm_count = 챔버별 C33(RF time) 리셋 감지 카운터 (C33≠pm_count — v4.5 멘토 확정)
  - 계약 필수 필드 추가: lot_id, slot_no, seq_in_step, elapsed_in_step,
    stabilization_flag, is_qual
  - 발표용 센서명 하드코딩(SENSOR_NAME_MAP) 삭제 — 헌법 6-4 (C코드 원칙)
  - 설정은 config/params.yaml 참조 (헌법 6-1)
  - YAML 시나리오 주입 (--scenario) + sim_events.jsonl 답안지 기록
  - graceful shutdown (SIGINT/SIGTERM — 헌법 6-2)

사용법:
    python -m src.simulator.kafka_producer                            # 6챔버, 0.1초 간격
    python -m src.simulator.kafka_producer --scenario src/simulator/scenarios/drift_c11.yaml
    python -m src.simulator.kafka_producer --delay 0 --limit 500      # 최대 속도, wafer 500장
    python -m src.simulator.kafka_producer --loop                     # 무한 리플레이
"""

import argparse
import json
import logging
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yaml
from confluent_kafka import Producer

from .chamber_replicator import ChamberReplicator
from .scenario_injector import ScenarioInjector, load_scenario
from .actual_publisher import ActualPublisher

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(levelname)-7s │ %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("fdc-simulator")

# ---------------------------------------------------------------------------
# 경로 (값 설정은 config/params.yaml — 헌법 6-1)
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CSV_PATH = ROOT / "Data" / "문제1(하)" / "train_data.csv"
PARAMS_PATH = ROOT / "config" / "params.yaml"

DEFAULT_BOOTSTRAP = "localhost:9092"
TOPIC_RAW = "fdc.raw"

# 최상위 필드로 승격되어 sensors에서 제외되는 컬럼
TOP_LEVEL_COLUMNS = {"C64", "C20", "C34", "C6", "C7", "C41", "C42"}

# sensors 제외 대상 (API Contract §0 — 전체 NULL·상수·중복·타겟)
DROP_COLUMNS = {
    # 전체 NULL (8)
    "C2", "C13", "C26", "C37", "C43", "C47", "C53", "C55",
    # 상수 (12)
    "C3", "C8", "C14", "C19", "C21", "C24", "C28", "C29", "C30", "C44", "C45", "C51",
    # 중복·파생 원본·시간 원본
    "C35", "C36", "C38", "C40", "C10", "C39", "C22", "C23",
    # Target — fdc.raw에 절대 미포함 (헌법 1-3). 실측은 fdc.actual 채널로만
    "C65",
}


def load_params() -> dict:
    """config/params.yaml 로드 — 없으면 명시적 에러 (조용한 기본값 금지)."""
    if not PARAMS_PATH.exists():
        raise FileNotFoundError(f"config/params.yaml 없음: {PARAMS_PATH}")
    with open(PARAMS_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def build_message(chamber_id: str, row: pd.Series, seq_in_step: int,
                  pm_count: int, replicator: ChamberReplicator,
                  injector, chamber_wafer_index: int, wafer_id: str) -> dict:
    """CSV Row 1건 → API Contract v4.4/4.5 `fdc.raw` JSON."""
    msg = {
        "wafer_id": wafer_id,
        "lot_id": str(row["C20"]) if pd.notna(row.get("C20")) else None,
        "slot_no": int(row["C34"]) if pd.notna(row.get("C34")) else None,
        "chamber_id": chamber_id,
        "recipe_id": str(row["C6"]) if pd.notna(row.get("C6")) else None,
        "step": int(row["C7"]) if pd.notna(row.get("C7")) else None,
        "seq_in_step": seq_in_step,
        "elapsed_in_step": float(row["C41"]) if pd.notna(row.get("C41")) else None,
        "stabilization_flag": int(row["C42"]) if pd.notna(row.get("C42")) else None,
        "pm_count": pm_count,
        "is_qual": False,  # QUAL 모드는 P5-3에서 추가
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
    }

    sensors: dict = {}
    excluded = TOP_LEVEL_COLUMNS | DROP_COLUMNS
    for col in row.index:
        if col in excluded or col == "C33":
            continue
        val = row[col]
        if pd.isna(val):
            sensors[col] = None
            continue
        if isinstance(val, (int, float)):
            v = replicator.perturb(chamber_id, col, float(val))
            if injector is not None:
                v += injector.delta(chamber_id, col, chamber_wafer_index)
            sensors[col] = round(v, 4)
        else:
            sensors[col] = val
    # C33(RF time)은 오프셋·노이즈 없이 원본 그대로 — B의 PM 감지 입력
    if pd.notna(row.get("C33")):
        sensors["C33"] = float(row["C33"])
    msg["sensors"] = sensors
    return msg


def run(args) -> None:
    """메인 루프 — 멀티챔버 리플레이 + 시나리오 주입 + 발행."""
    params = load_params()
    sim_cfg = params["simulator"]
    chamber_count = args.chambers or sim_cfg["chamber_count"]          # E1
    offset_sigma = sim_cfg["chamber_offset_sigma"]                      # E3
    label_delay = sim_cfg["label_delay"]["approx_wafers_fullscale"]     # E6

    log.info(f"📂 CSV 로딩: {args.csv}")
    df = pd.read_csv(args.csv)
    log.info(f"   → {len(df):,}행 / wafer {df['C64'].nunique():,}장")

    replicator = ChamberReplicator(df, chamber_count, offset_sigma)

    injector = None
    if args.scenario:
        scenarios = [load_scenario(Path(p)) for p in args.scenario]
        injector = ScenarioInjector(scenarios, replicator._std)
        log.info("💉 시나리오 장전: " + ", ".join(s["scenario_id"] for s in scenarios))

    producer = Producer({
        "bootstrap.servers": args.bootstrap,
        "client.id": "fdc-simulator",
        "linger.ms": 10,
        "batch.size": 65536,
        "compression.type": "lz4",
    })
    actual_pub = ActualPublisher(producer, label_delay_wafers=label_delay,
                                 enabled=False)  # 계약 확정(A 리뷰) 후 활성화

    # graceful shutdown (헌법 6-2)
    stop = {"flag": False}

    def _shutdown(signum, _frame):
        log.info(f"⏹  신호 수신({signum}) — 정리 후 종료")
        stop["flag"] = True

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    log.info(f"🔌 Kafka {args.bootstrap} → {TOPIC_RAW} │ 챔버 {chamber_count}대 │ "
             f"delay={args.delay}s │ loop={args.loop}")

    sent_wafers = 0
    sent_rows = 0
    for chamber_id, wafer, ch_wafer_idx, pm_count in replicator.stream_wafers(loop=args.loop):
        if stop["flag"] or (args.limit and sent_wafers >= args.limit):
            break

        orig_id = str(wafer["C64"].iloc[0])
        wafer_id = f"{orig_id}_{chamber_id.replace('SIM_', '')}"  # 예: C64_516_CH3

        step_counter: dict = {}
        for _, row in wafer.iterrows():
            step = int(row["C7"]) if pd.notna(row["C7"]) else -1
            step_counter[step] = step_counter.get(step, 0) + 1
            msg = build_message(chamber_id, row, step_counter[step], pm_count,
                                replicator, injector, ch_wafer_idx, wafer_id)
            producer.produce(
                topic=TOPIC_RAW,
                key=wafer_id.encode("utf-8"),
                value=json.dumps(msg, ensure_ascii=False).encode("utf-8"),
            )
            producer.poll(0)
            sent_rows += 1
            if args.delay > 0:
                time.sleep(args.delay)

        # wafer 완료 훅 — 실측 지연 발행 (스텁, 기본 off — fdc.actual 계약 초안)
        c65 = None
        if "C65" in wafer.columns and pd.notna(wafer["C65"].iloc[0]):
            c65 = float(wafer["C65"].iloc[0])
        actual_pub.on_wafer_complete(wafer_id, str(wafer["C20"].iloc[0]),
                                     chamber_id, c65, pm_count)

        sent_wafers += 1
        if sent_wafers % 100 == 0:
            log.info(f"📤 wafer {sent_wafers:,}장 / row {sent_rows:,}건 "
                     f"(마지막: {wafer_id}, pm_count={pm_count})")

    producer.flush()
    log.info(f"✅ 종료 — wafer {sent_wafers:,}장 / row {sent_rows:,}건 발행")


def main():
    """CLI 진입점."""
    p = argparse.ArgumentParser(description="FDC 멀티챔버 시뮬레이터 (P3-1)")
    p.add_argument("--bootstrap", default=DEFAULT_BOOTSTRAP)
    p.add_argument("--csv", type=Path, default=DEFAULT_CSV_PATH)
    p.add_argument("--chambers", type=int, default=None,
                   help="가상 챔버 수 (기본: params.yaml E1)")
    p.add_argument("--scenario", action="append", default=None,
                   help="시나리오 YAML 경로 (반복 지정 가능)")
    p.add_argument("--delay", type=float, default=0.1,
                   help="row 간 간격(초), 0=최대 속도")
    p.add_argument("--limit", type=int, default=None, help="최대 wafer 수")
    p.add_argument("--loop", action="store_true", help="무한 리플레이")
    args = p.parse_args()

    if not args.csv.exists():
        log.error(f"❌ CSV 없음: {args.csv}")
        sys.exit(1)
    run(args)


if __name__ == "__main__":
    main()
