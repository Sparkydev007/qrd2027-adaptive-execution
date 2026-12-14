"""Unit tests for src.data_fetch module (Gate 0)."""

from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from src.data_fetch import (
    MissingCredentialsError,
    check_credentials,
    fetch_angelone_historical_candles,
    fetch_ohlcv,
    fetch_upstox_historical_candles,
    load_offline_ohlcv,
)


def test_check_credentials_missing_upstox(monkeypatch):
    """Missing Upstox token must report configured=False cleanly."""
    monkeypatch.delenv("UPSTOX_ACCESS_TOKEN", raising=False)
    status = check_credentials("upstox")
    assert status.configured is False
    assert "UPSTOX_ACCESS_TOKEN" in status.missing_env_vars


def test_check_credentials_present_upstox(monkeypatch):
    """Present Upstox token must report configured=True."""
    monkeypatch.setenv("UPSTOX_ACCESS_TOKEN", "dummy_token_for_test")
    status = check_credentials("upstox")
    assert status.configured is True
    assert status.missing_env_vars == []


def test_check_credentials_missing_angelone(monkeypatch):
    """Missing Angel One SmartAPI credentials must report configured=False."""
    for var in [
        "ANGELONE_API_KEY",
        "ANGELONE_CLIENT_CODE",
        "ANGELONE_JWT_TOKEN",
        "ANGELONE_MPIN",
        "ANGELONE_TOTP",
    ]:
        monkeypatch.delenv(var, raising=False)
    status = check_credentials("angelone")
    assert status.configured is False
    assert "ANGELONE_API_KEY" in status.missing_env_vars


def test_fetch_upstox_raises_without_credentials(monkeypatch):
    """Upstox fetcher must fail loudly with MissingCredentialsError when env var absent."""
    monkeypatch.delenv("UPSTOX_ACCESS_TOKEN", raising=False)
    with pytest.raises(MissingCredentialsError, match="UPSTOX_ACCESS_TOKEN"):
        fetch_upstox_historical_candles("RELIANCE", "2024-01-01", "2024-01-05")


def test_fetch_angelone_raises_without_credentials(monkeypatch):
    """Angel One fetcher must fail loudly when env vars are missing."""
    monkeypatch.delenv("ANGELONE_API_KEY", raising=False)
    monkeypatch.delenv("ANGELONE_CLIENT_CODE", raising=False)
    monkeypatch.delenv("ANGELONE_JWT_TOKEN", raising=False)
    with pytest.raises(MissingCredentialsError, match="ANGELONE_API_KEY"):
        fetch_angelone_historical_candles("RELIANCE", "2024-01-01", "2024-01-05")


def test_fetch_upstox_mocked_response(monkeypatch):
    """Mocked Upstox v2 historical candle response parses into standard OHLCV schema."""
    monkeypatch.setenv("UPSTOX_ACCESS_TOKEN", "test_tok")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "status": "success",
        "data": {
            "candles": [
                ["2024-01-01T09:15:00+05:30", 2580.0, 2585.0, 2579.0, 2583.5, 12000, 0],
                ["2024-01-01T09:16:00+05:30", 2583.5, 2586.0, 2582.0, 2584.0, 9500, 0],
            ]
        },
    }
    mock_resp.raise_for_status.return_value = None

    with patch("src.data_fetch.requests.get", return_value=mock_resp) as mock_get:
        df = fetch_upstox_historical_candles("RELIANCE", "2024-01-01", "2024-01-02")
        assert mock_get.called
        assert list(df.columns) == ["timestamp", "open", "high", "low", "close", "volume"]
        assert len(df) == 2
        assert df["volume"].iloc[0] == 12000


def test_load_offline_ohlcv_csv_and_column_map():
    """Offline loader handles CSV files and column remapping."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        p = Path(tmp_dir) / "real_reliance.csv"
        pd.DataFrame({
            "DateTime": ["2024-01-01 09:15:00+05:30"],
            "Open": [2500.0],
            "High": [2505.0],
            "Low": [2498.0],
            "Close": [2502.0],
            "Vol": [1500],
        }).to_csv(p, index=False)

        df = load_offline_ohlcv(p, column_map={"datetime": "timestamp", "vol": "volume"})
        assert list(df.columns) == ["timestamp", "open", "high", "low", "close", "volume"]
        assert len(df) == 1


def test_fetch_ohlcv_offline_dispatcher():
    """Dispatcher routes provider='offline' cleanly."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        in_p = Path(tmp_dir) / "in.csv"
        out_p = Path(tmp_dir) / "out.parquet"
        pd.DataFrame({
            "timestamp": ["2024-01-01 09:15:00+05:30"],
            "open": [100.0],
            "high": [101.0],
            "low": [99.0],
            "close": [100.5],
            "volume": [500],
        }).to_csv(in_p, index=False)

        df = fetch_ohlcv(
            symbol="RELIANCE",
            provider="offline",
            date_start="2024-01-01",
            date_end="2024-01-01",
            offline_path=in_p,
            output_path=out_p,
        )
        assert len(df) == 1
        assert out_p.exists()
