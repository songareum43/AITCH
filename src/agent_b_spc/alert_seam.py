"""B4-1 M4 — alert seam: consumer 6-튜플 콜백 → 조인·enrichment·점수·crazy·발행 closure.

consumer 가 판정한 결과(6-튜플)를 받아 라이브 알람 파이프라인을 구동하는 closure 를 만든다.
consumer 컨텍스트(`get_phase`·`prediction_cache`)가 필요해 `agent_b_spc/` 에 둔다 — common 은
consumer 를 모른다(`__init__` 경계·의존 방향 agent_b_spc → common). 스위치 off 면 조립·적재만
하고 발행은 skip(D-11) 이라 M4 배선은 라이브 무영향(dry-run 기본).

배선(계획서 §3):
  1) build_joined(6-튜플 + prediction_cache)
  2) join_counter.record(joined) + N건당 요약(P2 — 리허설 계측)
  3) enrichment(D-7): pred 있으면 `phase`·`p95_threshold` 주입(collector·orchestrator 순수 유지)
  4) score = int(round(context_score(joined, cs_cfg)))   ← int 변환 단일 지점(D-5)
  5) verdict = is_crazy(pred, ...)                        ← predicted OR anomaly arm
  6) publisher.process(joined, score, verdict, deps)      ← 억제→채번→적재→조립→발행
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Callable, Optional

from src.common.context_score.collector import JoinCounter, build_joined
from src.common.context_score.context_score import context_score
from src.common.context_score.publisher import (
    CrazyConfig, PublisherConfig, PublisherCounters, PublisherDeps,
    YThresholdCache, is_crazy, process,
)

logger = logging.getLogger(__name__)

_JOIN_LOG_EVERY = 500       # 예측 조인 hit/miss 요약 주기(wafer) — 리허설 계측(P2·2-1)

# Step 6 P0-2 — joined 덤프 훅. **기본 off**(env 미설정 시 완전 no-op).
#   왜: Step 6 재채점 하네스(모드 A)가 `joined`를 입력으로 받는다. 배점을 바꿀 때마다
#   리플레이를 다시 돌릴 수 없으므로, **리플레이 1회에 joined 를 파일로 남겨** 두고
#   그 위에서 cfg 스윕을 반복한다. 덤프가 없으면 리플레이를 재실행해야 한다.
#   ⚠️ 라이브 경로에 파일 IO 를 추가하는 것이므로 **예외를 반드시 흡수**한다 —
#      덤프 실패가 알람 발행을 막으면 안 된다(계측은 side-channel · D-6 원칙).
_JOINED_DUMP_ENV = "SPC_JOINED_DUMP_PATH"


def _dump_joined(joined: dict, path: Path) -> None:
    """joined 1건을 JSONL 로 append (Step 6 재채점 입력).

    **예외를 삼킨다** — 덤프는 분석용 side-channel 이라 실패가 알람 경로를 막으면 안 된다.
    조용한 실패를 막기 위해 warning 은 남긴다(로그 스팸 방지로 exc_info 는 생략).
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(joined, ensure_ascii=False, default=str) + "\n")
    except Exception as exc:                         # noqa: BLE001 — side-channel 격리
        logger.warning("joined 덤프 실패(무시하고 진행): %s", exc)


def make_alert_collector(consumer, engine, cs_cfg, crazy_cfg: CrazyConfig,
                         y_cache: YThresholdCache, *,
                         producer=None, pub_cfg: Optional[PublisherConfig] = None,
                         sensor_map: Optional[dict] = None,
                         join_counter: Optional[JoinCounter] = None,
                         counters: Optional[PublisherCounters] = None,
                         next_id: Optional[Callable] = None) -> Callable:
    """`consumer.collector` 로 꽂을 closure 생성 (M4).

    Args:
        consumer: `get_phase`·`prediction_cache` 제공(SpcConsumer).
        engine: publisher 적재용 SQLAlchemy Engine.
        cs_cfg: ContextScoreConfig(orchestrator).
        crazy_cfg: CrazyConfig(B9 판정).
        y_cache: YThresholdCache(P99 조회 — crazy predicted arm·enrichment).
        producer: Kafka Producer(None 이면 발행 skip).
        pub_cfg: PublisherConfig(발행 스위치). None 이면 발행 off(fail-safe·D-11).
        sensor_map: 표시명 룩업(표시층 전용).
        join_counter/counters: 관측 누적(미주입=새로 만듦). 리허설 계측용으로 반환 closure 속성에 노출.
        next_id: 채번자 주입(테스트 백엔드 대체). None 이면 운영 `next_alert_id`.

    Returns:
        `collect(payload)` — payload = (wafer_id, chamber_id, ts, violations, tttm_obj, recipe_id).
        `collect.counters`·`collect.join_counter` 로 누적 관측 노출.
    """
    join_counter = join_counter if join_counter is not None else JoinCounter()
    counters = counters if counters is not None else PublisherCounters()
    # Step 6 P0-1 — 챔버별 wafer 순번(1-based). 계측 로그의 `chamber_wafer_index` 로 실려
    #   답안지(`sim_events.injected_at_wafer_index`)와 조인된다. 이 필드가 없으면 "이 wafer가
    #   주입 구간인가"를 판정할 수 없어 오탐·미탐 자체를 셀 수 없다(실행계획 R2 ⓒ).
    #   ⚠️ **PM 에도 리셋하지 않는다** — 답안지가 "리플레이 시작부터의 통산 순번"이므로
    #      PM 마다 0 으로 돌리면 매핑이 어긋난다(Step 7 D1 의 리캘리 카운터와는 별개 개념).
    #   인메모리·무영속: 재시작하면 1 부터 다시 센다 → 그 구간 로그는 채점에서 제외한다.
    wafer_seq: dict = {}
    # Step 6 P0-2 — env 로만 켠다. 미설정이면 `None` → 덤프 경로 자체가 안 돈다(라이브 무영향).
    dump_path = os.environ.get(_JOINED_DUMP_ENV)
    dump_path = Path(dump_path) if dump_path else None
    if dump_path is not None:
        logger.info("joined 덤프 활성 (Step 6 재채점 입력): %s", dump_path)
    deps = PublisherDeps(engine=engine, producer=producer, pub_cfg=pub_cfg,
                         sensor_map=sensor_map if sensor_map is not None else {},
                         get_phase=consumer.get_phase, next_id=next_id)

    def collect(payload) -> None:
        wafer_id, chamber_id, ts, violations, tttm_obj, recipe_id = payload
        joined = build_joined(wafer_id, chamber_id, ts, violations, tttm_obj,
                              consumer.prediction_cache, recipe_id=recipe_id)

        # P0-1 — 챔버별 wafer 순번 부여(1-based). `build_joined` 는 순수 함수라 카운터를
        #   갖지 않으므로 seam 이 주입한다(collector 계약 무변경).
        wafer_seq[chamber_id] = wafer_seq.get(chamber_id, 0) + 1
        joined["chamber_wafer_index"] = wafer_seq[chamber_id]

        join_counter.record(joined)                      # P2 — 예측 조인 hit/miss 계측
        if join_counter.total % _JOIN_LOG_EVERY == 0:
            logger.info("예측 조인 %d건: hit %d / miss %d (miss율 %.1f%%)",
                        join_counter.total, join_counter.hits, join_counter.misses,
                        join_counter.miss_rate * 100)

        pred = joined.get("prediction")
        if pred is not None:                             # enrichment(D-7) — pred None 이면 skip
            pred["phase"] = consumer.get_phase(chamber_id)
            # score_pred 는 P95(예측분포 상단)를 기대 → y_cache.p95() 공급(crazy 는 p99, 같은 행·1회 조회).
            #   pred 축은 v0-off(pred_weight=null → score_pred 0)라 현재 무영향이나, Step6 활성 시 방향 정합.
            pred["p95_threshold"] = y_cache.p95(chamber_id, recipe_id)

        # Step 6 P0-2 — joined 덤프. **enrichment 이후·is_qual skip 이전**에 둔다:
        #   ⓐ enrichment 후여야 `p95_threshold` 가 담겨 재채점에서 pred 축을 켤 수 있다(T21).
        #   ⓑ is_qual skip 전이어야 Qual wafer 도 덤프에 남아 억제 검증(T4)이 가능하다.
        if dump_path is not None:
            _dump_joined(joined, dump_path)

        # Q3 **확정: skip 유지** (2026-07-28, B). Qual wafer 는 챔버 개방(PM) 직후 5장
        #   (`qual.wafer_count`) 발행되고, 새 레짐의 첫 wafer 를 리샘플한 것이라 관리선을 벗어나는
        #   게 정상이다 → 알람을 내면 PM 마다 오탐 5장.
        #   감시 공백 아님: Qual 합불은 `qual_engine` 이 `qual.pass_*` 기준으로 **별도 판정**한다.
        #   적재·발행 둘 다 skip 이라 Phase 0 억제(D-8)와 규칙이 같다(예외 하나로 통일).
        #   ※ 시뮬레이터의 "Qual 전용 코드 경로 없음" 원칙과 상충하지 않는다 — 그건 발행·소비
        #     **파이프라인 구조** 얘기이고, 여기는 알람을 낼지 마는지의 **정책 분기**다.
        if joined.get("is_qual"):
            counters.qual_skipped += 1
            logger.debug("is_qual wafer — 적재·발행 skip: wafer=%s chamber=%s", wafer_id, chamber_id)
            return

        score = int(round(context_score(joined, cs_cfg)))   # int 변환 단일 지점(D-5)
        verdict = is_crazy(pred, chamber_id, recipe_id, crazy_cfg, y_cache)
        process(joined, score, verdict, deps, counters)

    collect.counters = counters                          # 관측 노출(테스트·리허설 계측)
    collect.join_counter = join_counter
    collect.wafer_seq = wafer_seq                        # P0-1 — 챔버별 순번(채점 매핑 검증용)
    return collect
