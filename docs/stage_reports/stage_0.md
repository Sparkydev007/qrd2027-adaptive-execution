# Stage 0 Report — Data Inventory and Mode Decision

**Mode Tag:** `SYNTH`  
**Timestamp:** 2026-12-14  
**Status:** Complete (No stop condition triggered)

---

## 1. What Ran
1. Inspected all files in `data/raw/` and `data/processed/`.
2. Installed the user-provided generative core in [src/synth_data.py](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/src/synth_data.py) and appended the `synthetic_data` configuration section to [config/config.yaml](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/config/config.yaml).
3. Generated the 120-day `SYNTH` dataset (`seed=42`, `2026-06-24` to `2026-12-08`, `375` bars/day `09:15–15:29 IST`, `Asia/Kolkata`) via:
   ```bash
   python -m src.synth_data --config config/config.yaml --out data/raw
   ```
4. Processed `SYNTH_RELIANCE_1min.csv`, `SYNTH_HDFCBANK_1min.csv`, and `SYNTH_TCS_1min.csv` into Parquet archives under `data/processed/` via `src/data_loader.process_ohlcv_pipeline` and `src/features.compute_volume_imbalance_proxy`.
5. Authored [docs/claims_policy.md](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/docs/claims_policy.md) encoding the mandatory Title Rule.

---

## 2. Dataset Inventory (`data/raw` and `data/processed`)

| File Path | Source | Rows | Stocks | Date Range | Timezone | Mode Tag |
|---|---|---|---|---|---|---|
| `data/raw/SYNTH_RELIANCE_1min.csv` | `src/synth_data.py` (seed=42) | 45,000 | RELIANCE | 2026-06-24 to 2026-12-08 (120 days) | `Asia/Kolkata` | `SYNTH` |
| `data/raw/SYNTH_HDFCBANK_1min.csv` | `src/synth_data.py` (seed=42) | 45,000 | HDFCBANK | 2026-06-24 to 2026-12-08 (120 days) | `Asia/Kolkata` | `SYNTH` |
| `data/raw/SYNTH_TCS_1min.csv` | `src/synth_data.py` (seed=42) | 45,000 | TCS | 2026-06-24 to 2026-12-08 (120 days) | `Asia/Kolkata` | `SYNTH` |
| `data/raw/SYNTH_latent_daily.csv` | `src/synth_data.py` diagnostics | 120 | RELIANCE, HDFCBANK, TCS | 2026-06-24 to 2026-12-08 | N/A (daily) | `SYNTH` |
| `data/raw/SYNTH_latent_jumps.csv` | `src/synth_data.py` diagnostics | 39 | RELIANCE, HDFCBANK, TCS | 2026-06-24 to 2026-12-08 | `Asia/Kolkata` | `SYNTH` |
| `data/raw/sample_RELIANCE_1min.csv` | Legacy Day 1/2 synthetic sample | 7,500 | RELIANCE | 2024-01-01 to 2024-01-26 (20 days) | `Asia/Kolkata` | `SYNTH` |
| `data/raw/sample_HDFCBANK_1min.csv` | Legacy Day 1/2 synthetic sample | 7,500 | HDFCBANK | 2024-01-01 to 2024-01-26 (20 days) | `Asia/Kolkata` | `SYNTH` |
| `data/raw/sample_TCS_1min.csv` | Legacy Day 1/2 synthetic sample | 7,500 | TCS | 2024-01-01 to 2024-01-26 (20 days) | `Asia/Kolkata` | `SYNTH` |
| `data/processed/SYNTH_RELIANCE_1min.parquet` | Processed from `SYNTH_RELIANCE_1min.csv` | 45,000 | RELIANCE | 2026-06-24 to 2026-12-08 | `Asia/Kolkata` | `SYNTH` |
| `data/processed/SYNTH_HDFCBANK_1min.parquet` | Processed from `SYNTH_HDFCBANK_1min.csv` | 45,000 | HDFCBANK | 2026-06-24 to 2026-12-08 | `Asia/Kolkata` | `SYNTH` |
| `data/processed/SYNTH_TCS_1min.parquet` | Processed from `SYNTH_TCS_1min.csv` | 45,000 | TCS | 2026-06-24 to 2026-12-08 | `Asia/Kolkata` | `SYNTH` |
| `data/processed/RELIANCE_1min.parquet` | Processed from legacy 20-day sample | 7,500 | RELIANCE | 2024-01-01 to 2024-01-26 | `Asia/Kolkata` | `SYNTH` |
| `data/processed/HDFCBANK_1min.parquet` | Processed from legacy 20-day sample | 7,500 | HDFCBANK | 2024-01-01 to 2024-01-26 | `Asia/Kolkata` | `SYNTH` |
| `data/processed/TCS_1min.parquet` | Processed from legacy 20-day sample | 7,500 | TCS | 2024-01-01 to 2024-01-26 | `Asia/Kolkata` | `SYNTH` |

---

## 3. Mode Decision & Flags

- **Real Trading Days Available:** **0** per stock (`RELIANCE: 0`, `HDFCBANK: 0`, `TCS: 0`). No real NSE CSVs or broker credentials were present.
- **Mode Selected:** **`data_mode = SYNTH`** in [config/config.yaml](file:///c:/Users/Prathmesh%20Bunde/qrd2027_adaptive_execution/config/config.yaml).
- **Title Rule Triggered:** Because `data_mode != REAL-FULL`, all titles, abstracts, posters, and reports must describe the study as a **"simulation framework with illustrative parameters"** and must **not** claim calibration to Indian equity markets.
- **Note on Latent Diagnostics:** `SYNTH_latent_daily.csv` and `SYNTH_latent_jumps.csv` are ground-truth diagnostics only; execution policies never read them.
