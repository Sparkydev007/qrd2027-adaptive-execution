# Stage 2 Report — Monte Carlo Simulation

**Mode Tag:** `SYNTH`  
**Timestamp:** 2026-12-15  
**Status:** Complete (4,500 paired paths in 390.54s / 6.51 min — well under 20-minute ceiling)

---

## 1. What Ran
Executed [src/stage2_monte_carlo.py](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/src/stage2_monte_carlo.py):
- **Design:** 100 causal out-of-burn-in sessions (days 20–119, using days $[0 : d]$ strictly without lookahead for ADV, intraday volume profile, and regime quantiles) $\times$ 3 stocks (`RELIANCE`, `HDFCBANK`, `TCS`) $\times$ 3 order sizes (`0.5%`, `1.0%`, `2.0%` ADV) $\times$ 5 policies (`TWAPPolicy`, `VWAPPolicy`, `NaiveAggressivePolicy`, `PercentageOfVolumePolicy`, `LiquidityAdaptivePolicy`).
- **Common Random Numbers (CRN):** Every policy sees the exact same session and seed (`42 + path_idx`) for paired comparisons.
- **Runtime:** `390.54 seconds` (`6.51 minutes`) for all 4,500 trajectories.

---

## 2. Outputs Generated
- [reports/tables/SYNTH_mc_per_path_results.parquet](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_mc_per_path_results.parquet) (4,500 rows)
- [reports/tables/SYNTH_mc_per_path_results.csv](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_mc_per_path_results.csv) (4,500 rows)
- [reports/tables/SYNTH_mc_summary_by_stock.csv](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_mc_summary_by_stock.csv)
- [reports/tables/SYNTH_mc_summary_overall.csv](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_mc_summary_overall.csv)
- [reports/tables/SYNTH_mc_metadata.json](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_mc_metadata.json)

---

## 3. Overall Summary (Pooled Across 3 Stocks, n=300 Paired Paths per Cell)

| Order Size | Policy | IS Mean (bps) | IS Median (bps) | IS Std | p05 – p95 (bps) | 95% Bootstrap CI | Completion | Inv Variance | Net Cost (bps) |
|---|---|---|---|---|---|---|---|---|---|
| **0.5% ADV** | **LiquidityAdaptivePolicy** | **284.51** | 255.53 | 123.76 | 133.00 – 514.65 | [270.23, 298.67] | 100.0% | 976,331 | 286.98 |
| 0.5% ADV | VWAPPolicy | 363.33 | 341.44 | 134.93 | 198.09 – 599.74 | [347.32, 379.10] | 100.0% | 1,661,560 | 365.80 |
| 0.5% ADV | TWAPPolicy | 364.54 | 342.85 | 132.36 | 195.07 – 613.46 | [348.91, 379.28] | 100.0% | 3,707 | 367.01 |
| 0.5% ADV | PercentageOfVolumePolicy | 752.03 | 631.12 | 476.95 | 261.04 – 1589.74 | [699.81, 805.28] | 100.0% | 176,070,602 | 754.49 |
| 0.5% ADV | NaiveAggressivePolicy | 951.58 | 797.39 | 616.56 | 318.48 – 2051.33 | [883.33, 1022.57] | 100.0% | 179,774,488 | 954.04 |
| **1.0% ADV** | **LiquidityAdaptivePolicy** | **532.55** | 501.09 | 196.58 | 292.63 – 880.08 | [509.14, 555.59] | 100.0% | 3,905,652 | 535.02 |
| 1.0% ADV | VWAPPolicy | 676.58 | 631.43 | 226.30 | 388.05 – 1090.21 | [650.58, 702.30] | 100.0% | 6,651,415 | 679.05 |
| 1.0% ADV | TWAPPolicy | 684.18 | 641.77 | 219.62 | 390.06 – 1087.36 | [659.21, 709.09] | 100.0% | 14,732 | 686.65 |
| 1.0% ADV | PercentageOfVolumePolicy | 947.44 | 801.75 | 588.06 | 361.09 – 1978.10 | [881.64, 1014.52] | 100.0% | 664,156,672 | 949.91 |
| 1.0% ADV | NaiveAggressivePolicy | 1148.20 | 966.25 | 747.61 | 396.42 – 2407.18 | [1064.74, 1234.35] | 100.0% | 704,282,409 | 1150.66 |
| **2.0% ADV** | **LiquidityAdaptivePolicy** | **1038.51** | 965.37 | 365.75 | 581.51 – 1712.89 | [994.72, 1079.86] | 100.0% | 15,619,967 | 1040.98 |
| 2.0% ADV | PercentageOfVolumePolicy | 1297.91 | 1113.99 | 681.60 | 595.04 – 2609.03 | [1218.66, 1377.91] | 100.0% | 2,158,958,295 | 1300.38 |
| 2.0% ADV | VWAPPolicy | 1319.37 | 1235.14 | 438.27 | 742.69 – 2144.05 | [1268.09, 1369.64] | 100.0% | 26,628,720 | 1321.83 |
| 2.0% ADV | TWAPPolicy | 1343.42 | 1263.47 | 425.31 | 756.18 – 2072.57 | [1294.39, 1393.61] | 100.0% | 57,063 | 1345.88 |
| 2.0% ADV | NaiveAggressivePolicy | 1570.49 | 1289.60 | 1030.05 | 599.18 – 3308.06 | [1453.37, 1689.66] | 100.0% | 2,656,626,689 | 1572.96 |

*Scope Note:* `SYNTH` mode only; 1-minute OHLCV is not Level-2 data; no live-profitability claims.
