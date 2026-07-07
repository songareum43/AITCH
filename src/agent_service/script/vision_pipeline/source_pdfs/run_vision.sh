#!/usr/bin/env bash
# Vision-LLM 크롤러 순차 실행 러너 (GPU 1개 → 병렬 대신 순차)
set -u
export PATH="/c/Users/cindy/AppData/Local/Microsoft/WinGet/Packages/oschwartz10612.Poppler_Microsoft.Winget.Source_8wekyb3d8bbwe/poppler-25.07.0/Library/bin:$LOCALAPPDATA/Programs/Ollama:$PATH"
export PYTHONUTF8=1
# 경로는 이 스크립트 위치 기준으로 계산 (머신/사용자 무관하게 동작)
HERE="$(cd "$(dirname "$0")" && pwd)"          # .../script/vision_pipeline/source_pdfs
PROOT="$(cd "$HERE/../../../../.." && pwd)"     # 저장소 루트
cd "$PROOT"
SCRIPT="src/agent_service/script/vision_llm_crawler.py"
MAN="$HERE/manuals"
VOUT="$HERE/../vision_out"
DPI=150

echo "############ [1/3] 작은 RIE 매뉴얼 7개 ############ $(date)"
python "$SCRIPT" \
  --input "$MAN/DRIE_SOP_-_August_2023.pdf" \
  --input "$MAN/Operation-Spec-Oxford-System-100-Rev-C.pdf" \
  --input "$MAN/Oxford_Deep_Reactive_Ion_Etch-PlasmaLab_System_100.pdf" \
  --input "$MAN/oxford_plasmalab80.pdf" \
  --input "$MAN/Oxford_Plasmalab_80_Plus_RIE_Operation_Training.pdf" \
  --input "$MAN/oxford_sop.pdf" \
  --input "$MAN/plasmatherm_790.pdf" \
  --doc-kind manual --equipment-tier all --dpi $DPI \
  --out "$VOUT/manuals_small"

echo "############ [2/3] DRAM 기초 슬라이드 5개 ############ $(date)"
python "$SCRIPT" \
  --input "$HERE/slides_pdf" \
  --doc-kind slides --equipment-tier all --dpi $DPI \
  --out "$VOUT/slides"

echo "############ [3/3] 대형 매뉴얼 Oxford_100_Manual (362p) ############ $(date)"
python "$SCRIPT" \
  --input "$MAN/Oxford_100_Manual.pdf" \
  --doc-kind manual --equipment-tier all --dpi $DPI \
  --out "$VOUT/manual_oxford100"

echo "############ 전체 완료 ############ $(date)"
