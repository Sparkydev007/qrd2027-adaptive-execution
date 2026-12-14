"""Data and artifact provenance tracking for Gate 0 (Data Honesty).

Inventories every dataset in `data/` and every table and figure in `reports/`,
recording provenance (`SYNTHETIC`, `REAL`, or `META`), source, date range,
stocks covered, and row counts.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

logger = logging.getLogger(__name__)


def _infer_dataset_info(path: Path) -> Dict[str, Any]:
    """Extract row count, date range, stock symbol, and provenance for a data file."""
    df = pd.read_csv(path) if path.suffix.lower() == ".csv" else pd.read_parquet(path)
    rows = len(df)
    date_range = "N/A"
    if "timestamp" in df.columns and rows > 0:
        ts = pd.to_datetime(df["timestamp"])
        date_range = f"{ts.dt.date.min()} to {ts.dt.date.max()}"
    elif "date" in df.columns and rows > 0:
        date_range = f"{df['date'].min()} to {df['date'].max()}"

    name = path.name
    upper = name.upper()
    if "LATENT" in upper:
        stocks = "RELIANCE, HDFCBANK, TCS"
    elif "RELIANCE" in upper:
        stocks = "RELIANCE"
    elif "HDFCBANK" in upper:
        stocks = "HDFCBANK"
    elif "TCS" in upper:
        stocks = "TCS"
    else:
        stocks = "UNKNOWN"

    is_synthetic = (
        name.startswith("sample_")
        or name.startswith("SYNTH_")
        or (path.parent.name == "processed" and rows == 7500 and "2024-01-01 to 2024-01-26" in date_range)
    )
    provenance = "SYNTH" if is_synthetic else "REAL"
    if name.startswith("SYNTH_"):
        source = "src/synth_data.py (GARCH+Markov+Student-t generator, seed=42)"
    elif is_synthetic:
        source = "Legacy Day 1/2 Poisson+GBM sample generator (seed=42)"
    else:
        source = "Real NSE 1-min OHLCV"

    return {
        "artifact_type": "dataset",
        "path": path.as_posix(),
        "real_or_synthetic": provenance,
        "source": source,
        "date_range": date_range,
        "stocks": stocks,
        "rows": rows,
    }


def _infer_table_info(path: Path) -> Dict[str, Any]:
    """Extract provenance and row count for a table/report file in reports/tables/."""
    name = path.name
    if name == "data_provenance.csv":
        df = pd.read_csv(path)
        return {
            "artifact_type": "provenance_table",
            "path": path.as_posix(),
            "real_or_synthetic": "META",
            "source": "src/provenance.py inventory",
            "date_range": "2024-01-01 to 2024-01-26",
            "stocks": "RELIANCE, HDFCBANK, TCS",
            "rows": len(df),
        }

    is_synthetic_legacy = name.startswith("SYNTHETIC_")
    is_synth = name.startswith("SYNTH_")
    is_real_full = name.startswith("REAL-FULL_")
    is_real_3day = name.startswith("REAL-3DAY_")
    is_real = name.startswith("REAL_")
    if is_synth:
        provenance = "SYNTH"
    elif is_synthetic_legacy:
        provenance = "SYNTHETIC"
    elif is_real_full:
        provenance = "REAL-FULL"
    elif is_real_3day:
        provenance = "REAL-3DAY"
    elif is_real:
        provenance = "REAL"
    else:
        provenance = "UNLABELED"

    rows: Union[int, str] = "N/A"
    date_range = "2026-06-24 to 2026-12-08" if is_synth else "2024-01-01 to 2024-01-26"
    stocks = "RELIANCE, HDFCBANK, TCS"

    if path.suffix.lower() == ".csv":
        df = pd.read_csv(path)
        rows = len(df)
        if "Ticker" in df.columns:
            stocks = ", ".join(sorted(df["Ticker"].astype(str).unique()))
    elif path.suffix.lower() == ".parquet":
        df = pd.read_parquet(path)
        rows = len(df)
        if "Ticker" in df.columns:
            stocks = ", ".join(sorted(df["Ticker"].astype(str).unique()))
    elif path.suffix.lower() == ".json":
        with open(path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        if isinstance(payload, list):
            rows = len(payload)
        elif isinstance(payload, dict):
            if "checks" in payload:
                rows = len(payload["checks"])
                stocks = "RELIANCE"
            elif "ticker" in payload:
                rows = 1
                stocks = str(payload["ticker"])
                date_range = f"{payload.get('sample_start_date')} to {payload.get('sample_end_date')}"
            else:
                rows = 1

    if "RELIANCE" in name.upper():
        stocks = "RELIANCE"
    elif "HDFCBANK" in name.upper():
        stocks = "HDFCBANK"
    elif "TCS" in name.upper():
        stocks = "TCS"
    elif "audit" in name.lower():
        stocks = "RELIANCE"

    source = (
        "Derived from 120-day SYNTH dataset (src/synth_data.py)"
        if provenance == "SYNTH"
        else (
            "Derived from legacy synthetic 20-day sample CSVs"
            if provenance == "SYNTHETIC"
            else ("Derived from real NSE 1-min OHLCV" if provenance.startswith("REAL") else "Unknown")
        )
    )

    return {
        "artifact_type": "table",
        "path": path.as_posix(),
        "real_or_synthetic": provenance,
        "source": source,
        "date_range": date_range,
        "stocks": stocks,
        "rows": rows,
    }


def _infer_figure_info(path: Path) -> Dict[str, Any]:
    """Extract provenance metadata for a figure PNG in reports/figures/."""
    name = path.name
    if "SYNTHETIC" in name.upper():
        provenance = "SYNTHETIC"
        source = "Rendered from synthetic 20-day sample data (title tagged [SYNTHETIC])"
    elif "REAL" in name.upper():
        provenance = "REAL"
        source = "Rendered from real NSE 1-min OHLCV data (title tagged [REAL])"
    else:
        provenance = "UNLABELED"
        source = "Unlabeled figure"

    idx_prefix = name.split("_")[0]
    if idx_prefix in {"01", "02", "03", "04", "05"}:
        stocks = "RELIANCE"
    else:
        stocks = "RELIANCE, HDFCBANK, TCS"

    return {
        "artifact_type": "figure",
        "path": path.as_posix(),
        "real_or_synthetic": provenance,
        "source": source,
        "date_range": "2024-01-01 to 2024-01-26",
        "stocks": stocks,
        "rows": "N/A (300 DPI PNG)",
    }


def build_provenance_table(
    base_dir: Optional[Union[str, Path]] = None,
) -> pd.DataFrame:
    """Scan data/ and reports/ to construct the Gate 0 provenance inventory table."""
    root = Path(base_dir) if base_dir else Path(".")
    records: List[Dict[str, Any]] = []

    data_dir = root / "data"
    if data_dir.exists():
        for p in sorted(data_dir.rglob("*")):
            if p.is_file() and p.suffix.lower() in {".csv", ".parquet", ".pq"}:
                records.append(_infer_dataset_info(p))

    tables_dir = root / "reports" / "tables"
    if tables_dir.exists():
        for p in sorted(tables_dir.glob("*")):
            if p.is_file() and p.name != ".gitkeep" and p.name != "data_provenance.csv":
                records.append(_infer_table_info(p))

    figures_dir = root / "reports" / "figures"
    if figures_dir.exists():
        for p in sorted(figures_dir.glob("*")):
            if p.is_file() and p.suffix.lower() in {".png", ".pdf", ".svg"}:
                records.append(_infer_figure_info(p))

    posters_dir = root / "reports" / "posters"
    if posters_dir.exists():
        for p in sorted(posters_dir.glob("*")):
            if p.is_file() and p.suffix.lower() in {".png", ".pdf"}:
                prov = "SYNTH" if "SYNTH" in p.name else ("REAL-FULL" if "REAL-FULL" in p.name else "SYNTH")
                records.append({
                    "artifact_type": "poster",
                    "path": p.as_posix(),
                    "real_or_synthetic": prov,
                    "source": "src/stage7_poster_pdf.py (841 x 1189 mm A0 portrait)",
                    "date_range": "2026-06-24 to 2026-12-08",
                    "stocks": "RELIANCE, HDFCBANK, TCS",
                    "rows": "N/A (A0 Poster)",
                })

    df = pd.DataFrame(records)
    return df


def save_provenance_outputs(
    base_dir: Optional[Union[str, Path]] = None,
) -> Path:
    """Write provenance inventory to reports/tables/data_provenance.csv and docs/data_provenance.md."""
    root = Path(base_dir) if base_dir else Path(".")
    df = build_provenance_table(root)

    csv_path = root / "reports" / "tables" / "data_provenance.csv"
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False)

    md_path = root / "docs" / "data_provenance.md"
    md_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Data & Artifact Provenance Table",
        "",
        "Complete inventory of every dataset in `data/` and every table, figure, and poster in `reports/`.",
        "",
        "| Artifact Type | Path | Mode Tag | Source | Date Range | Stocks | Rows |",
        "|---|---|---|---|---|---|---|",
    ]
    for _, r in df.iterrows():
        lines.append(
            f"| {r['artifact_type']} | `{r['path']}` | **{r['real_or_synthetic']}** | "
            f"{r['source']} | {r['date_range']} | {r['stocks']} | {r['rows']} |"
        )
    lines.extend([
        "",
        "---",
        "",
        "## AI-Use & Research Integrity Disclosure",
        "",
        "Generative AI coding and writing assistants were used to assist with boilerplate code structuring, "
        "unit test scaffolding, documentation formatting, and Matplotlib poster layout. All experimental designs, "
        "anti-circularity protocols, non-lookahead guarantees, statistical hypothesis formulations, data audits, "
        "interpretation of positive and negative results, and final scientific accountability remain exclusively with "
        "the human researcher (Prathmesh Bunde). No fabricated data, citations, or unverified results are included.",
    ])
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    logger.info("Saved provenance table to %s and %s (%d items)", csv_path, md_path, len(df))
    return csv_path
