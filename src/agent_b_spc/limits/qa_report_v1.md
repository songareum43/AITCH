# 초기 실력치 v1 — QA 리포트

- 생성: 2026-07-07T04:26:49.118988+00:00
- 표본: PM 리셋(C64_9664) 이후 8247장 − seasoning 10장 = 8237장 (2018-12-24 04:11:02.099999905 ~ 2019-02-08 00:42:35.900000095)
- 관리선 그룹 수: 148 / QA 플래그 그룹: 73

## 플래그 요약

- `low_n`: 0건
- `zero_sigma`: 29건
- `high_false_alarm`: 20건
- `wide_limits`: 28건
- `high_cv`: 24건

## 플래그 상세

| recipe_id   |   step | sensor_window   | sensor_id   |   n_wafers |         center |          sigma |       cv |   false_alarm_pct | qa_flags                             |
|:------------|-------:|:----------------|:------------|-----------:|---------------:|---------------:|---------:|------------------:|:-------------------------------------|
| C6_0        |      1 | settled         | C11         |        500 |     -1.03581   |      0.1233    |   0.119  |             5.8   | high_false_alarm                     |
| C6_0        |      1 | settled         | C15         |        500 |      2.954     |      3.74503   |   1.2678 |             0     | wide_limits;high_cv                  |
| C6_0        |      1 | settled         | C16         |        500 |     39.5537    |     45.9188    |   1.1609 |             0     | wide_limits;high_cv                  |
| C6_0        |      1 | settled         | C31         |        500 |      0         |      0         | nan      |             0     | zero_sigma                           |
| C6_0        |      1 | settled         | C32         |        500 |      0         |      0         | nan      |             0     | zero_sigma                           |
| C6_0        |      1 | settled         | C57         |        500 |     11         |      0         |   0      |             0     | zero_sigma                           |
| C6_0        |      1 | settled         | C61         |        500 |   -248.625     |      3.38762   |   0.0136 |             3.6   | high_false_alarm                     |
| C6_0        |      1 | settled         | D_CH5960    |        500 | 406138         | 375157         |   0.9237 |             0     | wide_limits;high_cv                  |
| C6_0        |      4 | settled         | C15         |        500 |     59.5812    |     36.2932    |   0.6091 |             0     | wide_limits;high_cv                  |
| C6_0        |      4 | settled         | C16         |        500 |    647.963     |    310.767     |   0.4796 |             0     | wide_limits                          |
| C6_0        |      4 | settled         | C32         |        500 |      0.627767  |      0.444811  |   0.7086 |             0.6   | wide_limits;high_cv                  |
| C6_0        |      4 | settled         | C57         |        500 |     11.3534    |      0.688069  |   0.0606 |             5.2   | high_false_alarm                     |
| C6_0        |      4 | settled         | C58         |        500 |     11.9914    |      0.0622259 |   0.0052 |             5.4   | high_false_alarm                     |
| C6_0        |      4 | settled         | D_CH5960    |        500 | 408270         | 374959         |   0.9184 |             0     | wide_limits;high_cv                  |
| C6_0        |      4 | transient       | C18         |        500 |      1.86151   |      1.85667   |   0.9974 |             0.2   | wide_limits;high_cv                  |
| C6_0        |      5 | settled         | C11         |        500 |     -1.29839   |      0.458012  |   0.3528 |             0.8   | wide_limits                          |
| C6_0        |      5 | settled         | C15         |        500 |     23         |      0         |   0      |             0     | zero_sigma                           |
| C6_0        |      5 | settled         | C31         |        500 |      0.533066  |      1.65024   |   3.0958 |             5.2   | high_false_alarm;wide_limits;high_cv |
| C6_0        |      5 | settled         | C32         |        500 |      0.0422535 |      0.47117   |  11.151  |             1.2   | wide_limits;high_cv                  |
| C6_0        |      5 | settled         | C57         |        500 |     11         |      0         |   0      |             0.2   | zero_sigma                           |
| C6_0        |      5 | settled         | D_CH5960    |        500 | 318915         | 366010         |   1.1477 |             0     | wide_limits;high_cv                  |
| C6_0        |      6 | settled         | C15         |        500 |     23         |      0         |   0      |             0     | zero_sigma                           |
| C6_0        |      6 | settled         | C16         |        500 |    235         |      0         |   0      |             0     | zero_sigma                           |
| C6_0        |      6 | settled         | C31         |        500 |      0         |      0         | nan      |             0     | zero_sigma                           |
| C6_0        |      6 | settled         | C32         |        500 |      0         |      0         | nan      |             0     | zero_sigma                           |
| C6_0        |      6 | settled         | C57         |        500 |     11         |      0         |   0      |             0     | zero_sigma                           |
| C6_0        |      6 | settled         | C61         |        500 |   -253.763     |     17.4694    |   0.0688 |             4.2   | high_false_alarm                     |
| C6_0        |      6 | settled         | D_CH5960    |        500 | 412049         | 375510         |   0.9113 |             0     | wide_limits;high_cv                  |
| C6_0        |      7 | settled         | C11         |        500 |     -1.099     |      0.246618  |   0.2244 |             4.2   | high_false_alarm                     |
| C6_0        |      7 | settled         | C15         |        500 |     23         |      0         |   0      |             0     | zero_sigma                           |
| C6_0        |      7 | settled         | C16         |        500 |    235         |      0         |   0      |             0     | zero_sigma                           |
| C6_0        |      7 | settled         | C31         |        500 |      0         |      0         | nan      |             0     | zero_sigma                           |
| C6_0        |      7 | settled         | C32         |        500 |      0         |      0         | nan      |             0     | zero_sigma                           |
| C6_0        |      7 | settled         | C57         |        500 |     11         |      0         |   0      |             0     | zero_sigma                           |
| C6_0        |      7 | settled         | C61         |        500 |   -247.772     |      3.29633   |   0.0133 |             3     | high_false_alarm                     |
| C6_0        |      7 | settled         | D_CH5960    |        500 | 411576         | 375813         |   0.9131 |             0     | wide_limits;high_cv                  |
| C6_1        |      1 | settled         | C15         |         93 |      2.12276   |      3.53826   |   1.6668 |             0     | wide_limits;high_cv                  |
| C6_1        |      1 | settled         | C16         |         93 |     29.9561    |     44.5913    |   1.4886 |             0     | wide_limits;high_cv                  |
| C6_1        |      1 | settled         | C31         |         93 |      0         |      0         | nan      |             0     | zero_sigma                           |
| C6_1        |      1 | settled         | C32         |         93 |      0         |      0         | nan      |             0     | zero_sigma                           |
| C6_1        |      1 | settled         | C57         |         93 |     11         |      0         |   0      |             0     | zero_sigma                           |
| C6_1        |      1 | settled         | C61         |         93 |   -240.237     |      2.49145   |   0.0104 |             2.151 | high_false_alarm                     |
| C6_1        |      1 | settled         | D_CH5960    |         93 | 474537         | 380773         |   0.8024 |             0     | wide_limits;high_cv                  |
| C6_1        |      1 | settled         | D_VDC_RES   |         93 |    229.451     |     29.3901    |   0.1281 |             2.151 | high_false_alarm                     |
| C6_1        |      4 | settled         | C32         |         93 |      0.0150538 |      0.125928  |   8.3652 |             1.075 | wide_limits;high_cv                  |
| C6_1        |      4 | settled         | C57         |         93 |     11.1737    |      0.220867  |   0.0198 |             3.226 | high_false_alarm                     |
| C6_1        |      4 | settled         | C61         |         93 |  -1149.76      |      9.44729   |   0.0082 |             3.226 | high_false_alarm                     |
| C6_1        |      4 | settled         | C62         |         93 |   1849.55      |      4.45132   |   0.0024 |             2.151 | high_false_alarm                     |
| C6_1        |      4 | settled         | D_CH5960    |         93 | 478338         | 380024         |   0.7945 |             0     | wide_limits;high_cv                  |
| C6_1        |      4 | settled         | D_VDC_RES   |         93 |     40.2323    |     32.3872    |   0.805  |             2.151 | high_false_alarm;wide_limits;high_cv |
| C6_1        |      4 | transient       | C18         |         93 |      2.13065   |      2.33201   |   1.0945 |             1.075 | wide_limits;high_cv                  |
| C6_1        |      5 | settled         | C11         |         33 |     -1.27273   |      0.452267  |   0.3554 |             0     | wide_limits                          |
| C6_1        |      5 | settled         | C15         |         33 |     23         |      0         |   0      |             0     | zero_sigma                           |
| C6_1        |      5 | settled         | C31         |         33 |      0.787879  |      2.54654   |   3.2321 |             3.03  | high_false_alarm;wide_limits;high_cv |
| C6_1        |      5 | settled         | C32         |         33 |      0.69697   |      2.25672   |   3.2379 |             3.03  | high_false_alarm;wide_limits;high_cv |
| C6_1        |      5 | settled         | C57         |         33 |     10.9394    |      0.242306  |   0.0221 |             6.061 | high_false_alarm                     |
| C6_1        |      5 | settled         | D_CH5960    |         33 | 522684         | 376952         |   0.7212 |             0     | wide_limits;high_cv                  |
| C6_1        |      5 | settled         | D_VDC_RES   |         33 |    224.212     |      1.13901   |   0.0051 |             3.03  | high_false_alarm                     |
| C6_1        |      6 | settled         | C15         |         93 |     23         |      0         |   0      |             0     | zero_sigma                           |
| C6_1        |      6 | settled         | C16         |         93 |    235         |      0         |   0      |             0     | zero_sigma                           |
| C6_1        |      6 | settled         | C31         |         93 |      0         |      0         | nan      |             0     | zero_sigma                           |
| C6_1        |      6 | settled         | C32         |         93 |      0         |      0         | nan      |             0     | zero_sigma                           |
| C6_1        |      6 | settled         | C57         |         93 |     11         |      0         |   0      |             0     | zero_sigma                           |
| C6_1        |      6 | settled         | C61         |         93 |   -252.489     |     27.9014    |   0.1105 |             3.226 | high_false_alarm                     |
| C6_1        |      6 | settled         | D_CH5960    |         93 | 480329         | 380677         |   0.7925 |             0     | wide_limits;high_cv                  |
| C6_1        |      7 | settled         | C11         |         93 |     -1.08602   |      0.240286  |   0.2213 |             4.301 | high_false_alarm                     |
| C6_1        |      7 | settled         | C15         |         93 |     23         |      0         |   0      |             0     | zero_sigma                           |
| C6_1        |      7 | settled         | C16         |         93 |    235         |      0         |   0      |             0     | zero_sigma                           |
| C6_1        |      7 | settled         | C31         |         93 |      0         |      0         | nan      |             0     | zero_sigma                           |
| C6_1        |      7 | settled         | C32         |         93 |      0         |      0         | nan      |             0     | zero_sigma                           |
| C6_1        |      7 | settled         | C57         |         93 |     11         |      0         |   0      |             0     | zero_sigma                           |
| C6_1        |      7 | settled         | C9          |         93 |      9.86066   |      3.32437   |   0.3371 |             0     | wide_limits                          |
| C6_1        |      7 | settled         | D_CH5960    |         93 | 482427         | 381830         |   0.7915 |             0     | wide_limits;high_cv                  |