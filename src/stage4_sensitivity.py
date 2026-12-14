"""Stage 4: Multi-parameter sensitivity grids and heatmaps (mode-tagged).

Grids over:
1. Temporary impact coefficient (eta)
2. Temporary impact exponent (alpha)
3. Permanent impact fraction (gamma)
4. Bid-ask spread (bps)
5. Top-of-book depth multiplier
6. Transaction costs (bps)
7. Max participation rate
8. Execution horizon (375 and 60 minutes)

Computes adaptive minus TWAP and adaptive minus VWAP implementation shortfall,
share of grid cells where adaptive wins, and exports 300 DPI heatmaps.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, List, Optional

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.backtester import ExecutionBacktester
from src.config import AppConfig, get_config
from src.evaluation import evaluate_trajectory
from src.execution_policies import LiquidityAdaptivePolicy, TWAPPolicy, VWAPPolicy
from src.order_book import LimitOrderBookSimulator
from src.stage2_monte_carlo import prepare_causal_session_slices
from src.visualisation import _format_labeled_title, set_publication_style

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def _run_grid_cell(
    slices: List[Dict[str, object]],
    ticker: str,
    seeds: List[int],
    eta: float,
    alpha: float,
    gamma: float,
    spread_bps: float,
    depth_mult: float,
    tx_bps: float,
    max_part: float,
    horizon: int,
) -> Dict[str, float]:
    """Run paired TWAP, VWAP, Adaptive across given slices and parameters."""
    sim = LimitOrderBookSimulator(
        baseline_spread_bps=spread_bps,
        depth_multiplier=depth_mult,
        temp_impact_alpha=alpha,
        temp_impact_eta=eta,
        perm_impact_gamma=gamma,
        transaction_cost_bps=tx_bps,
        random_seed=seeds[0],
    )
    bt = ExecutionBacktester(sim, max_participation=max_part)

    is_twap, is_vwap, is_adap = [], [], []
    for sl, seed in zip(slices, seeds):
        full_df = sl["session_df"]
        sess_df = full_df.iloc[:horizon].reset_index(drop=True)
        adv = float(sl["causal_adv"])
        # Scale order size proportionally for 60-min vs 375-min horizon (1% of window/day volume)
        q0 = adv * 0.01 * (horizon / 375.0)
        raw_vp = np.asarray(sl["causal_volume_profile"][:horizon], dtype=float)
        vp = (raw_vp / raw_vp.sum()).tolist()

        pols = {
            "TWAP": TWAPPolicy(q0, horizon),
            "VWAP": VWAPPolicy(q0, horizon, vp),
            "Adaptive": LiquidityAdaptivePolicy(
                q0, horizon, vp, max_participation=max_part, baseline_spread_bps=5.0
            ),
        }
        res = {}
        for pname, pol in pols.items():
            traj = bt.run_session(sess_df, pol, ticker=ticker, seed=seed)
            res[pname] = evaluate_trajectory(traj).implementation_shortfall_bps

        is_twap.append(res["TWAP"])
        is_vwap.append(res["VWAP"])
        is_adap.append(res["Adaptive"])

    m_twap = float(np.mean(is_twap))
    m_vwap = float(np.mean(is_vwap))
    m_adap = float(np.mean(is_adap))
    return {
        "twap_is_bps": m_twap,
        "vwap_is_bps": m_vwap,
        "adaptive_is_bps": m_adap,
        "adaptive_minus_twap_bps": m_adap - m_twap,
        "adaptive_minus_vwap_bps": m_adap - m_vwap,
    }


def run_stage4_sensitivity(cfg: Optional[AppConfig] = None) -> Dict[str, object]:
    config = cfg or get_config(reload=True)
    mode_tag = config.data.data_mode
    master_seed = int(config.simulation.random_seed)
    calm_pct = config.simulation.regime_definitions["calm"].volatility_percentile_max or 40.0
    stressed_pct = config.simulation.regime_definitions["stressed"].volatility_percentile_min or 80.0
    default_tx = config.calibration.transaction_costs.buy_side_intraday_bps

    df_rel = pd.read_parquet("data/processed/SYNTH_RELIANCE_1min.parquet")
    all_slices = prepare_causal_session_slices(df_rel, burn_in_days=20, calm_pct=calm_pct, stressed_pct=stressed_pct)
    # Use 15 evenly spaced held-out slices across regimes for clean, fast sensitivity grids
    eval_slices = all_slices[50::3][:15]
    seeds = [master_seed + 2000 + i for i in range(len(eval_slices))]

    rows: List[Dict[str, object]] = []

    # Grid 1: temp_eta x perm_gamma
    for eta in [0.25, 0.50, 0.75, 1.00]:
        for gamma in [0.05, 0.10, 0.15, 0.20]:
            res = _run_grid_cell(eval_slices, "RELIANCE", seeds, eta, 0.50, gamma, 5.0, 0.05, default_tx, 0.20, 375)
            rows.append({
                "mode_tag": mode_tag, "grid": "eta_vs_gamma",
                "eta": eta, "alpha": 0.50, "gamma": gamma, "spread_bps": 5.0,
                "depth_mult": 0.05, "tx_bps": default_tx, "max_part": 0.20, "horizon": 375,
                **res,
            })

    # Grid 2: spread_bps x depth_multiplier
    for spr in [2.0, 5.0, 8.0, 12.0]:
        for dep in [0.02, 0.05, 0.10, 0.20]:
            res = _run_grid_cell(eval_slices, "RELIANCE", seeds, 0.50, 0.50, 0.10, spr, dep, default_tx, 0.20, 375)
            rows.append({
                "mode_tag": mode_tag, "grid": "spread_vs_depth",
                "eta": 0.50, "alpha": 0.50, "gamma": 0.10, "spread_bps": spr,
                "depth_mult": dep, "tx_bps": default_tx, "max_part": 0.20, "horizon": 375,
                **res,
            })

    # Grid 3: impact_exponent (alpha) x horizon (375 and 60 min)
    for alpha in [0.35, 0.50, 0.65]:
        for hor in [375, 60]:
            res = _run_grid_cell(eval_slices, "RELIANCE", seeds, 0.50, alpha, 0.10, 5.0, 0.05, default_tx, 0.20, hor)
            rows.append({
                "mode_tag": mode_tag, "grid": "alpha_vs_horizon",
                "eta": 0.50, "alpha": alpha, "gamma": 0.10, "spread_bps": 5.0,
                "depth_mult": 0.05, "tx_bps": default_tx, "max_part": 0.20, "horizon": hor,
                **res,
            })

    # Grid 4: max_participation_rate x transaction_cost_bps
    for mp in [0.10, 0.20, 0.30]:
        for tx in [1.0, default_tx, 5.0]:
            res = _run_grid_cell(eval_slices, "RELIANCE", seeds, 0.50, 0.50, 0.10, 5.0, 0.05, tx, mp, 375)
            rows.append({
                "mode_tag": mode_tag, "grid": "participation_vs_txcost",
                "eta": 0.50, "alpha": 0.50, "gamma": 0.10, "spread_bps": 5.0,
                "depth_mult": 0.05, "tx_bps": tx, "max_part": mp, "horizon": 375,
                **res,
            })

    grid_df = pd.DataFrame(rows)
    tables_dir = Path("reports/tables")
    figures_dir = Path("reports/figures")
    tables_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)
    grid_df.to_csv(tables_dir / f"{mode_tag}_sensitivity_grid.csv", index=False)

    win_share_twap = float((grid_df["adaptive_minus_twap_bps"] < 0).mean())
    win_share_vwap = float((grid_df["adaptive_minus_vwap_bps"] < 0).mean())

    # Plot 2x2 sensitivity heatmaps (Adaptive - TWAP and Adaptive - VWAP)
    set_publication_style()
    fig, axes = plt.subplots(2, 2, figsize=(13, 9.5), dpi=300)

    def _draw_heatmap(ax, piv: pd.DataFrame, title: str, xlabel: str, ylabel: str):
        vals = piv.to_numpy(dtype=float)
        vmax = max(5.0, float(np.max(np.abs(vals))))
        im = ax.imshow(vals, cmap="RdYlGn_r", vmin=-vmax, vmax=vmax, aspect="auto")
        ax.set_xticks(np.arange(len(piv.columns)))
        ax.set_xticklabels([str(c) for c in piv.columns])
        ax.set_yticks(np.arange(len(piv.index)))
        ax.set_yticklabels([str(i) for i in piv.index])
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.set_title(title, fontsize=10, fontweight="bold")
        for r in range(vals.shape[0]):
            for c in range(vals.shape[1]):
                ax.text(c, r, f"{vals[r, c]:+.1f}", ha="center", va="center", color="black", fontsize=8)
        fig.colorbar(im, ax=ax, shrink=0.85, label="Δ IS (bps)")

    g1 = grid_df[grid_df["grid"] == "eta_vs_gamma"]
    _draw_heatmap(
        axes[0, 0],
        g1.pivot(index="eta", columns="gamma", values="adaptive_minus_twap_bps"),
        "Adaptive − TWAP: Impact (η vs γ)",
        "Permanent Impact γ",
        "Temporary Impact η",
    )
    _draw_heatmap(
        axes[0, 1],
        g1.pivot(index="eta", columns="gamma", values="adaptive_minus_vwap_bps"),
        "Adaptive − VWAP: Impact (η vs γ)",
        "Permanent Impact γ",
        "Temporary Impact η",
    )

    g2 = grid_df[grid_df["grid"] == "spread_vs_depth"]
    _draw_heatmap(
        axes[1, 0],
        g2.pivot(index="spread_bps", columns="depth_mult", values="adaptive_minus_twap_bps"),
        "Adaptive − TWAP: Liquidity (Spread vs Depth)",
        "Depth Multiplier",
        "Spread (bps)",
    )
    _draw_heatmap(
        axes[1, 1],
        g2.pivot(index="spread_bps", columns="depth_mult", values="adaptive_minus_vwap_bps"),
        "Adaptive − VWAP: Liquidity (Spread vs Depth)",
        "Depth Multiplier",
        "Spread (bps)",
    )

    fig.suptitle(
        _format_labeled_title(
            f"Sensitivity Heatmaps (< 0 = Adaptive Wins | Win Share: {win_share_twap*100:.1f}% vs TWAP, {win_share_vwap*100:.1f}% vs VWAP)",
            mode_tag,
        ),
        fontsize=12,
        fontweight="bold",
        y=0.99,
    )
    plt.tight_layout()
    hm_path = figures_dir / f"10_{mode_tag}_sensitivity_heatmap.png"
    fig.savefig(hm_path, bbox_inches="tight", dpi=300)
    plt.close(fig)

    summary = {
        "mode_tag": mode_tag,
        "total_grid_cells": len(grid_df),
        "win_share_vs_twap": round(win_share_twap, 4),
        "win_share_vs_vwap": round(win_share_vwap, 4),
        "heatmap_path": hm_path.as_posix(),
    }
    with open(tables_dir / f"{mode_tag}_sensitivity_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    logger.info(
        "Stage 4 complete: %d cells | Adaptive wins %.1f%% vs TWAP, %.1f%% vs VWAP",
        len(grid_df),
        win_share_twap * 100,
        win_share_vwap * 100,
    )
    return summary


if __name__ == "__main__":
    run_stage4_sensitivity()
