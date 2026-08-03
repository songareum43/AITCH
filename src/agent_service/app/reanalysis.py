"""재분석 폴링 — `[재분석]` 버튼이 세운 플래그를 소비해 Brief 를 재생성한다 (PM-4).

흐름 (PR #70 결정 4 · #80 코멘트 ⓐ안):

    S4 [재분석] 클릭
      → gateway `/incidents/{id}/reanalyze` 가 최신 SUP 행에 needs_reanalysis = TRUE
      → (여기부터 우리) 주기 폴링 → incident_alerts.raw 에서 원본 alert 복원
      → 파이프라인 재실행 → **같은 행 UPDATE** + brief_version + 1 + 플래그 내림

왜 자동 재생성이 아니라 사람이 당기나 (gateway 주석 인용):
    "자동 재생성은 '빨리 내면 정보 부족, 기다리면 늦음' 딜레마에 빠지고 pending 이 사람
     모르게 바뀐다. 사람이 당기는 구조면 그 딜레마가 소멸하고 감사도 깨끗하다."

왜 별도 스레드인가: consumer 루프(`run_kafka`)는 poll 이 최대 1초 블로킹이라 그 안에 끼우면
폴링이 그만큼 늦고, 알람이 없는 구간에는 루프 본문이 아예 안 돈다. PM 의 승인 자동시작
폴러(`gateway.main._start_approval_autostart`)와 같은 형태 — **데몬 스레드 + 전용 커넥션**.
psycopg 커넥션은 스레드 안전하지 않으므로 커넥션을 공유하지 않는다.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import TYPE_CHECKING, Any, Optional

from .db import connect
from .report_writer import update_brief

if TYPE_CHECKING:
    from .config import Settings

logger = logging.getLogger(__name__)

# 한 주기에 처리할 최대 건수 — 재생성은 LLM 호출이라 건당 수십 초다.
# 상한이 없으면 버튼이 여러 번 눌린 뒤 한 주기가 수 분간 잡혀 종료 신호에 늦게 반응한다.
_MAX_PER_TICK = 3

_SELECT_PENDING = """
SELECT report_id, incident_id, COALESCE(brief_version, 1)
  FROM agent_reports
 WHERE needs_reanalysis IS TRUE AND report_id LIKE 'SUP-%%'
 ORDER BY id ASC
 LIMIT %s
"""

# 재생성 재료 = 그 Incident 의 **가장 최근** alert 원문.
#   왜 최근인가: 재분석은 "지금 다시 보면 어떤가"를 묻는 것이므로, 최초 알람이 아니라
#   현재 상태에 가까운 쪽이 맞다. 멤버십은 그루퍼가 incident_alerts 에 누적해 둔다.
_SELECT_ALERT = """
SELECT raw FROM incident_alerts
 WHERE incident_id = %s AND raw IS NOT NULL
 ORDER BY alert_ts DESC, id DESC
 LIMIT 1
"""


def fetch_pending(conn, limit: int = _MAX_PER_TICK) -> list[tuple[str, str, int]]:
    """재분석 요청 목록 — (report_id, incident_id, 현재 brief_version)."""
    with conn.cursor() as cur:
        cur.execute(_SELECT_PENDING, (limit,))
        return [(r[0], r[1], int(r[2])) for r in cur.fetchall()]


def fetch_alert_payload(conn, incident_id: str) -> Optional[dict[str, Any]]:
    """재생성 재료 — incident_alerts.raw 에서 최신 alert 원문. 없으면 None."""
    with conn.cursor() as cur:
        cur.execute(_SELECT_ALERT, (incident_id,))
        row = cur.fetchone()
    if row is None or row[0] is None:
        return None
    raw = row[0]
    # jsonb 는 드라이버가 dict 로 준다. 문자열로 오는 구성(구 드라이버)도 방어한다 —
    # 파싱 성공이 곧 dict 를 뜻하지 않으므로 타입까지 확인한다 (헌법 §7).
    if isinstance(raw, str):
        import json
        try:
            raw = json.loads(raw)
        except ValueError:
            return None
    return raw if isinstance(raw, dict) else None


async def regenerate_one(report_id: str, incident_id: str, prev_version: int,
                         settings: "Settings") -> Optional[int]:
    """한 건 재생성 → 같은 행 UPDATE. 성공 시 새 brief_version, 실패 시 None."""
    from .pipeline import handle_alert_with_brief
    from .schemas.alert import AlertModel

    with connect() as conn:
        payload = fetch_alert_payload(conn, incident_id)
    if payload is None:
        logger.warning("재분석 재료 없음 — incident_alerts.raw 부재: incident=%s report=%s",
                       incident_id, report_id)
        return None
    try:
        alert = AlertModel.model_validate(payload)
    except Exception as exc:  # noqa: BLE001 — 손상 payload 로 루프가 죽지 않게 (6-2)
        logger.warning("재분석 alert 파싱 실패 — skip: incident=%s: %s", incident_id, exc)
        return None

    reports, brief = await handle_alert_with_brief(alert, settings, incident_id=incident_id)
    if brief is None:
        logger.warning("재분석 Brief 생성 실패(게이트 차단 또는 fallback) — incident=%s", incident_id)
        return None

    prev_selected = None
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT supervisor_recommendation FROM agent_reports WHERE report_id=%s",
                        (report_id,))
            got = cur.fetchone()
            prev_selected = got[0] if got else None

    # ⚠️ report_id 를 **기존 값으로 되돌린다** — 재생성은 alert 에서 새 report_id 를 파생시키지만
    #    우리는 같은 행을 덮어써야 한다(PR #70 결정 4). 이 한 줄이 "새 행이 안 생기는" 근거다.
    brief = brief.model_copy(update={"report_id": report_id})

    new_selected = brief.supervisor_recommendation.selected
    if prev_selected is not None and prev_selected != new_selected:
        # 미결 D10 — 판단 변경 이력이 스키마에 남지 않는다. 최소한 로그로는 보이게 한다.
        logger.warning("재분석으로 판정이 바뀜: report=%s v%d→v%d  %s → %s "
                       "(이력은 저장되지 않는다 — 미결 D10)",
                       report_id, prev_version, prev_version + 1, prev_selected, new_selected)
    return update_brief(brief, reports)


def _loop(settings: "Settings", interval_sec: float, stop: threading.Event) -> None:
    """폴링 루프 — 데몬 스레드에서 돈다. 예외가 나도 루프를 죽이지 않는다(6-2)."""
    import asyncio

    logger.info("재분석 폴러 시작 — %.0f초 주기", interval_sec)
    while not stop.is_set():
        try:
            with connect() as conn:
                pending = fetch_pending(conn)
            for report_id, incident_id, ver in pending:
                if stop.is_set():
                    break
                logger.info("재분석 요청 처리: report=%s incident=%s (현재 v%d)",
                            report_id, incident_id, ver)
                asyncio.run(regenerate_one(report_id, incident_id, ver, settings))
        except Exception as exc:  # noqa: BLE001 — 폴러가 죽으면 버튼이 조용히 무응답이 된다
            logger.warning("재분석 폴링 주기 실패(다음 주기에 재시도): %s", exc)
        stop.wait(interval_sec)
    logger.info("재분석 폴러 종료")


def start_poller(settings: "Settings") -> Optional[threading.Event]:
    """폴러를 데몬 스레드로 띄운다. 주기 미설정이면 **띄우지 않고** None (조용한 기본값 금지).

    Returns: 종료용 Event (호출측이 shutdown 때 set). 비활성이면 None.
    """
    try:
        interval = float(settings.require("agent.reanalysis_poll_sec"))
    except Exception:  # noqa: BLE001 — 키 부재는 "기능 끔"이지 크래시가 아니다
        logger.warning("재분석 폴러 비활성 — params agent.reanalysis_poll_sec 미설정. "
                       "[재분석] 버튼을 눌러도 재생성되지 않는다(조용한 무응답 방지 안내)")
        return None
    stop = threading.Event()
    threading.Thread(target=_loop, args=(settings, interval, stop),
                     daemon=True, name="reanalysis-poller").start()
    return stop
