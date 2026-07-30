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

import dataclasses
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


def _verdict_to_dict(verdict) -> Optional[dict]:
    """CrazyVerdict(frozen dataclass) → dict (JSON 직렬화용). None(비-crazy)은 None."""
    return dataclasses.asdict(verdict) if verdict is not None else None


def _dump_record(joined: dict, path: Path, *, score, verdict, alert_ids, skip_reason) -> None:
    """joined + 라이브 판정(score·verdict·alert_ids·skip_reason)을 JSONL 1줄 append (①).

    **왜 라이브 판정을 함께 남기나**: `score` 는 모드 A(`rescore`)가 joined 에서 재현 가능하나,
    `verdict`(is_crazy — 런타임 `y_cache` P99 의존)·`alert_ids`(런타임 채번·Phase 억제)는
    **사후 복구 불가**다. 리플레이가 길어(13.7h) 끝난 뒤 붙이면 재실행이라 반드시 리플레이 중 캡처.

    **flat 키**: joined 위에 4필드를 얹는다 → 모드 A(`load_joined`→`score_one`, joined 필드만 읽음)·
    모드 B(`replay`, bare joined)의 스키마를 **깨지 않는다**(추가 키는 무시된다).

    **예외를 삼킨다** — 덤프는 분석용 side-channel 이라 실패가 알람 경로를 막으면 안 된다(warning 만).
    """
    rec = {**joined, "score": score, "verdict": _verdict_to_dict(verdict),
           "alert_ids": list(alert_ids), "skip_reason": skip_reason}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    except Exception as exc:                         # noqa: BLE001 — side-channel 격리
        logger.warning("재채점 덤프 실패(무시하고 진행): %s", exc)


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

        # Q3 **확정: skip 유지** (2026-07-28, B). Qual wafer 는 챔버 개방(PM) 직후 5장
        #   (`qual.wafer_count`) 발행되고, 새 레짐의 첫 wafer 를 리샘플한 것이라 관리선을 벗어나는
        #   게 정상이다 → 알람을 내면 PM 마다 오탐 5장. 감시 공백 아님: Qual 합불은 `qual_engine` 이
        #   `qual.pass_*` 기준으로 **별도 판정**한다. 적재·발행 둘 다 skip(Phase 0 억제 D-8과 동일 규칙).
        #   ① is_qual 은 **채점도 안 한다** — `context_score()` 안의 기여도 로그가 라이브에 없던
        #      행을 만들기 때문(로그 오염). `skip_reason='is_qual'` 만 남기고 덤프엔 포함(T4).
        if joined.get("is_qual"):
            counters.qual_skipped += 1
            logger.debug("is_qual wafer — 적재·발행 skip: wafer=%s chamber=%s", wafer_id, chamber_id)
            score, verdict, alert_ids, skip_reason = None, None, [], "is_qual"
        else:
            score = int(round(context_score(joined, cs_cfg)))   # int 변환 단일 지점(D-5)
            verdict = is_crazy(pred, chamber_id, recipe_id, crazy_cfg, y_cache)
            alert_ids = process(joined, score, verdict, deps, counters)  # 발행 alert_id (dry-run도 채번)
            skip_reason = None

        # Step 6 P0-2/① — 재채점 덤프. **collect 끝에서 1회**(enrichment·판정 후):
        #   ⓐ enrichment 후여야 `p95_threshold`(T21) 가 담긴다. ⓑ is_qual 도 남는다(T4).
        #   ⓒ 라이브 판정(verdict·alert_ids)은 **사후 복구 불가**라 여기서 캡처(_dump_record 참조).
        if dump_path is not None:
            _dump_record(joined, dump_path, score=score, verdict=verdict,
                         alert_ids=alert_ids, skip_reason=skip_reason)

    collect.counters = counters                          # 관측 노출(테스트·리허설 계측)
    collect.join_counter = join_counter
    collect.wafer_seq = wafer_seq                        # P0-1 — 챔버별 순번(채점 매핑 검증용)
    return collect
