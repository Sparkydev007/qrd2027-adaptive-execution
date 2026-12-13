"""Real market data ingestion adapters for Indian equities (NSE).

Supports:
(a) Upstox Historical Candle API v2
(b) Angel One SmartAPI historical candle endpoint
(c) Offline CSV / Parquet files

All API credentials are read exclusively from environment variables.
Never hardcode or commit API keys, secrets, or access tokens.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union

import pandas as pd
import requests

from src.data_loader import REQUIRED_OHLCV_COLUMNS, load_raw_data, validate_required_columns

logger = logging.getLogger(__name__)

# Default NSE equity instrument keys for Upstox v2 API (ISIN-based)
DEFAULT_UPSTOX_INSTRUMENT_KEYS: Dict[str, str] = {
    "RELIANCE": "NSE_EQ|INE002A01018",
    "HDFCBANK": "NSE_EQ|INE040A01034",
    "TCS": "NSE_EQ|INE467B01029",
}

# Default NSE equity symbol tokens for Angel One SmartAPI
DEFAULT_ANGELONE_SYMBOL_TOKENS: Dict[str, str] = {
    "RELIANCE": "2885",
    "HDFCBANK": "1333",
    "TCS": "11536",
}

UPSTOX_REQUIRED_ENV_VARS: Tuple[str, ...] = ("UPSTOX_ACCESS_TOKEN",)
ANGELONE_REQUIRED_ENV_VARS: Tuple[str, ...] = (
    "ANGELONE_API_KEY",
    "ANGELONE_CLIENT_CODE",
    "ANGELONE_JWT_TOKEN",
)
ANGELONE_LOGIN_ENV_VARS: Tuple[str, ...] = (
    "ANGELONE_API_KEY",
    "ANGELONE_CLIENT_CODE",
    "ANGELONE_MPIN",
    "ANGELONE_TOTP",
)


class MissingCredentialsError(RuntimeError):
    """Raised when required broker API environment variables are missing."""


@dataclass(frozen=True)
class CredentialStatus:
    """Summary of available environment-variable credentials for a data provider."""

    provider: str
    configured: bool
    missing_env_vars: List[str]
    present_env_vars: List[str]


def check_credentials(provider: str) -> CredentialStatus:
    """Check whether required environment variables are set for a provider.

    Args:
        provider: One of 'upstox', 'angelone', or 'offline'.

    Returns:
        CredentialStatus describing present and missing environment variables.
    """
    norm = provider.strip().lower()
    if norm in {"offline", "csv", "parquet"}:
        return CredentialStatus(
            provider=norm,
            configured=True,
            missing_env_vars=[],
            present_env_vars=[],
        )

    if norm == "upstox":
        required = list(UPSTOX_REQUIRED_ENV_VARS)
        present = [v for v in required if os.environ.get(v)]
        missing = [v for v in required if not os.environ.get(v)]
        return CredentialStatus(
            provider="upstox",
            configured=len(missing) == 0,
            missing_env_vars=missing,
            present_env_vars=present,
        )

    if norm in {"angelone", "angel_one", "smartapi"}:
        # Either pre-issued JWT token OR (MPIN + TOTP) alongside API_KEY & CLIENT_CODE
        jwt_present = all(bool(os.environ.get(v)) for v in ANGELONE_REQUIRED_ENV_VARS)
        login_present = all(bool(os.environ.get(v)) for v in ANGELONE_LOGIN_ENV_VARS)
        if jwt_present:
            return CredentialStatus(
                provider="angelone",
                configured=True,
                missing_env_vars=[],
                present_env_vars=list(ANGELONE_REQUIRED_ENV_VARS),
            )
        if login_present:
            return CredentialStatus(
                provider="angelone",
                configured=True,
                missing_env_vars=[],
                present_env_vars=list(ANGELONE_LOGIN_ENV_VARS),
            )
        all_candidates = list(dict.fromkeys([*ANGELONE_REQUIRED_ENV_VARS, *ANGELONE_LOGIN_ENV_VARS]))
        present = [v for v in all_candidates if os.environ.get(v)]
        missing = [v for v in ANGELONE_REQUIRED_ENV_VARS if not os.environ.get(v)]
        return CredentialStatus(
            provider="angelone",
            configured=False,
            missing_env_vars=missing,
            present_env_vars=present,
        )

    raise ValueError(f"Unsupported data provider: '{provider}'. Expected 'upstox', 'angelone', or 'offline'.")


def _chunk_date_ranges(date_start: str, date_end: str, max_days: int = 30) -> List[Tuple[str, str]]:
    """Split [date_start, date_end] into inclusive chunks respecting API window limits."""
    start_dt = datetime.strptime(date_start, "%Y-%m-%d").date()
    end_dt = datetime.strptime(date_end, "%Y-%m-%d").date()
    if start_dt > end_dt:
        raise ValueError(f"date_start ({date_start}) must be <= date_end ({date_end}).")

    chunks: List[Tuple[str, str]] = []
    curr = start_dt
    while curr <= end_dt:
        chunk_end = min(end_dt, curr + timedelta(days=max_days - 1))
        chunks.append((curr.strftime("%Y-%m-%d"), chunk_end.strftime("%Y-%m-%d")))
        curr = chunk_end + timedelta(days=1)
    return chunks


def fetch_upstox_historical_candles(
    symbol: str,
    date_start: str,
    date_end: str,
    instrument_key: Optional[str] = None,
    interval: str = "1minute",
    timeout_seconds: int = 30,
) -> pd.DataFrame:
    """Fetch 1-minute historical OHLCV candles from Upstox API v2.

    Requires environment variable ``UPSTOX_ACCESS_TOKEN``.

    Args:
        symbol: NSE equity symbol (e.g., 'RELIANCE').
        date_start: Inclusive start date 'YYYY-MM-DD'.
        date_end: Inclusive end date 'YYYY-MM-DD'.
        instrument_key: Upstox instrument key (e.g., 'NSE_EQ|INE002A01018').
        interval: Upstox candle interval (default: '1minute').
        timeout_seconds: HTTP request timeout.

    Returns:
        DataFrame with standardized columns ['timestamp', 'open', 'high', 'low', 'close', 'volume'].
    """
    status = check_credentials("upstox")
    if not status.configured:
        raise MissingCredentialsError(
            "Missing Upstox credentials. Set environment variable(s): "
            + ", ".join(status.missing_env_vars)
        )

    token = os.environ["UPSTOX_ACCESS_TOKEN"]
    inst_key = instrument_key or DEFAULT_UPSTOX_INSTRUMENT_KEYS.get(symbol.upper())
    if not inst_key:
        raise ValueError(
            f"No Upstox instrument_key mapping for '{symbol}'. Pass instrument_key explicitly."
        )

    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {token}",
    }

    all_candles: List[Sequence[object]] = []
    for chunk_start, chunk_end in _chunk_date_ranges(date_start, date_end, max_days=30):
        # Upstox v2 historical candle path uses to_date before from_date
        url = (
            f"https://api.upstox.com/v2/historical-candle/"
            f"{inst_key}/{interval}/{chunk_end}/{chunk_start}"
        )
        logger.info("Requesting Upstox candles for %s (%s to %s)", symbol, chunk_start, chunk_end)
        resp = requests.get(url, headers=headers, timeout=timeout_seconds)
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("status") != "success":
            raise RuntimeError(f"Upstox API error for {symbol}: {payload}")
        candles = payload.get("data", {}).get("candles", [])
        all_candles.extend(candles)

    if not all_candles:
        return pd.DataFrame(columns=REQUIRED_OHLCV_COLUMNS)

    # Upstox candle array: [timestamp, open, high, low, close, volume, oi]
    df = pd.DataFrame(
        [c[:6] for c in all_candles],
        columns=["timestamp", "open", "high", "low", "close", "volume"],
    )
    df["volume"] = df["volume"].astype(int)
    return df


def fetch_angelone_historical_candles(
    symbol: str,
    date_start: str,
    date_end: str,
    symbol_token: Optional[str] = None,
    exchange: str = "NSE",
    interval: str = "ONE_MINUTE",
    timeout_seconds: int = 30,
) -> pd.DataFrame:
    """Fetch 1-minute historical OHLCV candles from Angel One SmartAPI.

    Requires environment variables:
    - ``ANGELONE_API_KEY``
    - ``ANGELONE_CLIENT_CODE``
    - ``ANGELONE_JWT_TOKEN`` (or ``ANGELONE_MPIN`` + ``ANGELONE_TOTP``)

    Args:
        symbol: NSE equity symbol (e.g., 'RELIANCE').
        date_start: Inclusive start date 'YYYY-MM-DD'.
        date_end: Inclusive end date 'YYYY-MM-DD'.
        symbol_token: Angel One numeric symbol token (e.g., '2885').
        exchange: Exchange code (default: 'NSE').
        interval: SmartAPI interval string (default: 'ONE_MINUTE').
        timeout_seconds: HTTP request timeout.

    Returns:
        DataFrame with standardized columns ['timestamp', 'open', 'high', 'low', 'close', 'volume'].
    """
    status = check_credentials("angelone")
    if not status.configured:
        raise MissingCredentialsError(
            "Missing Angel One SmartAPI credentials. Set environment variable(s): "
            + ", ".join(status.missing_env_vars)
        )

    api_key = os.environ["ANGELONE_API_KEY"]
    client_code = os.environ["ANGELONE_CLIENT_CODE"]
    jwt_token = os.environ.get("ANGELONE_JWT_TOKEN")

    if not jwt_token:
        # Authenticate via SmartAPI loginByPassword endpoint using MPIN + TOTP
        login_url = "https://apiconnect.angelone.in/rest/auth/angelbroking/user/v1/loginByPassword"
        login_headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-UserType": "USER",
            "X-SourceID": "WEB",
            "X-ClientLocalIP": os.environ.get("ANGELONE_LOCAL_IP", "127.0.0.1"),
            "X-ClientPublicIP": os.environ.get("ANGELONE_PUBLIC_IP", "127.0.0.1"),
            "X-MACAddress": os.environ.get("ANGELONE_MAC_ADDRESS", "00:00:00:00:00:00"),
            "X-PrivateKey": api_key,
        }
        login_payload = {
            "clientcode": client_code,
            "password": os.environ["ANGELONE_MPIN"],
            "totp": os.environ["ANGELONE_TOTP"],
        }
        login_resp = requests.post(
            login_url, json=login_payload, headers=login_headers, timeout=timeout_seconds
        )
        login_resp.raise_for_status()
        login_data = login_resp.json()
        if not login_data.get("status"):
            raise RuntimeError(f"Angel One login failed: {login_data}")
        jwt_token = login_data["data"]["jwtToken"]

    tok = symbol_token or DEFAULT_ANGELONE_SYMBOL_TOKENS.get(symbol.upper())
    if not tok:
        raise ValueError(
            f"No Angel One symbol_token mapping for '{symbol}'. Pass symbol_token explicitly."
        )

    candle_url = "https://apiconnect.angelone.in/rest/secure/angelbroking/historical/v1/getCandleData"
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Authorization": f"Bearer {jwt_token}",
        "X-UserType": "USER",
        "X-SourceID": "WEB",
        "X-ClientLocalIP": os.environ.get("ANGELONE_LOCAL_IP", "127.0.0.1"),
        "X-ClientPublicIP": os.environ.get("ANGELONE_PUBLIC_IP", "127.0.0.1"),
        "X-MACAddress": os.environ.get("ANGELONE_MAC_ADDRESS", "00:00:00:00:00:00"),
        "X-PrivateKey": api_key,
    }

    all_candles: List[Sequence[object]] = []
    # SmartAPI caps 1-minute history at ~30 days per call
    for chunk_start, chunk_end in _chunk_date_ranges(date_start, date_end, max_days=30):
        body = {
            "exchange": exchange,
            "symboltoken": tok,
            "interval": interval,
            "fromdate": f"{chunk_start} 09:15",
            "todate": f"{chunk_end} 15:30",
        }
        logger.info("Requesting SmartAPI candles for %s (%s to %s)", symbol, chunk_start, chunk_end)
        resp = requests.post(candle_url, json=body, headers=headers, timeout=timeout_seconds)
        resp.raise_for_status()
        payload = resp.json()
        if not payload.get("status"):
            raise RuntimeError(f"Angel One SmartAPI error for {symbol}: {payload}")
        all_candles.extend(payload.get("data") or [])

    if not all_candles:
        return pd.DataFrame(columns=REQUIRED_OHLCV_COLUMNS)

    df = pd.DataFrame(
        [c[:6] for c in all_candles],
        columns=["timestamp", "open", "high", "low", "close", "volume"],
    )
    df["volume"] = df["volume"].astype(int)
    return df


def load_offline_ohlcv(
    file_path: Union[str, Path],
    column_map: Optional[Dict[str, str]] = None,
) -> pd.DataFrame:
    """Load real 1-minute OHLCV data from a user-supplied offline CSV or Parquet file.

    Args:
        file_path: Path to CSV or Parquet file.
        column_map: Optional mapping from source column names to canonical
            ['timestamp', 'open', 'high', 'low', 'close', 'volume'].

    Returns:
        Standardized DataFrame validated for required OHLCV columns.
    """
    df = load_raw_data(file_path)
    if column_map:
        normalized_map = {k.strip().lower(): v.strip().lower() for k, v in column_map.items()}
        df = df.rename(columns=normalized_map)
    validate_required_columns(df, REQUIRED_OHLCV_COLUMNS)
    return df[list(REQUIRED_OHLCV_COLUMNS)].copy()


def fetch_ohlcv(
    symbol: str,
    provider: str,
    date_start: str,
    date_end: str,
    offline_path: Optional[Union[str, Path]] = None,
    output_path: Optional[Union[str, Path]] = None,
) -> pd.DataFrame:
    """Unified dispatcher for fetching real NSE 1-minute OHLCV data.

    Args:
        symbol: NSE equity symbol.
        provider: 'upstox', 'angelone', or 'offline'.
        date_start: Start date 'YYYY-MM-DD'.
        date_end: End date 'YYYY-MM-DD'.
        offline_path: Path when provider == 'offline'.
        output_path: Optional destination CSV/Parquet path to persist raw fetched bars.

    Returns:
        Raw OHLCV DataFrame.
    """
    norm = provider.strip().lower()
    if norm == "upstox":
        df = fetch_upstox_historical_candles(symbol=symbol, date_start=date_start, date_end=date_end)
    elif norm in {"angelone", "angel_one", "smartapi"}:
        df = fetch_angelone_historical_candles(symbol=symbol, date_start=date_start, date_end=date_end)
    elif norm in {"offline", "csv", "parquet"}:
        if offline_path is None:
            raise ValueError("offline_path must be provided when provider='offline'.")
        df = load_offline_ohlcv(offline_path)
    else:
        raise ValueError(f"Unknown provider '{provider}'.")

    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.suffix.lower() == ".parquet":
            df.to_parquet(out, index=False)
        else:
            df.to_csv(out, index=False)
        logger.info("Saved fetched raw data for %s to %s (%d rows)", symbol, out, len(df))

    return df
