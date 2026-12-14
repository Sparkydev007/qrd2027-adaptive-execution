# Stage 3 Report — Anti-Circularity, Out-of-Sample Validation & Negative Controls

**Mode Tag:** `SYNTH`  
**Timestamp:** 2026-12-15  
**Status:** Complete (Advantage vs. static/POV benchmarks holds OOS; important negative-control failure under baseline spread documented honestly)

---

## 1. Anti-Circularity Design
Executed [src/stage3_validation.py](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/src/stage3_validation.py):
- **Train/Test Split (Strictly Disjoint):**
  - Training set: first 50 causal out-of-burn-in days (`day_slot 0..49`), seeds `42..91`, training simulator parameters (`spread=5.0 bps`, `depth=0.05`, $\eta=0.50$, $\gamma=0.10$).
  - Held-out test set: last 50 causal out-of-burn-in days (`day_slot 50..99`), seeds `1042..1091`, evaluated across 3 stocks (`RELIANCE`, `HDFCBANK`, `TCS` $\rightarrow$ `n=150` paired paths per policy per scenario).
- **Training-Only Tuning Results:**
  - Best Adaptive thresholds on train (`RELIANCE` 1% ADV): `stressed_mult=0.85, calm_mult=1.35, passive_urgency_max=1.35` (`train IS = 583.31 bps`).
  - Best `TunedStaticSchedulePolicy` weight on train: `vwap_weight=0.75` (`0.75 * VWAP + 0.25 * FrontLoadedTWAP`).
- **Held-Out Evaluation Scenarios:**
  1. `oos_heldout_params`: `spread=6.5 bps`, `depth=0.04`, $\eta=0.65$, $\gamma=0.13$ (unseen dates, seeds, and parameters).
  2. `misspec_minus50`: true impact $\eta=0.25, \gamma=0.05$ (-50% vs policy assumption).
  3. `misspec_plus50`: true impact $\eta=0.75, \gamma=0.15$ (+50% vs policy assumption).

---

## 2. Out-of-Sample & Misspecification Summary (`1.0% ADV`, `n=150` Paired Paths)

| Scenario | Policy | Mean IS (bps) | 95% Bootstrap CI | Mean Spread (bps) | Completion | Mean Inv Variance |
|---|---|---|---|---|---|---|
| **oos_heldout_params** | **LiquidityAdaptivePolicy** | **496.16** | [458.70, 533.81] | -1.59 | 100.0% | 3,611,009 |
| oos_heldout_params | RandomizedAdaptiveControl | 605.86 | [573.82, 638.49] | 0.25 | 100.0% | 6,475,310 |
| oos_heldout_params | VWAPPolicy | 860.67 | [816.88, 904.57] | 3.54 | 100.0% | 6,093,299 |
| oos_heldout_params | TunedStaticSchedulePolicy | 866.88 | [822.80, 910.72] | 3.54 | 100.0% | 6,116,348 |
| oos_heldout_params | TWAPPolicy | 872.02 | [827.54, 915.91] | 3.46 | 100.0% | 14,084 |
| oos_heldout_params | FrontLoadedTWAPPolicy | 891.61 | [845.50, 938.22] | 3.51 | 100.0% | 37,506,717 |
| oos_heldout_params | POV (5%–20%) | 906.38 – 1402.11 | — | 3.95 – 4.30 | 100.0% | 515M – 670M |
| **misspec_minus50** | RandomizedAdaptiveControl | **229.63** | [214.21, 245.01] | 0.18 | 100.0% | 6,475,310 |
| misspec_minus50 | **LiquidityAdaptivePolicy** | **254.67** | [238.20, 272.31] | 0.96 | 100.0% | 3,613,798 |
| misspec_minus50 | VWAPPolicy | 323.86 | [305.45, 343.22] | 2.62 | 100.0% | 6,093,299 |
| misspec_minus50 | TunedStaticSchedulePolicy | 325.82 | [307.27, 345.36] | 2.61 | 100.0% | 6,116,348 |
| misspec_minus50 | TWAPPolicy | 327.53 | [308.58, 346.12] | 2.55 | 100.0% | 14,084 |
| **misspec_plus50** | RandomizedAdaptiveControl | **702.69** | [665.76, 739.37] | 0.19 | 100.0% | 6,475,310 |
| misspec_plus50 | **LiquidityAdaptivePolicy** | **779.21** | [737.20, 820.81] | 0.98 | 100.0% | 3,613,798 |
| misspec_plus50 | VWAPPolicy | 999.27 | [948.52, 1049.32] | 2.75 | 100.0% | 6,093,299 |
| misspec_plus50 | TunedStaticSchedulePolicy | 1006.63 | [955.14, 1058.03] | 2.75 | 100.0% | 6,116,348 |
| misspec_plus50 | TWAPPolicy | 1012.87 | [961.41, 1063.79] | 2.69 | 100.0% | 14,084 |

---

## 3. Verdict & Honest Negative-Control Finding
1. **Does Adaptive still beat TWAP, VWAP, FrontLoadedTWAP, TunedStaticSchedule, and POV out of sample and under $\pm 50\%$ misspecification?**  
   **YES.** Across `oos_heldout_params` (`496.16 vs 860.67–1402.11 bps`), `misspec_minus50` (`254.67 vs 323.86–528.54 bps`), and `misspec_plus50` (`779.21 vs 999.27–1625.98 bps`), `LiquidityAdaptivePolicy` consistently outperforms every deterministic, static, and POV benchmark.
2. **Where the Adaptive Policy Loses (Negative Control Diagnostic):**  
   Under `misspec_minus50` and `misspec_plus50` (where true baseline spread is `5.0 bps`), `RandomizedAdaptiveControl` beats `LiquidityAdaptivePolicy` by **25.04 bps** and **76.52 bps** respectively!  
   **Why:** In `LimitOrderBookSimulator`, passive maker orders enjoy high fill rates ($\theta = 0.40$ vs depth $0.05$), zero temporary impact, and a 50% permanent impact discount. Because `LiquidityAdaptivePolicy` intentionally disables passive routing during `calm` (`spread_ratio = 0.85 < 0.95`) and `stressed` regimes, whereas `RandomizedAdaptiveControl` routes 50% passively regardless of regime, the negative control captures more of the simulator's passive spread/impact discount under `5.0 bps` spread. Conversely, under widened spreads (`oos_heldout_params`, `6.5 bps`), `LiquidityAdaptivePolicy` beats `RandomizedAdaptiveControl` by **109.70 bps** (`496.16 vs 605.86 bps`).
   **Implications:** This directly exposes that a meaningful share of passive-routing gains in the baseline LOB model stems from the simulator's passive fill/impact assumption rather than purely timing selection, motivating stricter adverse-selection and queue-fill modeling in future work.
