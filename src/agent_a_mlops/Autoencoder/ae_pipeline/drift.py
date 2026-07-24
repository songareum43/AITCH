"""
drift.py — ae_drift_score (EWMA 레벨, 데이터주도 baseline).

원 노트북 `ae_v3.ipynb` P6-3 셀과 동일. drift = 같은 ae_score 스트림의 누적(EWMA)
읽기 — **단일 ae_raw 후처리, 별도 모델 없음**(불가침 12 정합).

역할: per-wafer ae_score가 놓치는 느린 sub-σ 지속 드리프트 + 레짐 전환 감지.
anomaly와 상보 — 스파이크=ae_score만, 느린 drift=ae_drift_score만, 레짐=둘 다.

상태성: per-chamber. 챔버별 EWMA 상태를 유지해야 하므로 운영 추론은 DriftTracker로
챔버당 하나씩 상태를 들고 간다.
"""
from __future__ import annotations

import json

import numpy as np

ALPHA = 0.05   # EWMA 계수 (긴 기억)
ALARM = 0.20   # 알람선 (Qual 임계와 동일)


def ewma(scores, e0, alpha=ALPHA) -> np.ndarray:
    """EWMA 스트림. E_t = alpha*s_t + (1-alpha)*E_{t-1}, 초기값 e0."""
    E = float(e0)
    out = []
    for s in scores:
        E = alpha * float(s) + (1 - alpha) * E
        out.append(E)
    return np.array(out)


def fit_drift_baseline(normal_scores, alpha=ALPHA, alarm=ALARM) -> dict:
    """정상 ae_score 스트림 → drift 계약 딕셔너리(drift.json 스키마).

    baseline_B0 = 정상 EWMA(초기값=정상 중앙값)의 P99 → 정상 drift 대부분 0.
    """
    normal_scores = np.asarray(normal_scores, float)
    e_norm = ewma(normal_scores, e0=float(np.median(normal_scores)), alpha=alpha)
    b0 = float(np.percentile(e_norm, 99))
    return {
        "method": "ewma_level",
        "alpha": float(alpha),
        "alarm_level": float(alarm),
        "baseline_B0": b0,
        "formula": "clip((EWMA_alpha(ae_score) - B0) / (alarm - B0), 0, 1)",
        "state": "per-chamber (stateful)",
    }


def drift_stream(scores, drift_cfg: dict) -> np.ndarray:
    """ae_score 스트림 → ae_drift_score 스트림 (배치·오프라인 검증용).

    스트림 시작 EWMA 초기값 = B0 (정상 기준선에서 출발).
    """
    b0 = float(drift_cfg["baseline_B0"])
    alarm = float(drift_cfg["alarm_level"])
    alpha = float(drift_cfg["alpha"])
    e = ewma(scores, e0=b0, alpha=alpha)
    return np.clip((e - b0) / (alarm - b0), 0.0, 1.0)


class DriftTracker:
    """per-chamber 상태 유지 드리프트 추적기 (운영 스트리밍 추론용).

    챔버마다 하나씩 생성해 wafer 도착 순서대로 update()를 호출한다.
    """

    def __init__(self, drift_cfg: dict, e0=None):
        self.b0 = float(drift_cfg["baseline_B0"])
        self.alarm = float(drift_cfg["alarm_level"])
        self.alpha = float(drift_cfg["alpha"])
        self.E = self.b0 if e0 is None else float(e0)   # 정상 기준선에서 출발

    def update(self, ae_score: float) -> float:
        """새 wafer의 ae_score 반영 → 현재 ae_drift_score [0,1]."""
        self.E = self.alpha * float(ae_score) + (1 - self.alpha) * self.E
        return float(np.clip((self.E - self.b0) / (self.alarm - self.b0), 0.0, 1.0))

    @property
    def state(self) -> float:
        return self.E


def evaluate_drift(d_norm, d_sub_sigma, d_seg2) -> bool:
    """drift 계약 성립 판정 (REPORT_05 §2): 정상≈0 · sub-σ↑ · 레짐↑."""
    return (
        float(np.percentile(d_norm, 95)) < 0.4
        and float(np.asarray(d_sub_sigma)[-1]) > 0.5
        and float(np.asarray(d_seg2)[-1]) > 0.5
    )


def save_drift(drift_cfg: dict, path) -> None:
    from pathlib import Path
    Path(path).write_text(json.dumps(drift_cfg, ensure_ascii=False, indent=1), encoding="utf-8")


def load_drift(path) -> dict:
    from pathlib import Path
    return json.loads(Path(path).read_text(encoding="utf-8"))
