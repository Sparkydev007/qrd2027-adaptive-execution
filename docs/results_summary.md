# Results Summary & Hypothesis Testing Report

**Mode Tag:** `SYNTH`  
**Framework Note:** All results come from a discrete-time simulation framework with illustrative parameters using 120-day `SYNTH` 1-minute OHLCV data (`src/synth_data.py`). **1-minute OHLCV is not Level-2 order-book data. No live-trading profitability is claimed.**

---

## Hypothesis Test Verdicts (Holm-Bonferroni Adjusted)

### H1: Adaptive Policy Reduces Implementation Shortfall vs TWAP and VWAP — **SUPPORTED**

| Comparison | n | Mean Diff | Paired t | p (Holm t) | Wilcoxon W | p (Holm W) | Effect Size (d) | Verdict |
|---|---|---|---|---|---|---|---|---|
| Adaptive IS < TWAPPolicy IS (bps) | 900 | -178.86 | -38.06 | 6.1401e-189 | 743.0 | 3.2169e-147 | -1.269 | Supported (p_holm < 0.05) |
| Adaptive IS < VWAPPolicy IS (bps) | 900 | -167.90 | -41.17 | 2.2912e-208 | 677.0 | 2.9060e-147 | -1.372 | Supported (p_holm < 0.05) |

### H2: Adaptive Policy Reduces Total Market Impact vs Naive Aggressive — **SUPPORTED**

| Comparison | n | Mean Diff | Paired t | p (Holm t) | Wilcoxon W | p (Holm W) | Effect Size (d) | Verdict |
|---|---|---|---|---|---|---|---|---|
| Adaptive Total Impact < NaiveAggressive Total Impact (bps) | 900 | -584.95 | -17.08 | 2.5915e-56 | 54066.0 | 1.7217e-80 | -0.569 | Supported (p_holm < 0.05) |

### H3: Adaptive Benefit Is Larger in Stressed Volatility and Low-Liquidity Regimes — **MIXED**

| Comparison | n | Mean Diff | Paired t | p (Holm t) | Wilcoxon W | p (Holm W) | Effect Size (d) | Verdict |
|---|---|---|---|---|---|---|---|---|
| Savings vs TWAP: Stressed Vol > Calm Vol | 96 vs 201 | +82.10 | 4.79 | 1.0218e-05 | 13336.0 | 2.4965e-07 | +0.625 | Supported (p_holm < 0.05) |
| Savings vs VWAP: Stressed Vol > Calm Vol | 96 vs 201 | +54.00 | 3.70 | 6.3525e-04 | 12487.0 | 8.2449e-05 | +0.493 | Supported (p_holm < 0.05) |
| Savings vs TWAP: Low Liq > High Liq | 489 vs 216 | +22.22 | 2.03 | 4.3060e-02 | 56127.0 | 1.8365e-01 | +0.160 | Not Supported |
| Savings vs VWAP: Low Liq > High Liq | 489 vs 216 | +28.40 | 2.88 | 6.3291e-03 | 59659.0 | 9.0359e-03 | +0.231 | Supported (p_holm < 0.05) |

### H4: Adaptive Keeps Completion High While Controlling Inventory Risk — **MIXED**
- Adaptive mean completion rate across all 900 paired mandates: **100.00%**.

| Comparison | n | Mean Diff | Paired t | p (Holm t) | Wilcoxon W | p (Holm W) | Effect Size (d) | Verdict |
|---|---|---|---|---|---|---|---|---|
| Adaptive Inv Variance < VWAPPolicy Inv Variance | 900 | -4813248.22 | -15.00 | 4.1919e-45 | 43682.0 | 7.4435e-92 | -0.500 | Supported (p_holm < 0.05) |
| Adaptive Inv Variance < PercentageOfVolumePolicy Inv Variance | 900 | -992894539.59 | -26.36 | 2.5785e-113 | 0.0 | 3.3863e-148 | -0.879 | Supported (p_holm < 0.05) |
| Adaptive Inv Variance < TWAPPolicy Inv Variance | 900 | +6808816.32 | 16.97 | 1.0000e+00 | 405450.0 | 1.0000e+00 | +0.566 | Not Supported |

---

## Regime Breakdown (With `n < 30` Cell Flags)

| Dimension | Regime | Policy | n | Flag (n<30) | Mean IS (bps) | Std IS (bps) | Completion |
|---|---|---|---|---|---|---|---|
| Volatility | calm | LiquidityAdaptivePolicy | 201 | OK | 519.51 | 305.13 | 100.0% |
| Volatility | calm | NaiveAggressivePolicy | 201 | OK | 904.15 | 495.77 | 100.0% |
| Volatility | calm | PercentageOfVolumePolicy | 201 | OK | 741.72 | 368.34 | 100.0% |
| Volatility | calm | TWAPPolicy | 201 | OK | 638.00 | 373.34 | 100.0% |
| Volatility | calm | VWAPPolicy | 201 | OK | 628.35 | 364.57 | 100.0% |
| Volatility | normal | LiquidityAdaptivePolicy | 603 | OK | 599.81 | 378.29 | 100.0% |
| Volatility | normal | NaiveAggressivePolicy | 603 | OK | 1271.30 | 902.52 | 100.0% |
| Volatility | normal | PercentageOfVolumePolicy | 603 | OK | 1031.79 | 651.71 | 100.0% |
| Volatility | normal | TWAPPolicy | 603 | OK | 795.33 | 481.09 | 100.0% |
| Volatility | normal | VWAPPolicy | 603 | OK | 788.20 | 486.87 | 100.0% |
| Volatility | stressed | LiquidityAdaptivePolicy | 96 | OK | 943.39 | 539.49 | 100.0% |
| Volatility | stressed | NaiveAggressivePolicy | 96 | OK | 1591.14 | 938.45 | 100.0% |
| Volatility | stressed | PercentageOfVolumePolicy | 96 | OK | 1332.90 | 716.33 | 100.0% |
| Volatility | stressed | TWAPPolicy | 96 | OK | 1143.98 | 643.93 | 100.0% |
| Volatility | stressed | VWAPPolicy | 96 | OK | 1106.24 | 620.61 | 100.0% |
| Liquidity | high | LiquidityAdaptivePolicy | 216 | OK | 585.56 | 412.38 | 100.0% |
| Liquidity | high | NaiveAggressivePolicy | 216 | OK | 1236.41 | 1018.52 | 100.0% |
| Liquidity | high | PercentageOfVolumePolicy | 216 | OK | 1007.22 | 745.41 | 100.0% |
| Liquidity | high | TWAPPolicy | 216 | OK | 750.91 | 492.14 | 100.0% |
| Liquidity | high | VWAPPolicy | 216 | OK | 733.79 | 487.42 | 100.0% |
| Liquidity | low | LiquidityAdaptivePolicy | 489 | OK | 649.07 | 407.40 | 100.0% |
| Liquidity | low | NaiveAggressivePolicy | 489 | OK | 1184.95 | 762.01 | 100.0% |
| Liquidity | low | PercentageOfVolumePolicy | 489 | OK | 974.99 | 555.60 | 100.0% |
| Liquidity | low | TWAPPolicy | 489 | OK | 836.64 | 513.45 | 100.0% |
| Liquidity | low | VWAPPolicy | 489 | OK | 825.71 | 512.12 | 100.0% |
| Liquidity | medium | LiquidityAdaptivePolicy | 195 | OK | 578.44 | 367.29 | 100.0% |
| Liquidity | medium | NaiveAggressivePolicy | 195 | OK | 1305.52 | 878.00 | 100.0% |
| Liquidity | medium | PercentageOfVolumePolicy | 195 | OK | 1050.71 | 663.12 | 100.0% |
| Liquidity | medium | TWAPPolicy | 195 | OK | 750.39 | 458.96 | 100.0% |
| Liquidity | medium | VWAPPolicy | 195 | OK | 746.22 | 453.99 | 100.0% |
