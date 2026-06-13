"""
Filter risiko tingkat sinyal.

  - volatilitas tidak ekstrem (ATR% terlalu tinggi = skip kecuali bounce jelas)
  - position sizing berbasis risiko (saran ukuran posisi spot)

Catatan: R:R minimum di-handle di levels.py (compute_levels), dan spread
bid-ask di-handle sebagai liquidity gate di scoring.py. Modul ini fokus pada
filter volatilitas yang dipakai generator sebelum analisis penuh.
"""
from __future__ import annotations

from typing import Optional

from config import settings


def acceptable_volatility(atr_pct: float, max_atr_pct: float = 12.0) -> bool:
    """ATR harian/triggertf terlalu liar -> skip (slippage & noise tinggi)."""
    return atr_pct <= max_atr_pct


def position_size(entry: float, sl: float,
                  equity_usd: Optional[float] = None,
                  risk_pct: Optional[float] = None) -> Optional[dict]:
    """Saran ukuran posisi spot berbasis risiko tetap per trade.

    Rumus klasik: risiko_usd = equity × risk%; size_usd = risiko_usd / (jarak SL).
    Mengembalikan None bila equity tidak diset (<=0) atau input tidak valid.

    Return dict: {risk_usd, qty, notional_usd, risk_pct, sl_distance_pct}.
    """
    eq = settings.account_equity_usd if equity_usd is None else equity_usd
    rp = settings.risk_per_trade_pct if risk_pct is None else risk_pct
    if eq <= 0 or rp <= 0 or entry <= 0 or sl <= 0 or sl >= entry:
        return None
    risk_usd = eq * (rp / 100.0)
    sl_distance = entry - sl
    qty = risk_usd / sl_distance
    notional = qty * entry
    # jangan sarankan notional melebihi equity (spot, tanpa leverage)
    capped = False
    if notional > eq:
        notional = eq
        qty = notional / entry
        capped = True
    return {
        "risk_usd": round(risk_usd, 2),
        "qty": qty,
        "notional_usd": round(notional, 2),
        "risk_pct": rp,
        "sl_distance_pct": round(sl_distance / entry * 100, 2),
        "capped": capped,
    }
