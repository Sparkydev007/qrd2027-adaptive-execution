# Stage 1 Report — Audit and Calibration

**Mode Tag:** `SYNTH`  
**Timestamp:** 2026-12-14  
**Status:** Complete (No corruption detected; no stop condition triggered)

---

## 1. What Ran
Executed [src/stage1_audit_calibration.py](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/src/stage1_audit_calibration.py):
1. Ran the 14-point microstructure data audit on all 3 main 120-day `SYNTH_*` CSVs and all 3 legacy 20-day `sample_*` CSVs without silently dropping or repairing records.
2. Calibrated per-stock empirical summary statistics (ADV, median daily volume, intraday 30-minute & 1-minute volume profiles, annualized realized volatility percentiles, regime thresholds) alongside explicitly marked simulation assumptions.
3. Computed buy-side and sell-side statutory transaction cost schedules programmatically.

---

## 2. Outputs Generated
- [reports/tables/SYNTH_data_audit_summary.csv](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_data_audit_summary.csv)
- Per-stock audit reports: `SYNTH_{RELIANCE,HDFCBANK,TCS}_data_audit_report.{json,_checks.csv}`
- [reports/tables/SYNTH_calibration_summary.csv](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/reports/tables/SYNTH_calibration_summary.csv)
- Per-stock calibration reports: `SYNTH_{RELIANCE,HDFCBANK,TCS}_calibration_report.json`

---

## 3. Audit Flags
- **Main 120-day `SYNTH` datasets (`RELIANCE`, `HDFCBANK`, `TCS`):** **14/14 checks PASSED** across all three stocks (0 OHLC violations, 0 duplicates, 0 non-monotonic timestamps, 0 missing candles, 0 corruption). Zero flags.
- **Legacy 20-day `sample_*` datasets:** **13/14 passed**; flagged exclusively on `insufficient_trading_history` (`20` unique days vs. `120` required).

---

## 4. Per-Stock Calibration Summary (`SYNTH` Mode)

### Estimated Statistics (from 120-day `SYNTH` 1-min OHLCV)
| Stock | Days | Date Range | Est. Mean ADV (Shares) | Est. Median Daily Vol | Est. Turnover (Cr INR) | Est. Mean Ann. Vol | Calm Max ($p_{40}$) | Stressed Min ($p_{80}$) |
|---|---|---|---|---|---|---|---|---|
| `RELIANCE` | 120 | 2026-06-24 to 2026-12-08 | 5,738,627 | 5,378,183 | 920.18 | 18.08% | 12.58% | 24.48% |
| `HDFCBANK` | 120 | 2026-06-24 to 2026-12-08 | 4,687,134 | 4,369,116 | 445.36 | 16.38% | 11.39% | 21.32% |
| `TCS` | 120 | 2026-06-24 to 2026-12-08 | 2,117,245 | 2,030,942 | 658.91 | 19.51% | 13.42% | 26.17% |

### Explicitly Marked Simulation Assumptions (NOT Empirical L2 Estimates)
- Baseline spread assumption: `5.0 bps` (`fixed_bps`)
- Top-of-book depth assumption: `0.05` (`volume_multiple` of 1-min bar volume)
- Temporary impact assumption: $\alpha = 0.50$, $\eta = 0.50$
- Permanent impact assumption: $\gamma = 0.10$
- Programmatic transaction cost assumptions:
  - Buy-side intraday: **2.4653 bps** (`1.50 + 0.325 + 0.01 + 0.3303 GST + 0.30 stamp duty`)
  - Sell-side intraday: **4.6653 bps** (`1.50 + 0.325 + 0.01 + 0.3303 GST + 2.50 STT`)
  - Round-turn intraday: **7.1306 bps**

### Real-vs-Synthetic Comparison (Stage 1.4)
- **Not applicable:** No `REAL-3DAY` or `REAL-FULL` dataset is present in `data/raw/`. All results remain strictly under `data_mode = SYNTH`.
