# Stage 4 Report — Sensitivity Grid & Break-Even Analysis

**Mode Tag:** `SYNTH`  
**Timestamp:** 2026-12-15  
**Status:** Complete

---

## 1. What Ran
Executed [src/stage4_sensitivity.py](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/src/stage4_sensitivity.py) over 47 parameter cells spanning all 8 requested axes across 15 held-out paired paths (`RELIANCE`, 1% ADV scaled proportionally to horizon):
1. Temporary impact coefficient $\eta \in \{0.25, 0.50, 0.75, 1.00\}$
2. Temporary impact exponent $\alpha \in \{0.35, 0.50, 0.65\}$
3. Permanent impact fraction $\gamma \in \{0.05, 0.10, 0.15, 0.20\}$
4. Spread $\in \{2.0, 5.0, 8.0, 12.0\}\text{ bps}$
5. Depth multiplier $\in \{0.02, 0.05, 0.10, 0.20\}$
6. Statutory transaction cost $\in \{1.0, 2.4653, 5.0\}\text{ bps}$
7. Max participation rate $\in \{0.10, 0.20, 0.30\}$
8. Execution horizon $\in \{375, 60\}\text{ minutes}$

---

## 2. Key Findings
- **Grid Win Share:** `LiquidityAdaptivePolicy` beats `TWAPPolicy` in **47 / 47 (100.0%)** cells and beats `VWAPPolicy` in **47 / 47 (100.0%)** cells.
- **Range of IS Advantage:**
  - vs TWAP: `-19.36 bps` (at $\alpha=0.65$, 60-min horizon) to `-355.90 bps` (at $\eta=1.00, \gamma=0.20$, 375-min horizon).
  - vs VWAP: `-15.00 bps` (at spread `2.0 bps`) to `-312.28 bps` (at $\eta=1.00, \gamma=0.20$).
- **Near-Break-Even / Sensitivity Insights:**
  - Advantage shrinks sharply toward break-even when spreads tighten (`2.0 bps`: `-15.00 bps` vs VWAP) or execution horizons compress (`60 min` + $\alpha=0.65$: `-19.17 bps` vs VWAP).
  - Depth multiplier in `[0.02..0.10]` is non-binding under $\theta = 0.40$ queue absorption and only alters adaptive IS at `0.20`.
  - Transaction costs are additive post-trade in `net_execution_cost_bps`, leaving pre-cost IS invariant across `[1.0, 2.4653, 5.0] bps`.

---

## 3. Outputs
- [reports/tables/SYNTH_sensitivity_grid.csv](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_sensitivity_grid.csv)
- [reports/tables/SYNTH_sensitivity_summary.json](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_sensitivity_summary.json)
- [reports/figures/10_SYNTH_sensitivity_heatmap.png](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/figures/10_SYNTH_sensitivity_heatmap.png) (300 DPI)
