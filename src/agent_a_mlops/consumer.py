"""
[Team A - MLOps] 실시간 머신러닝 예측 파이프라인 (Realistic Pipeline)

기능:
1. `fdc.raw` 토픽에서 Row 단위(Step 단위) 데이터를 실시간 수신
2. 메모리에서 `wafer_id` 단위로 데이터를 모음 (버퍼링)
3. 해당 Wafer의 공정이 Step 6에 도달하여 완료되면, 피처(Feature)를 추출
4. ML 모델(Realistic Pipeline)을 사용하여 C65 수치 예측
5. `fdc.prediction` 토픽으로 예측 결과 JSON 발행

* 참고: 실제 pkl 파일이 주어지기 전까지는 Dummy Random Prediction을 사용합니다.
"""

import json
import logging
import random
from collections import defaultdict
from datetime import datetime, timezone
import pandas as pd
from confluent_kafka import Consumer, Producer

# 로깅 설정
logging.basicConfig(level=logging.INFO, format="%(asctime)s │ %(levelname)-7s │ [Team A] %(message)s")
log = logging.getLogger("mlops-consumer")

KAFKA_BOOTSTRAP = "localhost:9092"
TOPIC_IN = "fdc.raw"
TOPIC_OUT = "fdc.prediction"
CONSUMER_GROUP = "consumer-group-prediction"

# 실시간 버퍼: wafer_id -> list of rows
wafer_buffer = defaultdict(list)

def extract_features(wafer_id: str, rows: list) -> dict:
    """
    모아진 센서 데이터(Step 1~6)에서 실무형 모델(Realistic)이 요구하는 핵심 피처를 추출합니다.
    (예: s4_mean_C17, s6_mean_C12 등)
    """
    df = pd.DataFrame(rows)
    
    # Step별 필터링
    s4_rows = df[df["step"] == 4]
    s6_rows = df[df["step"] == 6]
    s1_rows = df[df["step"] == 1]
    
    # 기초 통계 추출
    features = {}
    if not s4_rows.empty:
        features["s4_mean_C17"] = s4_rows["C17"].mean()
        features["s4_std_C63"] = s4_rows["C63"].std()
    
    if not s6_rows.empty:
        features["s6_mean_C12"] = s6_rows["C12"].mean()
        
    if not s1_rows.empty:
        features["s1_mean_C61"] = s1_rows["C61"].mean()
        
    return features

def predict_c65(features: dict) -> float:
    """
    미리 훈련된 실무형 앙상블 모델(XGB+LGBM+CAT) 추론 로직.
    (현재는 pkl 모델 로드 전이므로, 추출된 피처 기반의 모의 예측값 리턴)
    """
    # TODO: joblib.load('realistic_ensemble.pkl') 적용
    base_c65 = 100.0
    
    # Step 4의 C17(챔버온도)이 높으면 수율(불량률) 상승 (Mock Logic)
    s4_c17 = features.get("s4_mean_C17", 0)
    if s4_c17 > 0:
        base_c65 += (s4_c17 * 0.5)
        
    # 약간의 랜덤 노이즈 추가
    predicted = base_c65 + random.uniform(-10.0, 10.0)
    return round(predicted, 2)

def main():
    consumer = Consumer({
        "bootstrap.servers": KAFKA_BOOTSTRAP,
        "group.id": CONSUMER_GROUP,
        "auto.offset.reset": "earliest"
    })
    
    producer = Producer({
        "bootstrap.servers": KAFKA_BOOTSTRAP
    })
    
    consumer.subscribe([TOPIC_IN])
    log.info(f"🎧 구독 시작: {TOPIC_IN} (그룹: {CONSUMER_GROUP})")
    
    try:
        while True:
            msg = consumer.poll(1.0)
            if msg is None:
                continue
            if msg.error():
                log.error(f"Kafka 에러: {msg.error()}")
                continue
            
            data = json.loads(msg.value().decode('utf-8'))
            wafer_id = data["wafer_id"]
            step = data["step"]
            
            # 1. 버퍼링: 센서 데이터와 스텝 정보만 평탄화하여 저장
            row = {"step": step}
            row.update(data["sensors"])
            wafer_buffer[wafer_id].append(row)
            
            # 2. 종료 조건: 해당 웨이퍼의 현재 Step이 6이고, 이전 Step이 모두 들어왔다고 가정할 때 (또는 Wafer ID가 바뀔 때)
            # 여기서는 단순화를 위해 들어온 데이터의 길이가 10개 이상이면 예측한다고 가정하거나,
            # 실제 스트리밍 환경에서는 '이전 웨이퍼 종료 감지' 로직을 써야 합니다.
            # 데모를 위해 Step 6 데이터가 들어올 때 즉시 예측 실행 (단순화)
            if step == 6:
                # 같은 Wafer에 Step 6 데이터가 여러 줄일 수 있으므로, 
                # Step 6 데이터가 3줄 이상 쌓이면 공정이 끝났다고 가정.
                step6_count = sum(1 for r in wafer_buffer[wafer_id] if r["step"] == 6)
                
                if step6_count >= 3:
                    # 해당 웨이퍼 공정 종료로 간주 -> 피처 추출 및 예측 수행
                    rows = wafer_buffer.pop(wafer_id)
                    features = extract_features(wafer_id, rows)
                    pred_val = predict_c65(features)
                    
                    # fdc.prediction 발행 JSON 포맷 (API Contract 준수)
                    pred_msg = {
                        "wafer_id": wafer_id,
                        "chamber_id": data["chamber_id"],
                        "equipment_id": data["equipment_id"],
                        "predicted_c65": pred_val,
                        "drift_score": round(random.uniform(0.1, 0.4), 2),
                        "anomaly_score": round(random.uniform(0.01, 0.15), 2),
                        "shap_top3": [
                            {"sensor": "C17", "name": "Chamber_Temp", "contribution": 0.4},
                            {"sensor": "C12", "name": "Background_Pressure", "contribution": 0.2},
                            {"sensor": "C61", "name": "RF_Reflect_Analog", "contribution": 0.15}
                        ],
                        "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds")
                    }
                    
                    producer.produce(
                        TOPIC_OUT,
                        key=wafer_id.encode('utf-8'),
                        value=json.dumps(pred_msg, ensure_ascii=False).encode('utf-8')
                    )
                    producer.poll(0)
                    
                    log.info(f"🤖 [예측 완료] Wafer: {wafer_id} | 피처 추출: {len(features)}개 | 예상 C65: {pred_val} -> {TOPIC_OUT} 전송")

    except KeyboardInterrupt:
        log.info("사용자 종료 요청")
    finally:
        consumer.close()
        producer.flush()

if __name__ == "__main__":
    main()
