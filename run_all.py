"""End-to-end deterministic reproduction pipeline (Stage 8.1).

Reproduces every Stage 0-7 artifact from config/config.yaml and pinned random seed:
  Stage 0: Synthetic 120-day dataset generation & Parquet processing
  Stage 1: 14-point audit & per-stock causal calibration
  Stage 2: 4,500-path Monte Carlo simulation with CRN and bootstrap CIs
  Stage 3: Anti-circularity validation (OOS split, +/-50% misspecification, negative control)
  Stage 4: Multi-parameter sensitivity grid & 300 DPI heatmaps
  Stage 5: Holm-corrected hypothesis tests & regime breakdown
  Stage 6: 300 DPI poster figures & CSV/LaTeX results tables
  Stage 7: Abstract word-count check & A0 portrait poster PDF build
"""

from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

from src.config import get_config
from src.data_loader import process_ohlcv_pipeline, save_processed_data
from src.features import compute_volume_imbalance_proxy
from src.provenance import save_provenance_outputs
from src.stage1_audit_calibration import run_stage1
from src.stage2_monte_carlo import run_monte_carlo
from src.stage3_validation import run_stage3_validation
from src.stage4_sensitivity import run_stage4_sensitivity
from src.stage5_hypothesis_regimes import run_stage5_hypothesis_and_regimes
from src.stage6_poster_assets import run_stage6_poster_assets
from src.stage7_poster_pdf import build_a0_poster
from src.synth_data import generate, load_config as load_synth_cfg, write_outputs

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def run_all() -> None:
    cfg = get_config(reload=True)
    mode = cfg.data.data_mode
    logger.info("=== Starting Full Reproducible Pipeline (data_mode=%s, seed=%d) ===", mode, cfg.simulation.random_seed)

    # Stage 0: Generate and process SYNTH data when data_mode == SYNTH
    if mode == "SYNTH":
        scfg = load_synth_cfg("config/config.yaml")
        res = generate(scfg, seed=int(scfg["seed"]))
        write_outputs(res, "data/raw", float(scfg["session"]["tick_size"]))
        for ticker in ["RELIANCE", "HDFCBANK", "TCS"]:
            df = process_ohlcv_pipeline(f"data/raw/SYNTH_{ticker}_1min.csv", config=cfg)
            df["volume_imbalance"] = compute_volume_imbalance_proxy(df)
            save_processed_data(df, f"data/processed/SYNTH_{ticker}_1min.parquet")

    # Stage 1: Audit and calibration
    s1 = run_stage1()
    if s1["corruption_detected"]:
        raise RuntimeError("Stage 1 detected critical data corruption. Aborting pipeline.")

    # Stage 2: Monte Carlo
    run_monte_carlo(cfg=cfg, save_outputs=True)

    # Stage 3: Anti-circularity and misspecification
    run_stage3_validation(cfg=cfg)

    # Stage 4: Sensitivity grids and heatmaps
    run_stage4_sensitivity(cfg=cfg)

    # Stage 5: Hypothesis tests and regime breakdown
    run_stage5_hypothesis_and_regimes(cfg=cfg)

    # Stage 6: Poster assets
    run_stage6_poster_assets(cfg=cfg)

    # Stage 7: Abstract check & A0 Poster PDF
    rc = subprocess.call([sys.executable, "scripts/check_abstract_words.py", "--path", "docs/abstract.md"])
    if rc != 0:
        raise RuntimeError("Abstract word count check failed.")
    build_a0_poster(cfg=cfg)

    # Stage 8: Refresh data provenance inventory
    save_provenance_outputs()
    logger.info("=== Full Pipeline Completed Successfully ===")


if __name__ == "__main__":
    run_all()
