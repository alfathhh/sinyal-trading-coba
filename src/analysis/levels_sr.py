"""
Support / Resistance struktural.

  Swing pivots     : swing high/low lokal (fractal sederhana).
  Prev D/W H-L     : high/low candle harian & mingguan sebelumnya (level psikologis).
  Nearest S/R      : support terdekat di bawah harga & resistance terdekat di atas.

Dipakai untuk menentukan Entry (dekat support), TP1 (resistance terdekat),
dan SL struktural (di bawah swing low).
"""
from __future__ import annotations

from typing import List, Optional

import numpy as np
import pandas as pd


def swing_points(df: pd.DataFrame, left: int = 3, right: int = 3) -> dict:
    """Deteksi swing high/low via fractal: titik tertinggi/terendah lokal."""
    highs = df["high"].values
    lows = df["low"].values
    n = len(df)
    swing_highs: List[float] = []
    swing_lows: List[float] = []

    for i in range(left, n - right):
        window_h = highs[i - left:i + right + 1]
        window_l = lows[i - left:i + right + 1]
        if highs[i] == window_h.max() and (window_h.argmax() == left):
            swing_highs.append(float(highs[i]))
        if lows[i] == window_l.min() and (window_l.argmin() == left):
            swing_lows.append(float(lows[i]))

    return {"highs": swing_highs, "lows": swing_lows}


def nearest_levels(df: pd.DataFrame, price: float,
                   extra_levels: Optional[List[float]] = None) -> dict:
    """
    Cari support terdekat (< price) & resistance terdekat (> price)
    dari swing points + level tambahan (mis. POC, prev D/W).
    """
    sw = swing_points(df)
    levels = sw["highs"] + sw["lows"]
    if extra_levels:
        levels += [x for x in extra_levels if x and not np.isnan(x)]

    supports = sorted([l for l in levels if l < price], reverse=True)
    resistances = sorted([l for l in levels if l > price])

    return {
        "support": supports[0] if supports else None,
        "support_list": supports[:3],
        "resistance": resistances[0] if resistances else None,
        "resistance_list": resistances[:3],
        "swing_low": min(sw["lows"]) if sw["lows"] else None,
        "recent_swing_low": sw["lows"][-1] if sw["lows"] else None,
        "recent_swing_high": sw["highs"][-1] if sw["highs"] else None,
    }


def fib_levels(swing_low: Optional[float],
               swing_high: Optional[float]) -> Optional[dict]:
    """
    Hitung level Fibonacci lengkap dari satu leg uptrend (swing_low -> swing_high).

    Mengembalikan dict berisi:
      retr  : retracement {0.382, 0.5, 0.618, 0.786} — zona pullback (dip).
      ext   : extension   {1.272, 1.618, 2.0, 2.618} — target proyeksi.
      golden_pocket : (lo, hi) = rentang 0.618..0.5 (zona dip-buy favorit analis).

    Guard arah: leg HARUS valid (swing_high > swing_low), kalau tidak -> None
    (tidak memaksa Fibo pada leg yang salah arah).

    Catatan pemakaian: Fibonacci paling kuat sebagai KONFLUENSI (bertepatan dgn
    S/R / EMA / POC), bukan sinyal mandiri. Lihat scoring location pillar.
    """
    if swing_low is None or swing_high is None or swing_high <= swing_low:
        return None
    diff = swing_high - swing_low
    retr = {r: float(swing_high - diff * r) for r in (0.382, 0.5, 0.618, 0.786)}
    ext = {r: float(swing_high + diff * (r - 1.0))
           for r in (1.272, 1.618, 2.0, 2.618)}
    # golden pocket: antara 0.618 (lebih rendah) dan 0.5 (lebih tinggi)
    golden_pocket = (retr[0.618], retr[0.5])
    return {"retr": retr, "ext": ext, "golden_pocket": golden_pocket,
            "swing_low": float(swing_low), "swing_high": float(swing_high)}


def in_golden_pocket(price: float, swing_low: Optional[float],
                     swing_high: Optional[float], tol: float = 0.0) -> bool:
    """True bila harga berada di golden pocket (0.5..0.618) dari leg terakhir.

    `tol` memberi sedikit toleransi relatif (mis. 0.003 = 0.3%) di tepi zona.
    Dipakai SAMA oleh live (scoring) & backtest agar konsisten.
    """
    fib = fib_levels(swing_low, swing_high)
    if not fib:
        return False
    lo, hi = fib["golden_pocket"]  # lo=0.618 (lebih rendah), hi=0.5 (lebih tinggi)
    if tol:
        lo *= (1 - tol)
        hi *= (1 + tol)
    return lo <= price <= hi


# boost kecil & konservatif untuk pilar 'location' saat harga di golden pocket.
# Fibo dipakai sbg KONFLUENSI (penguat), bukan sinyal mandiri -> sengaja kecil.
FIB_GP_BOOST = 0.15


def golden_pocket_boost(price: float, swing_low: Optional[float],
                        swing_high: Optional[float], tol: float = 0.003) -> float:
    """Boost skor location bila harga di golden pocket, else 0.0.
    Fungsi tunggal ini dipakai live & backtest agar logika identik."""
    return FIB_GP_BOOST if in_golden_pocket(price, swing_low, swing_high, tol) else 0.0


def fib_extension(swing_low: float, swing_high: float,
                  ratio: float = 1.618) -> Optional[float]:
    """Fibonacci extension untuk target TP2 (proyeksi di atas swing high).

    Backward-compatible: dipertahankan untuk pemakaian TP2 yang sudah ada.
    """
    fib = fib_levels(swing_low, swing_high)
    if fib is None:
        return None
    if ratio in fib["ext"]:
        return fib["ext"][ratio]
    diff = swing_high - swing_low
    return float(swing_high + diff * (ratio - 1.0))
