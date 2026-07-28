# -*- coding: utf-8 -*-
"""P4-3 — Incident 그루퍼 (src/orchestrator).

fdc.alert(계약 §3)를 구독해 **같은 chamber_id + 시간창(merge_gap_sec) 근접** 알람을
하나의 Incident로 병합하고 `incidents`(부모) + `incident_alerts`(멤버십 정본)에 upsert한다.

설계 근거(헌법·계약):
  · 계약 §4 "[PM 백엔드] Incident 그룹핑" — 승인은 Incident당 1건(헌법 1-4),
    LangGraph thread_id = incident_id (후행 P4-1).
  · 병합축: mock alert.timestamp = wall-clock-now라 wafer-gap(B5) literal 불가 →
    dev는 시간축(params incident.merge_gap_sec). 실물 정합은 params 주석 참조.
  · 멤버십 정본 = incident_alerts (그룹핑=PM 소관). spc_violations.incident_id는 옵션 스탬프.
  · context_score < B7(context_score_agent_min)도 그룹핑·기록은 함 (agent 트리거만 downstream gating).

헌법 준수: 6-1(param·docstring·logging) / 6-2(graceful shutdown·역직렬화 skip+log) / 6-4(consumer-group-<역할>).
지연 import(psycopg2·confluent_kafka·yaml): 순수 헬퍼는 무거운 의존 없이 단위테스트 가능(P4-3 검증).

실행:
    DATABASE_URL=postgresql://... KAFKA_BOOTSTRAP=localhost:9092 \
        python -m src.orchestrator.incident_grouper
"""

from __future__ import annotations

import json
import logging
import os
import signal
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s │ %(levelname)-7s │ [grouper] %(message)s")
log = logging.getLogger("incident-grouper")

ROOT = Path(__file__).resolve().parents[2]
PARAMS_PATH = ROOT / "config" / "params.yaml"

TOPIC_ALERT = "fdc.alert"                              # 계약 §3 단일 경보 채널 (헌법 1-2)
CONSUMER_GROUP = "consumer-group-incident-grouper"    # 헌법 6-4
SEVERITY_RANK = {"INFO": 0, "WARNING": 1, "CRITICAL": 2}

_shutdown = False   # graceful shutdown 플래그 (헌법 6-2)


# ===========================================================================
# 순수 헬퍼 — DB/Kafka 무관, 단위 테스트 대상 (P4-3 검증)
# ===========================================================================
def load_params() -> dict:
    """config/params.yaml 로드 (없으면 명시적 에러 — 조용한 기본값 금지, 헌법 6-1)."""
    import yaml  # 지연 import
    if not PARAMS_PATH.exists():
        raise FileNotFoundError(f"config/params.yaml 없음: {PARAMS_PATH}")
    with open(PARAMS_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def chamber_token(chamber_id: str) -> str:
    """incident_id용 챔버 토큰 — 언더스코어 제거 (SIM_CH_3 → SIMCH3). 계약 예시 정합."""
    return chamber_id.replace("_", "")


def severity_rank(sev: Optional[str]) -> int:
    """severity 문자열 → 순위 정수 (미지값 0). WARNING < CRITICAL."""
    return SEVERITY_RANK.get((sev or "").upper(), 0)


def max_severity(a: Optional[str], b: Optional[str]) -> Optional[str]:
    """두 severity 중 높은 쪽 (None은 무시)."""
    if a is None:
        return b
    if b is None:
        return a
    return a if severity_rank(a) >= severity_rank(b) else b


def alert_max_severity(violations: list) -> Optional[str]:
    """violations[] 중 최고 severity (계약 §3 변경금지 필드). 미지 severity는 경고 후 rank 0."""
    best = None
    for v in violations or []:
        sev = v.get("severity")
        if sev is not None and str(sev).upper() not in SEVERITY_RANK:
            log.warning(f"미지 severity '{sev}' — rank 0 처리 (SEVERITY_RANK 확장 검토)")
        best = max_severity(best, sev)
    return best


def compute_priority(severity: Optional[str], context_score: Optional[int]) -> float:
    """결정 큐 정렬용 priority_score (interim).

    severity_rank×1000 + context_score — CRITICAL이 WARNING보다 항상 위, 동급은 context로 tie-break.
    TODO(P5/P6): HOLD 물량(wafer_dispositions)×단가 반영 (헌법 1-4 "severity × HOLD 물량").
    """
    return float(severity_rank(severity) * 1000 + (context_score or 0))


def next_seq(existing_ids: list) -> int:
    """같은 prefix(INC-<day>-<token>-) 기존 id들에서 다음 3자리 SEQ (없으면 1)."""
    mx = 0
    for iid in existing_ids:
        try:
            mx = max(mx, int(str(iid).rsplit("-", 1)[-1]))
        except (ValueError, IndexError):
            continue
    return mx + 1


def make_incident_id(chamber_id: str, seq: int, day: Optional[str] = None) -> str:
    """INC-<YYYYMMDD>-<CHAMBER>-<SEQ> (헌법 6-4 업무 ID 포맷)."""
    day = day or datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"INC-{day}-{chamber_token(chamber_id)}-{seq:03d}"


def parse_ts(ts: str) -> datetime:
    """ISO-8601 timestamp 파싱 (Z 접미사 허용) → aware datetime(UTC)."""
    if ts.endswith("Z"):
        ts = ts[:-1] + "+00:00"
    dt = datetime.fromisoformat(ts)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def within_merge_gap(last_ts: datetime, alert_ts: datetime, merge_gap_sec: float) -> bool:
    """직전 알람과의 간격이 merge_gap 이내인가 (시각근접 병합 판정)."""
    return abs((alert_ts - last_ts).total_seconds()) <= merge_gap_sec


# ===========================================================================
# 그루퍼 — DB I/O (알람 1건 = 1 트랜잭션)
# ===========================================================================
class IncidentGrouper:
    """fdc.alert → incidents/incident_alerts upsert."""

    def __init__(self, conn, merge_gap_sec: float, initial_lifecycle: str, agent_min: int):
        self.conn = conn
        self.merge_gap_sec = merge_gap_sec
        self.initial_lifecycle = initial_lifecycle
        self.agent_min = agent_min

    def _already_grouped(self, cur, alert_id: str) -> bool:
        """이미 편입된 alert_id면 True (Kafka 재전달 idempotency — 고아 incident 방지)."""
        cur.execute("SELECT 1 FROM incident_alerts WHERE alert_id = %s", (alert_id,))
        return cur.fetchone() is not None

    def _mergeable_incident(self, cur, chamber_id: str, alert_ts: datetime):
        """같은 chamber의 미종료 incident 중 최근 멤버 알람이 merge_gap 이내면 incident_id 반환.

        미종료 = lifecycle <> 'closed' (open/analyzing/pending/verifying/reopened).
        pending/verifying 병합 정교화는 P4-1과 함께 (지금은 같은 에피소드로 흡수).
        """
        cur.execute(
            """
            SELECT i.incident_id, MAX(ia.alert_ts) AS last_ts
              FROM incidents i
              JOIN incident_alerts ia ON ia.incident_id = i.incident_id
             WHERE i.chamber_id = %s AND i.lifecycle <> 'closed'
             GROUP BY i.incident_id
             ORDER BY last_ts DESC
             LIMIT 1
            """,
            (chamber_id,),
        )
        row = cur.fetchone()
        if row and row[1] and within_merge_gap(row[1], alert_ts, self.merge_gap_sec):
            return row[0]
        return None

    def _create_incident(self, cur, chamber_id: str, alert_ts: datetime,
                         severity: Optional[str], priority: float,
                         start_wafer, end_wafer) -> str:
        """신규 incident 채번·삽입 (SEQ = 같은 날·챔버 기존 id에서 +1).

        전제: 단일 컨슈머 인스턴스. SELECT+INSERT는 트랜잭션 내지만, 다중 인스턴스면
        incident_id UNIQUE 충돌 가능 → 스케일 시 DB 시퀀스/advisory lock 전환.
        """
        day = alert_ts.astimezone(timezone.utc).strftime("%Y%m%d")
        prefix = f"INC-{day}-{chamber_token(chamber_id)}-"
        cur.execute("SELECT incident_id FROM incidents WHERE incident_id LIKE %s",
                    (prefix + "%",))
        incident_id = make_incident_id(chamber_id, next_seq([r[0] for r in cur.fetchall()]), day)
        cur.execute(
            """
            INSERT INTO incidents
                (incident_id, chamber_id, lifecycle, severity_max, priority_score,
                 suspect_window_start, suspect_window_end)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (incident_id, chamber_id, self.initial_lifecycle, severity, priority,
             start_wafer, end_wafer),
        )
        return incident_id

    def _add_membership(self, cur, incident_id: str, alert: dict, alert_ts: datetime,
                        severity: Optional[str], sw: dict) -> None:
        """incident_alerts 멤버십 삽입 (alert_id 유니크 — ON CONFLICT 방어).

        raw는 json 문자열 → %s::jsonb 캐스팅 (psycopg2.extras.Json 의존 제거 — 테스트 용이).
        """
        cur.execute(
            """
            INSERT INTO incident_alerts
                (incident_id, alert_id, chamber_id, severity, context_score,
                 alert_ts, suspect_start, suspect_end, raw)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
            ON CONFLICT (alert_id) DO NOTHING
            """,
            (incident_id, alert.get("alert_id"), alert.get("chamber_id"), severity,
             alert.get("context_score"), alert_ts,
             sw.get("start_wafer"), sw.get("end_wafer"),
             json.dumps(alert, ensure_ascii=False)),
        )

    def _update_aggregates(self, cur, incident_id: str, severity: Optional[str],
                           priority: float, end_wafer) -> None:
        """병합 시 incident 집계 갱신 — severity_max 상향·priority 최대·suspect_window_end 최신·updated_at.

        suspect_window: start=최초 알람(create 시)·end=최신 알람 = **표시용 span proxy**.
        wafer 순서 불명이라 진짜 min/max 아님 (①시각근접 결정과 동일 전제).
        """
        cur.execute("SELECT severity_max, priority_score FROM incidents WHERE incident_id = %s",
                    (incident_id,))
        cur_sev, cur_pri = cur.fetchone()
        cur.execute(
            """
            UPDATE incidents
               SET severity_max = %s,
                   priority_score = %s,
                   suspect_window_end = COALESCE(%s, suspect_window_end),
                   updated_at = NOW()
             WHERE incident_id = %s
            """,
            (max_severity(cur_sev, severity), max(cur_pri or 0.0, priority), end_wafer, incident_id),
        )

    def handle_alert(self, alert: dict) -> Optional[str]:
        """알람 1건 처리 — idempotency 체크 + 병합/신규 결정 + 멤버십 + 집계 (1 트랜잭션).

        반환: 편입된 incident_id (중복이면 None).
        """
        chamber_id = alert["chamber_id"]
        alert_id = alert.get("alert_id", "?")
        alert_ts = parse_ts(alert["timestamp"])
        severity = alert_max_severity(alert.get("violations", []))
        ctx = alert.get("context_score")
        priority = compute_priority(severity, ctx)
        sw = alert.get("suspect_window") or {}

        with self.conn:                          # 성공 시 commit / 예외 시 rollback
            with self.conn.cursor() as cur:
                if self._already_grouped(cur, alert_id):
                    log.info(f"중복 alert 스킵 (idempotent): {alert_id}")
                    return None
                incident_id = self._mergeable_incident(cur, chamber_id, alert_ts)
                created = incident_id is None
                if created:
                    incident_id = self._create_incident(
                        cur, chamber_id, alert_ts, severity, priority,
                        sw.get("start_wafer"), sw.get("end_wafer"))
                self._add_membership(cur, incident_id, alert, alert_ts, severity, sw)
                if not created:
                    self._update_aggregates(cur, incident_id, severity, priority,
                                            sw.get("end_wafer"))

        gated = "" if (ctx or 0) >= self.agent_min else f" [context<{self.agent_min} 기록만·agent 미가동]"
        log.info(f"{'신규' if created else '병합'} {incident_id} ← {alert_id} "
                 f"(chamber={chamber_id}, sev={severity}, ctx={ctx}){gated}")
        return incident_id

    def run(self, consumer) -> None:
        """Kafka 소비 루프 — 역직렬화 실패 skip+log, 처리 예외 skip+rollback (헌법 6-2).

        오프셋은 **처리 완료(성공/스킵) 후 수동 커밋**(at-least-once). 성공 후 크래시로 재전달돼도
        alert_id UNIQUE로 idempotent 스킵됨. poison 메시지는 로그 후 커밋해 파티션 루프 방지
        (retry/DLQ 정교화는 후속).
        """
        consumer.subscribe([TOPIC_ALERT])
        log.info(f"구독 시작: {TOPIC_ALERT} (그룹 {CONSUMER_GROUP}, merge_gap={self.merge_gap_sec}s)")
        while not _shutdown:
            msg = consumer.poll(1.0)
            if msg is None:
                continue
            if msg.error():
                log.error(f"Kafka 에러: {msg.error()}")
                continue
            try:
                alert = json.loads(msg.value().decode("utf-8"))
                self.handle_alert(alert)
            except (json.JSONDecodeError, UnicodeDecodeError) as e:
                log.error(f"역직렬화 실패 — 스킵: {e}")   # 헌법 6-2
            except Exception as e:                      # noqa: BLE001 — 파이프라인 생존 우선
                log.exception(f"알람 처리 실패 — 스킵: {e}")
                try:
                    self.conn.rollback()
                except Exception:
                    pass
            consumer.commit(message=msg, asynchronous=False)   # 처리 완료 후 오프셋 전진


def _handle_signal(signum, _frame) -> None:
    """SIGINT/SIGTERM → graceful shutdown 플래그 (헌법 6-2)."""
    global _shutdown
    _shutdown = True
    log.info(f"시그널 {signum} 수신 — graceful shutdown")


def main() -> None:
    """CLI 진입점 — params/env 로드 → DB·Consumer 연결 → 소비 루프."""
    import psycopg2                              # 지연 import
    from confluent_kafka import Consumer
    try:                                         # .env 자동 로드 (2026-07-24 — B 스크립트들과 관례 통일)
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    params = load_params()
    inc = params.get("incident", {}) or {}
    merge_gap = inc.get("merge_gap_sec")
    if merge_gap is None:
        raise ValueError("params.incident.merge_gap_sec 미설정 (헌법 6-1 조용한 기본값 금지)")
    initial_lifecycle = inc.get("initial_lifecycle", "open")
    agent_min = (params.get("spc", {}) or {}).get("context_score_agent_min", 31)

    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        raise RuntimeError("DATABASE_URL 환경변수 필요 (.env.example 참조)")
    bootstrap = os.getenv("KAFKA_BOOTSTRAP", "localhost:9092")

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    conn = psycopg2.connect(dsn)
    consumer = Consumer({
        "bootstrap.servers": bootstrap,
        "group.id": CONSUMER_GROUP,
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,   # at-least-once — DB 성공 후 수동 커밋 (fdc.alert 유실 방지, 헌법 1-2)
    })
    grouper = IncidentGrouper(conn, float(merge_gap), initial_lifecycle, int(agent_min))
    try:
        grouper.run(consumer)
    finally:
        consumer.close()
        conn.close()
        log.info("종료 — consumer/DB 정리 완료")


if __name__ == "__main__":
    main()
