"""Agent Service 엔트리포인트 — alert → 리포트 3종 → Supervisor Brief → agent_reports.

    python -m agent_service.app.run

스위치(app/config.py):
- AGENT_SOURCE_MODE=replay(기본) → fixtures 30건 재생 (DB·Kafka 없이 파이프라인 확인).
                     =kafka       → fdc.alert 실구독 → 그루퍼 → 파이프라인 → agent_reports.
- AGENT_API_MODE / AGENT_LLM_MODE : mock/real · ollama/api (RUN_MODES.md).

kafka 라이브 연결 구조 (RUN_MODES.md §4 · 헌법 1-2·1-4):
    fdc.alert ─(우리 consumer)→ 그루퍼.handle_alert ─(incident_id)→ 파이프라인 ─(Brief)→
      agent_reports 적재 ─→ (이후 PM 승인그래프 merge_reports 경로③이 DB에서 자동 수합)
    낱개 alert 을 그루퍼가 Incident 로 묶고(1-4), 우리는 그 incident_id 로 Brief 를 만들어
    DB 에 남긴다. 그래프를 직접 호출하지 않는다 — 연결은 agent_reports 테이블 경유.
"""

from __future__ import annotations

import asyncio
import logging
import signal

from .config import Settings, SourceMode, load_settings
from .pipeline import handle_alert, handle_alert_with_brief, kb_empty_counts
from .report_writer import save_brief
from .source import iter_replay_alerts

logger = logging.getLogger(__name__)


async def run_replay(settings: Settings) -> dict[str, int]:
    """fixtures 를 재생하며 각 alert 를 파이프라인에 통과. 집계 요약을 반환."""
    parsed = gate_open = reports_total = 0
    for alert in iter_replay_alerts():
        parsed += 1
        reports = await handle_alert(alert, settings)
        if reports:
            gate_open += 1
            reports_total += len(reports)
    summary = {"parsed": parsed, "gate_open": gate_open, "reports": reports_total}
    logger.info("replay done: parsed=%d, gate_open=%d, reports=%d",
                parsed, gate_open, reports_total)
    return summary


# ---- kafka 라이브 -----------------------------------------------------------
def _build_grouper():
    """PM 그루퍼(orchestrator)를 라이브러리로 인스턴스화 — main() 셋업 재사용.

    orchestrator 를 수정하지 않고 **호출만** 한다(헌법 3-1 — 소유는 PM, 사용은 자유).
    psycopg2 연결·params 는 그루퍼 규약을 그대로 따른다(main() 과 동일).
    """
    import os
    import sys
    from pathlib import Path

    import psycopg2

    # orchestrator 는 src/ 아래 형제 패키지다. `python -m src.agent_service.app.run` 로 돌리면
    # src/ 가 path 에 없어 `orchestrator` 를 못 찾는다 → src/ 를 넣어준다(테스트 conftest 와 동일).
    src_dir = str(Path(__file__).resolve().parents[2])   # .../src (app→agent_service→src)
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)

    from orchestrator.incident_grouper import IncidentGrouper, load_params

    params = load_params()
    inc = params.get("incident", {}) or {}
    merge_gap = inc.get("merge_gap_sec")
    if merge_gap is None:
        raise ValueError("params.incident.merge_gap_sec 미설정 (헌법 6-1 조용한 기본값 금지)")
    initial_lifecycle = inc.get("initial_lifecycle", "open")
    agent_min = (params.get("spc", {}) or {}).get("context_score_agent_min", 31)

    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        raise RuntimeError("DATABASE_URL 환경변수 필요 (그루퍼 DB 적재용)")
    conn = psycopg2.connect(dsn)
    return IncidentGrouper(conn, float(merge_gap), initial_lifecycle, int(agent_min)), conn


async def run_kafka(settings: Settings) -> dict[str, int]:
    """fdc.alert 실구독 → 그루퍼 → 파이프라인 → agent_reports. graceful shutdown 지원."""
    from kafka import TopicPartition
    from kafka.structs import OffsetAndMetadata

    from .source import iter_kafka_alerts, make_kafka_consumer

    stop = {"flag": False}

    def _on_signal(signum, _frame):
        # 두 번째 시그널 = 즉시 종료. 첫 신호는 "현재 alert 처리 후 종료"인데 LLM slow-path 는
        # 수십 초가 걸려, 탈출구가 없으면 Ctrl+C 를 눌러도 멈추지 않는 것처럼 보인다.
        if stop["flag"]:
            logger.warning("시그널 %s 재수신 — 즉시 종료(현재 alert 중단)", signum)
            raise KeyboardInterrupt
        stop["flag"] = True
        logger.info("시그널 %s 수신 — graceful shutdown (한 번 더 누르면 즉시 종료)", signum)

    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)

    grouper, gconn = _build_grouper()
    consumer = make_kafka_consumer()
    # 카운터를 4종으로 분리한다 — consumed 하나에 섞으면 "10건 소비"가 정상 10건인지
    # 손상 3건 포함인지 구분되지 않아 지표로 못 쓴다.
    #   consumed : 파싱 성공(정상 alert)   · skipped : 손상·계약위반(스킵)
    #   grouped  : 그루퍼가 Incident 로 받음 · failed : 처리 중 예외
    consumed = skipped = grouped = briefs = failed = 0
    try:
        # poll 대기는 params D25 — 짧으면 CPU 회전, 길면 SIGTERM 반응이 그만큼 늦다(6-2).
        poll_ms = int(settings.require("agent.kafka_poll_timeout_ms"))
        for alert, record in iter_kafka_alerts(
            consumer, poll_timeout_ms=poll_ms, should_stop=lambda: stop["flag"]
        ):
            if alert is None:
                skipped += 1          # 손상 메시지 — 이미 source 에서 로그됨(6-2)
            else:
                consumed += 1
                try:
                    # 그루퍼로 Incident 묶기 — 중복이면 None (idempotent). 사건 단위 처리(1-4).
                    incident_id = grouper.handle_alert(alert.model_dump(mode="json"))
                    if incident_id is not None:
                        grouped += 1
                        _, brief = await handle_alert_with_brief(
                            alert, settings, incident_id=incident_id)
                        if brief is not None and save_brief(brief):
                            briefs += 1
                except Exception as exc:  # noqa: BLE001 — 파이프라인 생존 우선(6-2)
                    failed += 1
                    # ⚠️ 아래에서 오프셋은 전진한다 — 즉 이 alert 은 **재시도되지 않는다.**
                    #   일시 장애(Postgres 재시작·LLM 5xx)여도 같다. 커밋을 보류하면 영구 장애에서
                    #   무한 재시도 루프가 되므로 전진을 택했고, 대신 **조용히 넘어가지 않게**
                    #   failed 카운터로 세어 종료 요약에 남긴다.
                    #   복구 경로: 그루퍼가 먼저 실행돼 incident 행은 남으므로
                    #   POST /incidents/{id}/analyze (trigger_type='manual') 로 재분석 가능.
                    logger.exception(
                        "alert 처리 실패 — 오프셋은 전진(재시도 없음). "
                        "incident 행은 남으므로 수동 재분석으로 복구: alert=%s: %s",
                        alert.alert_id, exc,
                    )
            # 처리 완료(성공/스킵/실패) 후 오프셋 전진 (6-2·1-2).
            # kafka-python: 다음에 읽을 오프셋 = 현재+1 을 커밋한다.
            # 커밋 실패(그룹 리밸런스로 쫓겨남 등)는 삼킨다 — 다음 poll 에서 재조인하고,
            # 미커밋분은 재전달돼 그루퍼가 idempotent 스킵한다(무중단, 6-2).
            tp = TopicPartition(record.topic, record.partition)
            try:
                consumer.commit({tp: OffsetAndMetadata(record.offset + 1, None, -1)})
            except Exception as exc:  # noqa: BLE001 — 커밋 실패로 루프가 죽지 않게
                logger.warning("오프셋 커밋 실패(다음 poll 재조인·재전달 흡수): %s", exc)
    finally:
        consumer.close()
        gconn.close()
    summary = {"consumed": consumed, "skipped": skipped, "grouped": grouped,
               "briefs": briefs, "failed": failed}
    # failed>0 은 Brief 없는 incident 가 남았다는 뜻 — INFO 에 묻히지 않게 따로 경고한다.
    log = logger.warning if failed else logger.info
    log("kafka done: consumed=%d, skipped=%d, grouped=%d, briefs=%d, failed=%d",
        consumed, skipped, grouped, briefs, failed)
    if failed:
        logger.warning(
            "⚠️ 처리 실패 %d 건 — 해당 incident 는 Brief 가 없다. "
            "POST /incidents/{id}/analyze 로 재분석 필요.", failed,
        )
    # 재료 0장은 **실패가 아니다** — Brief 는 정상 생성되고 화면에도 뜬다. 그래서 위 failed
    # 카운터로는 안 잡히고, 로그를 안 보면 "근거 3층이 빈 Brief"가 조용히 나간다 (W16).
    # 대표 원인: Qdrant 미기동 · KB 미적재 · 임베딩(torch) 차단(TSR-0001 — 파이프 자식 실행).
    kb_empty = kb_empty_counts()
    if kb_empty:
        # summary 값은 int 로 통일한다(소비처가 카운터로 읽음) — 컬렉션별 내역은 로그에.
        summary["kb_empty"] = sum(kb_empty.values())
        logger.warning(
            "⚠️ 재료 0장 %d건 (컬렉션별 %s) — 리포트는 나왔지만 그 재료가 비었다. "
            "Qdrant 기동·KB 적재·임베딩 로드를 확인할 것.",
            sum(kb_empty.values()), kb_empty,
        )
        # knob_map 이 비면 recipe 손잡이 가드가 **비활성**된다(오탐 방지 설계). 근거가 얕아지는
        # 것과 달리 **검사가 꺼지는** 것이라 따로 눈에 띄게 남긴다.
        if kb_empty.get("knob_map"):
            logger.warning(
                "⚠️ knob_map 재료 0장 %d건 — `enforce_knob_guard` 가 그 동안 **비활성**이었다"
                "(허용 손잡이 화이트리스트 검사 없음). Qdrant tuning_axis 카드 적재를 확인할 것.",
                kb_empty["knob_map"],
            )
    return summary


def main() -> None:
    """엔트리포인트 — 스위치를 읽어 소스를 고르고 파이프라인을 돌린다."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s | %(message)s",
    )
    settings = load_settings()
    logger.info("start: source=%s api=%s llm=%s",
                settings.source_mode.value, settings.api_mode.value, settings.llm_mode.value)

    if settings.source_mode is SourceMode.KAFKA:
        asyncio.run(run_kafka(settings))
    else:
        asyncio.run(run_replay(settings))


if __name__ == "__main__":
    main()
