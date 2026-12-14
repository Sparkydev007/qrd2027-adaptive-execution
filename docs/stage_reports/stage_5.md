# Stage 5 Report — Hypothesis Tests and Regime Analysis

**Mode Tag:** `SYNTH`  
**Timestamp:** 2026-12-15  
**Status:** Complete

---

## 1. What Ran
Executed [src/stage5_hypothesis_regimes.py](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/src/stage5_hypothesis_regimes.py) on the 4,500 paired trajectories from Stage 2 (`n = 900` paired mandates per policy across 3 stocks $\times$ 3 order sizes $\times$ 100 paths), applying paired $t$-tests, Wilcoxon signed-rank tests, Cohen's $d_z$, and Holm-Bonferroni correction across all 10 hypothesis sub-tests.

---

## 2. Verdicts Summary
- **H1 (Adaptive IS < TWAP & VWAP): SUPPORTED** (`p_holm < 1e-146`, $d_z = -1.269$ vs TWAP, $d_z = -1.372$ vs VWAP).
- **H2 (Adaptive Impact < Naive Aggressive): SUPPORTED** (`-584.95 bps`, `p_holm < 1e-55`, $d_z = -0.569$).
- **H3 (Larger Benefit in Stressed Vol & Low Liquidity): MIXED**
  - Stressed Vol (`n=96`) vs Calm Vol (`n=201`): Supported vs TWAP (`+82.10 bps`, `p_holm = 1.02e-05`) and vs VWAP (`+54.00 bps`, `p_holm = 6.35e-04`).
  - Low Liq (`n=489`) vs High Liq (`n=216`): Supported vs VWAP (`+28.40 bps`, `p_holm = 9.04e-03`), **Not Supported vs TWAP** (`+22.22 bps`, Wilcoxon `p_holm = 0.1837`).
- **H4 (High Completion & Inventory Risk Control): MIXED**
  - Completion rate = `100.00%` (`900/900`).
  - Inventory variance significantly lower than VWAP (`-4.81M`, `p_holm = 4.19e-45`) and POV (`-992.89M`, `p_holm = 2.58e-113`), **Not Supported vs deterministic TWAP** (`+6.81M` higher variance than TWAP, `p_holm = 1.000`).
- **Low-Sample Cell Check ($n < 30$):** Minimum cell size across all volatility and liquidity cells is `n = 96` (`stressed`); **0 cells flagged** with $n < 30$.

---

## 3. Outputs
- [reports/tables/SYNTH_hypothesis_tests.csv](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_hypothesis_tests.csv)
- [reports/tables/SYNTH_regime_breakdown.csv](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_regime_breakdown.csv)
- [docs/results_summary.md](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/docs/results_summary.md)
