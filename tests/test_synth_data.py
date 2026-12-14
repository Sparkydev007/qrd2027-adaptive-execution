"""Unit tests for src.synth_data module (Stage 0)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.synth_data import generate, load_config, validate_config


def test_synth_data_config_valid():
    """Config synthetic_data section validates cleanly."""
    cfg = load_config("config/config.yaml")
    validate_config(cfg)
    assert cfg["data_mode"] == "SYNTHETIC"
    assert cfg["n_days"] == 120
    assert cfg["session"]["bars_per_day"] == 375


def test_synth_data_deterministic_and_valid_ohlcv():
    """Generator is deterministic under fixed seed and satisfies OHLC + 375 bars/day."""
    cfg = load_config("config/config.yaml")
    cfg = dict(cfg)
    cfg["n_days"] = 3
    res1 = generate(cfg, seed=42)
    res2 = generate(cfg, seed=42)

    for sym in ["RELIANCE", "HDFCBANK", "TCS"]:
        df1 = res1.ohlcv[sym]
        df2 = res2.ohlcv[sym]
        pd.testing.assert_frame_equal(df1, df2)
        assert len(df1) == 3 * 375
        assert (df1["high"] >= df1["low"]).all()
        assert (df1["high"] >= df1["open"]).all()
        assert (df1["high"] >= df1["close"]).all()
        assert (df1["low"] <= df1["open"]).all()
        assert (df1["low"] <= df1["close"]).all()
        assert (df1["volume"] >= 0).all()
        assert str(df1.index.tz) == "Asia/Kolkata"
