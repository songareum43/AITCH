#!/usr/bin/env bash
# bge-m3 임베딩 모델을 로컬 HF 캐시로 받아 S3 hf_cache/ 에 사전 스테이징.
#   목적 : EC2 삭제 상태에서 임베딩 모델(BAAI/bge-m3 ✅확정)을 미리 S3에 올려둔다.
#   복원 : 다음 EC2 부팅 시 user_data.sh.tftpl(L93)이
#            aws s3 sync s3://<bucket>/hf_cache/  →  /root/.cache/huggingface/hub/
#          로 복원 → HF 재다운로드 없이 로딩 가속. (레이아웃: hf_cache/models--BAAI--bge-m3/)
#
# 전제 : ① aws cli 크레덴셜 설정됨  ② 버킷 존재(create_model_bucket=false 전제 — EC2 destroy와 무관 존속)
#        ③ python + huggingface_hub 설치 가능
# 사용 : ./stage_bge_m3_to_s3.sh <s3_bucket>
#   예 : ./stage_bge_m3_to_s3.sh aitch-agent-service   # 실제 운영 버킷(2026-07-10 확인)
set -euo pipefail

BUCKET="${1:?사용: ./stage_bge_m3_to_s3.sh <s3_bucket>}"
MODEL="BAAI/bge-m3"                       # kb_schema.yaml embedding.model 단일 소스와 일치
CACHE_NAME="models--BAAI--bge-m3"         # huggingface_hub 캐시 디렉토리 규칙
HF_HUB="${HF_HOME:-$HOME/.cache/huggingface}/hub"
DEST="s3://$BUCKET/hf_cache/$CACHE_NAME"  # EC2 복원 경로(L93)와 정확히 일치

echo "[1/2] HF 다운로드: $MODEL → $HF_HUB/$CACHE_NAME"
python -m pip install -q -U "huggingface_hub[cli]"
# 신규 CLI `hf` 사용 (huggingface-cli 는 deprecated·no-op — hub>=1.20).
hf download "$MODEL"

if [ ! -d "$HF_HUB/$CACHE_NAME" ]; then
  echo "[중단] 캐시 디렉토리 없음: $HF_HUB/$CACHE_NAME" >&2
  exit 1
fi

echo "[2/2] S3 업로드: $DEST"
# 심볼릭 링크(snapshots→blobs)는 aws s3 sync 가 기본적으로 실체 내용으로 업로드.
aws s3 sync "$HF_HUB/$CACHE_NAME" "$DEST" --only-show-errors

echo "완료: $DEST"
echo "→ 다음 EC2 apply(enable_embedding=true) 부팅 시 자동 복원됨."
