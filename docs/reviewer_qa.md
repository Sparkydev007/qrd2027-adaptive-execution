# Reviewer Q&A — 15 Hardest Quantitative Research Questions (Stage 7.4)

**Mode Tag:** `SYNTH`  
**Project:** Liquidity-Adaptive Optimal Execution: A Microstructure-Aware Simulation Framework with Illustrative Parameters

---

### Q1. Why are you calling this an illustrative simulation framework rather than Indian equity calibration?
**Answer:** Under our Gate 0 / Stage 0 Claims Policy, empirical calibration claims require at least 60 trading days of real NSE 1-minute OHLCV data (`REAL-FULL`). Because zero real trading days were supplied (`data_mode = SYNTH`), we strictly use 120-day synthetic series (`src/synth_data.py`) and refrain from claiming Indian market calibration.  
**Evidence:** [docs/claims_policy.md](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/docs/claims_policy.md), [docs/stage_reports/stage_0.md](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/docs/stage_reports/stage_0.md).

---

### Q2. Isn't 1-minute OHLCV far too coarse to model queue position and limit-order fills?
**Answer:** Yes—we explicitly state in every results document that 1-minute OHLCV is **not** Level-2/Level-3 tick data. Queue fills in `LimitOrderBookSimulator` are top-of-book approximations governed by an assumed queue absorption factor ($\theta = 0.40$) against assumed visible depth ($5\%$ of bar volume), not true price-time priority matching logs.  
**Evidence:** [docs/simulator_scope.md](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/docs/simulator_scope.md), [src/order_book.py](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/src/order_book.py).

---

### Q3. Your randomized-routing negative control beat the adaptive policy in the `misspec_minus50` and `misspec_plus50` scenarios. Doesn't that invalidate your policy?
**Answer:** It reveals a genuine simulator artifact that we report prominently rather than hiding. In `LimitOrderBookSimulator`, passive maker orders fill easily ($\theta = 0.40$ vs depth $0.05$) with zero temporary impact and a 50% permanent impact discount. Under `5.0 bps` spread, `LiquidityAdaptivePolicy` turns aggressive in `calm` (`spread_ratio = 0.85 < 0.95`) and `stressed` regimes, whereas `RandomizedAdaptiveControl` blindly routes 50% passively everywhere (`229.63 vs 254.67 bps` in `-50%`; `702.69 vs 779.21 bps` in `+50%`). Under wider spreads (`6.5 bps` in `oos_heldout_params`), Adaptive beats the randomized control by **109.70 bps** (`496.16 vs 605.86 bps`).  
**Evidence:** [reports/tables/SYNTH_validation_summary.csv](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_validation_summary.csv), [docs/stage_reports/stage_3.md](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/docs/stage_reports/stage_3.md).

---

### Q4. Why did depth multiplier in `[0.02, 0.10]` show flat sensitivity in Stage 4?
**Answer:** Because `incoming_absorbing_volume = 0.40 * V_t` exceeds `bid_depth = depth_mult * V_t` plus the child order slice across `[0.02, 0.10]`, making passive fills 100% until `depth_mult` reaches `0.20` (where IS rises slightly from `523.56` to `524.93 bps`). This proves the need for adverse-selection and stochastic partial-fill hazards in Day 4+ simulator extensions.  
**Evidence:** [reports/tables/SYNTH_sensitivity_grid.csv](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_sensitivity_grid.csv), [docs/stage_reports/stage_4.md](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/docs/stage_reports/stage_4.md).

---

### Q5. Could your adaptive policy have lookahead bias from full-sample volatility or volume-profile quantiles?
**Answer:** No. In `prepare_causal_session_slices`, for every evaluation day $d \ge 20$, ADV, the 375-minute volume profile, and all volatility/liquidity regime quantile thresholds ($p_{40}, p_{80}, p_{33.3}, p_{66.7}$) are recomputed strictly on past days $[0 : d]$ without peeking at day $d$ or future days.  
**Evidence:** [src/stage2_monte_carlo.py](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/src/stage2_monte_carlo.py), [tests/test_day3_stages.py](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/tests/test_day3_stages.py).

---

### Q6. Why did you not test against a trained reinforcement learning agent?
**Answer:** Institutional execution desks and regulatory frameworks (such as SEBI algorithmic trading guidelines) prioritize deterministic auditability and explainable risk controls. A transparent rule-based controller establishes a rigorous baseline free of hyperparameter overfitting before any RL comparison is justified.  
**Evidence:** [src/execution_policies.py](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/src/execution_policies.py), [docs/research_design.md](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/docs/research_design.md).

---

### Q7. How do you ensure tuning adaptive thresholds did not overfit the evaluation paths?
**Answer:** Thresholds (`stressed_mult`, `calm_mult`, `passive_urgency_max`) and the `TunedStaticSchedulePolicy` mixture weight were tuned exclusively on training days `0..49` (`seeds 42..91`, `spread=5.0 bps`, $\eta=0.50, \gamma=0.10$) and evaluated frozen on disjoint held-out days `50..99` (`seeds 1042..1091`) with unseen simulator parameters (`spread=6.5 bps`, `depth=0.04`, $\eta=0.65, \gamma=0.13$).  
**Evidence:** [reports/tables/SYNTH_validation_metadata.json](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_validation_metadata.json), [tests/test_day3_stages.py](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/tests/test_day3_stages.py).

---

### Q8. Why is H3 ("benefit is larger in low-liquidity regimes") only MIXED?
**Answer:** While adaptive IS savings are strongly larger in stressed vs calm volatility regimes (`+82.10 bps` vs TWAP, $p_{\text{Holm}} = 1.02\times 10^{-5}$), the savings difference in low (`n=489`) vs high (`n=216`) liquidity sessions is small (`+22.22 bps` vs TWAP) and fails the Holm-corrected Wilcoxon test ($p_{\text{Holm}} = 0.1837$).  
**Evidence:** [docs/results_summary.md](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/docs/results_summary.md), [reports/tables/SYNTH_hypothesis_tests.csv](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_hypothesis_tests.csv).

---

### Q9. Why does Adaptive lose to TWAP on inventory variance (H4)?
**Answer:** TWAP executes a deterministic uniform time schedule, yielding near-zero divergence from the linear inventory path ($\sigma_Q^2 = 14{,}732$ at 1% ADV). Adaptive modulates speed across volatility regimes and volume smiles, yielding $\sigma_Q^2 = 3.91\times 10^6$—significantly tighter than VWAP ($6.65\times 10^6$) and POV ($664.16\times 10^6$), yet higher than TWAP ($p_{\text{Holm}} = 1.000$). Thus H4 is honestly verdicted **MIXED**.  
**Evidence:** [reports/tables/SYNTH_mc_summary_overall.csv](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_mc_summary_overall.csv), [docs/results_summary.md](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/docs/results_summary.md).

---

### Q10. Why is Implementation Shortfall so large (500–1300 bps) at 1%–2% ADV?
**Answer:** In the simulated Almgren-Chriss impact model, $\gamma = 0.10$ with full inter-interval persistence across 375 bars accumulates substantial permanent drift when order size reaches 1–2% ADV (`perm_impact = 871–1816 bps`). This reflects the illustrative parameter choice $\gamma = 0.10$ without exponential decay, which can be adjusted cleanly in `config/config.yaml`.  
**Evidence:** [config/config.yaml](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/config/config.yaml), [reports/tables/SYNTH_poster_results_table.csv](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_poster_results_table.csv).

---

### Q11. Did you verify buy-side vs sell-side statutory transaction costs separately?
**Answer:** Yes. Buy-side intraday cost (`2.4653 bps`: brokerage `1.50` + exchange `0.325` + SEBI `0.01` + 18% GST on services `0.3303` + buy stamp duty `0.30`, zero intraday buy STT) is separated from sell-side intraday cost (`4.6653 bps`, including `2.50 bps` STT) and unit-tested for exact programmatic summation.  
**Evidence:** [src/calibration.py](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/src/calibration.py), [tests/test_calibration.py](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/tests/test_calibration.py).

---

### Q12. Why exclude the 15:30 IST candle?
**Answer:** Continuous NSE equity trading runs from `09:15:00` to `15:29:59` IST (375 discrete 1-minute intervals). The `15:30:00` candle reflects the post-close boundary / closing price calculation auction (`15:30–16:00`), not continuous order-book trading.  
**Evidence:** [src/data_loader.py](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/src/data_loader.py), [docs/simulator_scope.md](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/docs/simulator_scope.md).

---

### Q13. Do your regime breakdown cells suffer from small sample sizes ($n < 30$)?
**Answer:** No. Across all 900 paired mandates per policy, the smallest regime cell is `stressed` volatility with `n = 96` observations (`calm = 201`, `normal = 603`; liquidity `low = 489`, `medium = 195`, `high = 216`). Zero cells fall below $n = 30$.  
**Evidence:** [reports/tables/SYNTH_regime_breakdown.csv](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_regime_breakdown.csv).

---

### Q14. Does shrinking the execution horizon to 60 minutes break the adaptive policy?
**Answer:** No, it stays positive vs TWAP and VWAP across all three impact exponents tested ($\alpha \in \{0.35, 0.50, 0.65\}$), though its margin compresses sharply to `-19.36 bps` vs TWAP and `-19.17 bps` vs VWAP at $\alpha = 0.65$.  
**Evidence:** [reports/tables/SYNTH_sensitivity_grid.csv](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_sensitivity_grid.csv).

---

### Q15. What happens when real NSE data is later plugged in?
**Answer:** `src/data_fetch.py` (Upstox v2, Angel One SmartAPI, offline CSV/Parquet) and `config/config.yaml` (`data_mode`) are ready. Once $\ge 60$ real trading days per stock are loaded, switching `data_mode` to `REAL-FULL` and running `run_all.py` automatically re-audits, re-calibrates, re-runs Monte Carlo, and tags every artifact `[REAL-FULL]`.  
**Evidence:** [src/data_fetch.py](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/src/data_fetch.py), [docs/claims_policy.md](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/docs/claims_policy.md).
