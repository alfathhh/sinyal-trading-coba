"""Test regime detection — mock OHLCV BTC + Fear&Greed, tanpa jaringan."""
import numpy as np
import pandas as pd

import src.analysis.regime as rg


def _df(prices, wick=0.01):
    """Bangun DataFrame OHLCV harian sintetis dari array harga close.

    `wick` mengatur lebar high/low relatif close. Structure-break butuh wick
    sempit agar close bisa menyentuh/menembus swing-low 20-bar (di data nyata
    ini terjadi via wick intraday)."""
    close = np.asarray(prices, dtype=float)
    idx = pd.date_range("2024-01-01", periods=len(close), freq="D", tz="UTC")
    high = close * (1 + wick)
    low = close * (1 - wick)
    return pd.DataFrame({"open": close, "high": high, "low": low,
                         "close": close, "volume": np.ones(len(close)) * 1000},
                        index=idx)


def _patch(monkeypatch, daily_df, fng=50):
    monkeypatch.setattr(rg, "fetch_fear_greed", lambda: fng)
    monkeypatch.setattr(rg, "fetch_ohlcv_df",
                        lambda sym, tf: daily_df if tf == "1d" else daily_df.tail(120))


def test_regime_bull_allows_signals(monkeypatch):
    # uptrend mulus 260 hari -> price > ema50 > ema200
    prices = np.linspace(20000, 60000, 260)
    _patch(monkeypatch, _df(prices), fng=60)
    res = rg.detect_regime()
    assert res.allow_new_signals is True
    assert res.state in ("RISK_ON", "BTC_BULL")
    assert res.score_multiplier > 0.5


def test_regime_bear_blocks_signals(monkeypatch):
    # downtrend -> price < ema50 < ema200 -> RISK_OFF / HIGH_VOL
    prices = np.linspace(60000, 25000, 260)
    _patch(monkeypatch, _df(prices), fng=20)
    res = rg.detect_regime()
    assert res.allow_new_signals is False
    assert res.state in ("RISK_OFF", "HIGH_VOL")
    assert res.score_multiplier <= 0.3


def test_regime_insufficient_data(monkeypatch):
    _patch(monkeypatch, _df(np.linspace(100, 110, 30)))
    res = rg.detect_regime()
    assert res.state == "UNKNOWN"
    assert res.allow_new_signals is False


def test_structure_break_detected(monkeypatch):
    # naik lalu jatuh tajam menembus swing low + di bawah ema200
    up = np.linspace(30000, 60000, 200)
    down = np.linspace(60000, 28000, 60)
    _patch(monkeypatch, _df(np.concatenate([up, down]), wick=0.001), fng=15)
    res = rg.detect_regime()
    assert res.structure_break is True
