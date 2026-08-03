# -*- coding: utf-8 -*-
"""③ 라벨↔발화 비교 하니스(`label_eval.py`) 단위 테스트.

라벨 리플레이(주입 구간) + 발화 덤프 → 오탐률(정상구간)·미탐/탐지(주입구간)·지연·룰별 분해.
"""
from __future__ import annotations

from src.common.context_score.analysis.step6 import label_eval


def _rec(wafer, chamber, *sensor_rule_pairs):
    """(sensor, rule) 쌍 → 위반 레코드. chamber+wafer 가 웨이퍼 신원."""
    return {"wafer_id": wafer, "chamber_id": chamber,
            "violations": [{"sensor_id": s, "rule_id": r} for s, r in sensor_rule_pairs]}


# ── 오탐률 (정상 구간, B-i 웨이퍼 단위) ─────────────────────────────────────────
def test_false_alarm_rate_over_normal_wafers():
    """주입 없음 → 전부 정상. 발화한 정상 웨이퍼 비율 = 오탐률."""
    recs = [_rec("W1", "CH1", ("C11", "N1")),   # 정상·발화 → 오탐
            _rec("W2", "CH1"),                    # 정상·무발화
            _rec("W3", "CH1")]                    # 정상·무발화
    out = label_eval.evaluate_labels(recs, injections=[])
    assert out["n_normal_wafers"] == 3
    assert out["false_alarm_rate"] == 1 / 3
    assert out["per_rule"]["N1"]["fa_wafers"] == 1


# ── 탐지 판정 (A-ii 주입센서 + A-i 챔버) ────────────────────────────────────────
def test_detection_sensor_vs_chamber():
    """주입센서(C11) 발화=센서탐지 · 다른센서(C17) 발화=챔버탐지만."""
    injections = [{"chamber_id": "CH1", "sensor_id": "C11",
                   "wafer_ids": ["W1", "W2"], "ground_truth": "drift"}]
    recs = [_rec("W1", "CH1", ("C17", "N1")),    # 주입 wafer·엉뚱센서 → 챔버탐지
            _rec("W2", "CH1", ("C11", "N2"))]    # 주입 wafer·주입센서 → 센서탐지
    out = label_eval.evaluate_labels(recs, injections)
    assert out["injections"][0]["detected_sensor"] is True
    assert out["injections"][0]["detected_chamber"] is True
    assert out["detection_rate_sensor"] == 1.0


def test_missed_when_no_target_sensor_fire():
    """주입 구간에 주입센서 발화 0 → 센서 기준 미탐(챔버 발화는 있어도)."""
    injections = [{"chamber_id": "CH1", "sensor_id": "C11",
                   "wafer_ids": ["W1", "W2"], "ground_truth": "drift"}]
    recs = [_rec("W1", "CH1"), _rec("W2", "CH1", ("C17", "N1"))]   # 엉뚱센서만
    out = label_eval.evaluate_labels(recs, injections)
    assert out["injections"][0]["detected_sensor"] is False
    assert out["injections"][0]["detected_chamber"] is True
    assert out["detection_rate_sensor"] == 0.0
    assert out["missed_rate_sensor"] == 1.0


# ── 탐지 지연 (C) ──────────────────────────────────────────────────────────────
def test_detection_latency_within_window():
    """주입 구간 3장 중 3번째에서 첫 발화 → 지연 = 2(0-based, 창 내 순번)."""
    injections = [{"chamber_id": "CH1", "sensor_id": "C11",
                   "wafer_ids": ["W1", "W2", "W3"], "ground_truth": "drift"}]
    recs = [_rec("W1", "CH1"), _rec("W2", "CH1"), _rec("W3", "CH1", ("C11", "N1"))]
    out = label_eval.evaluate_labels(recs, injections)
    assert out["injections"][0]["latency"] == 2
    assert out["mean_latency_wafers"] == 2.0


# ── 룰별 분해 (오탐 기여 vs 탐지 기여 → T18 직결) ──────────────────────────────
def test_per_rule_separates_noise_from_signal():
    """N1=주입센서 탐지 · N2=정상구간만 발화(순수 노이즈=프루닝 후보)."""
    injections = [{"chamber_id": "CH1", "sensor_id": "C11",
                   "wafer_ids": ["W1"], "ground_truth": "drift"}]
    recs = [_rec("W1", "CH1", ("C11", "N1")),    # 주입·주입센서 → N1 탐지
            _rec("W2", "CH1", ("C11", "N2"))]    # 정상 → N2 오탐
    out = label_eval.evaluate_labels(recs, injections)
    assert out["per_rule"]["N1"]["detects_sensor"] == 1
    assert out["per_rule"]["N1"]["fa_wafers"] == 0
    assert out["per_rule"]["N2"]["detects_sensor"] == 0
    assert out["per_rule"]["N2"]["fa_wafers"] == 1     # 순수 노이즈


def test_wafer_identity_is_chamber_scoped():
    """같은 wafer_id 라도 다른 챔버면 별개 — 주입은 해당 챔버에만."""
    injections = [{"chamber_id": "CH1", "sensor_id": "C11",
                   "wafer_ids": ["W1"], "ground_truth": "drift"}]
    recs = [_rec("W1", "CH1", ("C11", "N1")),    # CH1 주입 wafer
            _rec("W1", "CH2", ("C11", "N1"))]    # CH2 의 W1 = 정상(주입은 CH1만)
    out = label_eval.evaluate_labels(recs, injections)
    assert out["n_normal_wafers"] == 1            # CH2/W1 만 정상
    assert out["false_alarm_rate"] == 1.0         # 그 정상 wafer 가 발화 → 오탐
    assert out["injections"][0]["detected_sensor"] is True
