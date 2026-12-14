"""Unit tests for Stages 2-6: Monte Carlo CRN, bootstrap CI, OOS split, hypothesis tests, and regimes."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.backtester import ExecutionBacktester
from src.evaluation import bootstrap_ci, evaluate_trajectory, summarize_metric_distribution
from src.execution_policies import LiquidityAdaptivePolicy, TWAPPolicy, VWAPPolicy
from src.order_book import LimitOrderBookSimulator
from src.stage3_validation import split_train_test_slices
from src.stage5_hypothesis_regimes import holm_bonferroni, paired_hypothesis_test


def test_paired_seeds_identical_across_policies():
    """Paired common-random-number seeds produce identical market states and deterministic trajectories."""
    times = pd.date_range("2026-06-24 09:15:00", periods=375, freq="1min", tz="Asia/Kolkata")
    n = len(times)
    rng = np.random.default_rng(7)
    closes = 1500.0 + np.cumsum(rng.normal(0, 0.4, n))
    sess = pd.DataFrame({
        "timestamp": times,
        "open": closes,
        "high": closes + 0.5,
        "low": closes - 0.5,
        "close": closes,
        "volume": rng.integers(500, 3000, n),
        "realised_volatility": [0.18] * n,
        "volume_imbalance": [0.0] * n,
        "volatility_regime": ["normal"] * n,
        "liquidity_regime": ["medium"] * n,
    })

    sim = LimitOrderBookSimulator(random_seed=42)
    bt = ExecutionBacktester(sim)

    t1 = bt.run_session(sess, TWAPPolicy(10000.0, 375), ticker="RELIANCE", seed=123)
    t2 = bt.run_session(sess, VWAPPolicy(10000.0, 375, [1.0 / 375] * 375), ticker="RELIANCE", seed=123)
    t3 = bt.run_session(sess, LiquidityAdaptivePolicy(10000.0, 375), ticker="RELIANCE", seed=123)

    # All policies must observe identical arrival price, interval VWAP, market volume, and path seed
    assert t1.arrival_price == t2.arrival_price == t3.arrival_price
    assert t1.interval_vwap == t2.interval_vwap == t3.interval_vwap
    assert t1.total_market_volume == t2.total_market_volume == t3.total_market_volume
    assert t1.path_seed == t2.path_seed == t3.path_seed == 123

    # Running Adaptive twice with same seed must yield identical execution price
    t3_repeat = bt.run_session(sess, LiquidityAdaptivePolicy(10000.0, 375), ticker="RELIANCE", seed=123)
    assert np.isclose(t3.average_execution_price, t3_repeat.average_execution_price, atol=1e-8)


def test_bootstrap_ci_contains_mean():
    """95% bootstrap confidence interval must contain the sample mean."""
    rng = np.random.default_rng(42)
    sample = rng.normal(loc=250.0, scale=40.0, size=200)
    lo, hi = bootstrap_ci(sample, confidence=0.95, n_boot=1000, seed=42)
    mean_val = float(np.mean(sample))
    assert lo <= mean_val <= hi
    assert lo < hi

    summary = summarize_metric_distribution(sample, confidence=0.95, n_boot=1000, seed=42)
    assert summary["ci95_low"] <= summary["mean"] <= summary["ci95_high"]
    assert summary["p05"] < summary["median"] < summary["p95"]


def test_train_test_split_has_no_overlap():
    """Train/test session split must be strictly disjoint."""
    dummy_slices = [{"date": f"2026-07-{i+1:02d}"} for i in range(100)]
    train_s, test_s = split_train_test_slices(dummy_slices, train_count=50)
    assert len(train_s) == 50
    assert len(test_s) == 50
    train_dates = {s["date"] for s in train_s}
    test_dates = {s["date"] for s in test_s}
    assert train_dates.isdisjoint(test_dates)


def test_hypothesis_test_on_known_synthetic_differences():
    """Paired t-test, Wilcoxon, Cohen's d, and Holm correction behave accurately on known signals."""
    rng = np.random.default_rng(99)
    bench = rng.normal(loc=500.0, scale=50.0, size=100)
    # Strong reduction: x = bench - 40 +/- 10
    better = bench - 40.0 + rng.normal(loc=0.0, scale=10.0, size=100)
    # Zero effect: x = bench + noise
    null_x = bench + rng.normal(loc=0.0, scale=20.0, size=100)

    res_sig = paired_hypothesis_test(better, bench, alternative="less")
    assert res_sig["n"] == 100
    assert res_sig["mean_diff"] < -30.0
    assert res_sig["p_ttest"] < 1e-10
    assert res_sig["p_wilcoxon"] < 1e-10
    assert res_sig["cohens_dz"] < -2.0

    res_null = paired_hypothesis_test(null_x, bench, alternative="less")
    assert res_null["p_ttest"] > 0.05

    adj = holm_bonferroni([res_sig["p_ttest"], res_null["p_ttest"], 0.03])
    assert adj[0] < 1e-9
    assert adj[2] >= 0.03
    assert all(0.0 <= p <= 1.0 for p in adj)


def test_regime_cell_count_and_low_sample_flag():
    """Regime aggregation preserves total observation counts and flags cells with n < 30."""
    rows = (
        [{"regime": "calm", "policy": "TWAP", "is_bps": 100.0}] * 35
        + [{"regime": "stressed", "policy": "TWAP", "is_bps": 200.0}] * 18
    )
    df = pd.DataFrame(rows)
    grouped = df.groupby(["regime", "policy"]).agg(n_obs=("is_bps", "count")).reset_index()
    grouped["low_sample_flag"] = grouped["n_obs"] < 30

    calm_row = grouped[grouped["regime"] == "calm"].iloc[0]
    stressed_row = grouped[grouped["regime"] == "stressed"].iloc[0]
    assert int(grouped["n_obs"].sum()) == len(df)
    assert bool(calm_row["low_sample_flag"]) is False
    assert bool(stressed_row["low_sample_flag"]) is True
