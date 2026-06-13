"""
Korelasi & sektor — mencegah watchlist redundan.

Tujuan: jangan kirim 8 sinyal coin yang korelasinya ~0.9 (itu 1 taruhan, bukan
diversifikasi). Juga kelompokkan coin per narasi/sektor untuk konteks rotasi.

  - rolling correlation antar return harian terhadap kandidat yang sudah dipilih
  - tagging sektor sederhana berbasis daftar (L1/L2/DeFi/AI/meme/RWA/...)
"""
from __future__ import annotations

from typing import Dict, List

import numpy as np
import pandas as pd

# Tagging sektor sederhana (base asset -> sektor). Bisa diperluas.
_SECTOR_MAP: Dict[str, str] = {
    # L1
    "BTC": "L1", "ETH": "L1", "SOL": "L1", "ADA": "L1", "AVAX": "L1",
    "BNB": "L1", "TRX": "L1", "TON": "L1", "NEAR": "L1", "APT": "L1",
    "SUI": "L1", "SEI": "L1", "DOT": "L1", "ATOM": "L1", "INJ": "L1",
    # L2
    "ARB": "L2", "OP": "L2", "MATIC": "L2", "POL": "L2", "STRK": "L2",
    "MANTA": "L2", "METIS": "L2",
    # DeFi
    "UNI": "DeFi", "AAVE": "DeFi", "MKR": "DeFi", "LDO": "DeFi",
    "CRV": "DeFi", "PENDLE": "DeFi", "CAKE": "DeFi", "DYDX": "DeFi",
    # AI
    "FET": "AI", "RENDER": "AI", "TAO": "AI", "WLD": "AI", "AI16Z": "AI",
    "VIRTUAL": "AI", "ARKM": "AI", "NEAR": "AI",
    # meme
    "DOGE": "meme", "SHIB": "meme", "PEPE": "meme", "WIF": "meme",
    "BONK": "meme", "FLOKI": "meme", "TRUMP": "meme", "POPCAT": "meme",
    # RWA
    "ONDO": "RWA", "OM": "RWA", "POLYX": "RWA",
    # privacy
    "ZEC": "privacy", "XMR": "privacy",
    # payments
    "XRP": "payments", "XLM": "payments", "LTC": "payments",
}


def get_sector(base: str) -> str:
    return _SECTOR_MAP.get(base.upper(), "other")


def daily_returns(df: pd.DataFrame, n: int = 30) -> pd.Series:
    return df["close"].pct_change().dropna().iloc[-n:]


def correlation(df_a: pd.DataFrame, df_b: pd.DataFrame, n: int = 30) -> float:
    """Korelasi return harian dua coin (n hari terakhir)."""
    ra = daily_returns(df_a, n)
    rb = daily_returns(df_b, n)
    m = min(len(ra), len(rb))
    if m < 10:
        return 0.0
    ra, rb = ra.iloc[-m:].values, rb.iloc[-m:].values
    if ra.std() == 0 or rb.std() == 0:
        return 0.0
    return float(np.corrcoef(ra, rb)[0, 1])


def is_redundant(candidate_df: pd.DataFrame,
                 selected_dfs: List[pd.DataFrame],
                 threshold: float = 0.85) -> bool:
    """True jika kandidat terlalu berkorelasi dengan salah satu yang sudah dipilih."""
    for sel in selected_dfs:
        if correlation(candidate_df, sel) >= threshold:
            return True
    return False
