"""Stage 1 runner: 14-point audit and per-stock calibration (mode-tagged).

Runs the 14-point audit across all raw OHLCV datasets without silently dropping
or repairing records, checks for critical corruption, and produces per-stock
calibration summaries distinguishing estimated statistics from simulation assumptions.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, List

import pandas as pd

from src.calibration import generate_calibration_summary, save_calibration_report
from src.config import get_config
from src.data_audit import run_comprehensive_audit, save_audit_report

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

CORRUPTION_CHECKS = {
    "missing_required_columns",
    "duplicate_timestamps",
    "non_monotonic_timestamps",
    "zero_or_negative_prices",
    "negative_or_zero_volume",
    "high_less_than_low",
    "open_close_outside_high_low",
}


def run_stage1() -> Dict[str, object]:
    cfg = get_config(reload=True)
    mode_tag = cfg.data.data_mode
    tables_dir = Path("reports/tables")
    tables_dir.mkdir(parents=True, exist_ok=True)

    main_stocks = ["RELIANCE", "HDFCBANK", "TCS"]
    datasets = [(ticker, Path(f"data/raw/SYNTH_{ticker}_1min.csv"), "MAIN_SYNTH") for ticker in main_stocks]
    for ticker in main_stocks:
        sample_p = Path(f"data/raw/sample_{ticker}_1min.csv")
        if sample_p.exists():
            datasets.append((ticker, sample_p, "LEGACY_SAMPLE_SYNTH"))

    audit_rows: List[Dict[str, object]] = []
    corruption_detected = False

    for ticker, raw_path, role in datasets:
        df_raw = pd.read_csv(raw_path)
        report = run_comprehensive_audit(df_raw, file_path=str(raw_path), config=cfg)

        prefix = f"{mode_tag}_{ticker}_data_audit_report" if role == "MAIN_SYNTH" else f"SYNTHETIC_SAMPLE_{ticker}_data_audit_report"
        save_audit_report(report, output_dir=tables_dir, filename_prefix=prefix)

        for chk in report.checks:
            audit_rows.append({
                "mode_tag": mode_tag,
                "dataset_role": role,
                "ticker": ticker,
                "file_path": raw_path.as_posix(),
                "check_name": chk.check_name,
                "passed": chk.passed,
                "issue_count": chk.issue_count,
                "details": json.dumps(chk.details, default=str),
            })
            if role == "MAIN_SYNTH" and not chk.passed and chk.check_name in CORRUPTION_CHECKS:
                corruption_detected = True
                logger.error("CRITICAL CORRUPTION in %s: %s (%s)", raw_path, chk.check_name, chk.details)

    audit_df = pd.DataFrame(audit_rows)
    audit_df.to_csv(tables_dir / f"{mode_tag}_data_audit_summary.csv", index=False)

    # Calibrate on main processed 120-day datasets
    calib_rows: List[Dict[str, object]] = []
    for ticker in main_stocks:
        proc_path = Path(f"data/processed/SYNTH_{ticker}_1min.parquet")
        df_proc = pd.read_parquet(proc_path)
        calib = generate_calibration_summary(df_proc, ticker=ticker, config=cfg)
        save_calibration_report(
            calib,
            output_dir=tables_dir,
            filename_prefix=f"{mode_tag}_{ticker}_calibration_report",
            format_type="json",
        )
        tc = calib.simulation_assumptions.transaction_cost_schedule
        calib_rows.append({
            "mode_tag": mode_tag,
            "ticker": ticker,
            "trading_days": calib.total_trading_days,
            "date_start": calib.sample_start_date,
            "date_end": calib.sample_end_date,
            "est_adv_shares": round(calib.average_daily_volume, 2),
            "est_median_daily_vol": round(calib.median_daily_volume, 2),
            "est_daily_turnover_cr": round(calib.average_daily_turnover_inr / 1e7, 2),
            "est_mean_ann_vol": round(calib.volatility.mean_realised_vol, 4),
            "est_calm_max_vol_p40": round(calib.volatility.regime_threshold_calm_max, 4),
            "est_stressed_min_vol_p80": round(calib.volatility.regime_threshold_stressed_min, 4),
            "assumed_spread_bps": calib.simulation_assumptions.assumed_baseline_spread_bps,
            "assumed_depth_mult": calib.simulation_assumptions.assumed_depth_multiplier,
            "assumed_temp_exp_alpha": calib.simulation_assumptions.assumed_temporary_impact_exponent,
            "assumed_temp_eta": calib.simulation_assumptions.assumed_temporary_impact_eta,
            "assumed_perm_gamma": calib.simulation_assumptions.assumed_permanent_impact_fraction_gamma,
            "assumed_tx_buy_bps": tc["buy_side_total_bps"],
            "assumed_tx_sell_bps": tc["sell_side_total_bps"],
            "assumed_tx_round_turn_bps": tc["round_turn_total_bps"],
        })

    calib_df = pd.DataFrame(calib_rows)
    calib_df.to_csv(tables_dir / f"{mode_tag}_calibration_summary.csv", index=False)

    return {
        "corruption_detected": corruption_detected,
        "audit_flags": audit_df[~audit_df["passed"]].to_dict(orient="records"),
        "calibration_summary": calib_rows,
    }


if __name__ == "__main__":
    out = run_stage1()
    print("Corruption detected:", out["corruption_detected"])
    print("Audit flags:", json.dumps(out["audit_flags"], indent=2))
    print("Calibration summary:", json.dumps(out["calibration_summary"], indent=2))
