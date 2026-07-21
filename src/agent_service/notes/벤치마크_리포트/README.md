# 비교 실험 (benchmarks)

agent_service 의 모델·설정 선택을 위한 **비교 실험 결과·리포트** 모음.
실험 인프라(GPU EC2)는 [`../../infra/llm-ec2-experiment/`](../../infra/llm-ec2-experiment/) 참조.

## 실험 로그

| 실험 | 날짜 | 결론 | 하네스 | 리포트 |
|---|---|---|---|---|
| 임베딩 모델 비교 | 2026-07-09 | ✅ **BAAI/bge-m3 hybrid** 확정 (5컬렉션 47문항, MRR 0.901·hit@3 0.96 1위) | `compare_embed_models.py` + `eval_golden_set.py` | [embed_model_compare_report.md](embed_model_compare_report.md) |
| LLM 생성 모델 비교 | 2026-07-09~10 | ✅ **qwen3:30b-a3b** 확정 (재대결 판정 11/12 vs exaone 9/12 · 워밍업후 1.8s · enum준수 1.0) | `compare_llm_models.py` | [llm/README.md](../README.md) |
| 파서 비교 (MinerU) | — | MinerU 2.5 채택 | `../../script/mineru_pipeline/experiment/parser_showdown.py` | [parser_comparison_report.md](../../script/mineru_pipeline/experiment/parser_comparison_report.md) |

## 임베딩 확정 요약 (2026-07-09)

| 모델 | dim | MRR | hit@3 | 판정 |
|---|---|---|---|---|
| **bge_m3_hybrid** | 1024 | **0.901** | **0.96** | ✅ 채택 (sparse가 C코드 정확매칭 이점, process_knowledge 1.00) |
| bge_m3_dense | 1024 | 0.890 | 0.94 | 속도 대안 |
| qwen3(4B) | 4096 | 0.887 | 0.94 | 차원 4배·속도 부담으로 탈락 |
| korpatent | 1024 | 0.808 | 0.87 | 정확도 최하 탈락 |

→ `config/kb_schema.yaml` embedding.model / `config/params.yaml` D7 에 확정 반영.

## 하네스 실행 (참고)

하네스 코드(`compare_embed_models.py`·`compare_llm_models.py`·`eval_golden_set.py`)는 `python -m src.agent_service.benchmarks.<name>` 모듈로 실행한다. 2026-07-21 상위 정리로 **`benchmarks/` 폴더로 이동**(절대임포트 `src.agent_service.*`라 위치 무관). 실행은 EC2에서:

```bash
# 임베딩 (EC2 run_embedding.sh 가 래핑)
python -m src.agent_service.benchmarks.compare_embed_models --models bge_m3_hybrid,bge_m3_dense,korpatent,qwen3

# LLM (Ollama 후보 pull 후)
python -m src.agent_service.benchmarks.compare_llm_models --models qwen3:30b-a3b,gemma2:27b,exaone3.5:32b
```
