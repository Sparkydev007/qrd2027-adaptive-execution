"""
SYNTHETIC 1-minute OHLCV generator (module 1: generative core + CLI).

data_mode = SYNTHETIC.  Nothing produced here is real market data and nothing
here is calibrated to Indian markets.  Parameters are stylised-fact defaults
read from config (``synthetic_data`` section).

Independence rule: this module must not import or reference any execution-policy,
backtester or evaluation code.  It only needs numpy, pandas and pyyaml.

Model summary (every component configurable)
--------------------------------------------
Daily layer
  * Market-wide latent regime (calm/normal/stressed): 3-state Markov chain.
  * Daily variance h_d: GARCH(1,1) with variance targeting, updated from the
    realised (regime-scaled) intraday return of the previous day.
    daily_sigma_d = sqrt(h_d) * regime_multiplier[state_d].
  * Overnight gap = gap_scale * daily_sigma_{d-1} * Student-t shock.
Intraday layer (per bar t of day d)
  * bar_sd = daily_sigma_d / sqrt(B) * seasonality(t) * vol_noise_t * (1 + vol_boost * post_jump_state)
  * efficient return = bar_sd * z_t + jump_t
  * z_t = sqrt(rho)*M_t + sqrt(1-rho)*e_t, M_t common market Student-t shock,
    e_t idiosyncratic Student-t shock (both unit variance)
  * vol_noise_t: AR(1) lognormal with E[vol_noise^2] = 1
  * bid-ask bounce: observed log price = efficient log price + c * q_t, q_t = +-1
Volume
  * log daily volume: AR(1) around log(ADV), plus loading on log daily sigma
  * intraday volume = daily volume * U-shaped profile * lognormal multiplier
    coupled to local vol and |shock|, times a post-jump spike
OHLC
  * K sub-steps per bar: Brownian bridge from open to close, scaled by the
    bar's local volatility; high/low from that path.
Causality
  * Everything at bar t is a function of shocks up to bar t and of state
    built from earlier bars/days (GARCH uses previous days only).

Seeds
  * One master seed -> SeedSequence(master).spawn(1 + n_stocks): child 0 is
    the market, child i+1 is stock i (config order).  Each child spawns one
    independent stream per component (see _MARKET_STREAMS / _STOCK_STREAMS).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

MODULE_VERSION = "1.0-module1"
DATA_MODE = "SYNTHETIC"

_MARKET_STREAMS = ("regime", "market_shocks", "market_overnight")
_STOCK_STREAMS = (
    "overnight", "intraday_shocks", "vol_noise", "jump_times", "jump_sizes",
    "bounce", "gap", "zero_volume", "volume_daily", "volume_intraday",
    "ohlc_bridge", "calibration",
)


# --------------------------------------------------------------------------- #
# Config
# --------------------------------------------------------------------------- #
def load_config(path: str | Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        full = yaml.safe_load(f)
    if not isinstance(full, dict) or "synthetic_data" not in full:
        raise KeyError(f"'synthetic_data' section not found in {path}")
    return full["synthetic_data"]


def config_hash(cfg: dict) -> str:
    blob = json.dumps(cfg, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def validate_config(cfg: dict) -> None:
    errs: list[str] = []
    try:
        names = list(cfg["regimes"]["names"])
        P = np.asarray(cfg["regimes"]["transition_matrix"], dtype=float)
        if P.shape != (len(names), len(names)):
            errs.append("regimes.transition_matrix shape must match regimes.names")
        else:
            if (P < 0).any() or (P > 1).any():
                errs.append("transition probabilities must be in [0, 1]")
            if not np.allclose(P.sum(axis=1), 1.0, atol=1e-9):
                errs.append("each transition_matrix row must sum to 1")
        for n in names:
            if n not in cfg["regimes"]["vol_multiplier"]:
                errs.append(f"regimes.vol_multiplier missing '{n}'")
        init = cfg["regimes"].get("initial_state", "stationary")
        if init != "stationary" and init not in names:
            errs.append("regimes.initial_state must be 'stationary' or a regime name")
        g = cfg["daily_vol"]["garch"]
        if not (g["alpha"] >= 0 and g["beta"] >= 0 and g["alpha"] + g["beta"] < 1):
            errs.append("GARCH needs alpha, beta >= 0 and alpha + beta < 1")
        for key in (("overnight", "dof"), ("intraday", "shock_dof")):
            if cfg[key[0]][key[1]] <= 2:
                errs.append(f"{key[0]}.{key[1]} must be > 2 (finite variance)")
        if abs(cfg["intraday"]["vol_noise"]["phi"]) >= 1:
            errs.append("intraday.vol_noise.phi must satisfy |phi| < 1")
        if abs(cfg["volume"]["daily_ar1"]["phi"]) >= 1:
            errs.append("volume.daily_ar1.phi must satisfy |phi| < 1")
        if not (0 <= cfg["market"]["target_daily_corr"] < 1):
            errs.append("market.target_daily_corr must be in [0, 1)")
        if cfg["ohlc"]["substeps"] < 2:
            errs.append("ohlc.substeps must be >= 2")
        if cfg["n_days"] < 1:
            errs.append("n_days must be >= 1")
        if cfg["session"]["bars_per_day"] < 2:
            errs.append("session.bars_per_day must be >= 2")
        if not cfg["stocks"]:
            errs.append("at least one stock required")
        if cfg.get("data_mode", DATA_MODE) != DATA_MODE:
            errs.append("data_mode must be SYNTHETIC")
    except KeyError as e:  # missing key
        errs.append(f"missing config key: {e}")
    if errs:
        raise ValueError("Invalid synthetic_data config:\n  - " + "\n  - ".join(errs))


# --------------------------------------------------------------------------- #
# Calendar / timestamps
# --------------------------------------------------------------------------- #
def trading_dates(end_date, n_days: int, holidays) -> list[date]:
    """Last n_days weekdays (not in holidays) on or before end_date, ascending."""
    hol = {date.fromisoformat(str(h)) for h in (holidays or [])}
    d = date.fromisoformat(str(end_date))
    out: list[date] = []
    while len(out) < n_days:
        if d.weekday() < 5 and d not in hol:
            out.append(d)
        d -= timedelta(days=1)
    return out[::-1]


def build_timestamps(dates: list[date], open_time: str, bars: int, tz: str) -> pd.DatetimeIndex:
    hh, mm = (int(x) for x in open_time.split(":"))
    parts = []
    for d in dates:
        start = pd.Timestamp(year=d.year, month=d.month, day=d.day, hour=hh, minute=mm, tz=tz)
        parts.append(pd.date_range(start, periods=bars, freq="min"))
    return parts[0].append(parts[1:]) if len(parts) > 1 else parts[0]


# --------------------------------------------------------------------------- #
# Building blocks
# --------------------------------------------------------------------------- #
def _std_t(rng: np.random.Generator, dof: float, size) -> np.ndarray:
    """Student-t scaled to unit variance."""
    return rng.standard_t(dof, size=size) / np.sqrt(dof / (dof - 2.0))


def make_rngs(master_seed: int, n_stocks: int):
    """Return (market_rngs, [stock_rngs...]) using SeedSequence spawning."""
    root = np.random.SeedSequence(int(master_seed))
    kids = root.spawn(1 + n_stocks)
    market = {
        name: np.random.default_rng(ss)
        for name, ss in zip(_MARKET_STREAMS, kids[0].spawn(len(_MARKET_STREAMS)))
    }
    stocks = [
        {name: np.random.default_rng(ss) for name, ss in zip(_STOCK_STREAMS, k.spawn(len(_STOCK_STREAMS)))}
        for k in kids[1:]
    ]
    return market, stocks


def stationary_distribution(P: np.ndarray) -> np.ndarray:
    w, v = np.linalg.eig(P.T)
    i = int(np.argmin(np.abs(w - 1.0)))
    pi = np.abs(np.real(v[:, i]))
    return pi / pi.sum()


def simulate_regimes(P, n_days: int, rng: np.random.Generator, initial) -> np.ndarray:
    P = np.asarray(P, dtype=float)
    k = len(P)
    u = rng.random(n_days)  # u[0] picks the initial state when 'stationary'
    if initial == "stationary":
        s0 = int(min(np.searchsorted(np.cumsum(stationary_distribution(P)), u[0], side="right"), k - 1))
    else:
        s0 = int(initial)
    cum = np.cumsum(P, axis=1)
    states = np.empty(n_days, dtype=int)
    states[0] = s0
    for d in range(1, n_days):
        states[d] = min(int(np.searchsorted(cum[states[d - 1]], u[d], side="right")), k - 1)
    return states


def vol_seasonality(n: int, open_amp: float, open_tau: float, close_amp: float, close_tau: float) -> np.ndarray:
    """U-shaped volatility multiplier, RMS-normalised so mean(s^2) = 1."""
    t = np.arange(n, dtype=float)
    s = 1.0 + open_amp * np.exp(-t / open_tau) + close_amp * np.exp(-(n - 1 - t) / close_tau)
    return s / np.sqrt(np.mean(s ** 2))


def volume_profile(n: int, open_amp: float, open_tau: float, close_amp: float, close_tau: float) -> np.ndarray:
    """U-shaped intraday volume profile, sums to 1."""
    t = np.arange(n, dtype=float)
    p = 1.0 + open_amp * np.exp(-t / open_tau) + close_amp * np.exp(-(n - 1 - t) / close_tau)
    return p / p.sum()


def ar1_log_multiplier(normals: np.ndarray, phi: float, sd: float):
    """
    AR(1) in logs.  normals has length n+1 (first draws the stationary start).
    Returns (log_mult, mult, v) with log_mult = x - v so that E[mult^2] = 1,
    where v = Var(x) = sd^2 / (1 - phi^2).
    """
    n = len(normals) - 1
    v = sd ** 2 / (1.0 - phi ** 2)
    x = np.empty(n)
    prev = np.sqrt(v) * normals[0]
    for i in range(n):
        prev = phi * prev + sd * normals[i + 1]
        x[i] = prev
    lm = x - v
    return lm, np.exp(lm), v


def decaying_state(impulses: np.ndarray, rho: float) -> np.ndarray:
    """j_t = rho * j_{t-1} + impulse_t  (includes the current impulse)."""
    out = np.empty(len(impulses))
    prev = 0.0
    for i, a in enumerate(impulses):
        prev = rho * prev + a
        out[i] = prev
    return out


def round_to_tick(x: np.ndarray, tick: float) -> np.ndarray:
    return np.round(np.round(x / tick) * tick, 6)


def _decimals(tick: float) -> int:
    s = f"{tick:.10f}".rstrip("0")
    return max(2, len(s.split(".")[-1]) if "." in s else 2)


def _git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5)
        return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else "unknown"
    except Exception:
        return "unknown"


# --------------------------------------------------------------------------- #
# Result container
# --------------------------------------------------------------------------- #
@dataclass
class SynthResult:
    ohlcv: dict[str, pd.DataFrame]          # per stock, index = tz-aware timestamp
    latent_daily: pd.DataFrame              # ground-truth diagnostics (NOT for policies)
    latent_jumps: pd.DataFrame              # ground-truth diagnostics (NOT for policies)
    metadata: dict
    regimes: np.ndarray = field(repr=False, default=None)
    regime_names: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Per-stock simulation
# --------------------------------------------------------------------------- #
def _simulate_stock(name: str, scfg: dict, cfg: dict, rngs: dict, states: np.ndarray,
                    M: np.ndarray, Mg: np.ndarray, timestamps: pd.DatetimeIndex) -> dict:
    D = int(cfg["n_days"])
    B = int(cfg["session"]["bars_per_day"])
    K = int(cfg["ohlc"]["substeps"])
    tick = float(cfg["session"]["tick_size"])
    ann = float(cfg["session"]["trading_days_per_year"])
    dpm = float(cfg["session"]["days_per_month"])

    names = list(cfg["regimes"]["names"])
    rm = np.array([cfg["regimes"]["vol_multiplier"][n] for n in names], dtype=float)
    P = np.asarray(cfg["regimes"]["transition_matrix"], dtype=float)

    base_ann = float(scfg.get("base_annual_vol", cfg["daily_vol"]["base_annual_vol"]))
    sigma_base = base_ann / np.sqrt(ann)
    g = cfg["daily_vol"]["garch"]
    alpha, beta, cap = float(g["alpha"]), float(g["beta"]), float(g["eps2_cap"])
    omega = (1.0 - alpha - beta) * sigma_base ** 2

    rho = float(scfg.get("market_corr", cfg["market"]["target_daily_corr"]))
    a, b = np.sqrt(rho), np.sqrt(1.0 - rho)

    dof = float(cfg["intraday"]["shock_dof"])
    dof_on = float(cfg["overnight"]["dof"])
    gap_scale = float(cfg["overnight"]["gap_scale"])

    se = cfg["intraday"]["seasonality"]
    season = vol_seasonality(B, se["open_amp"], se["open_tau"], se["close_amp"], se["close_tau"])
    vp = cfg["volume"]["profile"]
    profile = volume_profile(B, vp["open_amp"], vp["open_tau"], vp["close_amp"], vp["close_tau"])

    c_bounce = float(cfg["intraday"]["bounce_half_spread_bps"]) * 1e-4
    jc = cfg["intraday"]["jumps"]
    p_bar = float(jc["per_month_per_stock"]) / (dpm * B)
    rho_j = float(np.exp(-1.0 / float(jc["decay_bars"])))
    gap_sd = float(cfg["ohlc"]["open_gap_sd_bps"]) * 1e-4
    bridge_scale = float(cfg["ohlc"]["bridge_vol_scale"])

    # ---- pre-draw all randomness (fixed order => deterministic) -------------
    z_idio = _std_t(rngs["intraday_shocks"], dof, (D, B))
    z = a * M + b * z_idio                                           # (D, B) unit variance
    e_on = _std_t(rngs["overnight"], dof_on, D)
    G_std = a * Mg + b * e_on                                        # (D,)

    vn = cfg["intraday"]["vol_noise"]
    lv_flat, vm_flat, v_var = ar1_log_multiplier(rngs["vol_noise"].standard_normal(D * B + 1),
                                                  float(vn["phi"]), float(vn["sd"]))
    lv, vm = lv_flat.reshape(D, B), vm_flat.reshape(D, B)

    zero = rngs["zero_volume"].random((D, B)) < float(cfg["volume"]["zero_volume_rate"])
    zero[:, 0] = False

    jt = rngs["jump_times"].random((D, B)) < p_bar
    jt &= ~zero
    jsign = np.where(rngs["jump_sizes"].random((D, B)) < 0.5, -1.0, 1.0)
    jmult = np.minimum(float(jc["min_mult"]) + rngs["jump_sizes"].exponential(float(jc["exp_scale"]), (D, B)),
                       float(jc["max_mult"]))
    j_cur = decaying_state(jt.ravel().astype(float), rho_j).reshape(D, B)
    j_prev = np.concatenate(([0.0], j_cur.ravel()[:-1])).reshape(D, B)

    s_raw = np.where(rngs["bounce"].random((D, B + 1)) < 0.5, -1.0, 1.0)
    zpos = np.zeros((D, B + 1), dtype=bool)
    zpos[:, 1:] = zero
    idx = np.maximum.accumulate(np.where(zpos, 0, np.arange(B + 1)[None, :]), axis=1)
    q = np.take_along_axis(s_raw, idx, axis=1)                        # sign held through zero-volume bars

    gap = rngs["gap"].standard_normal((D, B)) * gap_sd
    gap[:, 0] = 0.0
    gap[zero] = 0.0

    W = rngs["ohlc_bridge"].standard_normal((D, B, K))

    # ---- daily loop (GARCH needs previous-day realised return) --------------
    kfrac = (np.arange(1, K + 1) / K)[None, :]
    log_open = np.empty((D, B))
    log_close = np.empty((D, B))
    log_hi = np.empty((D, B))
    log_lo = np.empty((D, B))
    sigma_d = np.empty(D)
    jump_ret = np.zeros((D, B))
    eff = float(np.log(float(scfg["start_price"])))
    h = sigma_base ** 2
    vol_boost = float(jc["vol_boost"])
    for d in range(D):
        m = rm[states[d]]
        sigma_d[d] = np.sqrt(h) * m
        G = 0.0 if d == 0 else gap_scale * sigma_d[d - 1] * G_std[d]
        eff_open = eff + G
        bar_sd = sigma_d[d] / np.sqrt(B) * season * vm[d] * (1.0 + vol_boost * j_prev[d])
        bar_sd = np.where(zero[d], 0.0, bar_sd)
        J = jt[d] * jsign[d] * jmult[d] * bar_sd
        jump_ret[d] = J
        r_eff = bar_sd * z[d] + J
        eff_path = eff_open + np.cumsum(r_eff)

        lc = eff_path + c_bounce * q[d, 1:]
        lo0 = eff_open + c_bounce * q[d, 0]
        lopen = np.concatenate(([lo0], lc[:-1])) + gap[d]

        inc = W[d] * (bar_sd[:, None] * bridge_scale / np.sqrt(K))
        cs = np.cumsum(inc, axis=1)
        bridge = cs - kfrac * cs[:, -1:]
        path = lopen[:, None] + (lc - lopen)[:, None] * kfrac + bridge
        log_open[d], log_close[d] = lopen, lc
        log_hi[d] = np.maximum(path.max(axis=1), lopen)
        log_lo[d] = np.minimum(path.min(axis=1), lopen)

        eff = float(eff_path[-1])
        eps2 = min((r_eff.sum() / m) ** 2, cap * h)
        h = omega + alpha * eps2 + beta * h

    # ---- price rounding / consistency ---------------------------------------
    o = round_to_tick(np.exp(log_open), tick)
    c = round_to_tick(np.exp(log_close), tick)
    hi = np.maximum(round_to_tick(np.exp(log_hi), tick), np.maximum(o, c))
    lo = np.minimum(round_to_tick(np.exp(log_lo), tick), np.minimum(o, c))

    # ---- volume -------------------------------------------------------------
    vd = cfg["volume"]["daily_ar1"]
    phi_v, sd_v = float(vd["phi"]), float(vd["sd"])
    var_x = sd_v ** 2 / (1.0 - phi_v ** 2)
    nv = rngs["volume_daily"].standard_normal(D + 1)
    xs = np.empty(D)
    prev = np.sqrt(var_x) * nv[0]
    for i in range(D):
        prev = phi_v * prev + sd_v * nv[i + 1]
        xs[i] = prev
    beta_v = float(cfg["volume"]["daily_vol_beta"])
    pi = stationary_distribution(P)
    mean_log_m = float(np.sum(pi * np.log(rm)))
    ln_vol_d = (np.log(float(scfg["adv"])) - var_x / 2.0 + xs
                + beta_v * (np.log(sigma_d / sigma_base) - mean_log_m))
    vol_day = np.exp(ln_vol_d)

    cp = cfg["volume"]["coupling"]
    c_vol, c_abs, clip_abs, nsd = float(cp["c_vol"]), float(cp["c_abs"]), float(cp["abs_clip"]), float(cp["noise_sd"])
    crng = rngs["calibration"]
    zc = a * _std_t(crng, dof, 200_000) + b * _std_t(crng, dof, 200_000)
    e_abs = float(np.mean(np.exp(c_abs * np.clip(np.abs(zc), 0.0, clip_abs))))
    norm = np.exp(c_vol ** 2 * v_var / 2.0 - c_vol * v_var) * e_abs * np.exp(nsd ** 2 / 2.0)
    mult = np.exp(c_vol * lv + c_abs * np.clip(np.abs(z), 0.0, clip_abs)
                  + nsd * rngs["volume_intraday"].standard_normal((D, B))) / norm
    spike = 1.0 + float(jc["volume_boost"]) * j_cur
    vol = np.rint(vol_day[:, None] * profile[None, :] * mult * spike)
    vol = np.maximum(vol, 1.0)
    vol[zero] = 0.0
    vol = vol.astype(np.int64)

    df = pd.DataFrame({
        "open": o.ravel(), "high": hi.ravel(), "low": lo.ravel(), "close": c.ravel(),
        "volume": vol.ravel(),
    }, index=timestamps)
    df.index.name = "timestamp"

    jd, jb = np.nonzero(jt)
    jumps = pd.DataFrame({
        "timestamp": timestamps[jd * B + jb],
        "stock": name,
        "jump_log_return": jump_ret[jd, jb],
        "size_mult": (jsign * jmult)[jd, jb],
    })
    return {"df": df, "sigma_d": sigma_d, "vol_day": vol_day, "jumps": jumps, "n_zero": int(zero.sum())}


# --------------------------------------------------------------------------- #
# Generation
# --------------------------------------------------------------------------- #
def generate(cfg: dict, seed: int | None = None, prefix: str = "SYNTH_") -> SynthResult:
    validate_config(cfg)
    master = int(cfg["seed"] if seed is None else seed)
    D = int(cfg["n_days"])
    B = int(cfg["session"]["bars_per_day"])
    stocks = list(cfg["stocks"].keys())

    dates = trading_dates(cfg["end_date"], D, cfg.get("holidays", []))
    ts = build_timestamps(dates, cfg["session"]["open_time"], B, cfg["session"]["timezone"])

    market_rngs, stock_rngs = make_rngs(master, len(stocks))
    names = list(cfg["regimes"]["names"])
    init = cfg["regimes"].get("initial_state", "stationary")
    init = init if init == "stationary" else names.index(init)
    states = simulate_regimes(cfg["regimes"]["transition_matrix"], D, market_rngs["regime"], init)

    M = _std_t(market_rngs["market_shocks"], float(cfg["intraday"]["shock_dof"]), (D, B))
    Mg = _std_t(market_rngs["market_overnight"], float(cfg["overnight"]["dof"]), D)

    ohlcv: dict[str, pd.DataFrame] = {}
    daily = pd.DataFrame({"date": [d.isoformat() for d in dates],
                          "regime": [names[s] for s in states]})
    jump_frames = []
    n_zero = {}
    for i, name in enumerate(stocks):
        res = _simulate_stock(name, cfg["stocks"][name], cfg, stock_rngs[i], states, M, Mg, ts)
        ohlcv[name] = res["df"]
        daily[f"sigma_daily_{name}"] = res["sigma_d"]
        daily[f"annualised_vol_{name}"] = res["sigma_d"] * np.sqrt(float(cfg["session"]["trading_days_per_year"]))
        daily[f"target_daily_volume_{name}"] = res["vol_day"]
        jump_frames.append(res["jumps"])
        n_zero[name] = res["n_zero"]
    jumps = pd.concat(jump_frames, ignore_index=True) if jump_frames else pd.DataFrame()

    metadata = {
        "data_mode": DATA_MODE,
        "notice": "SYNTHETIC data. Not real market data. Not calibrated to Indian markets. "
                  "Parameters are stylised-fact defaults; any anchoring uses a 3-session real sample only.",
        "generator": "src/synth_data.py",
        "module_version": MODULE_VERSION,
        "seed": master,
        "seed_scheme": "numpy SeedSequence(master).spawn(1 + n_stocks): child 0 = market, child i+1 = stock i "
                       "(config order); each child spawns one independent stream per component",
        "market_streams": list(_MARKET_STREAMS),
        "stock_streams": list(_STOCK_STREAMS),
        "stock_order": stocks,
        "config_hash_sha256": config_hash(cfg),
        "git_commit": _git_commit(),
        "n_days": D,
        "end_date_config": str(cfg["end_date"]),
        "first_date": dates[0].isoformat(),
        "last_date": dates[-1].isoformat(),
        "holidays": [str(h) for h in cfg.get("holidays", [])],
        "bars_per_day": B,
        "timezone": cfg["session"]["timezone"],
        "tick_size": cfg["session"]["tick_size"],
        "filename_prefix": prefix,
        "zero_volume_bars": n_zero,
        "anchor": {
            "source": "config",
            "confidence": "n/a (no real-sample anchoring applied in this run)",
            "note": "start_price and adv are config placeholders unless --anchor-from-real was used",
        },
        "parameters": cfg,
    }
    return SynthResult(ohlcv=ohlcv, latent_daily=daily, latent_jumps=jumps, metadata=metadata,
                       regimes=states, regime_names=names)


# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #
def write_outputs(result: SynthResult, out_dir: str | Path, tick_size: float, prefix: str = "SYNTH_") -> list[Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    dec = _decimals(tick_size)
    written: list[Path] = []
    for name, df in result.ohlcv.items():
        p = out / f"{prefix}{name}_1min.csv"
        df.to_csv(p, float_format=f"%.{dec}f", date_format="%Y-%m-%d %H:%M:%S%z")
        written.append(p)
    p = out / f"{prefix}latent_daily.csv"
    result.latent_daily.to_csv(p, index=False)
    written.append(p)
    p = out / f"{prefix}latent_jumps.csv"
    result.latent_jumps.to_csv(p, index=False)
    written.append(p)
    meta = dict(result.metadata)
    meta["files"] = [w.name for w in written] + ["generation_metadata.json"]
    p = out / "generation_metadata.json"
    with open(p, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, default=str)
    written.append(p)
    return written


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="python -m src.synth_data",
        description="Generate a SYNTHETIC 1-minute OHLCV dataset (data_mode = SYNTHETIC).",
    )
    ap.add_argument("--config", required=True, help="YAML file containing a 'synthetic_data' section")
    ap.add_argument("--out", required=True, help="output directory (e.g. data/raw)")
    ap.add_argument("--seed", type=int, default=None, help="override master seed from config")
    ap.add_argument("--anchor-from-real", action="store_true", help="(module 4) anchor to real 3-session sample")
    ap.add_argument("--stress", action="store_true", help="(module 5) stressed-regime-heavy dataset")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.anchor_from_real or args.stress:
        print("--anchor-from-real and --stress are not implemented yet (modules 4 and 5).", file=sys.stderr)
        return 2
    cfg = load_config(args.config)
    res = generate(cfg, seed=args.seed)
    files = write_outputs(res, args.out, float(cfg["session"]["tick_size"]))
    m = res.metadata
    print(f"[SYNTHETIC] seed={m['seed']} days={m['n_days']} {m['first_date']}..{m['last_date']} "
          f"stocks={','.join(m['stock_order'])} commit={m['git_commit'][:8]}")
    for f in files:
        print("  wrote", f)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
