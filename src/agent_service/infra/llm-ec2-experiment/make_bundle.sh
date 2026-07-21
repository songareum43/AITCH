#!/usr/bin/env bash
# 임베딩 실험용 코드+KB 번들 생성·S3 업로드.
#   EC2가 GitHub 크레덴셜 없이 스크립트·KB를 받도록, 필요한 파일만 tar.gz로 묶어 model 버킷에 올린다.
#   enable_embedding=true 로 apply 하기 "전에" 한 번 실행.
#
# 사용: ./make_bundle.sh <s3_bucket> [s3_key]
#   예: ./make_bundle.sh aitch-agent-service bundles/agent_service_embed.tar.gz
set -euo pipefail

BUCKET="${1:?사용: ./make_bundle.sh <s3_bucket> [s3_key]}"
KEY="${2:-bundles/agent_service_embed.tar.gz}"

# infra/llm-ec2-experiment → repo 루트 (4단계 상위)
REPO_ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
cd "$REPO_ROOT"

TAR="$(mktemp -t embed_bundle.XXXXXX.tar.gz)"

# python -m src.agent_service.benchmarks.compare_embed_models 가 돌 최소 파일 + KB jsonl.
# (mineru 원본·ocr 캐시·sample/stats json 은 제외 — 하네스에 불필요)
tar -czf "$TAR" \
  src/__init__.py \
  src/agent_service/__init__.py \
  src/agent_service/vectordb.py \
  src/agent_service/benchmarks/__init__.py \
  src/agent_service/benchmarks/eval_golden_set.py \
  src/agent_service/benchmarks/compare_embed_models.py \
  src/agent_service/benchmarks/compare_llm_models.py \
  src/agent_service/qdrant_init.py \
  src/agent_service/qdrant_ingest.py \
  src/agent_service/config/kb_schema.yaml \
  $(find src/agent_service/rag_kb -name '*.jsonl')

SIZE="$(du -h "$TAR" | cut -f1)"
aws s3 cp "$TAR" "s3://$BUCKET/$KEY" --only-show-errors
rm -f "$TAR"
echo "업로드 완료: s3://$BUCKET/$KEY ($SIZE)"
echo "→ terraform.tfvars 에 enable_embedding=true, embedding_bundle_s3_key=\"$KEY\" 설정 후 apply"
