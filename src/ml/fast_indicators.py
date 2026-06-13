"""
Precompute indikator sebagai Series penuh (O(n)) untuk backtest cepat.

Daripada memanggil compute_indicators() pada window yang membesar tiap bar
(O(n^2)), modul ini menghitung semua indikator + skor pilar sekali sebagai
kolom DataFrame, lalu backtest cukup membaca baris ke-i (O(1) per bar).

Skor memakai fungsi skalar yang SAMA dengan pipeline live
(src/analysis/indicators.py: score_ema/score_macd/...), jadi hasil konsisten.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.analysis.indicators import (
    ema, rsi, macd, atr, adx, vwap,
    score_ema, score_macd, score_rsi, score_adx, score_vwap,
)


def precompute(df: pd.DataFrame) -> pd.DataFrame:
    """
    Tambahkan kolom indikator + skor pilar ke salinan df.
    Kolom: ema20/50/200, rsi, macd/macd_sig/macd_hist, adx, atr, atr_pct, vwap,
           s_ema, s_macd, s_rsi, s_adx, s_vwap (skor skalar [-1,1]),
           pillar_trend, pillar_momentum (skor pilar parsial dari indikator).
    """
    out = df.copy()
    close = out["close"]

    out["ema20"] = ema(close, 20)
    out["ema50"] = ema(close, 50)
    out["ema200"] = ema(close, 200) if len(out) >= 200 else ema(close, 100)
    out["rsi"] = rsi(close, 14)
    md = macd(close)
    out["macd"] = md["macd"]; out["macd_sig"] = md["signal"]; out["macd_hist"] = md["hist"]
    out["adx"] = adx(out, 14)
    out["atr"] = atr(out, 14)
    out["atr_pct"] = out["atr"] / close * 100
    out["vwap"] = vwap(out, 20)

    # skor skalar vektorized (pakai fungsi live via apply baris — tetap O(n))
    out["s_ema"] = [
        score_ema(c, e20, e50, e200)
        for c, e20, e50, e200 in zip(close, out["ema20"], out["ema50"], out["ema200"])
    ]
    out["s_macd"] = [
        score_macd(m, s, h)
        for m, s, h in zip(out["macd"], out["macd_sig"], out["macd_hist"])
    ]
    out["s_rsi"] = out["rsi"].apply(score_rsi)
    out["s_adx"] = out["adx"].apply(score_adx)
    out["s_vwap"] = [
        score_vwap(c, v) for c, v in zip(close, out["vwap"])
    ]

    # pilar parsial dari indikator (location/volume/smartmoney butuh data lain)
    out["pillar_trend"] = 0.6 * out["s_ema"] + 0.4 * out["s_adx"]
    out["pillar_momentum"] = 0.6 * out["s_macd"] + 0.4 * out["s_rsi"]

    # ── volume score (vektorized, aproksimasi compute_volume live) ──
    vol = out["volume"]
    rvol = vol / vol.rolling(20).mean()
    out["rvol"] = rvol.fillna(1.0)
    direction = np.sign(close.diff().fillna(0))
    obv = (direction * vol).cumsum()
    rng = (out["high"] - out["low"]).replace(0, np.nan)
    pressure = (((close - out["low"]) - (out["high"] - close)) / rng).fillna(0)
    cvd = (pressure * vol).cumsum()
    # slope sign 10-bar (dinormalisasi sederhana)
    obv_sl = np.sign(obv - obv.shift(10)).fillna(0)
    cvd_sl = np.sign(cvd - cvd.shift(10)).fillna(0)
    rvol_score = (out["rvol"] - 1.0).clip(-0.5, 1.0)
    out["s_volume"] = (
        ((obv_sl + cvd_sl) / 2) * (0.6 + 0.4 * out["rvol"].clip(upper=2) / 2)
        + 0.2 * rvol_score
    ).clip(-1, 1)

    return out


def resample_ema_score(df: pd.DataFrame, rule: str) -> pd.Series:
    """
    Resample ke timeframe lebih tinggi (rule mis. '4h','1D'), hitung skor EMA,
    lalu reindex + forward-fill ke index asli. Untuk konfirmasi MTF di backtest
    tanpa lookahead (shift 1 bar TF tinggi).
    """
    agg = df.resample(rule).agg({"open": "first", "high": "max", "low": "min",
                                 "close": "last", "volume": "sum"}).dropna()
    if len(agg) < 50:
        return pd.Series(0.0, index=df.index)
    c = agg["close"]
    e20 = ema(c, 20); e50 = ema(c, 50)
    e200 = ema(c, 200) if len(agg) >= 200 else ema(c, 100)
    s = pd.Series(
        [score_ema(cc, a, b, d) for cc, a, b, d in zip(c, e20, e50, e200)],
        index=agg.index,
    )
    # shift 1 agar bar TF tinggi yang dipakai sudah CLOSED (no lookahead)
    s = s.shift(1)
    return s.reindex(df.index, method="ffill").fillna(0.0)
