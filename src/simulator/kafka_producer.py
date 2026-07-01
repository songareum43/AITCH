"""
능동형 제조 AI 플랫폼 v4 — Kafka FDC 시뮬레이터

Etch 공정의 train_data.csv를 읽어 **Row(Step) 단위**로
지정된 간격(기본 0.1초)마다 Kafka `fdc.raw` 토픽으로 JSON을 Publish 합니다.

[API Contract v4.2 준수]
- 전송 단위: Row(Step) 1건씩 (현업 Fab과 동일)
- C65(Defect Test 결과)는 fdc.raw에 포함하지 않음
- 무의미한 컬럼(전체 NULL, 단일 상수 등 20개)은 sensors에서 제외

사용법:
    python -m src.simulator.kafka_producer                          # 기본: 0.1초 간격
    python -m src.simulator.kafka_producer --delay 1.0              # 1초 간격
    python -m src.simulator.kafka_producer --delay 0 --limit 1000   # 최대 속도, 1000건만
    python -m src.simulator.kafka_producer --loop                   # 무한 반복
"""

import argparse
import json
import logging
import sys
import time
from pathlib import Path

import pandas as pd
from confluent_kafka import Producer

# ---------------------------------------------------------------------------
# 로깅 설정
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(levelname)-7s │ %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("fdc-simulator")

# ---------------------------------------------------------------------------
# 기본 설정값
# ---------------------------------------------------------------------------
DEFAULT_BOOTSTRAP = "localhost:9092"
DEFAULT_TOPIC     = "fdc.raw"
DEFAULT_CSV_PATH  = Path(__file__).resolve().parents[2] / "Data" / "문제1(하)" / "train_data.csv"

# ---------------------------------------------------------------------------
# 컬럼 분류 (API Contract v4.2 기준)
# ---------------------------------------------------------------------------

# 식별자 컬럼 → JSON 최상위 필드로 추출
ID_COLUMNS = {
    "C64": "wafer_id",
    "C6":  "chamber_id",      # Recipe ID이자 Chamber 구분자
    "C14": "equipment_id",
    "C7":  "step",
    "C33": "pm_count",
}

# 제거 대상 컬럼 (전체 NULL, 단일 상수, 중복 ID 등 — 총 20개 + C65)
DROP_COLUMNS = {
    # 전체 NULL (8개)
    "C2", "C13", "C26", "C37", "C43", "C47", "C53", "C55",
    # 단일 상수 (6개)
    "C3", "C8", "C19", "C44", "C45", "C51",
    # 단일 ID (4개)
    "C14", "C24", "C28", "C29",
    # 그 외 상수 (2개)
    "C21", "C30",
    # 중복 식별자
    "C38",   # C64와 동일 (Wafer ID 중복)
    "C20",   # Lot ID — 식별자이므로 sensors에서 제외
    "C22",   # Sub-Lot ID
    "C23",   # Lot 배치 관리 코드
    "C34", "C35",  # FOUP 슬롯 번호
    "C36",   # C7과 동일 (Step 중복)
    "C40",   # C10의 datetime 문자열 버전
    # Target (Defect Test 후 측정 → fdc.raw에 포함 안 함)
    "C65",
}

# 컬럼 매핑 (발표용 이름)
SENSOR_NAME_MAP = {
    "C1":  "RF_Power",
    "C9":  "Analog_Sensor",
    "C10": "Timestamp_Unix",
    "C11": "Chamber_Pressure",
    "C12": "Background_Pressure",
    "C15": "Gas_Flow_A",
    "C16": "Gas_Flow_B_Setpoint",
    "C17": "Chamber_Temp",
    "C18": "RF_Match_Error",
    "C25": "DC_Bias",
    "C27": "RF_Match_Residual",
    "C31": "RF_Forward",
    "C32": "RF_Reflect",
    "C39": "Step_Start_Unix",
    "C41": "Step_Elapsed_Sec",
    "C42": "Stabilization_Flag",
    "C46": "Sequence_Counter",
    "C48": "Gas_Flow_B_Actual",
    "C49": "Voltage_Offset",
    "C50": "Status_Code",
    "C52": "Aux_Temp",
    "C54": "RF_Match_Load_Pos",
    "C56": "RF_Match_Tune_Pos",
    "C57": "Throttle_Position",
    "C58": "Throttle_Feedback",
    "C59": "Cumulative_Counter_A",
    "C60": "Cumulative_Counter_B",
    "C61": "RF_Reflect_Analog",
    "C62": "RF_Vpp",
    "C63": "RF_Impedance",
    # 고정값이지만 참고용으로 포함
    "C4":  "Gas_Setpoint_A",
    "C5":  "Gas_Setpoint_B",
}


def delivery_callback(err, msg):
    """메시지 전송 결과 콜백 (에러 시 로깅)"""
    if err:
        log.error(f"❌ 전송 실패: {err}")


def row_to_message(row: pd.Series) -> dict:
    """
    CSV의 한 Row(Step)를 API Contract v4.2 형식의 JSON으로 변환합니다.

    Returns:
        {
            "wafer_id": "C64_1",
            "chamber_id": "C6_0",
            "equipment_id": "C14_0",
            "recipe_id": "C6_0",
            "step": 4,
            "pm_count": 24,
            "timestamp": "2026-07-01T10:00:00.000Z",
            "sensors": { "C1": 118.0, "C11": -1.0, ... }
        }
    """
    # 1) 식별자 추출
    msg = {
        "wafer_id":     str(row["C64"]),
        "chamber_id":   str(row["C6"]),
        "equipment_id": str(row["C14"]),
        "recipe_id":    str(row["C6"]),
        "step":         int(row["C7"]) if pd.notna(row["C7"]) else None,
        "pm_count":     int(row["C33"]) if pd.notna(row["C33"]) else None,
    }

    # 2) 타임스탬프 (C10 Unix epoch → ISO 8601)
    if pd.notna(row.get("C10")):
        from datetime import datetime, timezone
        ts = datetime.fromtimestamp(float(row["C10"]), tz=timezone.utc)
        msg["timestamp"] = ts.isoformat(timespec="milliseconds")
    else:
        msg["timestamp"] = None

    # 3) 센서 데이터 (식별자/제거 대상 제외)
    sensors = {}
    all_ids = set(ID_COLUMNS.keys()) | DROP_COLUMNS
    for col in row.index:
        if col in all_ids:
            continue
        val = row[col]
        if pd.isna(val):
            sensors[col] = None
        elif isinstance(val, float):
            sensors[col] = round(val, 4)
        else:
            sensors[col] = val

    msg["sensors"] = sensors
    return msg


def run_simulator(
    bootstrap: str,
    topic: str,
    csv_path: Path,
    delay: float,
    limit: int | None,
    loop: bool,
):
    """메인 시뮬레이터 루프"""

    # Kafka Producer 초기화
    producer = Producer({
        "bootstrap.servers": bootstrap,
        "client.id":         "fdc-simulator",
        "linger.ms":         10,
        "batch.size":        65536,
        "compression.type":  "lz4",
    })
    log.info(f"🔌 Kafka 연결: {bootstrap} → 토픽: {topic}")

    # CSV 로딩
    log.info(f"📂 CSV 로딩 중: {csv_path}")
    df = pd.read_csv(csv_path)
    total_rows = len(df)
    log.info(f"   → {total_rows:,}행 로딩 완료 (Row = Step 단위 전송)")

    sent_count = 0
    run_number = 0
    prev_wafer = None

    try:
        while True:
            run_number += 1
            log.info(f"\n{'='*60}")
            log.info(f"🚀 시뮬레이션 시작 (Run #{run_number}) — {total_rows:,}개 Step")
            log.info(f"{'='*60}")

            for idx, row in df.iterrows():
                if limit and sent_count >= limit:
                    log.info(f"🛑 전송 제한({limit})에 도달. 종료합니다.")
                    producer.flush()
                    return

                msg = row_to_message(row)

                # Wafer 변경 시 로깅
                current_wafer = msg["wafer_id"]
                if current_wafer != prev_wafer:
                    if prev_wafer is not None:
                        log.info(f"  ── Wafer 완료: {prev_wafer}")
                    prev_wafer = current_wafer

                # Kafka로 JSON 메시지 전송
                payload = json.dumps(msg, ensure_ascii=False).encode("utf-8")
                producer.produce(
                    topic=topic,
                    key=msg["wafer_id"].encode("utf-8"),
                    value=payload,
                    callback=delivery_callback,
                )
                producer.poll(0)

                sent_count += 1
                if sent_count % 500 == 0 or sent_count <= 3:
                    log.info(
                        f"  📤 [{sent_count:>7,}/{total_rows:,}] "
                        f"Wafer={msg['wafer_id']:>10} | "
                        f"Step={msg['step']} | "
                        f"Chamber={msg['chamber_id']}"
                    )

                if delay > 0:
                    time.sleep(delay)

            producer.flush()
            log.info(f"✅ Run #{run_number} 완료: 총 {sent_count:,}개 Step 전송됨")

            if not loop:
                break

            log.info("🔄 루프 모드: 처음부터 다시 시작합니다...")
            prev_wafer = None

    except KeyboardInterrupt:
        log.info(f"\n⏹  사용자 중단. 총 {sent_count:,}개 Step 전송 완료.")
    finally:
        producer.flush()
        log.info("🔌 Kafka Producer 종료.")


def main():
    parser = argparse.ArgumentParser(
        description="FDC Trace CSV → Kafka 실시간 스트리밍 시뮬레이터 (Row/Step 단위)"
    )
    parser.add_argument(
        "--bootstrap", default=DEFAULT_BOOTSTRAP,
        help=f"Kafka bootstrap 서버 (default: {DEFAULT_BOOTSTRAP})"
    )
    parser.add_argument(
        "--topic", default=DEFAULT_TOPIC,
        help=f"Kafka 토픽 이름 (default: {DEFAULT_TOPIC})"
    )
    parser.add_argument(
        "--csv", type=Path, default=DEFAULT_CSV_PATH,
        help=f"CSV 파일 경로 (default: {DEFAULT_CSV_PATH})"
    )
    parser.add_argument(
        "--delay", type=float, default=0.1,
        help="Step 간 전송 간격(초) (default: 0.1, 0=최대속도)"
    )
    parser.add_argument(
        "--limit", type=int, default=None,
        help="최대 전송 Step 수 (default: 무제한)"
    )
    parser.add_argument(
        "--loop", action="store_true",
        help="CSV 끝까지 보낸 뒤 처음부터 반복"
    )

    args = parser.parse_args()

    if not args.csv.exists():
        log.error(f"❌ CSV 파일을 찾을 수 없습니다: {args.csv}")
        sys.exit(1)

    run_simulator(
        bootstrap=args.bootstrap,
        topic=args.topic,
        csv_path=args.csv,
        delay=args.delay,
        limit=args.limit,
        loop=args.loop,
    )


if __name__ == "__main__":
    main()
