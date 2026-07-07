# agent_b_spc — Smart SPC Engine (팀원 B 송아름)

`fdc.raw`를 구독해 Nelson Rules(N1~N8)·TTTM을 판정하고 `fdc.alert`를 발행하며,
실력치(Control Limit)를 관리하는 모듈. (RnR v3 / 기획서 v4.5 Pipeline C·D)

## 구성

| 파일 | 내용 | 상태 |
|---|---|---|
| `initial_limits.py` | **B2-1**: 초기 실력치 테이블 산출 (train PM 리셋 이후 세그먼트 기반) | ✅ |
| `limits/initial_limits_v1.csv` | 산출된 초기 관리선 148그룹 (limit_version=v1) | ✅ |
| `limits/initial_limits_v1_meta.json` | 표본 구간·파라미터 메타 | ✅ |
| `limits/qa_report_v1.md` | 그룹별 QA (표본 수·σ·가성알람 sanity) | ✅ |
| `limits/control_limits_ddl_proposal.sql` | `control_limits` 테이블 DDL **제안** (PM 승인 대기) | 🕐 |

## 초기 실력치 산출 방법 (B2-1)

```
표본:  마지막 C33 리셋(C64_9664, 3692번째 wafer) 이후 세그먼트 8,247장
       − seasoning 첫 10장 (A7)                        [A8: PM 리셋 이후 안정 구간]
지표:  wafer × Step × Window(C42 과도/정착) 단위 센서 평균 (summary indicator)
산식:  그룹별 시간순 최근 min(500, n)장 → 양쪽 1% 트림 → mean ± 3σ
       [A1 k=3.0, A4 rolling N=500 — 멘토 확정 산식을 t=0에 적용]
그룹:  Chamber(C24) × Recipe(C6) × Step(C7) × Window × 센서 = 148그룹
센서:  API Contract 0절 "SPC 대상 ✅" 12종 + 파생 2종(D_VDC_RES=C11−C12,
       D_CH5960=C59/C60 재구성) + 매칭 4종(C18/C27/C54/C56 — 과도 window만)
```

실행: `python -m src.agent_b_spc.initial_limits` (파라미터는 파일 상단 상수 —
`config/params.yaml` 생성 시 이관 예정)

## QA 결과 요약 (v1)

- **zero_sigma 29그룹** — RF(C31/C32)·가스(C15/C16)·C57이 비활성 step(1·6·7 등)에서
  상수인 물리적 OFF 조합. 모니터링 대상에서 제외 권고 (qa_flags로 식별 가능).
- **high_false_alarm 20그룹** — 비플라즈마 step의 C11(양자화된 미소값), C61·C57·C58
  (장기 드리프트) 등. ±3σ 정규 가정이 약한 분포 — Nelson 적용 시 노이즈 예상 구간으로
  문서화. 실력치 엔진(B4-3)의 정기 리캘리브레이션이 흡수할 영역.
- **C6_1 표본 얇음** — 리셋 이후 93장(step5는 33장). low_n 기준(30)은 넘지만
  관리선 신뢰도 낮음 — 회의 공유 필요.

## 팀 합의 대기 항목

1. **`control_limits` DDL** → PM 승인 필요 (`db/init.sql` PM 소유).
2. **chamber_id 매핑** — 본 테이블은 train 실챔버(`C24_0`) 기준. 시뮬레이터
   가상 챔버(SIM_CH_1~6)로 복제 시 챔버 오프셋(E3) 반영 방식 → PM과 협의.
3. **C6_1(표본 93장) 관리선 포함 여부** — 포함하되 신뢰도 마킹 vs 제외.
4. **파생 지표 sensor_id 표기**(`D_VDC_RES` 등)가 alert 페이로드에 실릴 경우
   → API Contract 추가 필요 (헌법 2-2, 소비자 리뷰).
