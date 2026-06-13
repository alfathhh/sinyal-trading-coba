"""
Indikator teknikal inti — implementasi manual (pandas/numpy) agar stabil di
Python 3.13 tanpa dependency pandas-ta.

Disediakan: EMA, SMA, RSI, MACD, ADX, ATR, VWAP, Bollinger.
Tiap fungsi menerima DataFrame OHLCV (kolom: open/high/low/close/volume) dan
mengembalikan Series/dict.

`compute_indicators()` menghitung semua sekaligus + memberi "lampu" 🟢🟡🔴
ala Zeta untuk tampilan, sekaligus skor kontinu [-1,+1] untuk scoring internal.
"""
from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd


# ── primitives ─────────────────────────────────────────────────────
def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def sma(series: pd.Series, period: int) -> pd.Series:
    return series.rolling(period).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    out = 100 - (100 / (1 + rs))
    return out.fillna(50)


def macd(series: pd.Series, fast: int = 12, slow: int = 26,
         signal: int = 9) -> Dict[str, pd.Series]:
    macd_line = ema(series, fast) - ema(series, slow)
    signal_line = ema(macd_line, signal)
    hist = macd_line - signal_line
    return {"macd": macd_line, "signal": signal_line, "hist": hist}


def true_range(df: pd.DataFrame) -> pd.Series:
    high, low, close = df["high"], df["low"], df["close"]
    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    return true_range(df).ewm(alpha=1 / period, adjust=False,
                              min_periods=period).mean()


def adx(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high, low = df["high"], df["low"]
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    tr = true_range(df)
    atr_ = tr.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    plus_di = 100 * pd.Series(plus_dm, index=df.index).ewm(
        alpha=1 / period, adjust=False).mean() / atr_.replace(0, np.nan)
    minus_di = 100 * pd.Series(minus_dm, index=df.index).ewm(
        alpha=1 / period, adjust=False).mean() / atr_.replace(0, np.nan)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return dx.ewm(alpha=1 / period, adjust=False).mean().fillna(0)


def vwap(df: pd.DataFrame, period: int = 20) -> pd.Series:
    """Rolling VWAP (intraday sejati butuh reset harian; ini rolling proxy)."""
    typical = (df["high"] + df["low"] + df["close"]) / 3
    pv = typical * df["volume"]
    return pv.rolling(period).sum() / df["volume"].rolling(period).sum()


# ── agregasi + lampu/skor ──────────────────────────────────────────
def _light(score: float) -> str:
    if score > 0.25:
        return "🟢"
    if score < -0.25:
        return "🔴"
    return "🟡"


# ── fungsi skor skalar (REUSABLE oleh live & backtest) ─────────────
# Dipisah agar logika scoring identik di pipeline live dan engine backtest.
def score_ema(price: float, e20: float, e50: float, e200: float) -> float:
    s = 0.0
    s += 0.4 if price > e20 else -0.4
    s += 0.3 if e20 > e50 else -0.3
    s += 0.3 if e50 > e200 else -0.3
    return float(np.clip(s, -1, 1))


def score_macd(macd_line: float, signal_line: float, hist: float) -> float:
    base = np.tanh(hist / (abs(macd_line) + 1e-9)) if macd_line != 0 else 0.0
    return float(np.clip(base + (0.3 if macd_line > signal_line else -0.3), -1, 1))


def score_rsi(r: float) -> float:
    """Skor RSI [-1,+1] — kurva HALUS (piecewise-linear), bukan step.

    Bentuk dipertahankan dari versi lama: puncak di momentum sehat (~55–65),
    turun saat overbought (>70), dan sedikit lantai di oversold (rawan bounce).
    Memakai interpolasi (np.interp) agar perubahan RSI kecil -> perubahan skor
    kecil. Ini menghapus 'cliff' di batas tajam (mis. tepat di 55) yang sebelumnya
    membuat hasil rapuh terhadap pergeseran threshold sedikit saja.
    """
    anchors_x = [20.0, 30.0, 45.0, 55.0, 65.0, 72.0, 80.0, 90.0]
    anchors_y = [-0.10, -0.25, 0.10, 0.55, 0.60, 0.30, 0.10, 0.00]
    return float(np.clip(np.interp(r, anchors_x, anchors_y), -1, 1))


def score_adx(a: float) -> float:
    return float(np.clip((a - 20) / 30, -0.5, 1.0))


def score_vwap(price: float, vwap_val: float) -> float:
    return 0.4 if price > vwap_val else -0.4


def light_rsi(v: float) -> str:
    if v < 40:
        return "🟢"
    if v > 60:
        return "🔴"
    return "🟡"


def compute_indicators(df: pd.DataFrame) -> dict:
    """
    Hitung semua indikator pada candle terakhir.
    Return dict berisi nilai, lampu (tampilan), dan skor [-1,+1] (internal).
    """
    if df is None or len(df) < 60:
        return {"valid": False}

    close = df["close"]
    last = close.iloc[-1]

    ema20 = ema(close, 20)
    ema50 = ema(close, 50)
    ema200 = ema(close, 200) if len(df) >= 200 else ema(close, 100)
    rsi14 = rsi(close, 14)
    macd_d = macd(close)
    adx14 = adx(df, 14)
    atr14 = atr(df, 14)
    vwap20 = vwap(df, 20)

    e20, e50, e200 = ema20.iloc[-1], ema50.iloc[-1], ema200.iloc[-1]
    r = rsi14.iloc[-1]
    m, msig, mhist = macd_d["macd"].iloc[-1], macd_d["signal"].iloc[-1], macd_d["hist"].iloc[-1]
    a = adx14.iloc[-1]
    at = atr14.iloc[-1]
    vw = vwap20.iloc[-1]

    # ── skor tiap indikator [-1,+1] — pakai fungsi skalar reusable ──
    ema_score = score_ema(last, e20, e50, e200)
    macd_score = score_macd(m, msig, mhist)
    rsi_score = score_rsi(r)
    adx_score = score_adx(a)
    vwap_score = score_vwap(last, vw)

    atr_pct = (at / last * 100) if last else 0.0

    return {
        "valid": True,
        "price": float(last),
        "ema20": float(e20), "ema50": float(e50), "ema200": float(e200),
        "rsi": float(r),
        "macd": float(m), "macd_signal": float(msig), "macd_hist": float(mhist),
        "adx": float(a),
        "atr": float(at), "atr_pct": float(atr_pct),
        "vwap": float(vw),
        # skor internal
        "scores": {
            "ema": float(np.clip(ema_score, -1, 1)),
            "macd": float(macd_score),
            "rsi": float(rsi_score),
            "adx": float(adx_score),
            "vwap": float(vwap_score),
        },
        # lampu tampilan
        "lights": {
            "macd": _light(macd_score),
            "rsi": light_rsi(r),
            "ema": "🟢" if (last > e20 and e20 > e50) else "🔴" if last < e50 else "🟡",
            "vwap": "🟢" if last > vw else "🔴",
            "adx": "🟢" if a > 25 else "🟡",
            "atr": "🟡",
        },
        # series untuk modul lain (S/R, dll)
        "_series": {
            "ema20": ema20, "ema50": ema50, "ema200": ema200,
            "atr": atr14, "rsi": rsi14,
        },
    }
