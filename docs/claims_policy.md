# Claims & Title Policy (Stage 0.4)

**Project:** `qrd2027-adaptive-execution`  
**Active `data_mode`:** **`SYNTH`** (0 real trading days per stock; 120 synthetic trading days per stock via `src/synth_data.py`)

---

## 1. Mandatory Title Rule

- **If `data_mode == "REAL-FULL"` ($\ge 60$ real NSE trading days per stock):**  
  The title and abstract are permitted to state: *"...calibrated to Indian equity market data"*.
- **Otherwise (`data_mode == "SYNTH"` or `"REAL-3DAY"`):**  
  The title, abstract, poster, and README **MUST** describe the study as a **"simulation framework with illustrative parameters"** and **MUST NOT** claim empirical calibration to Indian equity markets.

### Active Approved Title (`data_mode = SYNTH`)
> **Liquidity-Adaptive Optimal Execution: A Microstructure-Aware Simulation Framework with Illustrative Parameters**

---

## 2. Mode Tagging Rules

1. Every dataset, table, figure, and report must carry an explicit mode tag: `REAL-3DAY`, `SYNTH`, or `REAL-FULL` (legacy Day 1/2 artifacts tagged `SYNTHETIC`).
2. Modes must **never** be mixed within the same table or chart without explicit separation and labeling.
3. All results documents must state explicitly:
   - The study is **simulation-based**.
   - 1-minute OHLCV bars are **not** Level-2/Level-3 order-book data.
   - No live-trading profitability or return-prediction claims are made.
4. Negative, mixed, and non-significant results (where the adaptive policy underperforms or fails to reject the null) must be reported with equal prominence.
