# 초기 실력치 v1 — QA 리포트

- 생성: 2026-07-13T01:46:08.977205+00:00
- 표본: PM 리셋(C64_9664) 이후 복귀 블록 6824장 − seasoning 10장 = 6814장 (2019-01-01 04:07:22.900000095 ~ 2019-02-08 00:42:35.900000095)
- 제외(실험구간): C6_1 93장 · 실험前 C6_0 1330장
- 관리선 그룹 수: 77 / QA 플래그 그룹: 39

## 플래그 요약

- `low_n`: 0건
- `zero_sigma`: 23건
- `high_false_alarm`: 8건
- `wide_limits`: 9건
- `high_cv`: 7건

## 플래그 상세

| recipe_id   |   step | sensor_window   | sensor_id   |   n_wafers |       center |       sigma |       cv |   false_alarm_pct | qa_flags                             |
|:------------|-------:|:----------------|:------------|-----------:|-------------:|------------:|---------:|------------------:|:-------------------------------------|
| C6_0        |      1 | settled         | C11         |        500 |   -1.03581   |   0.1233    |   0.119  |               5.8 | high_false_alarm                     |
| C6_0        |      1 | settled         | C15         |        500 |    2.954     |   3.74503   |   1.2678 |               0   | wide_limits;high_cv                  |
| C6_0        |      1 | settled         | C16         |        500 |   39.5537    |  45.9188    |   1.1609 |               0   | wide_limits;high_cv                  |
| C6_0        |      1 | settled         | C31         |        500 |    0         |   0         | nan      |               0   | zero_sigma                           |
| C6_0        |      1 | settled         | C32         |        500 |    0         |   0         | nan      |               0   | zero_sigma                           |
| C6_0        |      1 | settled         | C54         |        500 |    0         |   0         | nan      |               0   | zero_sigma                           |
| C6_0        |      1 | settled         | C56         |        500 |    0         |   0         | nan      |               0   | zero_sigma                           |
| C6_0        |      1 | settled         | C57         |        500 |   11         |   0         |   0      |               0   | zero_sigma                           |
| C6_0        |      1 | settled         | C61         |        500 | -248.625     |   3.38762   |   0.0136 |               3.6 | high_false_alarm                     |
| C6_0        |      4 | settled         | C15         |        500 |   59.5812    |  36.2932    |   0.6091 |               0   | wide_limits;high_cv                  |
| C6_0        |      4 | settled         | C16         |        500 |  647.963     | 310.767     |   0.4796 |               0   | wide_limits                          |
| C6_0        |      4 | settled         | C32         |        500 |    0.627767  |   0.444811  |   0.7086 |               0.6 | wide_limits;high_cv                  |
| C6_0        |      4 | settled         | C57         |        500 |   11.3534    |   0.688069  |   0.0606 |               5.2 | high_false_alarm                     |
| C6_0        |      4 | settled         | C58         |        500 |   11.9914    |   0.0622259 |   0.0052 |               5.4 | high_false_alarm                     |
| C6_0        |      4 | transient       | C18         |        500 |    1.86151   |   1.85667   |   0.9974 |               0.2 | wide_limits;high_cv                  |
| C6_0        |      5 | settled         | C11         |        500 |   -1.29839   |   0.458012  |   0.3528 |               0.8 | wide_limits                          |
| C6_0        |      5 | settled         | C15         |        500 |   23         |   0         |   0      |               0   | zero_sigma                           |
| C6_0        |      5 | settled         | C31         |        500 |    0.533066  |   1.65024   |   3.0958 |               5.2 | high_false_alarm;wide_limits;high_cv |
| C6_0        |      5 | settled         | C32         |        500 |    0.0422535 |   0.47117   |  11.151  |               1.2 | wide_limits;high_cv                  |
| C6_0        |      5 | settled         | C54         |        500 |    0         |   0         | nan      |               0   | zero_sigma                           |
| C6_0        |      5 | settled         | C56         |        500 |    0         |   0         | nan      |               0   | zero_sigma                           |
| C6_0        |      5 | settled         | C57         |        500 |   11         |   0         |   0      |               0.2 | zero_sigma                           |
| C6_0        |      6 | settled         | C15         |        500 |   23         |   0         |   0      |               0   | zero_sigma                           |
| C6_0        |      6 | settled         | C16         |        500 |  235         |   0         |   0      |               0   | zero_sigma                           |
| C6_0        |      6 | settled         | C31         |        500 |    0         |   0         | nan      |               0   | zero_sigma                           |
| C6_0        |      6 | settled         | C32         |        500 |    0         |   0         | nan      |               0   | zero_sigma                           |
| C6_0        |      6 | settled         | C54         |        500 |    0         |   0         | nan      |               0   | zero_sigma                           |
| C6_0        |      6 | settled         | C56         |        500 |    0         |   0         | nan      |               0   | zero_sigma                           |
| C6_0        |      6 | settled         | C57         |        500 |   11         |   0         |   0      |               0   | zero_sigma                           |
| C6_0        |      6 | settled         | C61         |        500 | -253.763     |  17.4694    |   0.0688 |               4.2 | high_false_alarm                     |
| C6_0        |      7 | settled         | C11         |        500 |   -1.099     |   0.246618  |   0.2244 |               4.2 | high_false_alarm                     |
| C6_0        |      7 | settled         | C15         |        500 |   23         |   0         |   0      |               0   | zero_sigma                           |
| C6_0        |      7 | settled         | C16         |        500 |  235         |   0         |   0      |               0   | zero_sigma                           |
| C6_0        |      7 | settled         | C31         |        500 |    0         |   0         | nan      |               0   | zero_sigma                           |
| C6_0        |      7 | settled         | C32         |        500 |    0         |   0         | nan      |               0   | zero_sigma                           |
| C6_0        |      7 | settled         | C54         |        500 |    0         |   0         | nan      |               0   | zero_sigma                           |
| C6_0        |      7 | settled         | C56         |        500 |    0         |   0         | nan      |               0   | zero_sigma                           |
| C6_0        |      7 | settled         | C57         |        500 |   11         |   0         |   0      |               0   | zero_sigma                           |
| C6_0        |      7 | settled         | C61         |        500 | -247.772     |   3.29633   |   0.0133 |               3   | high_false_alarm                     |