# 모니터링 화이트리스트 v1

- 생성: 2026-07-10T05:21:04.507847+00:00
- 총 148그룹 → **감시(KEEP/KEEP\*) 106** / 제외(EXCLUDE?/EXCLUDE) 42

> **소비 규칙**: Nelson 엔진(B3-1)은 `KEEP`·`KEEP*`만 감시한다. `EXCLUDE`·`EXCLUDE?`는 감시하지 않는다.

## 결정 기록

- **EXCLUDE?(C11 비플라즈마 step 1·5·6·7, 8그룹) → 제외 확정** (B, 2026-07-07). 사유: Vdc는 플라즈마 ON에서만 유효 — 비플라즈마 step은 −1~−2 양자화라 ±3σ 무효, 자기 표본 오탐 4~6%(step1·7)가 `fdc.alert`·Incident를 오염. 사각지대(예상치 못한 점화)는 아래 '향후 감시 조건'으로 별도 대비.
- EXCLUDE(상수) → 자동 제외 확정.
- **D_VDC_RES(C6_0 정착 5그룹) → 감시 제외** (B, F14, 2026-07-10). 자동판정은 KEEP(active_normal)이나, 알람 가치 없음이 확인됨: step4에서 C11보다 열등, step5·6·7 corr(C65) 0.78은 챔버 노후 시간추세 교란(단일레짐 +0.13·차분 −0.03). **계산(initial_limits)은 보존** — 향후 PM 타이밍/실력치 재캘리브 드리프트 트리거(B4-3/B5-1) 후보로 백로그. 상세: `analysis/F14_feature_review.md`.

## 판정별 그룹 수

| 판정 | 뜻 | 그룹 수 |
|---|---|---|
| KEEP | 활성·정상 → 감시 | 89 |
| KEEP* | 활성·비정규 → 감시하되 보완② | 17 |
| EXCLUDE? | 준-꺼짐 → 제외 제안(검토) | 8 |
| EXCLUDE | 상수 → 제외 확정 | 34 |

## KEEP (89그룹)

| recipe_id   |   step | sensor_window   | sensor_id   |   n_distinct |        range |   activity_ratio |   false_alarm_pct | decision_reason   |
|:------------|-------:|:----------------|:------------|-------------:|-------------:|-----------------:|------------------:|:------------------|
| C6_0        |      4 | settled         | C11         |          181 |    135       |           1      |             0     | active_normal     |
| C6_1        |      4 | settled         | C11         |           71 |     40.8     |           0.3022 |             0     | active_normal     |
| C6_0        |      1 | settled         | C15         |            5 |     11.5     |           0.1394 |             0     | active_normal     |
| C6_1        |      1 | settled         | C15         |            6 |     11.5     |           0.1394 |             0     | active_normal     |
| C6_0        |      4 | settled         | C15         |            8 |     82.5     |           1      |             0     | active_normal     |
| C6_1        |      4 | settled         | C15         |            5 |     32.8     |           0.3976 |             0     | active_normal     |
| C6_0        |      1 | settled         | C16         |            7 |    117.5     |           0.1722 |             0     | active_normal     |
| C6_1        |      1 | settled         | C16         |            8 |    117.5     |           0.1722 |             0     | active_normal     |
| C6_0        |      4 | settled         | C16         |           24 |    682.5     |           1      |             0     | active_normal     |
| C6_1        |      4 | settled         | C16         |           19 |    273.2     |           0.4003 |             0     | active_normal     |
| C6_0        |      5 | settled         | C16         |            3 |     23       |           0.0337 |             0     | active_normal     |
| C6_1        |      5 | settled         | C16         |            2 |     12       |           0.0176 |             0     | active_normal     |
| C6_0        |      1 | settled         | C17         |          150 |     81.3333  |           0.8857 |             1.4   | active_normal     |
| C6_1        |      1 | settled         | C17         |           66 |     91.8333  |           1      |             0     | active_normal     |
| C6_0        |      4 | settled         | C17         |           15 |      7.5     |           0.0817 |             0     | active_normal     |
| C6_1        |      4 | settled         | C17         |           19 |      2.65    |           0.0289 |             0     | active_normal     |
| C6_0        |      5 | settled         | C17         |           12 |      9       |           0.098  |             0     | active_normal     |
| C6_1        |      5 | settled         | C17         |            7 |      6       |           0.0653 |             0     | active_normal     |
| C6_0        |      6 | settled         | C17         |           71 |     45       |           0.49   |             0     | active_normal     |
| C6_1        |      6 | settled         | C17         |           49 |     59       |           0.6425 |             0     | active_normal     |
| C6_0        |      7 | settled         | C17         |           50 |     23       |           0.2505 |             0     | active_normal     |
| C6_1        |      7 | settled         | C17         |           43 |     28       |           0.3049 |             0     | active_normal     |
| C6_0        |      4 | transient       | C18         |          379 |      6.84333 |           0.5058 |             0.2   | active_normal     |
| C6_1        |      4 | transient       | C18         |           89 |     13.53    |           1      |             1.075 | active_normal     |
| C6_0        |      4 | transient       | C27         |           82 |    119.333   |           1      |             0     | active_normal     |
| C6_1        |      4 | transient       | C27         |           29 |     82.3333  |           0.6899 |             0     | active_normal     |
| C6_0        |      4 | settled         | C31         |          160 |    109       |           1      |             0     | active_normal     |
| C6_1        |      4 | settled         | C31         |           59 |     25.45    |           0.2335 |             0     | active_normal     |
| C6_0        |      4 | settled         | C32         |            7 |      1.5     |           0.1667 |             0.6   | active_normal     |
| C6_1        |      4 | settled         | C32         |            3 |      1.2     |           0.1333 |             1.075 | active_normal     |
| C6_0        |      5 | settled         | C32         |            5 |      6       |           0.6667 |             1.2   | active_normal     |
| C6_0        |      4 | transient       | C54         |           41 |    411.667   |           1      |             0     | active_normal     |
| C6_1        |      4 | transient       | C54         |           23 |    411.667   |           1      |             0     | active_normal     |
| C6_0        |      4 | transient       | C56         |           46 |    469.333   |           0.9078 |             0     | active_normal     |
| C6_1        |      4 | transient       | C56         |           29 |    517       |           1      |             0     | active_normal     |
| C6_0        |      1 | settled         | C58         |            8 |      0.02    |           0.0494 |             0     | active_normal     |
| C6_1        |      1 | settled         | C58         |            8 |      0.02    |           0.0494 |             0     | active_normal     |
| C6_1        |      4 | settled         | C58         |           38 |      0.1875  |           0.463  |             0     | active_normal     |
| C6_0        |      5 | settled         | C58         |           14 |      0.12    |           0.2963 |             0     | active_normal     |
| C6_1        |      5 | settled         | C58         |           12 |      0.13    |           0.321  |             0     | active_normal     |
| C6_0        |      6 | settled         | C58         |            8 |      0.025   |           0.0617 |             0.2   | active_normal     |
| C6_1        |      6 | settled         | C58         |            7 |      0.035   |           0.0864 |             1.075 | active_normal     |
| C6_0        |      7 | settled         | C58         |            5 |      0.02    |           0.0494 |             0     | active_normal     |
| C6_1        |      7 | settled         | C58         |            5 |      0.02    |           0.0494 |             0     | active_normal     |
| C6_0        |      4 | settled         | C61         |          193 |    127       |           0.1639 |             0.2   | active_normal     |
| C6_0        |      5 | settled         | C61         |          307 |    748       |           0.9652 |             0     | active_normal     |
| C6_1        |      5 | settled         | C61         |           31 |    775       |           1      |             0     | active_normal     |
| C6_1        |      7 | settled         | C61         |           21 |     14       |           0.0181 |             0     | active_normal     |
| C6_0        |      1 | settled         | C62         |           71 |     20.6667  |           0.0038 |             2     | active_normal     |
| C6_1        |      1 | settled         | C62         |           35 |     21.8333  |           0.0041 |             1.075 | active_normal     |
| C6_0        |      4 | settled         | C62         |          104 |     56.5     |           0.0105 |             0.6   | active_normal     |
| C6_0        |      5 | settled         | C62         |          342 |   5371       |           1      |             0     | active_normal     |
| C6_1        |      5 | settled         | C62         |           32 |   5301       |           0.987  |             0     | active_normal     |
| C6_0        |      6 | settled         | C62         |           47 |     24.5     |           0.0046 |             1.6   | active_normal     |
| C6_1        |      6 | settled         | C62         |           26 |     45       |           0.0084 |             1.075 | active_normal     |
| C6_0        |      7 | settled         | C62         |           43 |     20       |           0.0037 |             1.2   | active_normal     |
| C6_1        |      7 | settled         | C62         |           29 |     17       |           0.0032 |             0     | active_normal     |
| C6_0        |      1 | settled         | C63         |          137 |    290.5     |           1      |             0     | active_normal     |
| C6_1        |      1 | settled         | C63         |           62 |    290       |           0.9983 |             0     | active_normal     |
| C6_0        |      4 | settled         | C63         |           23 |      9.5     |           0.0327 |             0     | active_normal     |
| C6_1        |      4 | settled         | C63         |           34 |      6.35    |           0.0219 |             0     | active_normal     |
| C6_0        |      5 | settled         | C63         |           10 |     10       |           0.0344 |             0     | active_normal     |
| C6_1        |      5 | settled         | C63         |            6 |     10       |           0.0344 |             0     | active_normal     |
| C6_0        |      6 | settled         | C63         |            2 |    100       |           0.3442 |             0     | active_normal     |
| C6_1        |      6 | settled         | C63         |            3 |    200       |           0.6885 |             0     | active_normal     |
| C6_0        |      7 | settled         | C63         |            2 |    200       |           0.6885 |             0     | active_normal     |
| C6_1        |      7 | settled         | C63         |            2 |    200       |           0.6885 |             0     | active_normal     |
| C6_0        |      1 | settled         | C9          |          411 |     26.5855  |           0.9815 |             0     | active_normal     |
| C6_1        |      1 | settled         | C9          |           91 |     27.0855  |           1      |             0     | active_normal     |
| C6_0        |      4 | settled         | C9          |          134 |      3.4055  |           0.1257 |             0     | active_normal     |
| C6_1        |      4 | settled         | C9          |           64 |      1.312   |           0.0484 |             0     | active_normal     |
| C6_0        |      5 | settled         | C9          |          106 |      7.311   |           0.2699 |             0     | active_normal     |
| C6_1        |      5 | settled         | C9          |           26 |      7.185   |           0.2653 |             0     | active_normal     |
| C6_0        |      6 | settled         | C9          |          228 |     13.84    |           0.511  |             0     | active_normal     |
| C6_1        |      6 | settled         | C9          |           76 |     19.744   |           0.729  |             0     | active_normal     |
| C6_0        |      7 | settled         | C9          |          274 |     10.184   |           0.376  |             0     | active_normal     |
| C6_1        |      7 | settled         | C9          |           80 |     10.434   |           0.3852 |             0     | active_normal     |
| C6_0        |      1 | settled         | D_CH5960    |          395 | 814308       |           0.987  |             0     | active_normal     |
| C6_1        |      1 | settled         | D_CH5960    |           88 | 825050       |           1      |             0     | active_normal     |
| C6_0        |      4 | settled         | D_CH5960    |          333 | 814901       |           0.9877 |             0     | active_normal     |
| C6_1        |      4 | settled         | D_CH5960    |           91 | 821156       |           0.9953 |             0     | active_normal     |
| C6_0        |      5 | settled         | D_CH5960    |          253 | 786324       |           0.9531 |             0     | active_normal     |
| C6_1        |      5 | settled         | D_CH5960    |           31 | 825053       |           1      |             0     | active_normal     |
| C6_0        |      6 | settled         | D_CH5960    |          297 | 814303       |           0.987  |             0     | active_normal     |
| C6_1        |      6 | settled         | D_CH5960    |           69 | 825053       |           1      |             0     | active_normal     |
| C6_0        |      7 | settled         | D_CH5960    |          340 | 816092       |           0.9891 |             0     | active_normal     |
| C6_1        |      7 | settled         | D_CH5960    |           82 | 825053       |           1      |             0     | active_normal     |
| C6_1        |      6 | settled         | D_VDC_RES   |            7 |      4       |           0.0177 |             0     | active_normal     |
| C6_1        |      7 | settled         | D_VDC_RES   |            9 |      5       |           0.0221 |             0     | active_normal     |

## KEEP* (17그룹)

| recipe_id   |   step | sensor_window   | sensor_id   |   n_distinct |    range |   activity_ratio |   false_alarm_pct | decision_reason                             |
|:------------|-------:|:----------------|:------------|-------------:|---------:|-----------------:|------------------:|:--------------------------------------------|
| C6_0        |      5 | settled         | C31         |            8 |   8      |           0.0734 |             5.2   | active_nonnormal(→보완② 관리선 방식 재검토) |
| C6_1        |      5 | settled         | C31         |            3 |  10      |           0.0917 |             3.03  | active_nonnormal(→보완② 관리선 방식 재검토) |
| C6_1        |      5 | settled         | C32         |            3 |   9      |           1      |             3.03  | active_nonnormal(→보완② 관리선 방식 재검토) |
| C6_0        |      4 | settled         | C57         |            8 |   3      |           1      |             5.2   | active_nonnormal(→보완② 관리선 방식 재검토) |
| C6_1        |      4 | settled         | C57         |            7 |   1.25   |           0.4167 |             3.226 | active_nonnormal(→보완② 관리선 방식 재검토) |
| C6_1        |      5 | settled         | C57         |            2 |   1      |           0.3333 |             6.061 | active_nonnormal(→보완② 관리선 방식 재검토) |
| C6_0        |      4 | settled         | C58         |           69 |   0.405  |           1      |             5.4   | active_nonnormal(→보완② 관리선 방식 재검토) |
| C6_0        |      1 | settled         | C61         |           57 |  19.5    |           0.0252 |             3.6   | active_nonnormal(→보완② 관리선 방식 재검토) |
| C6_1        |      1 | settled         | C61         |           23 |  12.6667 |           0.0163 |             2.151 | active_nonnormal(→보완② 관리선 방식 재검토) |
| C6_1        |      4 | settled         | C61         |           61 |  43.25   |           0.0558 |             3.226 | active_nonnormal(→보완② 관리선 방식 재검토) |
| C6_0        |      6 | settled         | C61         |          103 | 105.5    |           0.1361 |             4.2   | active_nonnormal(→보완② 관리선 방식 재검토) |
| C6_1        |      6 | settled         | C61         |           34 | 142      |           0.1832 |             3.226 | active_nonnormal(→보완② 관리선 방식 재검토) |
| C6_0        |      7 | settled         | C61         |           40 |  19.5    |           0.0252 |             3     | active_nonnormal(→보완② 관리선 방식 재검토) |
| C6_1        |      4 | settled         | C62         |           55 |  27.4    |           0.0051 |             2.151 | active_nonnormal(→보완② 관리선 방식 재검토) |
| C6_1        |      1 | settled         | D_VDC_RES   |           13 | 204      |           0.9027 |             2.151 | active_nonnormal(→보완② 관리선 방식 재검토) |
| C6_1        |      4 | settled         | D_VDC_RES   |           74 | 226      |           1      |             2.151 | active_nonnormal(→보완② 관리선 방식 재검토) |
| C6_1        |      5 | settled         | D_VDC_RES   |            6 |   5      |           0.0221 |             3.03  | active_nonnormal(→보완② 관리선 방식 재검토) |

## EXCLUDE? (8그룹)

| recipe_id   |   step | sensor_window   | sensor_id   |   n_distinct |   range |   activity_ratio |   false_alarm_pct | decision_reason                                     |
|:------------|-------:|:----------------|:------------|-------------:|--------:|-----------------:|------------------:|:----------------------------------------------------|
| C6_0        |      1 | settled         | C11         |            5 |     0.5 |           0.0037 |             5.8   | quasi_off(활성도 0.4%·크기 0.5% — 해당 step 비활성) |
| C6_1        |      1 | settled         | C11         |            4 |     0.5 |           0.0037 |             0     | quasi_off(활성도 0.4%·크기 0.5% — 해당 step 비활성) |
| C6_0        |      5 | settled         | C11         |            3 |     1   |           0.0074 |             0.8   | quasi_off(활성도 0.7%·크기 0.6% — 해당 step 비활성) |
| C6_1        |      5 | settled         | C11         |            2 |     1   |           0.0074 |             0     | quasi_off(활성도 0.7%·크기 0.6% — 해당 step 비활성) |
| C6_0        |      6 | settled         | C11         |            3 |     1   |           0.0074 |             0     | quasi_off(활성도 0.7%·크기 0.5% — 해당 step 비활성) |
| C6_1        |      6 | settled         | C11         |            3 |     1   |           0.0074 |             0     | quasi_off(활성도 0.7%·크기 0.5% — 해당 step 비활성) |
| C6_0        |      7 | settled         | C11         |            3 |     1   |           0.0074 |             4.2   | quasi_off(활성도 0.7%·크기 0.5% — 해당 step 비활성) |
| C6_1        |      7 | settled         | C11         |            3 |     1   |           0.0074 |             4.301 | quasi_off(활성도 0.7%·크기 0.5% — 해당 step 비활성) |

## EXCLUDE (34그룹)

| recipe_id   |   step | sensor_window   | sensor_id   |   n_distinct |   range |   activity_ratio |   false_alarm_pct | decision_reason                                                 |
|:------------|-------:|:----------------|:------------|-------------:|--------:|-----------------:|------------------:|:----------------------------------------------------------------|
| C6_0        |      5 | settled         | C15         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_1        |      5 | settled         | C15         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_0        |      6 | settled         | C15         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_1        |      6 | settled         | C15         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_0        |      7 | settled         | C15         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_1        |      7 | settled         | C15         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_0        |      6 | settled         | C16         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_1        |      6 | settled         | C16         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_0        |      7 | settled         | C16         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_1        |      7 | settled         | C16         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_0        |      1 | settled         | C31         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_1        |      1 | settled         | C31         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_0        |      6 | settled         | C31         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_1        |      6 | settled         | C31         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_0        |      7 | settled         | C31         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_1        |      7 | settled         | C31         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_0        |      1 | settled         | C32         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_1        |      1 | settled         | C32         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_0        |      6 | settled         | C32         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_1        |      6 | settled         | C32         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_0        |      7 | settled         | C32         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_1        |      7 | settled         | C32         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_0        |      1 | settled         | C57         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_1        |      1 | settled         | C57         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_0        |      5 | settled         | C57         |            2 |     0   |           0      |               0.2 | dead(상수 — 물리적 OFF)                                         |
| C6_0        |      6 | settled         | C57         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_1        |      6 | settled         | C57         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_0        |      7 | settled         | C57         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_1        |      7 | settled         | C57         |            1 |     0   |           0      |               0   | dead(상수 — 물리적 OFF)                                         |
| C6_0        |      1 | settled         | D_VDC_RES   |           24 |     6   |           0.0265 |               0.4 | F14_drift_dominated_no_alarm_value(→PM/recalib_trigger_backlog) |
| C6_0        |      4 | settled         | D_VDC_RES   |          201 |   134.5 |           0.5951 |               0   | F14_drift_dominated_no_alarm_value(→PM/recalib_trigger_backlog) |
| C6_0        |      5 | settled         | D_VDC_RES   |           11 |     9   |           0.0398 |               0.4 | F14_drift_dominated_no_alarm_value(→PM/recalib_trigger_backlog) |
| C6_0        |      6 | settled         | D_VDC_RES   |           15 |     6   |           0.0265 |               0   | F14_drift_dominated_no_alarm_value(→PM/recalib_trigger_backlog) |
| C6_0        |      7 | settled         | D_VDC_RES   |           16 |     6   |           0.0265 |               0   | F14_drift_dominated_no_alarm_value(→PM/recalib_trigger_backlog) |

## 향후 감시 조건 (제외 그룹 사각지대 대비)

C11 비플라즈마 step 제외로 놓치는 상황은 **±3σ가 아닌 별도 규칙**으로 대비한다. 아래는
양자화 노이즈에 안 걸리는 **고정 임계·교차검증** 방식이라 오탐 스팸 없이 실질 위험만 잡는다.
**추가 시점**: 시연 시나리오에 비플라즈마 step 이상이 포함되거나, 운영 중 실제 미탐이 확인될 때.
**추가 위치**: Nelson 엔진(B3-1)의 별도 규칙 계층 (실력치 ±3σ 관리선과 분리).

| 우선 | 감시 조건 | 규칙(±3σ 아님) | 근거 | 심각도 |
|---|---|---|---|---|
| 1 | 예상치 못한 플라즈마 점화 | 비플라즈마 step에서 `C11 < THRESHOLD`(예: −50V) | idle ~−1 vs plasma ~−221 — 중간값이면 이상 점화 | High |
| 2 | RF 교차검증 (모순 감지) | `C1`(RF power)≈0 인데 `\|C11\|` 큼 → 모순 | 플라즈마는 RF와 동행해야 함 (데이터 사전: C11=RF와 −0.978) | High |
| 3 | idle 바닥값 오프셋 이동 | idle `C11`이 고정밴드(예: −3~0) 밖 | 센서/오프셋 결함 | Low |

- **미정 파라미터**(추가 시 데이터 기반 튜닝 + config 확정): 점화 임계값(−50V 등),
  RF-off 판정 기준, idle 고정밴드. 전부 `config/params.yaml` 대상.
- **주의**: 위 조건은 현재 EXCLUDE? = C11 전제. 향후 규칙 변경으로 EXCLUDE? 센서 구성이
  바뀌면 이 표도 재작성할 것.
