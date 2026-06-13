"""
Volume Profile — distribusi volume per level harga (bukan per waktu).

  POC (Point of Control) : level harga dengan volume terbanyak = magnet harga.
  Value Area (VAH/VAL)   : rentang ~70% volume = zona harga "wajar".

Karena OHLCV tidak punya volume per-tick, kita pakai aproksimasi: volume tiap
candle disebar pada rentang [low, high] candle tersebut ke dalam bin harga.
Cukup baik untuk mengidentifikasi level S/R berbasis volume.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def volume_profile(df: pd.DataFrame, bins: int = 50,
                   value_area_pct: float = 0.70) -> dict:
    if df is None or len(df) < 30:
        return {"valid": False}

    lo = df["low"].min()
    hi = df["high"].max()
    if hi <= lo:
        return {"valid": False}

    edges = np.linspace(lo, hi, bins + 1)
    centers = (edges[:-1] + edges[1:]) / 2
    vol_bins = np.zeros(bins)

    # sebar volume tiap candle merata pada bin yang dilewati [low, high]
    for low, high, vol in zip(df["low"].values, df["high"].values,
                              df["volume"].values):
        if high <= low:
            idx = np.searchsorted(edges, low) - 1
            idx = min(max(idx, 0), bins - 1)
            vol_bins[idx] += vol
            continue
        lo_idx = max(np.searchsorted(edges, low) - 1, 0)
        hi_idx = min(np.searchsorted(edges, high) - 1, bins - 1)
        span = hi_idx - lo_idx + 1
        if span <= 0:
            continue
        vol_bins[lo_idx:hi_idx + 1] += vol / span

    poc_idx = int(np.argmax(vol_bins))
    poc = float(centers[poc_idx])

    # value area: ekspansi dari POC sampai mencakup value_area_pct total volume
    total = vol_bins.sum()
    target = total * value_area_pct
    lo_i = hi_i = poc_idx
    acc = vol_bins[poc_idx]
    while acc < target and (lo_i > 0 or hi_i < bins - 1):
        left = vol_bins[lo_i - 1] if lo_i > 0 else -1
        right = vol_bins[hi_i + 1] if hi_i < bins - 1 else -1
        if right >= left:
            hi_i += 1
            acc += vol_bins[hi_i]
        else:
            lo_i -= 1
            acc += vol_bins[lo_i]

    val = float(centers[lo_i])   # value area low
    vah = float(centers[hi_i])   # value area high

    return {
        "valid": True,
        "poc": poc,
        "val": val,
        "vah": vah,
        "bins": vol_bins.tolist(),
        "centers": centers.tolist(),
    }
