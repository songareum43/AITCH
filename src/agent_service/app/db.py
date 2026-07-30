"""Postgres 연결 + KB 로그 페어링 조회 (C5-2).

역할 경계 (`config/kb_schema.yaml:9` — 2026-07-10 개정):
    **KB = 근거 서사 + 의미검색(Qdrant) · Postgres = 정밀 수치 + 정확 필터 + 통계 + 감사**

`limit_change_log`·`recipe_r2r_log` 는 "비슷한 걸 찾는" 대상이 아니라 "그 사건의 수치를 정확히
꺼내는" 대상이라 벡터 KB 에서 제외됐다. 그래서 근거 조회가 2단이다:

    historical_case 벡터 검색  →  payload.incident_id  →  이 모듈  →  정밀 수치
      (무슨 일이 있었나 · 서사)                            (얼마나 바꿨나 · 섀도 실적)

이 모듈은 **읽기 전용**이다. 리포트 적재(agent_reports 등, 계약 §5)는 담당·일정 확인 후 별도.

무중단 (헌법 6-2): 연결 실패·조회 실패는 예외를 삼키고 빈 결과 + 경고를 낸다. Postgres 가
없어도 파이프라인은 돌아야 하며, 로그가 없으면 리포트 근거가 얕아질 뿐이다(§0 정직 반영).
"""

from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from typing import Any, Iterator

logger = logging.getLogger(__name__)

# 접속 정보는 배포마다 바뀌는 인프라 값이라 .env (params.yaml 은 알고리즘 값 — config.py 주석 참조).
# 기본값은 docker-compose.yml 의 postgres 서비스와 일치시킨다.
DSN_ENV = "AGENT_PG_DSN"
_DEFAULT_DSN = "postgresql://fdc_admin:fdc_pass_2026@localhost:5432/fdc_platform"

# 연결 타임아웃 (초) — **무중단의 핵심**. 없으면 Postgres 미기동 시 OS 기본 타임아웃(수십 초~분)
# 까지 파이프라인이 멈춘다. "빈 결과로 진행"이 의미가 있으려면 빨리 포기해야 한다.
# 리포트 지연 예산(D4 slow_path_max_sec=30) 안에서 근거 조회가 전체를 잡아먹지 않도록 짧게.
#
# params `agent.pg_connect_timeout_sec`(D24)에서 읽는다 (헌법 6-4 — 매직 넘버는 전부 params).
# **모듈 속성으로 남기는 이유**: 테스트가 `monkeypatch.setattr(db, "CONNECT_TIMEOUT_SEC", 1)` 로
# 짧게 줄여 미기동 경로를 검증한다(test_pipeline_fanout). 함수로 바꾸면 그 축이 깨진다.
# import 시점에 `require` 로 읽으므로 키가 없으면 **즉시 명시적 에러** — 조용한 기본값 금지(6-1).
from .config import load_settings  # noqa: E402 — 순환 없음(config 는 db 를 임포트하지 않는다)

CONNECT_TIMEOUT_SEC = int(load_settings().require("agent.pg_connect_timeout_sec"))


def dsn() -> str:
    """Postgres 접속 문자열 — .env 우선, 없으면 로컬 compose 기본값."""
    return os.environ.get(DSN_ENV) or _DEFAULT_DSN


@contextmanager
def connect() -> Iterator[Any]:
    """psycopg 연결 컨텍스트. 호출자가 예외를 처리한다(시딩 스크립트용).

    파이프라인 경로에서는 이 함수를 직접 쓰지 말고 fetch_* 를 쓴다 — 그쪽이 무중단이다.
    """
    import psycopg  # 지연 임포트 — Postgres 없이도 모듈 임포트는 되게

    conn = psycopg.connect(dsn(), connect_timeout=CONNECT_TIMEOUT_SEC)
    try:
        yield conn
    finally:
        conn.close()


# --- 페어링 조회 (읽기 전용·무중단) ---------------------------------------------
# historical_case 히트의 incident_id 로 조치로그를 꺼낸다.
# 컬럼을 * 로 긁지 않고 명시한다 — 리포트 근거에 실제로 쓰는 값만 가져오고,
# 테이블에 컬럼이 추가돼도 payload 모양이 흔들리지 않게.
_LIMIT_COLS = (
    "correction_id", "incident_id", "chamber_id", "sensor_id", "sensor_window",
    "limit_version_before", "limit_version_after",
    "center_before", "center_after", "delta_pct", "delta_sigma",
    "trigger_type", "status",
    "shadow_false_alarm_reduction_pct", "shadow_missed_detection",
)
_RECIPE_COLS = (
    "recipe_correction_id", "incident_id", "chamber_id", "recipe_id", "step",
    "parameter_id", "value_before", "value_after", "delta_pct", "status", "verify_result",
)


def _fetch(table: str, cols: tuple[str, ...], incident_ids: list[str]) -> list[dict[str, Any]]:
    """incident_id IN (...) 조회. 실패하면 빈 리스트 + 경고 (무중단)."""
    if not incident_ids:
        return []
    try:
        import psycopg
        from psycopg.rows import dict_row

        sql = f"SELECT {', '.join(cols)} FROM {table} WHERE incident_id = ANY(%s)"
        with psycopg.connect(
            dsn(), row_factory=dict_row, connect_timeout=CONNECT_TIMEOUT_SEC
        ) as conn, conn.cursor() as cur:
            cur.execute(sql, (list(incident_ids),))
            return [dict(r) for r in cur.fetchall()]
    except Exception as exc:  # 연결/조회 실패 — 근거만 얕아지고 파이프라인은 산다
        logger.warning("%s 조회 실패 — 로그 근거 없이 진행 (%s)", table, exc)
        return []


def incident_ids_of(cases: list[dict[str, Any]] | None) -> list[str]:
    """historical_case 검색 결과에서 페어링 키를 뽑는다 (없는 건 조용히 제외).

    신규 데이터엔 incident_id 가 없을 수 있다(kb_schema.yaml:123 — "발번 필수").
    그런 사례는 로그 페어링 없이 서사 근거로만 쓰인다.
    """
    out: list[str] = []
    for c in cases or []:
        iid = (c or {}).get("incident_id")
        if isinstance(iid, str) and iid:
            out.append(iid)
    return list(dict.fromkeys(out))  # 중복 제거·순서 유지


def fetch_limit_logs(incident_ids: list[str]) -> list[dict[str, Any]]:
    """실력치 재설정 조치로그 — limit tool 의 근거 ③(과거에 무엇이 통했나)."""
    return _fetch("limit_corrections", _LIMIT_COLS, incident_ids)


def fetch_recipe_logs(incident_ids: list[str]) -> list[dict[str, Any]]:
    """레시피 튜닝 조치로그 — recipe tool 의 근거 ③."""
    return _fetch("recipe_corrections", _RECIPE_COLS, incident_ids)
