"""
Konfirmasi volume — membedakan breakout asli dari fakeout.

  RVOL (Relative Volume) : volume terkini vs rata-rata. >1.5 = ada perhatian.
  OBV  (On-Balance Volume): akumulasi volume berarah; trennya konfirmasi harga.
  CVD proxy              : delta buy vs sell aggressor. Karena OHLCV tidak
                           memberi sisi aggressor, kita pakai proxy berbasis
                           posisi close dalam range candle (close dekat high =
                           tekanan beli) dikali volume.

Mengembalikan skor [-1,+1] + lampu + nilai mentah.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def rvol(df: pd.DataFrame, period: int = 20) -> float:
    vol = df["volume"]
    avg = vol.rolling(period).mean().iloc[-1]
    if not avg or np.isnan(avg) or avg == 0:
        return 1.0
    return float(vol.iloc[-1] / avg)


def obv(df: pd.DataFrame) -> pd.Series:
    direction = np.sign(df["close"].diff().fillna(0))
    return (direction * df["volume"]).cumsum()


def cvd_proxy(df: pd.DataFrame) -> pd.Series:
    """
    Proxy CVD: (close-low) - (high-close) dinormalisasi ke range, dikali volume.
    Positif = tekanan beli dominan (close dekat high).
    """
    rng = (df["high"] - df["low"]).replace(0, np.nan)
    pressure = ((df["close"] - df["low"]) - (df["high"] - df["close"])) / rng
    pressure = pressure.fillna(0)
    return (pressure * df["volume"]).cumsum()


def compute_volume(df: pd.DataFrame) -> dict:
    if df is None or len(df) < 30:
        return {"valid": False, "score": 0.0, "light": "⚪"}

    rv = rvol(df, 20)
    obv_s = obv(df)
    cvd_s = cvd_proxy(df)

    # tren OBV & CVD: slope 10 candle terakhir, dinormalisasi
    def slope_score(s: pd.Series, n: int = 10) -> float:
        tail = s.iloc[-n:]
        if len(tail) < n:
            return 0.0
        x = np.arange(n)
        y = tail.values.astype(float)
        denom = (y.std() + 1e-9)
        sl = np.polyfit(x, (y - y.mean()) / denom, 1)[0]
        return float(np.clip(sl, -1, 1))

    obv_score = slope_score(obv_s)
    cvd_score = slope_score(cvd_s)

    # RVOL jadi pengali keyakinan (tinggi = konfirmasi)
    rvol_score = float(np.clip((rv - 1.0), -0.5, 1.0))

    # gabungan: arah dari OBV/CVD, dikuatkan RVOL
    direction = (obv_score + cvd_score) / 2
    score = float(np.clip(direction * (0.6 + 0.4 * min(rv, 2) / 2)
                          + 0.2 * rvol_score, -1, 1))

    light = "🟢" if score > 0.25 else "🔴" if score < -0.25 else "🟡"

    return {
        "valid": True,
        "rvol": rv,
        "obv_score": obv_score,
        "cvd_score": cvd_score,
        "score": score,
        "light": light,
        "note": f"RVOL {rv:.1f}x | OBV {'↑' if obv_score>0 else '↓'} "
                f"| CVD {'+' if cvd_score>0 else '-'}",
    }
