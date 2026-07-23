"""B5-1a: 승인된 재설정을 control_limits에 즉시 적용 (승인 루프 마지막 고리).

B4-3 재산정(recalc_engine)이 이동량이 커서 자동 적용을 못 하고 `record_proposed`로 남긴
승인대기(status='PROPOSED') 재설정을, 승인 결과로 받은 correction_id 하나를 입력받아
control_limits에 새 버전으로 반영하고 이력을 PROPOSED→APPROVED_APPLIED로 전이한다.

스펙: specs/B5-1a_승인적용_스펙플랜.md. 트랜잭션 경계·commit은 호출자 소유(recalc_writer 패턴).
Kafka fdc.correction 구독·라이브 배선·거부 전이·approver 기록은 B5-1 이월(§8).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import text

# B4-3 무수정 재사용(§7 A안) — 이 상수·헬퍼는 recalc_writer에서 빌려온다.
#   ⚠️ recalc_writer에서 이름 변경·삭제 시 approval_apply 동반 수정 (top-level import라 즉시 ImportError로 드러남).
from src.agent_b_spc.recalc_writer import (
    _DEACTIVATE,
    _INSERT_LIMIT,
    _NEXT_VERSION,
    _current,
    _gk_params,
)

logger = logging.getLogger(__name__)

_MAX_RECHECK = 3   # 동시 교체(승인 겹침) 시 현행 활성행 재조회 최대 횟수 (§4 동시성 ①)

# 승인 대상 PROPOSED 행 (correction_id + status 가드, 잠그며 읽어 멱등·경합 방어)
_SELECT_PROPOSED = text(
    """
    SELECT chamber_id, recipe_id, step, sensor_window, sensor_id,
           center_after, ucl_after, lcl_after, calc_window_n, trigger_type
    FROM limit_corrections
    WHERE correction_id = :cid AND status = 'PROPOSED'
    FOR UPDATE
    """
)

# 상태 전이 — status 가드로 멱등(2회 호출 시 두 번째는 0행 매칭)
_MARK_APPLIED = text(
    """
    UPDATE limit_corrections
    SET status = 'APPROVED_APPLIED', limit_version_after = :ver
    WHERE correction_id = :cid AND status = 'PROPOSED'
    """
)


def _reverse_sigma(proposed, current) -> float:
    """밴드에서 sigma 역산 (§6). limit_corrections엔 sigma_after 컬럼이 없어 저장용으로 복원.

    - sigma 그룹: `(ucl_after − center_after) / k_sigma` (대칭 밴드 → 정확값).
    - quantile 그룹: k_sigma 컬럼이 NULL이고 sigma는 판정 미사용 참고 통계 → **현행 sigma 승계**.
    """
    if current["method"] == "quantile":
        return current["sigma"]                                   # 승계(판정 미사용, NOT NULL 보장)
    return (proposed["ucl_after"] - proposed["center_after"]) / current["k_sigma"]


def apply_approved(conn, correction_id: str) -> None:
    """승인된 correction_id의 PROPOSED 재설정을 control_limits에 적용 + 상태 전이. commit=호출자.

    멱등: 없는/이미 처리된 correction_id는 no-op. control_limits 신규 버전은 UPDATE(기존
    is_active=false) → INSERT(신규 active=true) 순서(부분 유니크 불변식). 버전 문자열은
    항상 f"v{n}"(정수 앞 'v' 접두 — _NEXT_VERSION 채번 정합).
    """
    # 1. PROPOSED 행 조회 (없음/이미 처리 → 멱등 no-op)
    proposed = conn.execute(_SELECT_PROPOSED, {"cid": correction_id}).mappings().first()
    if proposed is None:
        logger.info("apply_approved: %s PROPOSED 아님/없음 — no-op(멱등)", correction_id)
        return
    group_key = (proposed["chamber_id"], proposed["recipe_id"], proposed["step"],
                 proposed["sensor_window"], proposed["sensor_id"])

    # 2. 현행(is_active) 관리선 조회 — 동시 교체 시 재조회(§4 동시성 ①)
    current = None
    for _ in range(_MAX_RECHECK):
        current = _current(conn, group_key, lock=True)
        if current is not None:
            break
    if current is None:
        logger.warning("apply_approved: %s 현행(is_active) 행 없음 — 적용 생략", group_key)
        return

    # 3. NULL 가드 — control_limits는 NOT NULL (limit_corrections는 허용)
    if proposed["center_after"] is None or proposed["ucl_after"] is None or proposed["lcl_after"] is None:
        logger.warning("apply_approved: %s center/ucl/lcl_after NULL — 적용 생략", correction_id)
        return

    # 4. sigma 역산 / 승계
    sigma = _reverse_sigma(proposed, current)

    # 5. 신규 버전 — _NEXT_VERSION은 정수 스칼라(이미 MAX+1) → 'v' 접두 부착
    n = conn.execute(_NEXT_VERSION, _gk_params(group_key)).scalar()
    new_version = f"v{n}"

    now = datetime.now(timezone.utc)
    p = _gk_params(group_key)
    # 6. DEACTIVATE(기존 active=false) → 7. INSERT(신규 active=true) (쓰기 순서 불변식 L2)
    conn.execute(_DEACTIVATE, p)
    conn.execute(_INSERT_LIMIT, {
        **p, "ver": new_version, "method": current["method"],
        "center": proposed["center_after"], "sigma": sigma,
        "ucl": proposed["ucl_after"], "lcl": proposed["lcl_after"], "k_sigma": current["k_sigma"],
        "q_low": current["q_low"], "q_high": current["q_high"],   # quantile 승계 / sigma면 NULL
        "calc_window_n": proposed["calc_window_n"], "trigger_type": proposed["trigger_type"],
        "effective_from": now,
    })
    # 8. 상태 전이 (같은 f"v{n}"을 limit_version_after에)
    conn.execute(_MARK_APPLIED, {"cid": correction_id, "ver": new_version})
    logger.info("apply_approved: %s %s applied %s center=%.4g", correction_id, group_key,
                new_version, proposed["center_after"])
