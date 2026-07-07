# agent_b_spc — Smart SPC Engine (팀원 B 송아름)

`fdc.raw`를 구독해 Nelson Rules(N1~N8)·TTTM을 판정하고 `fdc.alert`를 발행하며,
실력치(Control Limit)를 관리하는 모듈. (RnR v3 / 기획서 v4.5 Pipeline C·D)

## 구성

| 파일 | 내용 | 상태 |
|---|---|---|
| `initial_limits.py` | **B2-1**: 초기 실력치 테이블 산출 (train PM 리셋 이후 세그먼트 기반) | ✅ |
| `limits/initial_limits_v1.csv` | 산출된 초기 관리선 148그룹 (limit_version=v1) | ✅ |
| `limits/initial_limits_v1_meta.json` | 표본 구간·파라미터 메타 | ✅ |
| `limits/qa_report_v1.md` | 그룹별 QA (표본 수·σ·CV·가성알람·한계 폭 sanity) | ✅ |
| `monitoring_whitelist.py` | **B2-1 보완①**: 센서×step×window 감시 대상 판정 (초안) | ✅ |
| `limits/monitoring_whitelist_v1.csv` | 그룹별 감시 판정 (**B가 검토·수정할 원본**) | 🔶 초안 |
| `limits/monitoring_whitelist_v1.md` | 판정 카테고리별 요약 | ✅ |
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

## QA 플래그 (5종)

`compute_limits`가 그룹별로 자동 진단. 자동 탈락이 아니라 **엔지니어(B) 검토용 표식**.

| 플래그 | 조건 | 의미 |
|---|---|---|
| `low_n` | 표본 < 30장 | 통계 불안정 |
| `zero_sigma` | σ = 0 | 해당 step에서 센서가 상수(물리적 OFF) |
| `high_false_alarm` | 자기 표본 이탈율 > 2% | ±3σ 정규 가정이 약함(알람 과다 예상) |
| `wide_limits` | 한쪽 부호 센서인데 ±3σ 밴드가 0을 넘어감 | 정규 가정 붕괴 — 한계가 물리적으로 무의미 |
| `high_cv` | σ/\|center\| > 0.5 (0을 안 걸치는 센서) | 변동계수 과대 — 한계가 무의미하게 넓음 |

> `wide_limits`·`high_cv`는 **D_CH5960 발견을 계기로 추가**(2026-07-07). 기존 QA는
> "알람 과다"만 봤을 뿐 "한계가 쓸모없이 넓어 아무 알람도 안 나는" 경우를 못 잡았음
> (`false_alarm_pct=0`이라 통과처럼 보임). 이제 자동으로 표식된다.

## QA 결과 요약 (v1)

- **zero_sigma 29그룹** — RF(C31/C32)·가스(C15/C16)·C57이 비활성 step에서 상수인 물리적
  OFF 조합. 모니터링 대상 제외 권고.
- **high_false_alarm 20 / wide_limits 28 / high_cv 24그룹** — 대부분 해당 step에서
  꺼져있거나 0 근처인 센서(C32 정착 시 반사파≈0 등). 진짜 플라즈마 활성 센서
  (C11 step4 CV 0.16 등)는 무플래그.
- **C6_1 표본 얇음** — 리셋 이후 93장(step5는 33장). low_n(30) 기준은 넘지만 신뢰도 낮음.

## 보완① — 모니터링 화이트리스트 (센서×step×window 감시 대상)

**목적**: 148그룹을 그대로 Nelson 엔진(B3-1)에 먹이면 꺼진 센서에서 가성알람이 폭증하므로,
감시 대상을 명시적으로 확정한다. `monitoring_whitelist.py`가 **초안**을 자동 판정하고,
**B가 `monitoring_whitelist_v1.csv`의 `decision`을 검토·수정해 확정**한다.

**판정 규칙** — "활성도(range 비율)"와 "크기(|center| 비율)"를 **둘 다** 봄:
```
EXCLUDE   : σ=0 (상수 — 물리적 OFF). 감시 불가. [자동 확정]
EXCLUDE?  : activity < 5% 그리고 mag < 10% (준-꺼짐). [제외 제안 — B 검토]
KEEP*     : 활성이나 false_alarm > 2% (비정규 → 보완②). [감시]
KEEP      : 활성·정상. [감시]
```
> range만 보면 C62/C63처럼 **높은 값에 안정적으로 활성**인 센서(range 작음)가 "꺼짐"으로
> 오판됨 → 크기 조건을 함께 걸어 해결 (C62 step4·C63 step4 정상 KEEP 확인).

**결과**: KEEP 94 / KEEP\* 17 / EXCLUDE 29 / EXCLUDE? 8 → **감시 대상(KEEP+KEEP\*) 111그룹**
- **소비 규칙**: B3-1 Nelson 엔진은 `KEEP`·`KEEP*`만 감시. EXCLUDE·EXCLUDE?는 제외.
- **EXCLUDE? 8그룹 = C11(Vdc) 비플라즈마 step(1·5·6·7) → 제외 확정** (B, 2026-07-07).
  Vdc는 플라즈마 ON에서만 유효 — 오탐 4~6%가 alert·Incident 오염. **사각지대(예상치 못한
  점화 등)는 별도 고정임계 규칙으로 대비** → `monitoring_whitelist_v1.md`의 "향후 감시 조건" 참조.
- KEEP\* 17그룹 = C61·C31·C57·C58·D_VDC_RES 등 → **보완②(관리선 방식)** 대상.

**신규 파라미터**(B 권한 — config 확인 필요): `ACTIVITY_MIN=0.05`, `MAG_MIN=0.10`.

실행: `python -m src.agent_b_spc.monitoring_whitelist`

## ⚠️ 회의 안건 — D_CH5960(C59/C60 재구성) SPC 적용 여부

**발견(2026-07-07)**: C59/C60 재구성값 `D_CH5960`은 wafer 레벨에서 **bimodal**(작은 무리
~40 / 큰 무리 ~80만)이라 mean±3σ 틀에 맞지 않음. 산출된 관리선이 CV 0.79~1.15,
LCL ≈ −70만(원본은 전부 양수)으로 **물리적으로 무의미**. 전 그룹 `wide_limits;high_cv` 표식됨.

- **제안**: v1 실력치에서 D_CH5960 **제외**. 필요 시 채널별 개별 관리 또는
  "작은/큰 무리" 상태 범주 룰(SPC 아닌 방식)로 별도 검토.
- **현 상태**: 제외하지 않고 **산출은 유지**(QA 플래그로 가시화만) — 팀 결정 대기.
- 근거 데이터: `데이터_사전_v1.md`(C59/C60 상호배타 멀티플렉스, 물리량 미상).

## ⚠️ 회의 안건 — C54·C56 과도/정착 분류 재검토

**발견(2026-07-07)**: 현재 `SENSORS_TRANSIENT_ONLY = [C18, C27, C54, C56]`은 API Contract
센서표가 매칭 계열 4개를 한 묶음으로 "과도 Window만"으로 표기한 것을 따른 것. 그러나
Step 4 실측 검증 결과 **C54·C56은 정착 구간에서도 신호가 살아있음**(과도/정착 std 거의 동일):

| 센서 | 과도 std | 정착 std | 판정 |
|---|---|---|---|
| C18 | 4.26 | 1.11 | 과도 전용 ✓ (정착에서 잠잠) |
| C27 | 85.90 | 2.81 | 과도 전용 ✓ (정착에서 죽음) |
| C54 | 818 | **832** | ⚠️ 정착에서도 살아있음 |
| C56 | 885 | **866** | ⚠️ 정착에서도 살아있음 |

- **원인**: C54·C56은 "매칭 축 **절대 위치**"값(`데이터_사전_v1.md`: "정착 구간 준고정")이라
  정착에도 유효. 과도 전용 분류 시 **정착 값 모니터링 누락**(틀린 값 아님 — 커버리지 갭).
- **제안**: C54·C56을 `SENSORS_SETTLED`로 이동(또는 과도+정착 양쪽 관리). C18·C27은 현행 유지.
- **현 상태**: 현행 분류 유지 — 팀 결정 대기. 결정 시 API Contract 센서표도 동시 갱신(헌법 2-2).

## 팀 합의 대기 항목

1. **`control_limits` DDL** → PM 승인 필요 (`db/init.sql` PM 소유).
2. **chamber_id 매핑** — 본 테이블은 train 실챔버(`C24_0`) 기준. 시뮬레이터
   가상 챔버(SIM_CH_1~6)로 복제 시 챔버 오프셋(E3) 반영 방식 → PM과 협의.
3. **C6_1(표본 93장) 관리선 포함 여부** — 포함하되 신뢰도 마킹 vs 제외.
4. **파생 지표 sensor_id 표기**(`D_VDC_RES` 등)가 alert 페이로드에 실릴 경우
   → API Contract 추가 필요 (헌법 2-2, 소비자 리뷰).
5. **D_CH5960 SPC 적용 여부** — 위 회의 안건 참조.
6. **C54·C56 과도/정착 분류 재검토** — 위 회의 안건 참조 (API Contract 센서표 연동 갱신).
