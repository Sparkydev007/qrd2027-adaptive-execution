"""Stage 5: Formal hypothesis tests (paired t-test, Wilcoxon, Holm correction) and regime breakdown.

Evaluates H1-H4 on paired per-path Monte Carlo outcomes from Stage 2, applies
Holm-Bonferroni step-down correction for multiple comparisons, breaks out results
by volatility and liquidity regimes (flagging cells with n < 30), and writes
docs/results_summary.md.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy import stats

from src.config import AppConfig, get_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def paired_hypothesis_test(
    x: np.ndarray | List[float],
    y: np.ndarray | List[float],
    alternative: str = "less",
) -> Dict[str, float]:
    """Run paired t-test and Wilcoxon signed-rank test on paired arrays (x vs y).

    Args:
        x: Proposed policy metric vector (e.g. Adaptive IS).
        y: Benchmark policy metric vector (e.g. TWAP IS).
        alternative: 'less' (x < y), 'greater' (x > y), or 'two-sided'.

    Returns:
        Dictionary with sample size, mean difference (x - y), t-stat, p_t,
        Wilcoxon W, p_w, and paired Cohen's d_z.
    """
    ax = np.asarray(x, dtype=float)
    ay = np.asarray(y, dtype=float)
    valid = ~(np.isnan(ax) | np.isnan(ay))
    ax, ay = ax[valid], ay[valid]
    diff = ax - ay
    n = len(diff)
    if n < 2:
        return {
            "n": int(n),
            "mean_diff": float("nan"),
            "t_stat": float("nan"),
            "p_ttest": 1.0,
            "w_stat": float("nan"),
            "p_wilcoxon": 1.0,
            "cohens_dz": float("nan"),
        }

    mean_diff = float(np.mean(diff))
    sd_diff = float(np.std(diff, ddof=1))
    cohens_dz = mean_diff / sd_diff if sd_diff > 1e-12 else 0.0

    t_res = stats.ttest_rel(ax, ay, alternative=alternative)
    if np.allclose(diff, 0.0):
        w_stat, p_w = 0.0, 1.0
    else:
        w_res = stats.wilcoxon(ax, ay, alternative=alternative, zero_method="wilcox")
        w_stat, p_w = float(w_res.statistic), float(w_res.pvalue)

    return {
        "n": int(n),
        "mean_diff": mean_diff,
        "t_stat": float(t_res.statistic),
        "p_ttest": float(t_res.pvalue),
        "w_stat": w_stat,
        "p_wilcoxon": p_w,
        "cohens_dz": cohens_dz,
    }


def holm_bonferroni(p_values: List[float]) -> List[float]:
    """Step-down Holm-Bonferroni multiple-testing p-value adjustment."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda kv: kv[1])
    adj = [0.0] * m
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        corrected = min(1.0, (m - rank) * p)
        running_max = max(running_max, corrected)
        adj[orig_idx] = running_max
    return adj


def run_stage5_hypothesis_and_regimes(cfg: Optional[AppConfig] = None) -> Dict[str, object]:
    config = cfg or get_config(reload=True)
    mode_tag = config.data.data_mode
    tables_dir = Path("reports/tables")
    mc_path = tables_dir / f"{mode_tag}_mc_per_path_results.parquet"
    df = pd.read_parquet(mc_path)

    # Pivot paired rows by (ticker, path_idx, order_size_adv)
    idx_cols = ["ticker", "path_idx", "order_size_adv"]
    piv_is = df.pivot(index=idx_cols, columns="policy", values="implementation_shortfall_bps")
    piv_imp = df.assign(total_impact=df["temporary_impact_bps"] + df["permanent_impact_bps"]).pivot(
        index=idx_cols, columns="policy", values="total_impact"
    )
    piv_comp = df.pivot(index=idx_cols, columns="policy", values="execution_completion_rate")
    piv_inv = df.pivot(index=idx_cols, columns="policy", values="inventory_variance")

    # Meta for regimes on unique paired keys
    meta_df = df[df["policy"] == "LiquidityAdaptivePolicy"].set_index(idx_cols)

    tests_raw: List[Dict[str, object]] = []

    # H1: Adaptive reduces implementation shortfall vs TWAP and vs VWAP
    for bench in ["TWAPPolicy", "VWAPPolicy"]:
        res = paired_hypothesis_test(piv_is["LiquidityAdaptivePolicy"], piv_is[bench], alternative="less")
        tests_raw.append({
            "hypothesis": "H1",
            "comparison": f"Adaptive IS < {bench} IS (bps)",
            **res,
        })

    # H2: Adaptive reduces total market impact vs Naive Aggressive
    res_h2 = paired_hypothesis_test(
        piv_imp["LiquidityAdaptivePolicy"], piv_imp["NaiveAggressivePolicy"], alternative="less"
    )
    tests_raw.append({
        "hypothesis": "H2",
        "comparison": "Adaptive Total Impact < NaiveAggressive Total Impact (bps)",
        **res_h2,
    })

    # H3: Benefit (savings = Benchmark - Adaptive) is larger in stressed vs calm vol, and low vs high liq
    savings_vs_twap = piv_is["TWAPPolicy"] - piv_is["LiquidityAdaptivePolicy"]
    savings_vs_vwap = piv_is["VWAPPolicy"] - piv_is["LiquidityAdaptivePolicy"]

    vol_reg = meta_df["session_volatility_regime"].reindex(savings_vs_twap.index)
    liq_reg = meta_df["session_liquidity_regime"].reindex(savings_vs_twap.index)

    for reg_label, s_hi, s_lo, desc in [
        ("vol_stressed_vs_calm_twap", savings_vs_twap[vol_reg == "stressed"], savings_vs_twap[vol_reg == "calm"], "Savings vs TWAP: Stressed Vol > Calm Vol"),
        ("vol_stressed_vs_calm_vwap", savings_vs_vwap[vol_reg == "stressed"], savings_vs_vwap[vol_reg == "calm"], "Savings vs VWAP: Stressed Vol > Calm Vol"),
        ("liq_low_vs_high_twap", savings_vs_twap[liq_reg == "low"], savings_vs_twap[liq_reg == "high"], "Savings vs TWAP: Low Liq > High Liq"),
        ("liq_low_vs_high_vwap", savings_vs_vwap[liq_reg == "low"], savings_vs_vwap[liq_reg == "high"], "Savings vs VWAP: Low Liq > High Liq"),
    ]:
        a_hi = s_hi.dropna().to_numpy()
        a_lo = s_lo.dropna().to_numpy()
        if len(a_hi) >= 30 and len(a_lo) >= 30:
            t_u = stats.ttest_ind(a_hi, a_lo, equal_var=False, alternative="greater")
            u_res = stats.mannwhitneyu(a_hi, a_lo, alternative="greater")
            pooled_sd = np.sqrt((np.var(a_hi, ddof=1) + np.var(a_lo, ddof=1)) / 2.0)
            d_val = (np.mean(a_hi) - np.mean(a_lo)) / pooled_sd if pooled_sd > 1e-12 else 0.0
            tests_raw.append({
                "hypothesis": "H3",
                "comparison": desc,
                "n": f"{len(a_hi)} vs {len(a_lo)}",
                "mean_diff": float(np.mean(a_hi) - np.mean(a_lo)),
                "t_stat": float(t_u.statistic),
                "p_ttest": float(t_u.pvalue),
                "w_stat": float(u_res.statistic),
                "p_wilcoxon": float(u_res.pvalue),
                "cohens_dz": float(d_val),
            })
        else:
            tests_raw.append({
                "hypothesis": "H3",
                "comparison": f"{desc} [EXCLUDED: n < 30]",
                "n": f"{len(a_hi)} vs {len(a_lo)}",
                "mean_diff": float("nan"),
                "t_stat": float("nan"),
                "p_ttest": 1.0,
                "w_stat": float("nan"),
                "p_wilcoxon": 1.0,
                "cohens_dz": float("nan"),
            })

    # H4: Adaptive keeps completion high while controlling inventory risk (vs VWAP, POV, and TWAP)
    for bench in ["VWAPPolicy", "PercentageOfVolumePolicy", "TWAPPolicy"]:
        res_inv = paired_hypothesis_test(
            piv_inv["LiquidityAdaptivePolicy"], piv_inv[bench], alternative="less"
        )
        tests_raw.append({
            "hypothesis": "H4",
            "comparison": f"Adaptive Inv Variance < {bench} Inv Variance",
            **res_inv,
        })

    # Apply Holm correction across all p-values
    p_t_adj = holm_bonferroni([float(r["p_ttest"]) for r in tests_raw])
    p_w_adj = holm_bonferroni([float(r["p_wilcoxon"]) for r in tests_raw])
    for i, r in enumerate(tests_raw):
        r["p_ttest_holm"] = p_t_adj[i]
        r["p_wilcoxon_holm"] = p_w_adj[i]
        sig = (p_t_adj[i] < 0.05) and (p_w_adj[i] < 0.05)
        r["verdict"] = "Supported (p_holm < 0.05)" if sig else "Not Supported"

    hyp_df = pd.DataFrame(tests_raw)
    hyp_df.to_csv(tables_dir / f"{mode_tag}_hypothesis_tests.csv", index=False)

    # 5.2 Regime Breakdown with cell sizes and n < 30 flag
    regime_rows: List[Dict[str, object]] = []
    for dim_col, dim_name in [
        ("session_volatility_regime", "Volatility"),
        ("session_liquidity_regime", "Liquidity"),
    ]:
        for (reg_val, pol), grp in df.groupby([dim_col, "policy"]):
            n_obs = len(grp)
            regime_rows.append({
                "mode_tag": mode_tag,
                "regime_dimension": dim_name,
                "regime": reg_val,
                "policy": pol,
                "n_obs": n_obs,
                "low_sample_flag_lt_30": n_obs < 30,
                "is_mean_bps": round(float(grp["implementation_shortfall_bps"].mean()), 3),
                "is_std_bps": round(float(grp["implementation_shortfall_bps"].std(ddof=1)), 3) if n_obs > 1 else 0.0,
                "temp_impact_mean_bps": round(float(grp["temporary_impact_bps"].mean()), 3),
                "perm_impact_mean_bps": round(float(grp["permanent_impact_bps"].mean()), 3),
                "completion_rate_mean": round(float(grp["execution_completion_rate"].mean()), 4),
            })

    regime_df = pd.DataFrame(regime_rows)
    regime_df.to_csv(tables_dir / f"{mode_tag}_regime_breakdown.csv", index=False)

    # Check adaptive completion rate
    adap_comp = float(piv_comp["LiquidityAdaptivePolicy"].mean())

    # 5.3 Write docs/results_summary.md
    def _verdict_for(h: str) -> str:
        sub = hyp_df[hyp_df["hypothesis"] == h]
        n_sup = (sub["verdict"].str.startswith("Supported")).sum()
        if n_sup == len(sub):
            return "SUPPORTED"
        if n_sup == 0:
            return "NOT SUPPORTED"
        return "MIXED"

    md_lines = [
        "# Results Summary & Hypothesis Testing Report",
        "",
        f"**Mode Tag:** `{mode_tag}`  ",
        "**Framework Note:** All results come from a discrete-time simulation framework with illustrative parameters using 120-day `SYNTH` 1-minute OHLCV data (`src/synth_data.py`). **1-minute OHLCV is not Level-2 order-book data. No live-trading profitability is claimed.**",
        "",
        "---",
        "",
        "## Hypothesis Test Verdicts (Holm-Bonferroni Adjusted)",
        "",
    ]

    for h_code, h_title in [
        ("H1", "H1: Adaptive Policy Reduces Implementation Shortfall vs TWAP and VWAP"),
        ("H2", "H2: Adaptive Policy Reduces Total Market Impact vs Naive Aggressive"),
        ("H3", "H3: Adaptive Benefit Is Larger in Stressed Volatility and Low-Liquidity Regimes"),
        ("H4", "H4: Adaptive Keeps Completion High While Controlling Inventory Risk"),
    ]:
        sub = hyp_df[hyp_df["hypothesis"] == h_code]
        md_lines.append(f"### {h_title} — **{_verdict_for(h_code)}**")
        if h_code == "H4":
            md_lines.append(f"- Adaptive mean completion rate across all 900 paired mandates: **{adap_comp*100:.2f}%**.")
        md_lines.append("")
        md_lines.append("| Comparison | n | Mean Diff | Paired t | p (Holm t) | Wilcoxon W | p (Holm W) | Effect Size (d) | Verdict |")
        md_lines.append("|---|---|---|---|---|---|---|---|---|")
        for _, r in sub.iterrows():
            md_lines.append(
                f"| {r['comparison']} | {r['n']} | {r['mean_diff']:+.2f} | {r['t_stat']:.2f} | "
                f"{r['p_ttest_holm']:.4e} | {r['w_stat']:.1f} | {r['p_wilcoxon_holm']:.4e} | "
                f"{r['cohens_dz']:+.3f} | {r['verdict']} |"
            )
        md_lines.append("")

    md_lines.extend([
        "---",
        "",
        "## Regime Breakdown (With `n < 30` Cell Flags)",
        "",
        "| Dimension | Regime | Policy | n | Flag (n<30) | Mean IS (bps) | Std IS (bps) | Completion |",
        "|---|---|---|---|---|---|---|---|",
    ])
    for _, r in regime_df.iterrows():
        flag_str = "FLAGGED (n<30)" if r["low_sample_flag_lt_30"] else "OK"
        md_lines.append(
            f"| {r['regime_dimension']} | {r['regime']} | {r['policy']} | {r['n_obs']} | {flag_str} | "
            f"{r['is_mean_bps']:.2f} | {r['is_std_bps']:.2f} | {r['completion_rate_mean']*100:.1f}% |"
        )

    Path("docs/results_summary.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    logger.info("Stage 5 complete. Saved hypothesis tests, regime breakdown, and docs/results_summary.md")
    return {
        "mode_tag": mode_tag,
        "verdicts": {h: _verdict_for(h) for h in ["H1", "H2", "H3", "H4"]},
        "adaptive_completion_rate": adap_comp,
    }


if __name__ == "__main__":
    run_stage5_hypothesis_and_regimes()
