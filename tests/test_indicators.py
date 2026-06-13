"""Test indikator & volume pada data sintetis (tanpa jaringan)."""
import numpy as np
import pandas as pd

from src.analysis.indicators import ema, rsi, macd, atr, adx, compute_indicators
from src.analysis.volume import rvol, compute_volume
from src.analysis.volume_profile import volume_profile


def _trend_df(n=250, start=100.0, step=0.5, noise=0.3, seed=1):
    rng = np.random.default_rng(seed)
    close = start + np.cumsum(np.full(n, step) + rng.normal(0, noise, n))
    high = close + rng.uniform(0.1, 0.5, n)
    low = close - rng.uniform(0.1, 0.5, n)
    open_ = close - rng.normal(0, 0.2, n)
    vol = rng.uniform(1000, 3000, n)
    idx = pd.date_range("2024-01-01", periods=n, freq="h", tz="UTC")
    return pd.DataFrame({"open": open_, "high": high, "low": low,
                         "close": close, "volume": vol}, index=idx)


def test_ema_monotonic_uptrend():
    df = _trend_df()
    e = ema(df["close"], 20)
    assert e.iloc[-1] > e.iloc[-50]


def test_rsi_bounds():
    df = _trend_df()
    r = rsi(df["close"], 14)
    assert (r.dropna() >= 0).all() and (r.dropna() <= 100).all()


def test_macd_keys():
    df = _trend_df()
    m = macd(df["close"])
    assert set(m.keys()) == {"macd", "signal", "hist"}


def test_atr_positive():
    df = _trend_df()
    a = atr(df, 14).dropna()
    assert (a > 0).all()


def test_adx_range():
    df = _trend_df()
    a = adx(df, 14).dropna()
    assert (a >= 0).all() and (a <= 100).all()


def test_compute_indicators_uptrend_bullish():
    df = _trend_df()
    ind = compute_indicators(df)
    assert ind["valid"]
    # uptrend -> EMA score positif
    assert ind["scores"]["ema"] > 0
    assert "lights" in ind and "macd" in ind["lights"]


def test_rvol_reasonable():
    df = _trend_df()
    rv = rvol(df, 20)
    assert rv > 0


def test_volume_profile_poc_in_range():
    df = _trend_df()
    vp = volume_profile(df)
    assert vp["valid"]
    assert df["low"].min() <= vp["poc"] <= df["high"].max()
    assert vp["val"] <= vp["vah"]


def test_compute_indicators_invalid_short():
    df = _trend_df(n=10)
    assert compute_indicators(df)["valid"] is False
