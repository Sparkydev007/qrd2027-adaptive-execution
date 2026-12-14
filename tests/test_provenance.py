"""Unit tests for Gate 0 data provenance and SYNTHETIC/REAL artifact labeling."""

from __future__ import annotations

from pathlib import Path
import pandas as pd

from src.provenance import build_provenance_table


def test_provenance_table_covers_all_data_and_reports():
    """Provenance table must inventory every dataset in data/ and every file in reports/."""
    df = build_provenance_table()
    assert not df.empty

    recorded_paths = set(df["path"].tolist())

    # Every CSV/Parquet in data/ must appear
    for p in Path("data").rglob("*"):
        if p.is_file() and p.suffix.lower() in {".csv", ".parquet"}:
            assert p.as_posix() in recorded_paths

    # Every table in reports/tables/ (excluding provenance itself) must appear and be labeled
    valid_prefixes = ("SYNTH_", "SYNTHETIC_", "REAL_", "REAL-FULL_", "REAL-3DAY_")
    for p in Path("reports/tables").glob("*"):
        if p.is_file() and p.name not in {".gitkeep", "data_provenance.csv"}:
            assert p.as_posix() in recorded_paths
            assert p.name.startswith(valid_prefixes), (
                f"Unlabeled table filename in reports/tables/: {p.name}"
            )

    # Every figure in reports/figures/ must appear and be labeled
    for p in Path("reports/figures").glob("*.png"):
        assert p.as_posix() in recorded_paths
        assert any(tag in p.name for tag in ("SYNTH", "SYNTHETIC", "REAL")), (
            f"Unlabeled figure filename in reports/figures/: {p.name}"
        )


def test_provenance_labels_are_valid():
    """Every provenance row must use valid tags: SYNTH, SYNTHETIC, REAL, REAL-3DAY, REAL-FULL, or META."""
    df = build_provenance_table()
    allowed = {"SYNTH", "SYNTHETIC", "REAL", "REAL-3DAY", "REAL-FULL", "META"}
    assert set(df["real_or_synthetic"].unique()).issubset(allowed)
    assert "UNLABELED" not in set(df["real_or_synthetic"].unique())
