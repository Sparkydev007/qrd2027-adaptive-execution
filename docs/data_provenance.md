# Data & Artifact Provenance Table (Gate 0)

Complete inventory of every dataset in `data/` and every table and figure in `reports/`.

| Artifact Type | Path | Real / Synthetic | Source | Date Range | Stocks | Rows |
|---|---|---|---|---|---|---|
| dataset | `data/processed/HDFCBANK_1min.parquet` | **SYNTHETIC** | Synthetic Poisson+GBM generator (seed=42) | 2024-01-01 to 2024-01-26 | HDFCBANK | 7500 |
| dataset | `data/processed/RELIANCE_1min.parquet` | **SYNTHETIC** | Synthetic Poisson+GBM generator (seed=42) | 2024-01-01 to 2024-01-26 | RELIANCE | 7500 |
| dataset | `data/processed/TCS_1min.parquet` | **SYNTHETIC** | Synthetic Poisson+GBM generator (seed=42) | 2024-01-01 to 2024-01-26 | TCS | 7500 |
| dataset | `data/raw/sample_HDFCBANK_1min.csv` | **SYNTHETIC** | Synthetic Poisson+GBM generator (seed=42) | 2024-01-01 to 2024-01-26 | HDFCBANK | 7500 |
| dataset | `data/raw/sample_RELIANCE_1min.csv` | **SYNTHETIC** | Synthetic Poisson+GBM generator (seed=42) | 2024-01-01 to 2024-01-26 | RELIANCE | 7500 |
| dataset | `data/raw/sample_TCS_1min.csv` | **SYNTHETIC** | Synthetic Poisson+GBM generator (seed=42) | 2024-01-01 to 2024-01-26 | TCS | 7500 |
| table | `reports/tables/SYNTHETIC_calibration_report.json` | **SYNTHETIC** | Derived from synthetic 20-day sample CSVs | 2024-01-01 to 2024-01-26 | RELIANCE | 1 |
| table | `reports/tables/SYNTHETIC_data_audit_report.json` | **SYNTHETIC** | Derived from synthetic 20-day sample CSVs | 2024-01-01 to 2024-01-26 | RELIANCE | 14 |
| table | `reports/tables/SYNTHETIC_data_audit_report_checks.csv` | **SYNTHETIC** | Derived from synthetic 20-day sample CSVs | 2024-01-01 to 2024-01-26 | RELIANCE | 14 |
| table | `reports/tables/SYNTHETIC_HDFCBANK_calibration_report.json` | **SYNTHETIC** | Derived from synthetic 20-day sample CSVs | 2024-01-01 to 2024-01-26 | HDFCBANK | 1 |
| table | `reports/tables/SYNTHETIC_policy_comparison_summary.csv` | **SYNTHETIC** | Derived from synthetic 20-day sample CSVs | 2024-01-01 to 2024-01-26 | RELIANCE, HDFCBANK, TCS | 45 |
| table | `reports/tables/SYNTHETIC_policy_comparison_summary.json` | **SYNTHETIC** | Derived from synthetic 20-day sample CSVs | 2024-01-01 to 2024-01-26 | RELIANCE, HDFCBANK, TCS | 45 |
| table | `reports/tables/SYNTHETIC_RELIANCE_calibration_report.json` | **SYNTHETIC** | Derived from synthetic 20-day sample CSVs | 2024-01-01 to 2024-01-26 | RELIANCE | 1 |
| table | `reports/tables/SYNTHETIC_simulation_configuration_report.json` | **SYNTHETIC** | Derived from synthetic 20-day sample CSVs | 2024-01-01 to 2024-01-26 | RELIANCE, HDFCBANK, TCS | 1 |
| table | `reports/tables/SYNTHETIC_simulation_results.csv` | **SYNTHETIC** | Derived from synthetic 20-day sample CSVs | 2024-01-01 to 2024-01-26 | HDFCBANK, RELIANCE, TCS | 45 |
| table | `reports/tables/SYNTHETIC_simulation_results.parquet` | **SYNTHETIC** | Derived from synthetic 20-day sample CSVs | 2024-01-01 to 2024-01-26 | HDFCBANK, RELIANCE, TCS | 45 |
| table | `reports/tables/SYNTHETIC_TCS_calibration_report.json` | **SYNTHETIC** | Derived from synthetic 20-day sample CSVs | 2024-01-01 to 2024-01-26 | TCS | 1 |
| figure | `reports/figures/01_SYNTHETIC_closing_prices.png` | **SYNTHETIC** | Rendered from synthetic 20-day sample data (title tagged [SYNTHETIC]) | 2024-01-01 to 2024-01-26 | RELIANCE | N/A (300 DPI PNG) |
| figure | `reports/figures/02_SYNTHETIC_daily_volume.png` | **SYNTHETIC** | Rendered from synthetic 20-day sample data (title tagged [SYNTHETIC]) | 2024-01-01 to 2024-01-26 | RELIANCE | N/A (300 DPI PNG) |
| figure | `reports/figures/03_SYNTHETIC_intraday_volume_profile.png` | **SYNTHETIC** | Rendered from synthetic 20-day sample data (title tagged [SYNTHETIC]) | 2024-01-01 to 2024-01-26 | RELIANCE | N/A (300 DPI PNG) |
| figure | `reports/figures/04_SYNTHETIC_rolling_volatility.png` | **SYNTHETIC** | Rendered from synthetic 20-day sample data (title tagged [SYNTHETIC]) | 2024-01-01 to 2024-01-26 | RELIANCE | N/A (300 DPI PNG) |
| figure | `reports/figures/05_SYNTHETIC_volatility_regimes.png` | **SYNTHETIC** | Rendered from synthetic 20-day sample data (title tagged [SYNTHETIC]) | 2024-01-01 to 2024-01-26 | RELIANCE | N/A (300 DPI PNG) |
| figure | `reports/figures/06_SYNTHETIC_policy_performance_is.png` | **SYNTHETIC** | Rendered from synthetic 20-day sample data (title tagged [SYNTHETIC]) | 2024-01-01 to 2024-01-26 | RELIANCE, HDFCBANK, TCS | N/A (300 DPI PNG) |
| figure | `reports/figures/07_SYNTHETIC_market_impact_breakdown.png` | **SYNTHETIC** | Rendered from synthetic 20-day sample data (title tagged [SYNTHETIC]) | 2024-01-01 to 2024-01-26 | RELIANCE, HDFCBANK, TCS | N/A (300 DPI PNG) |
| figure | `reports/figures/08_SYNTHETIC_inventory_trajectories.png` | **SYNTHETIC** | Rendered from synthetic 20-day sample data (title tagged [SYNTHETIC]) | 2024-01-01 to 2024-01-26 | RELIANCE, HDFCBANK, TCS | N/A (300 DPI PNG) |
| figure | `reports/figures/09_SYNTHETIC_regime_performance.png` | **SYNTHETIC** | Rendered from synthetic 20-day sample data (title tagged [SYNTHETIC]) | 2024-01-01 to 2024-01-26 | RELIANCE, HDFCBANK, TCS | N/A (300 DPI PNG) |
