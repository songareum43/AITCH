# =============================================================================
# orchestrator — Incident 그루퍼 컨테이너 이미지
#
# ⚠ `src/orchestrator/` 는 PM/PO 소유(헌법 3-1). 이 파일은 PM 이 PR #121 본문에서
#   "PM 소유 디렉토리 Dockerfile — 승인. 컨테이너화 전체를 은비 주도로(작성 은비, 리뷰 PM)"
#   라고 위임한 범위에서 작성했다. **리뷰는 PM.**
#
# 빌드는 **repo 루트에서** 한다 (코드가 `python -m src.orchestrator.incident_grouper` 로
# 돌고 config/params.yaml 을 루트 기준으로 찾기 때문 — B6-2·C6-2 Dockerfile 과 동일 규약):
#
#     docker build -f src/orchestrator/Dockerfile -t aitch-orchestrator:p4-3 .
#
# ── 무엇을 굽고 무엇을 밖에 두나 ─────────────────────────────────────────────
#   🔥 이미지에 굽는 것 : 파이썬 · 의존성 · **소스 · config**
#   📦 볼륨            : 없음
#   🌐 이미지 밖(env)  : DATABASE_URL · KAFKA_BOOTSTRAP
#
# ── ⚠️ 세 가지 의도적 결정 (PR 리뷰 포인트) ─────────────────────────────────
#   ① **소스를 굽는다 (B6-2 와 상이 · C6-2 와 동일).**
#      b-spc 가 소스를 안 굽고 리포 루트를 `./:/app` 로 붙이는 이유는 편의가 아니라
#      `pm_log` 의 `os.replace` 제약이었다(같은 디렉토리 tmp → 원자 교체라 부모째 마운트 필요).
#      **그루퍼는 디스크에 아무것도 쓰지 않는다** — `open()` 은 params.yaml 읽기 한 곳뿐이고
#      (incident_grouper.py:55) 산출물은 전부 Postgres 다. 제약이 없으므로 굽는 쪽이 맞다:
#      실행 평면이 이미지 하나로 닫혀 "코드가 밖에 있다"가 사라진다(인프라 설계 v2 §4-②
#      — 워크트리 갈림 3연타의 구조 해결이 이것이다).
#
#   ② **CMD 는 반드시 exec form** (B6-2 §1-② 실측 답습): `sh -c "…"` 는 dash 가 마지막
#      명령을 fork 해 SIGTERM 이 python 에 전달되지 않는다. 그루퍼는 `enable.auto.commit=False`
#      로 **DB 적재 성공 후 수동 커밋**하므로(헌법 7장 "영속화 consumer 자동 커밋 금지"),
#      시그널을 못 받고 SIGKILL 되면 처리 중이던 구간이 커밋도 롤백도 아닌 채로 끊긴다.
#      exec form 이면 python 이 PID 1 을 차지해 시그널을 직접 받는다(_handle_signal → 루프 탈출).
#
#   ③ **USER agent (uid 10001) — 비루트** (C6-2 와 동일 · B6-2 와 상이).
#      b-spc 가 root 인 이유는 호스트 리포 루트 bind mount 에 써야 해서인데(D5),
#      그루퍼는 볼륨도 없고 쓰기도 없다. 권한을 줄 이유가 없으므로 낮춰 둔다.
#
# ── 넣지 않는 것 ─────────────────────────────────────────────────────────────
#   langgraph · psycopg(3) — `approval_graph.py`·`ct2_deploy_approval.py` 쪽 의존이고
#   그루퍼 진입점은 그 모듈을 import 하지 않는다. 같은 판단의 선례가 C6-2 Dockerfile
#   66~72행이다("우리 경로에 안 걸린다"고 확인한 의존은 이미지에서 뺀다).
#   ⚠️ 나중에 approval 계열을 같은 이미지로 돌리려면 requirements 를 **분리**할 것 —
#      한 파일에 합치면 그루퍼가 langgraph 를 지고 다니게 된다.
# =============================================================================

FROM python:3.11-slim
# 3.11 고정 — B6-2·C6-2·개발/검증 환경과 동일. 런타임 파이썬을 서비스마다 흔들지 않는다
# (pandas DLL 사고 계열의 재발 방지 — 같은 이유로 b-spc 도 3.11 을 못박았다).

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app

WORKDIR /app

# ── 1) 의존성 — 코드보다 먼저 복사해 레이어 캐시를 살린다 ────────────────────
# psycopg2-binary·confluent-kafka 모두 휠로 오므로 libpq-dev·librdkafka 빌드툴이 필요 없다(apt 0).
COPY src/orchestrator/requirements.txt /app/src/orchestrator/requirements.txt
RUN pip install -r /app/src/orchestrator/requirements.txt

# ── 2) 코드·설정 ──────────────────────────────────────────────────────────────
# params.yaml 은 repo 루트 기준으로 해석된다 (incident_grouper.py:37 ROOT = parents[2]).
COPY config/ /app/config/
COPY src/__init__.py /app/src/__init__.py
COPY src/orchestrator/ /app/src/orchestrator/

RUN useradd --create-home --uid 10001 agent \
 && chown -R agent:agent /app
USER agent

# exec form (JSON 배열) — sh 를 거치지 않아 SIGTERM 이 python(PID 1)에 직접 전달된다(②).
# ⚠️ Dockerfile 은 인스트럭션 줄에 인라인 주석(#)을 지원하지 않는다 → 이 줄엔 JSON 만 둔다.
#    (주석을 붙이면 JSON 파싱 실패 → shell form 폴백 → `/bin/sh: [python,: not found`)
CMD ["python", "-m", "src.orchestrator.incident_grouper"]
