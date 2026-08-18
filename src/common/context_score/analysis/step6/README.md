# Step6 — context_score 배점·게이트 튜닝 측정 코퍼스

| | |
| --- | --- |
| **무엇** | 게이트(31)와 배점을 확정하기 위해 돌린 측정 12건 + 라이브 검증의 **결과 문서** |
| **소유** | 팀원 B (송아름) |
| **결론 정본** | [`Step6_종합결론_v1.md`](results/Step6_종합결론_v1.md) → 최종 확정은 [`../../Docs/ContextScore_확정_검증경로_v1.md`](../../Docs/ContextScore_확정_검증경로_v1.md) |

---

## ⚠️ 여기엔 결과만 있다 — 하네스는 브랜치에 있다

측정 하네스(`scorer.py`·`replay.py`·`rescore.py`·`lattice.py`·`persistence.py`·`cofire.py`·
`label_eval.py`·`autocorr_mask.py`)는 **`feat/b4-1-step6-tuning` 브랜치**에 있고 여기엔 없다.

```bash
git show feat/b4-1-step6-tuning:src/common/context_score/analysis/step6/scorer.py
```

**왜 안 가져왔나** — 하네스가 `explain_ae()`·`explain_spc()` 같은 **계측 함수**에 의존하는데,
그 함수들은 같은 브랜치의 미머지분이라 이 브랜치에서는 `ImportError` 가 난다.
결과 문서만 옮기고 코드는 정본 자리에 뒀다. 재현하려면 그 브랜치로 가야 한다.

---

## 결과 문서

### 종합

| 문서 | 내용 |
| --- | --- |
| [`Step6_종합결론_v1.md`](results/Step6_종합결론_v1.md) | AE 0 상태의 검증 12건을 하나의 방향으로 |

### T 계열 — 배점·집계 측정

| 문서 | 내용 |
| --- | --- |
| [`T1_baseline_false_call_rate.md`](results/T1_baseline_false_call_rate.md) | 평시 오호출 기준선 (baseline false call rate) |
| [`T2_transient_discount.md`](results/T2_transient_discount.md) | 과도(C42) 할인 유효성 |
| [`T3_keepstar_residual.md`](results/T3_keepstar_residual.md) | KEEP\* 비정규 6그룹 잔존 오탐 |
| [`T4_qual_phase0_suppression.md`](results/T4_qual_phase0_suppression.md) | Qual·Phase 0 억제 경로 누수 |
| [`T7_intensity_sweep.md`](results/T7_intensity_sweep.md) | 강도 스윕 — 이상 크기 vs 에이전트 호출 |
| [`T14_stream_aggregate.md`](results/T14_stream_aggregate.md) | 스트림 간 집계 대안 (max vs 감쇠 합) — **damping 채택 근거** |
| [`T18_rule_pruning.md`](results/T18_rule_pruning.md) | Nelson 룰 프루닝 시뮬 (라벨 리플레이) |
| [`t11_공발화_v0.md`](results/t11_공발화_v0.md) | Nelson 룰 공발화 분석 · 알람 부풀림 진단 |
| [`t19_examples_v0.md`](results/t19_examples_v0.md) | 설계 §5 예시 · v0 코드 대조 |

### G 계열 — 게이트 도달·비용

| 문서 | 내용 |
| --- | --- |
| [`lattice_v0.md`](results/lattice_v0.md) | G1 도달 격자 분석 (게이트 31) |
| [`G2_persistent_miss.md`](results/G2_persistent_miss.md) | 지속형 「에이전트 미부착」 집계 (R6 재검토 조건) |
| [`G3_boundary_density.md`](results/G3_boundary_density.md) | 경계 주변 밀도(사역) 분석 |
| [`G6_cost_curve.md`](results/G6_cost_curve.md) | 비용·지연 곡선 — 임계별 Agent 호출 비용 ↔ 사건 탐지 지연 |
| [`G7_critical_bypass.md`](results/G7_critical_bypass.md) | critical 바이패스 정합 |

### 라이브·보조

| 문서 | 내용 |
| --- | --- |
| [`B4_주입라벨_미탐측정_v1.md`](results/B4_주입라벨_미탐측정_v1.md) | 주입 라벨 기반 에이전트 부착률/오탐 실측 (라이브 시뮬) |
| [`autocorr_mask_v0.md`](results/autocorr_mask_v0.md) + `.csv` | 자기상관 후보 마스크 (T18 사전작업) |

---

## 유실된 산출물 — 재현 불가

확정 문서 §6 이 가리키던 아래 셋은 **디스크·전 브랜치 어디에도 없다**(2026-08-18 전수 확인).
결론 수치는 확정 문서 §2·§5 표에 옮겨져 살아 있으나, **원본 후보 스윕은 복원할 수 없다.**

| 유실 | 그 수치가 살아 있는 곳 |
| --- | --- |
| `G8_배점임계_후보_v1.md` (배점 5차원 전수 탐색) | 확정 문서 §2 단계 2 표 |
| `T21_pred_axis_v1.md` (e8 예측축 판정) | 확정 문서 §2 단계 1 표 |
| `ae_join_2026-08-11/` (대안 4종 실험 스크립트 9종) | 확정 문서 §5 표 |

---

## 무효화 조건

이 코퍼스의 수치는 **AE·TTTM 격리 + 게이트 31 + 당시 관리선 정본**을 전제한다.
그중 하나라도 바뀌면 전부 다른 자(尺)의 값이 된다 — 상세는 확정 문서 §4.
