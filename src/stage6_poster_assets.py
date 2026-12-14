"""Stage 6: Publication-grade 300 DPI poster assets and CSV/LaTeX results tables.

Generates mode-tagged (`SYNTH` or `REAL-FULL`) figures readable at A0 viewing distance:
1. Method flow diagram
2. Policy comparison with 95% bootstrap CIs
3. Implementation shortfall by volatility & liquidity regime
4. Sensitivity heatmap (links/verifies Stage 4 heatmap)
5. Inventory-variance vs completion-rate trade-off
Plus results table (policy x order size) in CSV and LaTeX-ready `.tex` format.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, Optional

import matplotlib.patches as patches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.config import AppConfig, get_config
from src.visualisation import _format_labeled_title, set_publication_style

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

POLICY_LABELS = {
    "TWAPPolicy": "TWAP",
    "VWAPPolicy": "VWAP",
    "NaiveAggressivePolicy": "Naive Aggressive",
    "PercentageOfVolumePolicy": "POV (10%)",
    "LiquidityAdaptivePolicy": "Adaptive (Proposed)",
}

POLICY_COLORS = {
    "TWAPPolicy": "#4c72b0",
    "VWAPPolicy": "#55a868",
    "NaiveAggressivePolicy": "#c44e52",
    "PercentageOfVolumePolicy": "#8172b3",
    "LiquidityAdaptivePolicy": "#d95f02",
}


def generate_method_flow_diagram(mode_tag: str, out_path: Path) -> Path:
    """Generate clean horizontal/vertical method flow diagram at 300 DPI."""
    set_publication_style()
    fig, ax = plt.subplots(figsize=(14, 4.5), dpi=300)
    ax.set_xlim(0, 14)
    ax.set_ylim(0, 4.5)
    ax.axis("off")

    boxes = [
        (0.3, 2.3, 2.3, 1.4, "1. 1-Min OHLCV\n& 14-Point Audit\n(375 bars, IST)", "#e8f1fa"),
        (3.0, 2.3, 2.3, 1.4, "2. Causal Past-Only\nCalibration\n(ADV, Smile, Vol)", "#e8f6ec"),
        (5.7, 2.3, 2.4, 1.4, "3. Discrete LOB\nSimulator (CRN)\n(Spread, Depth, Queue)", "#fff3e0"),
        (8.5, 2.3, 2.4, 1.4, "4. Five Policies +\nImpact & Taxes\n(Sqrt Temp + Linear Perm)", "#fce8e6"),
        (11.3, 2.3, 2.4, 1.4, "5. Holm Tests,\nOOS Validation &\nRegime Analysis", "#f3e8fd"),
    ]
    for x, y, w, h, txt, fc in boxes:
        rect = patches.FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.08,rounding_size=0.15",
            facecolor=fc, edgecolor="#222222", linewidth=1.6,
        )
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h / 2, txt, ha="center", va="center", fontsize=10, fontweight="bold")

    for x_start, x_end in [(2.68, 2.92), (5.38, 5.62), (8.18, 8.42), (10.98, 11.22)]:
        ax.annotate("", xy=(x_end, 3.0), xytext=(x_start, 3.0),
                    arrowprops=dict(arrowstyle="->", lw=2.2, color="#333333"))

    # Bottom disclaimer banner
    banner = patches.FancyBboxPatch(
        (0.3, 0.35), 13.4, 1.15, boxstyle="round,pad=0.06,rounding_size=0.12",
        facecolor="#f7f7f7", edgecolor="#666666", linestyle="--", linewidth=1.2,
    )
    ax.add_patch(banner)
    ax.text(
        7.0, 0.92,
        "Non-Lookahead Causal Design | 1-min OHLCV != Level-2 Order Book | Simulation Framework with Illustrative Parameters\n"
        "Anti-Circularity: Train/Test Split (Disjoint Seeds & Params) | +/-50% Impact Misspecification | Randomized Negative Control",
        ha="center", va="center", fontsize=9.5, color="#222222",
    )

    ax.set_title(_format_labeled_title("Methodology Flow: Microstructure-Aware Execution Simulation", mode_tag),
                 fontsize=13, fontweight="bold", pad=10)
    fig.savefig(out_path, bbox_inches="tight", dpi=300)
    plt.close(fig)
    return out_path


def generate_policy_comparison_ci_chart(summary_df: pd.DataFrame, mode_tag: str, out_path: Path) -> Path:
    """Plot policy Implementation Shortfall across order sizes with 95% bootstrap error bars."""
    set_publication_style()
    fig, ax = plt.subplots(figsize=(10.5, 5.8), dpi=300)

    policies = ["TWAPPolicy", "VWAPPolicy", "NaiveAggressivePolicy", "PercentageOfVolumePolicy", "LiquidityAdaptivePolicy"]
    sizes = sorted(summary_df["order_size_adv"].unique())
    x = np.arange(len(sizes))
    width = 0.16

    for i, pol in enumerate(policies):
        sub = summary_df[summary_df["policy"] == pol].set_index("order_size_adv")
        means = [float(sub.loc[s, "implementation_shortfall_mean"]) for s in sizes]
        err_lo = [max(0.0, float(sub.loc[s, "implementation_shortfall_mean"] - sub.loc[s, "implementation_shortfall_ci95_low"])) for s in sizes]
        err_hi = [max(0.0, float(sub.loc[s, "implementation_shortfall_ci95_high"] - sub.loc[s, "implementation_shortfall_mean"])) for s in sizes]
        offset = (i - len(policies) / 2 + 0.5) * width
        ax.bar(
            x + offset, means, width=width, yerr=[err_lo, err_hi], capsize=3,
            label=POLICY_LABELS[pol], color=POLICY_COLORS[pol], edgecolor="black", alpha=0.88,
        )

    ax.set_title(_format_labeled_title("Implementation Shortfall by Policy & Order Size (Mean ± 95% Bootstrap CI)", mode_tag),
                 fontsize=12.5, fontweight="bold")
    ax.set_xlabel("Parent Order Size (% of ADV)", fontsize=11)
    ax.set_ylabel("Implementation Shortfall (bps)", fontsize=11)
    ax.set_xticks(x)
    ax.set_xticklabels([f"{s*100:.1f}% ADV" for s in sizes], fontsize=10.5)
    ax.legend(loc="upper left", frameon=True, fontsize=9.5)
    ax.axhline(0, color="black", linestyle="--", linewidth=0.8)
    fig.savefig(out_path, bbox_inches="tight", dpi=300)
    plt.close(fig)
    return out_path


def generate_regime_chart(regime_df: pd.DataFrame, mode_tag: str, out_path: Path) -> Path:
    """Plot Implementation Shortfall stratified by volatility and liquidity regimes with cell n."""
    set_publication_style()
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.5), dpi=300)
    policies = ["TWAPPolicy", "VWAPPolicy", "PercentageOfVolumePolicy", "LiquidityAdaptivePolicy"]

    for ax, (dim, order_vals) in zip(
        axes,
        [("Volatility", ["calm", "normal", "stressed"]), ("Liquidity", ["low", "medium", "high"])],
    ):
        sub_dim = regime_df[regime_df["regime_dimension"] == dim]
        x = np.arange(len(order_vals))
        width = 0.19
        for i, pol in enumerate(policies):
            sp = sub_dim[sub_dim["policy"] == pol].set_index("regime")
            y = [float(sp.loc[r, "is_mean_bps"]) if r in sp.index else np.nan for r in order_vals]
            offset = (i - len(policies) / 2 + 0.5) * width
            ax.bar(x + offset, y, width=width, label=POLICY_LABELS[pol], color=POLICY_COLORS[pol], edgecolor="black", alpha=0.88)

        # Annotate cell sample sizes from Adaptive row
        sp_n = sub_dim[sub_dim["policy"] == "LiquidityAdaptivePolicy"].set_index("regime")
        xtick_labels = [
            f"{r.capitalize()}\n(n={int(sp_n.loc[r, 'n_obs'])})" if r in sp_n.index else r
            for r in order_vals
        ]
        ax.set_xticks(x)
        ax.set_xticklabels(xtick_labels, fontsize=10)
        ax.set_title(f"By {dim} Regime", fontsize=11.5, fontweight="bold")
        ax.set_ylabel("Mean Implementation Shortfall (bps)", fontsize=10.5)
        ax.axhline(0, color="black", linestyle="--", linewidth=0.8)
        ax.legend(loc="upper left", fontsize=8.5, frameon=True)

    fig.suptitle(_format_labeled_title("Execution Shortfall Across Volatility and Liquidity Regimes", mode_tag),
                 fontsize=13, fontweight="bold", y=1.01)
    plt.tight_layout()
    fig.savefig(out_path, bbox_inches="tight", dpi=300)
    plt.close(fig)
    return out_path


def generate_inventory_completion_chart(summary_df: pd.DataFrame, mode_tag: str, out_path: Path) -> Path:
    """Plot Inventory Variance (log scale) vs Mean Completion Rate trade-off across policies."""
    set_publication_style()
    fig, ax = plt.subplots(figsize=(9.5, 5.5), dpi=300)

    sub = summary_df[np.isclose(summary_df["order_size_adv"], 0.01)]
    for _, r in sub.iterrows():
        pol = r["policy"]
        x_val = max(1.0, float(r["inventory_variance_mean"]))
        y_val = float(r["execution_completion_rate_mean"]) * 100.0
        is_val = float(r["implementation_shortfall_mean"])
        ax.scatter(
            x_val, y_val, s=260, color=POLICY_COLORS.get(pol, "#555555"),
            edgecolor="black", linewidth=1.4, zorder=4, label=POLICY_LABELS.get(pol, pol),
        )
        ax.annotate(
            f"{POLICY_LABELS.get(pol, pol)}\n(IS={is_val:.1f} bps)",
            xy=(x_val, y_val), xytext=(8, -14 if pol != "TWAPPolicy" else 10),
            textcoords="offset points", fontsize=9, fontweight="bold",
        )

    ax.set_xscale("log")
    ax.set_ylim(95.0, 101.2)
    ax.set_xlabel("Mean Inventory Variance (Log Scale — Lower = Tighter Schedule)", fontsize=10.5)
    ax.set_ylabel("Execution Completion Rate (%)", fontsize=10.5)
    ax.set_title(_format_labeled_title("Inventory Risk vs Completion Trade-Off (1.0% ADV Orders)", mode_tag),
                 fontsize=12.5, fontweight="bold")
    ax.grid(True, which="both", linestyle=":", alpha=0.6)
    fig.savefig(out_path, bbox_inches="tight", dpi=300)
    plt.close(fig)
    return out_path


def export_poster_results_table(summary_df: pd.DataFrame, mode_tag: str, tables_dir: Path) -> Path:
    """Export clean policy x order size table in CSV and LaTeX-ready .tex format."""
    rows = []
    for _, r in summary_df.sort_values(["order_size_adv", "implementation_shortfall_mean"]).iterrows():
        rows.append({
            "Mode": mode_tag,
            "Order Size": f"{r['order_size_adv']*100:.1f}% ADV",
            "Policy": POLICY_LABELS.get(r["policy"], r["policy"]),
            "IS Mean (bps)": f"{r['implementation_shortfall_mean']:.2f}",
            "IS 95% CI": f"[{r['implementation_shortfall_ci95_low']:.2f}, {r['implementation_shortfall_ci95_high']:.2f}]",
            "Temp Impact (bps)": f"{r['temporary_impact_mean']:.2f}",
            "Perm Impact (bps)": f"{r['permanent_impact_mean']:.2f}",
            "Spread (bps)": f"{r['average_spread_paid_mean']:.2f}",
            "Completion (%)": f"{r['execution_completion_rate_mean']*100:.1f}%",
            "Net Cost (bps)": f"{r['net_execution_cost_mean']:.2f}",
        })
    df_out = pd.DataFrame(rows)
    csv_path = tables_dir / f"{mode_tag}_poster_results_table.csv"
    tex_path = tables_dir / f"{mode_tag}_poster_results_table.tex"
    df_out.to_csv(csv_path, index=False)

    tex_str = df_out.drop(columns=["Mode"]).to_latex(
        index=False,
        caption=f"[{mode_tag}] Execution Policy Performance Summary (Mean and 95\\% Bootstrap CIs, 300 Paired Paths per Size)",
        label="tab:policy_results",
        escape=True,
    )
    tex_path.write_text(tex_str, encoding="utf-8")
    return csv_path


def run_stage6_poster_assets(cfg: Optional[AppConfig] = None) -> Dict[str, str]:
    config = cfg or get_config(reload=True)
    mode_tag = config.data.data_mode
    tables_dir = Path("reports/tables")
    figures_dir = Path("reports/figures")
    figures_dir.mkdir(parents=True, exist_ok=True)

    summary_df = pd.read_csv(tables_dir / f"{mode_tag}_mc_summary_overall.csv")
    regime_df = pd.read_csv(tables_dir / f"{mode_tag}_regime_breakdown.csv")

    p1 = generate_method_flow_diagram(mode_tag, figures_dir / f"11_{mode_tag}_method_flow_diagram.png")
    p2 = generate_policy_comparison_ci_chart(summary_df, mode_tag, figures_dir / f"12_{mode_tag}_policy_comparison_ci.png")
    p3 = generate_regime_chart(regime_df, mode_tag, figures_dir / f"13_{mode_tag}_regime_shortfall.png")
    p5 = generate_inventory_completion_chart(summary_df, mode_tag, figures_dir / f"14_{mode_tag}_inventory_completion_tradeoff.png")
    t_csv = export_poster_results_table(summary_df, mode_tag, tables_dir)

    logger.info("Stage 6 poster assets generated in %s and %s", figures_dir, tables_dir)
    return {
        "method_flow": p1.as_posix(),
        "policy_comparison_ci": p2.as_posix(),
        "regime_shortfall": p3.as_posix(),
        "sensitivity_heatmap": (figures_dir / f"10_{mode_tag}_sensitivity_heatmap.png").as_posix(),
        "inventory_completion": p5.as_posix(),
        "poster_table_csv": t_csv.as_posix(),
    }


if __name__ == "__main__":
    run_stage6_poster_assets()
