# =============================================================================
# publisher.py   —  [담당: B]  Step5 · Step5b
# =============================================================================
# 역할: 억제(suppression) 집행 후 fdc.alert 를 조립·발행하고, spc_violations 에
#       적재한다. B9 crazy wafer 판정(5b)도 여기서 처리.
#       (계획서 §2 다이어그램 · §3 Step5/5b)
#
# [Step5 흐름]
#   1) 억제 집행: get_phase() 로 현재 Phase 확인 → 억제 규칙 적용.
#   2) alert_id 채번:  포맷 ALERT-<YYYYMMDD>-<CHAMBER>-<SEQ>  (6-4).
#   3) fdc.alert 조립·발행.
#   4) spc_violations INSERT.
#
# [Step5b — B9 crazy wafer]
#   - 챔버별 y_thresholds 를 read (B5-1b) 하여 crazy 판정.
#
# [fdc.alert 토픽 계약]  (CLAUDE.md 2-1)
#   변경 금지 필드: wafer_id, chamber_id, rule_id, severity, context_score
#   → 이 필드명을 그대로 채운다. 이름 변경/삭제 금지.
#
# [단일 토픽 원칙]  (CLAUDE.md 1-2)
#   fdc.alert 는 유일한 이상 경보 채널. Agent 를 직접 호출하는 경로 금지 —
#   반드시 이 토픽으로만 발행. 구독자(C·D)는 fdc.alert 경유로만 트리거된다.
#
# [ID 채번 주체]  (CLAUDE.md 6-4)
#   correction ID 의 채번 주체는 B 엔진. C 리포트/승인 워크플로는 승계만.
#   alert_id 는 여기(B)서 채번.
#
# [규칙]
#   - Producer graceful shutdown·직렬화 실패 처리 (6-2).
#   - 데이터 누수 금지 (1-3). 매직넘버(억제 창·SEQ 규칙) → params.yaml.
#   - AI 가 승인 없이 실력치(control limit)를 직접 변경하는 코드 절대 금지 (1-1).
#     이 파일은 "경보 발행/적재"만 하며 한계선 변경은 하지 않는다.
#   - 센서 C코드 원칙 (6-4). docstring 필수. print 금지 → logging.
# =============================================================================
from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import yaml

from src.common.config_util import _key, _section   # 부재 시 명시 실패(헌법 6-1)

logger = logging.getLogger(__name__)

CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "params.yaml"

# B4-1 Step5b — y_thresholds 캐시 TTL backstop(리뷰①). 단일 consumer라 분산 stale 없음 —
#   out-of-consumer 재수립(정기 recalc·재Qual)·재시작 대비 짧은 backstop(prediction_cache TTL 선례).
#   [잠정] 운영 튜닝 시 params.yaml `spc.y_threshold_cache_ttl_sec`로 승격(4-3 doc-sync).
_Y_CACHE_TTL_SEC = 600.0    # 10분


# =============================================================================
# B9 crazy wafer — 판정 코어 (detect only). 발행(마커 조립·적재)은 §7 step4~6 회신 대기.
# =============================================================================
@dataclass(frozen=True)
class CrazyConfig:
    """B9 crazy 판정 임계(주입식·params 매핑). 컷은 두 config의 곱이라 매직넘버 아님(6-1)."""

    predicted_c65_threshold: float   # y_thresholds 부재 시 fallback (spc.crazy_wafer.predicted_c65_threshold)
    anomaly_multiplier: float        # spc.crazy_wafer.anomaly_score_multiplier
    ae_anomaly_threshold: float      # ct.ae_anomaly_threshold (C6 — Qual 기준과 동일값 출발)

    @property
    def anomaly_cut(self) -> float:
        """anomaly arm 컷 = multiplier × C6 (=0.6, D2). C6 재튜닝 시 자동 추종."""
        return self.anomaly_multiplier * self.ae_anomaly_threshold

    @classmethod
    def load(cls, path=CONFIG_PATH) -> "CrazyConfig":
        """params.yaml → CrazyConfig. 키 부재 시 매직넘버 대체 없이 명시 실패(6-1).

        crazy_wafer 임계는 `spc.crazy_wafer.*`, anomaly C6는 `ct.ae_anomaly_threshold`
        (라이브 config 실소속 — 스펙 표기 `qual.*`와 달리 실제는 ct 섹션). D2 컷=곱.
        """
        with open(path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        spc = _section(cfg, "spc", path)
        ct = _section(cfg, "ct", path)
        cw = _key(spc, "crazy_wafer", "spc", path)
        return cls(
            predicted_c65_threshold=float(_key(cw, "predicted_c65_threshold", "spc.crazy_wafer", path)),
            anomaly_multiplier=float(_key(cw, "anomaly_score_multiplier", "spc.crazy_wafer", path)),
            ae_anomaly_threshold=float(_key(ct, "ae_anomaly_threshold", "ct", path)),
        )


@dataclass(frozen=True)
class CrazyVerdict:
    """crazy 판정 결과 — 걸린 arm·값·컷을 담아 build_crazy_violation(step4)로 넘긴다."""

    pred_hit: bool
    an_hit: bool
    predicted_c65: Optional[float]
    anomaly_score: Optional[float]
    threshold: float          # predicted arm 비교 컷 (챔버×recipe P99 or 1572 fallback)
    anomaly_cut: float        # anomaly arm 컷 (=0.6)


def _num(x) -> bool:
    """int/float(비-bool)·유한값이면 True. 비수치·NaN·inf → False (total 판정, raise 금지)."""
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _anomaly_is_crazy(anomaly_score, cfg: CrazyConfig) -> bool:
    """anomaly arm 판정 — 컷 계산을 이 헬퍼에만 가둔다(형태 변경 국소화, D2).

    현 라이브 anomaly=dummy(0.01~0.15)라 컷(0.6) 미도달 → 구조적 오발동 불가.
    실동작은 A3-3(실 AE 값) 이후. 경계는 strict >(컷 자체는 미발동).
    """
    return _num(anomaly_score) and anomaly_score > cfg.anomaly_cut


def is_crazy(prediction, chamber_id, recipe_id, cfg: CrazyConfig, y_cache) -> Optional[CrazyVerdict]:
    """B9 crazy wafer 판정 (predicted arm OR anomaly arm) — total(무크래시).

    predicted arm: `predicted_c65 > 챔버×recipe P99`(y_cache 조회, 부재 시 config 1572 fallback).
    anomaly arm: `_anomaly_is_crazy`(컷 0.6). 둘 중 하나라도 걸리면 CrazyVerdict, 아니면 None.
    prediction None·비수치 값은 해당 arm False로 흡수하고 raise하지 않는다(§3 total). y_cache
    미주입(None)이어도 fallback 경로로 무크래시. 소비(마커 조립·발행)는 §7 step4~6(회신 대기).
    """
    if not isinstance(prediction, dict):
        return None
    pc = prediction.get("predicted_c65")
    an = prediction.get("anomaly_score")
    thr = y_cache.p99(chamber_id, recipe_id) if y_cache is not None else None
    if thr is None:
        thr = cfg.predicted_c65_threshold          # 1572 fallback (y_thresholds·recipe 부재)
    pred_hit = _num(pc) and pc > thr
    an_hit = _anomaly_is_crazy(an, cfg)
    if not (pred_hit or an_hit):
        return None
    return CrazyVerdict(
        pred_hit=pred_hit, an_hit=an_hit,
        predicted_c65=pc if _num(pc) else None,
        anomaly_score=an if _num(an) else None,
        threshold=float(thr), anomaly_cut=cfg.anomaly_cut,
    )


class YThresholdCache:
    """(chamber, recipe) → P99 캐시. 로컬 dict 무효화 + 짧은 TTL backstop (B4-1 Step5b 리뷰①).

    `reader(chamber, recipe) -> float|None` 주입(테스트=fake, 운영=read_y_threshold+conn) —
    DB 세부에 결합하지 않는 순수 래퍼. 재수립(write_y_threshold) 시 `invalidate`로 즉시 무효화하고,
    놓친 out-of-consumer 갱신은 TTL이 backstop한다. `p99`가 is_crazy predicted arm 컷을 공급한다.
    miss(None)도 캐시해 반복 miss가 DB를 때리지 않게 하되, 재수립 시 invalidate로 갱신을 본다.
    """

    def __init__(self, reader: Callable[[str, str], Optional[float]],
                 ttl_seconds: float = _Y_CACHE_TTL_SEC,
                 clock: Callable[[], float] = time.time) -> None:
        self._reader = reader
        self._ttl = ttl_seconds
        self._clock = clock
        self._store: dict[tuple, tuple] = {}       # (ch, rc) -> (value, fetched_at)

    def p99(self, chamber_id: str, recipe_id: Optional[str]) -> Optional[float]:
        """활성 P99 조회(캐시 우선). recipe 결측(None)이면 조회 안 함 → None(호출부 1572 fallback)."""
        if recipe_id is None:
            return None
        key = (chamber_id, recipe_id)
        hit = self._store.get(key)
        if hit is not None and (self._clock() - hit[1]) <= self._ttl:
            return hit[0]
        value = self._reader(chamber_id, recipe_id)
        self._store[key] = (value, self._clock())
        return value

    def invalidate(self, chamber_id: Optional[str] = None, recipe_id: Optional[str] = None) -> None:
        """재수립 시 캐시 무효화 — 인자 없으면 전체 clear, (ch,rc)면 해당 키만."""
        if chamber_id is None:
            self._store.clear()
        else:
            self._store.pop((chamber_id, recipe_id), None)


# =============================================================================
# 발행 (§7 step4~6) — PM/C 회신 확정 대기 스텁. 절대 지금 구현 금지(마커 형태 미확정).
# =============================================================================
# ⚠️ 마커 필드 형태(rule_id·sensor·window·lower 센티넬)는 PM-4(1급필드 vs 마커)·C(anomaly_score
#    스키마·doc-sync) 회신 확정 후 build_crazy_violation에서 소비. 지금은 상수만 선등재(6-1 인라인 금지).
_MARKER_RULE_ID = "B9"                    # 종류 마커(Nelson 룰 아님 — C 통보 대상)
_MARKER_SENSOR_ID = "C65"                 # 예측 타겟 마커(sensor_map 미등록 허용)
_MARKER_WINDOW = "settled"                # alert.py Violation 필수(누락 시 C ValidationError·리뷰2)
_MARKER_LIMIT_LOWER = 0.0                 # 비Optional float 센티넬(null 금지·리뷰2)
_MARKER_SEVERITY = "CRITICAL"             # auto-inhibit B8 → HOLD
_MARKER_LIMIT_VERSION_SENTINEL = "v1"     # anomaly-only(버전 테이블 없음) 센티넬


def build_crazy_violation(*args, **kwargs):
    """[스텁 · PM/C 회신 대기] CrazyVerdict → AlertModel 봉투(마커 Violation·prediction_context).

    ⚠️ 미구현 — 마커 형태(rule_id=B9·sensor=C65·window='settled'·lower=0.0 float 센티넬)가 PM-4·
    C 스키마 회신에 엮여 확정 후 착수(§7 step4). 격리 스왑 지점(PM 1급필드 전환 시 이 함수만 교체).
    """
    raise NotImplementedError("build_crazy_violation: PM/C 회신(마커 형태) 확정 후 구현 — §7 step4")


def insert_spc_violation(*args, **kwargs):
    """[스텁 · PM/C 회신 대기] 합성 crazy Violation을 spc_violations에 적재(발행 前 독립 try).

    ⚠️ 미구현 — 마커 컬럼값(rule_id=B9·sensor=C65·window·lower)이 회신 확정 후 착수(§7 step5).
    alert_id 채번=recalc_writer SEQ 패턴(일자내 max+1·재시작안전) 재사용 예정.
    """
    raise NotImplementedError("insert_spc_violation: PM/C 회신(마커 형태) 확정 후 구현 — §7 step5")


def publish_crazy_alert(*args, **kwargs):
    """[스텁 · PM/C 회신 대기] 조립된 crazy AlertModel을 fdc.alert로 발행(단일 채널·1-2).

    ⚠️ 미구현 — fdc.alert producer 배선은 Step5 공통 골격과 함께 회신 확정 후 착수(§7 step6).
    적재(insert_spc_violation)를 발행보다 먼저·독립 try로 두어 발행 실패에도 기록 보전.
    """
    raise NotImplementedError("publish_crazy_alert: PM/C 회신·Step5 골격 확정 후 구현 — §7 step6")
