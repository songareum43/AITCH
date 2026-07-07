# 초기 실력치 v1 — QA 리포트

- 생성: 2026-07-07T01:56:06.563098+00:00
- 표본: PM 리셋(C64_9664) 이후 8247장 − seasoning 10장 = 8237장 (2018-12-24 04:11:02.099999905 ~ 2019-02-08 00:42:35.900000095)
- 관리선 그룹 수: 148 / QA 플래그 그룹: 49

## 플래그 요약

- `low_n`: 0건
- `zero_sigma`: 29건
- `high_false_alarm`: 20건

## 플래그 상세

| recipe_id   |   step | sensor_window   | sensor_id   |   n_wafers |      sigma |   false_alarm_pct | qa_flags         |
|:------------|-------:|:----------------|:------------|-----------:|-----------:|------------------:|:-----------------|
| C6_0        |      1 | settled         | C11         |        500 |  0.1233    |             5.8   | high_false_alarm |
| C6_0        |      1 | settled         | C31         |        500 |  0         |             0     | zero_sigma       |
| C6_0        |      1 | settled         | C32         |        500 |  0         |             0     | zero_sigma       |
| C6_0        |      1 | settled         | C57         |        500 |  0         |             0     | zero_sigma       |
| C6_0        |      1 | settled         | C61         |        500 |  3.38762   |             3.6   | high_false_alarm |
| C6_0        |      4 | settled         | C57         |        500 |  0.688069  |             5.2   | high_false_alarm |
| C6_0        |      4 | settled         | C58         |        500 |  0.0622259 |             5.4   | high_false_alarm |
| C6_0        |      5 | settled         | C15         |        500 |  0         |             0     | zero_sigma       |
| C6_0        |      5 | settled         | C31         |        500 |  1.65024   |             5.2   | high_false_alarm |
| C6_0        |      5 | settled         | C57         |        500 |  0         |             0.2   | zero_sigma       |
| C6_0        |      6 | settled         | C15         |        500 |  0         |             0     | zero_sigma       |
| C6_0        |      6 | settled         | C16         |        500 |  0         |             0     | zero_sigma       |
| C6_0        |      6 | settled         | C31         |        500 |  0         |             0     | zero_sigma       |
| C6_0        |      6 | settled         | C32         |        500 |  0         |             0     | zero_sigma       |
| C6_0        |      6 | settled         | C57         |        500 |  0         |             0     | zero_sigma       |
| C6_0        |      6 | settled         | C61         |        500 | 17.4694    |             4.2   | high_false_alarm |
| C6_0        |      7 | settled         | C11         |        500 |  0.246618  |             4.2   | high_false_alarm |
| C6_0        |      7 | settled         | C15         |        500 |  0         |             0     | zero_sigma       |
| C6_0        |      7 | settled         | C16         |        500 |  0         |             0     | zero_sigma       |
| C6_0        |      7 | settled         | C31         |        500 |  0         |             0     | zero_sigma       |
| C6_0        |      7 | settled         | C32         |        500 |  0         |             0     | zero_sigma       |
| C6_0        |      7 | settled         | C57         |        500 |  0         |             0     | zero_sigma       |
| C6_0        |      7 | settled         | C61         |        500 |  3.29633   |             3     | high_false_alarm |
| C6_1        |      1 | settled         | C31         |         93 |  0         |             0     | zero_sigma       |
| C6_1        |      1 | settled         | C32         |         93 |  0         |             0     | zero_sigma       |
| C6_1        |      1 | settled         | C57         |         93 |  0         |             0     | zero_sigma       |
| C6_1        |      1 | settled         | C61         |         93 |  2.49145   |             2.151 | high_false_alarm |
| C6_1        |      1 | settled         | D_VDC_RES   |         93 | 29.3901    |             2.151 | high_false_alarm |
| C6_1        |      4 | settled         | C57         |         93 |  0.220867  |             3.226 | high_false_alarm |
| C6_1        |      4 | settled         | C61         |         93 |  9.44729   |             3.226 | high_false_alarm |
| C6_1        |      4 | settled         | C62         |         93 |  4.45132   |             2.151 | high_false_alarm |
| C6_1        |      4 | settled         | D_VDC_RES   |         93 | 32.3872    |             2.151 | high_false_alarm |
| C6_1        |      5 | settled         | C15         |         33 |  0         |             0     | zero_sigma       |
| C6_1        |      5 | settled         | C31         |         33 |  2.54654   |             3.03  | high_false_alarm |
| C6_1        |      5 | settled         | C32         |         33 |  2.25672   |             3.03  | high_false_alarm |
| C6_1        |      5 | settled         | C57         |         33 |  0.242306  |             6.061 | high_false_alarm |
| C6_1        |      5 | settled         | D_VDC_RES   |         33 |  1.13901   |             3.03  | high_false_alarm |
| C6_1        |      6 | settled         | C15         |         93 |  0         |             0     | zero_sigma       |
| C6_1        |      6 | settled         | C16         |         93 |  0         |             0     | zero_sigma       |
| C6_1        |      6 | settled         | C31         |         93 |  0         |             0     | zero_sigma       |
| C6_1        |      6 | settled         | C32         |         93 |  0         |             0     | zero_sigma       |
| C6_1        |      6 | settled         | C57         |         93 |  0         |             0     | zero_sigma       |
| C6_1        |      6 | settled         | C61         |         93 | 27.9014    |             3.226 | high_false_alarm |
| C6_1        |      7 | settled         | C11         |         93 |  0.240286  |             4.301 | high_false_alarm |
| C6_1        |      7 | settled         | C15         |         93 |  0         |             0     | zero_sigma       |
| C6_1        |      7 | settled         | C16         |         93 |  0         |             0     | zero_sigma       |
| C6_1        |      7 | settled         | C31         |         93 |  0         |             0     | zero_sigma       |
| C6_1        |      7 | settled         | C32         |         93 |  0         |             0     | zero_sigma       |
| C6_1        |      7 | settled         | C57         |         93 |  0         |             0     | zero_sigma       |