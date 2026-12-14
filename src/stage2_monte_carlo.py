"""Stage 2: Monte Carlo execution simulation with common random numbers.

Runs `number_of_paths` (100 by default from config.yaml) per stock x parent order size
x policy using strict non-lookahead causal past-only calibration and common random numbers
so every policy is evaluated on identical market paths for each seed.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from src.backtester import ExecutionBacktester
from src.calibration import estimate_average_daily_volume, estimate_intraday_volume_profile
from src.config import AppConfig, get_config
from src.evaluation import evaluate_trajectory, summarize_metric_distribution
from src.execution_policies import (
    LiquidityAdaptivePolicy,
    NaiveAggressivePolicy,
    PercentageOfVolumePolicy,
    TWAPPolicy,
    VWAPPolicy,
)
from src.order_book import LimitOrderBookSimulator

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

POLICY_DISPLAY_ORDER = [
    "TWAPPolicy",
    "VWAPPolicy",
    "NaiveAggressivePolicy",
    "PercentageOfVolumePolicy",
    "LiquidityAdaptivePolicy",
]

METRICS_TO_SUMMARIZE = [
    "implementation_shortfall_bps",
    "slippage_vs_arrival_bps",
    "slippage_vs_vwap_bps",
    "temporary_impact_bps",
    "permanent_impact_bps",
    "average_spread_paid_bps",
    "fill_rate_pct",
    "execution_completion_rate",
    "inventory_variance",
    "max_inventory",
    "net_execution_cost_bps",
]


def prepare_causal_session_slices(
    df_stock: pd.DataFrame,
    burn_in_days: int = 20,
    calm_pct: float = 40.0,
    stressed_pct: float = 80.0,
) -> List[Dict[str, object]]:
    """Precompute strictly non-lookahead session slices for Monte Carlo paths.

    For each evaluation day d >= burn_in_days:
    - ADV and intraday volume profile are estimated ONLY on days [0 : d].
    - Volatility and liquidity regime boundaries are estimated ONLY on days [0 : d],
      then applied to day d without peeking at future days.
    """
    ts = pd.to_datetime(df_stock["timestamp"])
    dates = sorted(ts.dt.date.unique())
    if len(dates) <= burn_in_days:
        raise ValueError(f"Need > {burn_in_days} days for causal split, got {len(dates)}")

    df = df_stock.copy()
    df["_date"] = ts.dt.date
    day_groups = {d: g.reset_index(drop=True) for d, g in df.groupby("_date")}

    slices: List[Dict[str, object]] = []
    past_frames: List[pd.DataFrame] = [day_groups[d] for d in dates[:burn_in_days]]

    for d in dates[burn_in_days:]:
        hist_df = pd.concat(past_frames, ignore_index=True)
        adv_info = estimate_average_daily_volume(hist_df)
        vol_prof = estimate_intraday_volume_profile(hist_df)

        # Past-only quantile cutoffs for regime classification (zero lookahead)
        p_calm = float(np.percentile(hist_df["realised_volatility"].dropna(), calm_pct))
        p_stressed = float(np.percentile(hist_df["realised_volatility"].dropna(), stressed_pct))
        v_low = float(np.percentile(hist_df["volume"].dropna(), 33.33))
        v_high = float(np.percentile(hist_df["volume"].dropna(), 66.67))

        sess = day_groups[d].copy()
        sess["volatility_regime"] = np.select(
            [
                sess["realised_volatility"] <= p_calm,
                (sess["realised_volatility"] > p_calm) & (sess["realised_volatility"] <= p_stressed),
                sess["realised_volatility"] > p_stressed,
            ],
            ["calm", "normal", "stressed"],
            default="normal",
        )
        sess["liquidity_regime"] = np.select(
            [
                sess["volume"] <= v_low,
                (sess["volume"] > v_low) & (sess["volume"] <= v_high),
                sess["volume"] > v_high,
            ],
            ["low", "medium", "high"],
            default="medium",
        )

        # Session-level dominant regime (mean realized vol and total daily volume vs past)
        sess_vol_mean = float(sess["realised_volatility"].mean())
        sess_vol_regime = (
            "calm" if sess_vol_mean <= p_calm else ("stressed" if sess_vol_mean > p_stressed else "normal")
        )
        past_daily_vols = hist_df.groupby("_date")["volume"].sum()
        d_low = float(np.percentile(past_daily_vols, 33.33))
        d_high = float(np.percentile(past_daily_vols, 66.67))
        sess_tot_vol = float(sess["volume"].sum())
        sess_liq_regime = "low" if sess_tot_vol <= d_low else ("high" if sess_tot_vol > d_high else "medium")

        slices.append({
            "date": str(d),
            "session_df": sess,
            "causal_adv": adv_info["adv_mean"],
            "causal_volume_profile": vol_prof.intraday_1min,
            "session_volatility_regime": sess_vol_regime,
            "session_liquidity_regime": sess_liq_regime,
        })
        past_frames.append(day_groups[d])

    return slices


def build_policies(
    order_size: float,
    horizon_steps: int,
    volume_profile: List[float],
    max_participation: float,
    baseline_spread_bps: float,
    adaptive_kwargs: Optional[Dict[str, float]] = None,
) -> Dict[str, object]:
    """Instantiate the 5 standardized execution policies."""
    akw = adaptive_kwargs or {}
    return {
        "TWAPPolicy": TWAPPolicy(parent_order_size=order_size, horizon_steps=horizon_steps),
        "VWAPPolicy": VWAPPolicy(
            parent_order_size=order_size, horizon_steps=horizon_steps, volume_profile=volume_profile
        ),
        "NaiveAggressivePolicy": NaiveAggressivePolicy(
            parent_order_size=order_size, horizon_steps=horizon_steps
        ),
        "PercentageOfVolumePolicy": PercentageOfVolumePolicy(
            parent_order_size=order_size, horizon_steps=horizon_steps, target_participation_rate=0.10
        ),
        "LiquidityAdaptivePolicy": LiquidityAdaptivePolicy(
            parent_order_size=order_size,
            horizon_steps=horizon_steps,
            volume_profile=volume_profile,
            max_participation=max_participation,
            baseline_spread_bps=baseline_spread_bps,
            **akw,
        ),
    }


def run_monte_carlo(
    cfg: Optional[AppConfig] = None,
    stocks: Optional[List[str]] = None,
    n_paths: Optional[int] = None,
    save_outputs: bool = True,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict[str, object]]:
    """Run paired Monte Carlo simulation across stocks x order sizes x policies."""
    t_start = time.perf_counter()
    config = cfg or get_config(reload=True)
    mode_tag = config.data.data_mode
    target_stocks = stocks or ["RELIANCE", "HDFCBANK", "TCS"]
    paths_per_combo = int(n_paths if n_paths is not None else config.simulation.number_of_paths)
    master_seed = int(config.simulation.random_seed)
    horizon = int(config.execution.execution_horizon_minutes)
    max_part = float(config.execution.max_participation_rate)
    order_sizes_adv = [float(x) for x in config.execution.parent_order_sizes_adv]

    calm_pct = config.simulation.regime_definitions["calm"].volatility_percentile_max or 40.0
    stressed_pct = config.simulation.regime_definitions["stressed"].volatility_percentile_min or 80.0

    simulator = LimitOrderBookSimulator(
        baseline_spread_bps=config.calibration.spread_assumption.value_bps,
        depth_multiplier=config.calibration.depth_assumption.multiplier,
        temp_impact_alpha=config.calibration.impact_model.temporary_impact_exponent,
        temp_impact_eta=0.50,
        perm_impact_gamma=config.calibration.impact_model.permanent_impact_fraction,
        transaction_cost_bps=config.calibration.transaction_costs.buy_side_intraday_bps,
        random_seed=master_seed,
    )
    backtester = ExecutionBacktester(simulator, max_participation=max_part)

    per_path_rows: List[Dict[str, object]] = []

    for ticker in target_stocks:
        proc_path = Path(f"data/processed/SYNTH_{ticker}_1min.parquet")
        df_stock = pd.read_parquet(proc_path)
        logger.info("Preparing causal session slices for %s (%d rows)...", ticker, len(df_stock))
        slices = prepare_causal_session_slices(
            df_stock, burn_in_days=20, calm_pct=calm_pct, stressed_pct=stressed_pct
        )
        n_avail = len(slices)

        for path_idx in range(paths_per_combo):
            path_seed = master_seed + path_idx
            day_slot = path_idx % n_avail if paths_per_combo <= n_avail else int(
                np.random.default_rng(path_seed).integers(0, n_avail)
            )
            sl = slices[day_slot]
            sess_df = sl["session_df"]
            adv = float(sl["causal_adv"])
            vol_prof = list(sl["causal_volume_profile"])

            for size_frac in order_sizes_adv:
                parent_shares = adv * size_frac
                policies = build_policies(
                    order_size=parent_shares,
                    horizon_steps=horizon,
                    volume_profile=vol_prof,
                    max_participation=max_part,
                    baseline_spread_bps=config.calibration.spread_assumption.value_bps,
                )
                for policy_name, policy in policies.items():
                    traj = backtester.run_session(sess_df, policy, ticker=ticker, seed=path_seed)
                    met = evaluate_trajectory(traj)
                    per_path_rows.append({
                        "mode_tag": mode_tag,
                        "ticker": ticker,
                        "path_idx": path_idx,
                        "path_seed": path_seed,
                        "session_date": sl["date"],
                        "session_volatility_regime": sl["session_volatility_regime"],
                        "session_liquidity_regime": sl["session_liquidity_regime"],
                        "order_size_adv": size_frac,
                        "parent_order_shares": parent_shares,
                        "policy": policy_name,
                        "arrival_price": met.arrival_price,
                        "interval_vwap": met.interval_vwap,
                        "average_execution_price": met.average_execution_price,
                        "implementation_shortfall_bps": met.implementation_shortfall_bps,
                        "slippage_vs_arrival_bps": met.slippage_vs_arrival_bps,
                        "slippage_vs_vwap_bps": met.slippage_vs_vwap_bps,
                        "temporary_impact_bps": met.temporary_impact_bps,
                        "permanent_impact_bps": met.permanent_impact_bps,
                        "average_spread_paid_bps": met.average_spread_paid_bps,
                        "fill_rate_pct": met.fill_rate_pct,
                        "execution_completion_rate": met.execution_completion_rate,
                        "inventory_variance": met.inventory_variance,
                        "max_inventory": met.max_inventory,
                        "participation_rate_pct": met.participation_rate_pct,
                        "turnover_inr": met.turnover_inr,
                        "transaction_cost_bps": met.transaction_cost_bps,
                        "net_execution_cost_bps": met.net_execution_cost_bps,
                    })

    per_path_df = pd.DataFrame(per_path_rows)

    def _build_summary(group_cols: List[str]) -> pd.DataFrame:
        rows = []
        for keys, grp in per_path_df.groupby(group_cols):
            if not isinstance(keys, tuple):
                keys = (keys,)
            base = dict(zip(group_cols, keys))
            base["mode_tag"] = mode_tag
            base["n_paths"] = len(grp)
            for metric in METRICS_TO_SUMMARIZE:
                stats = summarize_metric_distribution(
                    grp[metric].to_numpy(),
                    confidence=config.evaluation.confidence_level,
                    n_boot=1000,
                    seed=master_seed,
                )
                short = metric.replace("_bps", "").replace("_pct", "")
                for k, v in stats.items():
                    if k != "n":
                        base[f"{short}_{k}"] = v
            rows.append(base)
        return pd.DataFrame(rows)

    summary_by_stock_df = _build_summary(["ticker", "order_size_adv", "policy"])
    summary_overall_df = _build_summary(["order_size_adv", "policy"])

    elapsed_sec = time.perf_counter() - t_start
    run_meta = {
        "mode_tag": mode_tag,
        "stocks": target_stocks,
        "paths_per_combo": paths_per_combo,
        "order_sizes_adv": order_sizes_adv,
        "policies": POLICY_DISPLAY_ORDER,
        "total_trajectories": len(per_path_df),
        "runtime_seconds": round(elapsed_sec, 2),
        "master_seed": master_seed,
        "common_random_numbers": True,
        "causal_burn_in_days": 20,
    }
    logger.info(
        "Monte Carlo complete: %d trajectories in %.2fs (%.2f min)",
        len(per_path_df),
        elapsed_sec,
        elapsed_sec / 60.0,
    )

    if save_outputs:
        tables_dir = Path("reports/tables")
        tables_dir.mkdir(parents=True, exist_ok=True)
        per_path_df.to_parquet(tables_dir / f"{mode_tag}_mc_per_path_results.parquet", index=False)
        per_path_df.to_csv(tables_dir / f"{mode_tag}_mc_per_path_results.csv", index=False)
        summary_by_stock_df.to_csv(tables_dir / f"{mode_tag}_mc_summary_by_stock.csv", index=False)
        summary_overall_df.to_csv(tables_dir / f"{mode_tag}_mc_summary_overall.csv", index=False)
        with open(tables_dir / f"{mode_tag}_mc_metadata.json", "w", encoding="utf-8") as f:
            json.dump(run_meta, f, indent=2)

    return per_path_df, summary_by_stock_df, summary_overall_df, run_meta


if __name__ == "__main__":
    run_monte_carlo()
