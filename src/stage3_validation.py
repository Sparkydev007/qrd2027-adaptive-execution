"""Stage 3: Anti-circularity, out-of-sample validation, misspecification, negative control, and tuned baselines.

Implements:
3.1 Strict train/test split (disjoint dates/seeds AND held-out simulator parameters)
3.2 Misspecification tests (+/-50% true impact vs policy assumptions)
3.3 Negative control: RandomizedAdaptivePolicy
3.4 Stronger baselines: FrontLoadedTWAP, POV (5%, 10%, 15%, 20%), TunedStaticSchedule
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from src.backtester import ExecutionBacktester
from src.config import AppConfig, get_config
from src.evaluation import evaluate_trajectory, summarize_metric_distribution
from src.execution_policies import (
    BaseExecutionPolicy,
    LiquidityAdaptivePolicy,
    PercentageOfVolumePolicy,
    PolicyDecision,
    TWAPPolicy,
    VWAPPolicy,
)
from src.order_book import LimitOrderBookSimulator, OrderBookState
from src.stage2_monte_carlo import prepare_causal_session_slices

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


class FrontLoadedTWAPPolicy(BaseExecutionPolicy):
    """Almgren-Chriss style exponential front-loaded execution schedule."""

    def __init__(self, parent_order_size: float, horizon_steps: int = 375, decay_kappa: float = 1.5):
        super().__init__(parent_order_size, horizon_steps)
        t = np.arange(horizon_steps, dtype=float)
        raw = np.exp(-decay_kappa * t / max(1.0, float(horizon_steps)))
        self.weights = (raw / raw.sum()).tolist()

    def compute_action(self, current_step: int, state: OrderBookState) -> PolicyDecision:
        if self.remaining_inventory <= 0:
            return PolicyDecision(0.0, False, 0.0, {"policy": "FrontLoadedTWAP"})
        if current_step >= self.horizon_steps - 1:
            target = self.remaining_inventory
        else:
            w = self.weights[min(current_step, len(self.weights) - 1)]
            target = min(self.remaining_inventory, self.parent_order_size * w)
        return PolicyDecision(float(target), False, 0.7, {"policy": "FrontLoadedTWAP"})


class TunedStaticSchedulePolicy(BaseExecutionPolicy):
    """Static convex combination w * VWAP + (1 - w) * FrontLoadedTWAP tuned on train set."""

    def __init__(
        self,
        parent_order_size: float,
        horizon_steps: int,
        volume_profile: List[float],
        vwap_weight: float = 0.5,
        decay_kappa: float = 1.5,
    ):
        super().__init__(parent_order_size, horizon_steps)
        t = np.arange(horizon_steps, dtype=float)
        fl_raw = np.exp(-decay_kappa * t / max(1.0, float(horizon_steps)))
        fl = fl_raw / fl_raw.sum()
        vp = np.asarray(volume_profile[:horizon_steps], dtype=float)
        vp = vp / vp.sum()
        blended = vwap_weight * vp + (1.0 - vwap_weight) * fl
        self.weights = (blended / blended.sum()).tolist()

    def compute_action(self, current_step: int, state: OrderBookState) -> PolicyDecision:
        if self.remaining_inventory <= 0:
            return PolicyDecision(0.0, False, 0.0, {"policy": "TunedStatic"})
        if current_step >= self.horizon_steps - 1:
            target = self.remaining_inventory
        else:
            w = self.weights[min(current_step, len(self.weights) - 1)]
            target = min(self.remaining_inventory, self.parent_order_size * w)
        return PolicyDecision(float(target), False, 0.6, {"policy": "TunedStatic"})


class RandomizedAdaptivePolicy(BaseExecutionPolicy):
    """Negative control: mimics adaptive structure with randomized urgency & maker/taker routing."""

    def __init__(
        self,
        parent_order_size: float,
        horizon_steps: int = 375,
        volume_profile: Optional[List[float]] = None,
        max_participation: float = 0.20,
        seed: int = 9999,
    ):
        super().__init__(parent_order_size, horizon_steps)
        self.volume_profile = volume_profile or [1.0 / horizon_steps] * horizon_steps
        self.max_participation = max_participation
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def reset(self):
        super().reset()
        self.rng = np.random.default_rng(self.seed)

    def compute_action(self, current_step: int, state: OrderBookState) -> PolicyDecision:
        if self.remaining_inventory <= 0:
            return PolicyDecision(0.0, False, 0.0, {"policy": "RandomizedAdaptive"})
        steps_remaining = max(1, self.horizon_steps - current_step)
        if current_step >= self.horizon_steps - 1:
            return PolicyDecision(float(self.remaining_inventory), False, 2.0, {"policy": "RandomizedAdaptive"})

        base_slice = self.parent_order_size * self.volume_profile[min(current_step, len(self.volume_profile) - 1)]
        rand_mult = float(self.rng.uniform(0.5, 1.5))
        target = min(self.remaining_inventory, self.max_participation * state.market_volume, max(1.0, base_slice * rand_mult))
        is_passive = bool(self.rng.random() < 0.5) and (steps_remaining > 10)
        return PolicyDecision(float(target), is_passive, rand_mult, {"policy": "RandomizedAdaptive"})


def split_train_test_slices(
    slices: List[Dict[str, object]],
    train_count: int = 50,
) -> Tuple[List[Dict[str, object]], List[Dict[str, object]]]:
    """Temporal train/test split with zero date overlap."""
    if train_count <= 0 or train_count >= len(slices):
        raise ValueError(f"Invalid train_count={train_count} for {len(slices)} slices")
    return slices[:train_count], slices[train_count:]


def _eval_slice_set(
    slices: List[Dict[str, object]],
    ticker: str,
    sim: LimitOrderBookSimulator,
    max_part: float,
    order_size_adv: float,
    seeds: List[int],
    policy_factory,
) -> List[float]:
    bt = ExecutionBacktester(sim, max_participation=max_part)
    is_vals: List[float] = []
    for sl, seed in zip(slices, seeds):
        sess_df = sl["session_df"]
        adv = float(sl["causal_adv"])
        vol_prof = list(sl["causal_volume_profile"])
        pol = policy_factory(adv * order_size_adv, vol_prof, seed)
        traj = bt.run_session(sess_df, pol, ticker=ticker, seed=seed)
        met = evaluate_trajectory(traj)
        is_vals.append(met.implementation_shortfall_bps)
    return is_vals


def run_stage3_validation(cfg: Optional[AppConfig] = None) -> Dict[str, object]:
    config = cfg or get_config(reload=True)
    mode_tag = config.data.data_mode
    master_seed = int(config.simulation.random_seed)
    horizon = int(config.execution.execution_horizon_minutes)
    max_part = float(config.execution.max_participation_rate)
    calm_pct = config.simulation.regime_definitions["calm"].volatility_percentile_max or 40.0
    stressed_pct = config.simulation.regime_definitions["stressed"].volatility_percentile_min or 80.0
    tx_bps = config.calibration.transaction_costs.buy_side_intraday_bps

    stocks = ["RELIANCE", "HDFCBANK", "TCS"]
    train_slices_by_stock: Dict[str, List[Dict[str, object]]] = {}
    test_slices_by_stock: Dict[str, List[Dict[str, object]]] = {}

    for ticker in stocks:
        df_stock = pd.read_parquet(f"data/processed/SYNTH_{ticker}_1min.parquet")
        all_slices = prepare_causal_session_slices(df_stock, burn_in_days=20, calm_pct=calm_pct, stressed_pct=stressed_pct)
        tr, te = split_train_test_slices(all_slices, train_count=50)
        train_slices_by_stock[ticker] = tr
        test_slices_by_stock[ticker] = te

    # Disjoint seeds: train [42..91], held-out test [1042..1091]
    train_seeds = [master_seed + i for i in range(50)]
    test_seeds = [master_seed + 1000 + i for i in range(50)]

    # Assert zero overlap in dates and seeds
    assert set(train_seeds).isdisjoint(set(test_seeds))
    for ticker in stocks:
        tr_dates = {s["date"] for s in train_slices_by_stock[ticker]}
        te_dates = {s["date"] for s in test_slices_by_stock[ticker]}
        assert tr_dates.isdisjoint(te_dates)

    # 3.1 Tune Adaptive thresholds ONLY on training paths + training parameters (on RELIANCE 1% ADV for speed & anti-circularity)
    train_sim = LimitOrderBookSimulator(
        baseline_spread_bps=5.0,
        depth_multiplier=0.05,
        temp_impact_alpha=0.50,
        temp_impact_eta=0.50,
        perm_impact_gamma=0.10,
        transaction_cost_bps=tx_bps,
        random_seed=master_seed,
    )

    grid_candidates = [
        {"stressed_mult": 0.65, "calm_mult": 1.15, "passive_urgency_max": 1.20},
        {"stressed_mult": 0.75, "calm_mult": 1.25, "passive_urgency_max": 1.25},
        {"stressed_mult": 0.85, "calm_mult": 1.35, "passive_urgency_max": 1.35},
    ]
    best_adaptive_params = grid_candidates[1]
    best_train_is = float("inf")
    tuning_log = []

    for cand in grid_candidates:
        vals = _eval_slice_set(
            train_slices_by_stock["RELIANCE"][:25],
            "RELIANCE",
            train_sim,
            max_part,
            0.01,
            train_seeds[:25],
            lambda q, vp, s, c=cand: LiquidityAdaptivePolicy(
                parent_order_size=q,
                horizon_steps=horizon,
                volume_profile=vp,
                max_participation=max_part,
                baseline_spread_bps=5.0,
                **c,
            ),
        )
        mean_is = float(np.mean(vals))
        tuning_log.append({**cand, "train_mean_is_bps": round(mean_is, 3)})
        if mean_is < best_train_is:
            best_train_is = mean_is
            best_adaptive_params = cand

    # Also tune TunedStaticSchedule w ONLY on training paths
    best_static_w = 0.5
    best_static_is = float("inf")
    for w_cand in [0.25, 0.50, 0.75, 1.00]:
        vals = _eval_slice_set(
            train_slices_by_stock["RELIANCE"][:25],
            "RELIANCE",
            train_sim,
            max_part,
            0.01,
            train_seeds[:25],
            lambda q, vp, s, w=w_cand: TunedStaticSchedulePolicy(q, horizon, vp, vwap_weight=w),
        )
        mean_is = float(np.mean(vals))
        if mean_is < best_static_is:
            best_static_is = mean_is
            best_static_w = w_cand

    # Evaluate on held-out test set across 4 parameter regimes:
    # (A) Held-out OOS params (different impact, spread, depth from training!)
    # (B) Misspecification -50% (true impact 50% lower than policy assumption)
    # (C) Misspecification +50% (true impact 50% higher than policy assumption)
    scenarios = {
        "oos_heldout_params": {
            "spread_bps": 6.5,
            "depth_mult": 0.04,
            "temp_eta": 0.65,
            "perm_gamma": 0.13,
        },
        "misspec_minus50": {
            "spread_bps": 5.0,
            "depth_mult": 0.05,
            "temp_eta": 0.25,
            "perm_gamma": 0.05,
        },
        "misspec_plus50": {
            "spread_bps": 5.0,
            "depth_mult": 0.05,
            "temp_eta": 0.75,
            "perm_gamma": 0.15,
        },
    }

    val_rows: List[Dict[str, object]] = []
    for scen_name, sp in scenarios.items():
        sim = LimitOrderBookSimulator(
            baseline_spread_bps=sp["spread_bps"],
            depth_multiplier=sp["depth_mult"],
            temp_impact_alpha=0.50,
            temp_impact_eta=sp["temp_eta"],
            perm_impact_gamma=sp["perm_gamma"],
            transaction_cost_bps=tx_bps,
            random_seed=master_seed + 1000,
        )
        bt = ExecutionBacktester(sim, max_participation=max_part)

        for ticker in stocks:
            for sl, seed in zip(test_slices_by_stock[ticker], test_seeds):
                sess_df = sl["session_df"]
                adv = float(sl["causal_adv"])
                vol_prof = list(sl["causal_volume_profile"])
                q0 = adv * 0.01  # 1.0% ADV primary comparison

                pol_map = {
                    "TWAPPolicy": TWAPPolicy(q0, horizon),
                    "VWAPPolicy": VWAPPolicy(q0, horizon, vol_prof),
                    "FrontLoadedTWAPPolicy": FrontLoadedTWAPPolicy(q0, horizon, decay_kappa=1.5),
                    "TunedStaticSchedulePolicy": TunedStaticSchedulePolicy(q0, horizon, vol_prof, vwap_weight=best_static_w),
                    "POV_05pct": PercentageOfVolumePolicy(q0, horizon, target_participation_rate=0.05),
                    "POV_10pct": PercentageOfVolumePolicy(q0, horizon, target_participation_rate=0.10),
                    "POV_15pct": PercentageOfVolumePolicy(q0, horizon, target_participation_rate=0.15),
                    "POV_20pct": PercentageOfVolumePolicy(q0, horizon, target_participation_rate=0.20),
                    "RandomizedAdaptiveControl": RandomizedAdaptivePolicy(q0, horizon, vol_prof, max_part, seed=seed),
                    "LiquidityAdaptivePolicy": LiquidityAdaptivePolicy(
                        q0,
                        horizon,
                        vol_prof,
                        max_part,
                        baseline_spread_bps=5.0,  # Policy still assumes baseline 5.0 bps!
                        **best_adaptive_params,
                    ),
                }

                for pname, pol in pol_map.items():
                    traj = bt.run_session(sess_df, pol, ticker=ticker, seed=seed)
                    met = evaluate_trajectory(traj)
                    val_rows.append({
                        "mode_tag": mode_tag,
                        "scenario": scen_name,
                        "ticker": ticker,
                        "session_date": sl["date"],
                        "seed": seed,
                        "policy": pname,
                        "implementation_shortfall_bps": met.implementation_shortfall_bps,
                        "temporary_impact_bps": met.temporary_impact_bps,
                        "permanent_impact_bps": met.permanent_impact_bps,
                        "average_spread_paid_bps": met.average_spread_paid_bps,
                        "inventory_variance": met.inventory_variance,
                        "execution_completion_rate": met.execution_completion_rate,
                        "net_execution_cost_bps": met.net_execution_cost_bps,
                    })

    val_df = pd.DataFrame(val_rows)
    summary_rows = []
    for (scen, pol), grp in val_df.groupby(["scenario", "policy"]):
        st = summarize_metric_distribution(grp["implementation_shortfall_bps"].to_numpy(), seed=master_seed)
        summary_rows.append({
            "mode_tag": mode_tag,
            "scenario": scen,
            "policy": pol,
            "n_paths": st["n"],
            "is_mean_bps": round(st["mean"], 3),
            "is_median_bps": round(st["median"], 3),
            "is_std_bps": round(st["std"], 3),
            "is_ci95_low": round(st["ci95_low"], 3),
            "is_ci95_high": round(st["ci95_high"], 3),
            "mean_temp_impact_bps": round(float(grp["temporary_impact_bps"].mean()), 3),
            "mean_perm_impact_bps": round(float(grp["permanent_impact_bps"].mean()), 3),
            "mean_spread_bps": round(float(grp["average_spread_paid_bps"].mean()), 3),
            "completion_rate": round(float(grp["execution_completion_rate"].mean()), 4),
            "mean_inv_variance": round(float(grp["inventory_variance"].mean()), 1),
        })

    summary_df = pd.DataFrame(summary_rows)
    tables_dir = Path("reports/tables")
    tables_dir.mkdir(parents=True, exist_ok=True)
    val_df.to_parquet(tables_dir / f"{mode_tag}_validation_per_path.parquet", index=False)
    val_df.to_csv(tables_dir / f"{mode_tag}_validation_per_path.csv", index=False)
    summary_df.to_csv(tables_dir / f"{mode_tag}_validation_summary.csv", index=False)

    # Check if adaptive wins OOS vs TWAP and VWAP
    oos = summary_df[summary_df["scenario"] == "oos_heldout_params"].set_index("policy")
    adaptive_oos = float(oos.loc["LiquidityAdaptivePolicy", "is_mean_bps"])
    twap_oos = float(oos.loc["TWAPPolicy", "is_mean_bps"])
    vwap_oos = float(oos.loc["VWAPPolicy", "is_mean_bps"])
    rand_oos = float(oos.loc["RandomizedAdaptiveControl", "is_mean_bps"])
    tuned_static_oos = float(oos.loc["TunedStaticSchedulePolicy", "is_mean_bps"])
    advantage_holds_oos = (adaptive_oos < twap_oos) and (adaptive_oos < vwap_oos)

    meta = {
        "mode_tag": mode_tag,
        "best_adaptive_params_train": best_adaptive_params,
        "best_static_vwap_weight_train": best_static_w,
        "tuning_log": tuning_log,
        "adaptive_oos_is_bps": adaptive_oos,
        "twap_oos_is_bps": twap_oos,
        "vwap_oos_is_bps": vwap_oos,
        "randomized_control_oos_is_bps": rand_oos,
        "tuned_static_oos_is_bps": tuned_static_oos,
        "advantage_holds_oos": advantage_holds_oos,
        "train_test_disjoint_verified": True,
    }
    with open(tables_dir / f"{mode_tag}_validation_metadata.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    logger.info(
        "Stage 3 complete | OOS IS (bps): Adaptive=%.2f, TWAP=%.2f, VWAP=%.2f, TunedStatic=%.2f, RandCtrl=%.2f | Advantage holds=%s",
        adaptive_oos,
        twap_oos,
        vwap_oos,
        tuned_static_oos,
        rand_oos,
        advantage_holds_oos,
    )
    return meta


if __name__ == "__main__":
    run_stage3_validation()
