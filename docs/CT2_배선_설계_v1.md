# CT²(AE) 재학습 배선 설계 v1 — A 개정판 통합 확정본

> 2026-07-29 PM. 원안 평가 = `제안_CT2_자동화_평가_및_절충설계_v1.md` · A 개정판(적재/학습 분리 도표) 검토 결과 반영.
> 상태: **설계 확정 (구현 착공은 PM 지시 대기)**. 헌법 개정 문안 = `feat/ct2-groundwork` 브랜치 CLAUDE.md.

## 1. 확정 결정

| # | 항목 | 결정 | 근거·상태 |
|---|---|---|---|
| D1 | 트리거 | **안 A — `ChamberRequalified`(§8-C) 하류에서만 학습 개시** | 기존 계약 재사용·순차 승인 자동 충족·R9=데이터 창 간접 검증 |
| D2 | 생성 승인 | **R9 Brief에 "CT² 생성 동의" 병합** — 생성용 별도 승인 없음 | A 개정판 채택. ⚠️ 범위 확답 대기 1건: 병합 대상 = **생성까지만** (배포 포함 시 백지 승인 — PM 반대 확정) |
| D3 | 배포 승인 | **존치 — 모델 게이트 승인으로 분류, 파생 thread `<incident_id>-CT2`로 신규 invoke** | C 확인(7/29): resolve된 thread 연장 불가·재invoke 복잡 → 파생 thread가 정답. C 추가 구현 0 |
| D4 | 동시 pending 1건 | 물리 thread가 아니라 **Incident 기준** — 오케스트레이터가 요청 오픈 전 체크 | 헌법 1-4 각주로 명문화 (개정 PR) |
| D5 | 표본 창 | **B 재산정 창 완전 포함** + 부족 시 firm 이후 전방 연장 | A 개정판 "관리선과 AE가 같은 정상" |
| D6 | 오염 필터 | **소급 필터** — 앞 구간(광폭 아래 수집분)을 **firm 관리선으로 재평가**해 위반 wafer 제외. v1 판정 깊이 = firm UCL/LCL 초과 컷 (Nelson 전체 재판정은 B 로직이라 v2 검토) | A 개정판 핵심 기여 — 광폭 구간 "알람 꺼진 창" 오염 대응 |
| D7 | 연장 적재 만료 | **다음 요란 PM 도래 시 적재분 폐기** | PM 보강 (무기한 대기 방지) |
| D8 | converged 전달 | **DB 조회** — `limit_corrections.settle_converged`(§8-D, 패키지 AND) / False면 생성 금지·에스컬레이션 | B 추가 작업 0 (택ⓑ) |
| D9 | 적재 구현 | 상주 적재기 대신 **Kafka `fdc.raw` 되감기** (offsets_for_times) — Phase2Signal의 A 전달 계약 신설 불요 | 도표의 "적재 개시"와 논리 동등. 조건: retention > 정착 소요 (config 항목) |
| D10 | 창 경계 소스 | v1 = `requalified_at`(§8-C)에서 **backward `calc_window_n`장**(§8-D) 근사 + 연장분 forward | `settled_at`·`window_start`는 계약에 없음 — 정밀화(필드 추가)는 15~16차 결정 사항 |
| D12 | 배포 자동화 | **2단계** — 현재는 사람 승인. 게이트 3종(정상 조용·**합성 프로브 채점**·임계 건전성) + 배포 후 감시·롤백 구현 + **시뮬 Scorecard 프로브 미탐 0건** 실증 시 `ct2_auto_deploy: true`로 승격. **미탐 1건 발생 시 사람 게이트 회귀** | A 통합 도표 채택 + 헌법 3-3② 전환 조항 (실운영엔 답안지가 없으므로 사전 게이트가 아니라 **사후 감시**가 잔여 위험을 갚는 구조) |
| D13 | 표본 수 | **min 1,000(게이트) / target 2,000(권장)** 출발 — 확정은 **A 스윕**(n=500/1k/2k/3922 × 시드 3 · 앵커 CI·프로브 분리도·오경보율). 옵션: 하한 도달 시 ②scorer+calib 임시 갱신 → target 도달 시 ③정식 재학습(과도기 노출 8.7일→4.3일) | 적으면 앵커 요동(VAL 100 = 상위 1~2번째), 많으면 구 AE 오채점 노출 — 경험적 최적점 |
| D11 | 개통 순서 | `ct2_auto_generate: false`로 머지 → dry-run(후보 감지 리포트만) → **AE 재보정(A, ~8/3) 착지 + 챔버 스코프 판단 후** true | 헌법 개정 승인 선행. 발표 전 = dry-run까지 |

## 2. 시퀀스 (A 개정판 도표 요지)

```
Phase2Signal(정착) ──┬─ [B] 재산정(500장) → R9 승인 요청 (Brief에 CT² 생성 동의 포함)
                     └─ [AE] 표본 창 확보 개시 (구현 = 되감기 예약 — 학습 X)
R9 반려 → provisional 유지 · CT² 미개시 (창 정보만 보존)
R9 승인 → firm 발행 → ChamberRequalified ──→ [CT² 오케스트레이터]
  ① 가드: 동의 승계 · converged(D8) · 챔버 스코프(선결) · 멱등(incident_id)
  ② 표본: 되감기(D9·D10) → 소급 필터(D6) → n ≥ ct2_min_train_wafers? 미달 시 전방 연장(D7 만료)
  ③ run_ct2 비동기(본선 격리) → challenger 번들(신규 stamp, 미배포) → 검증 리포트 → ct_decisions(shadow)
  ④ 배포 승인 요청 — 파생 thread <incident_id>-CT2 (D3·D4)
      승인 → deploy_bundle → consumer 관리형 리로드 + DriftTracker 리셋 → CHANGELOG·ct_decisions(promoted)
      반려 → challenger 보존·미배포 (재요청 = 엔지니어 발의)
```

## 3. 소유권·산출물 분담

| 주체 | 산출물 |
|---|---|
| **PM** | 헌법 개정 PR(3-3 ②·1-4 각주) · `params.yaml` ct2 키 · 데이터 배치 `scripts/ct2_assemble_trainset.py`(구현 완료 — CSV 경로 실측, Kafka 경로 실브로커 스모크 대기) · 승인 요청 오픈(orchestrator — 파생 thread invoke) · 합의안 16차 등재(#59 머지 후) |
| **A** | CT² 오케스트레이터 코어(`fdc.agent` 구독·가드·retrain 연동 — retrain 인터페이스는 A 정본) · 검증 리포트 산출 · 번들 규약(4-1) |
| **B** | 추가 작업 **0** (converged=DB 조회·소급 필터 v1=단순 컷) |
| **C** | 추가 작업 **0** (기존 승인 게이트에 새 thread 1회 더 도는 것) |

## 4. 잔여 확인·후속

1. **A 확답 1건**: D2 병합 범위 = 생성까지 (질의 발송됨 7/29).
2. 창 경계 정밀화(D10): `window_start` 필드 추가 여부 — 계약 2-2 절차로 후속.
3. 챔버 스코프(선결 과제 1): AE 재보정 결과가 입력 — 8/3 이후 설계.
4. Kafka retention 정책 키(실운영) — 합의안 16차 등재 시 함께.
