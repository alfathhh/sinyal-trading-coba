"""
"Smart Money Flow" — PENGGANTI Bandarmologi untuk kripto.

PENTING (kejujuran analitis): tanpa data on-chain berbayar, ini adalah PROXY
SENTIMEN & FLOW AGREGAT, bukan jejak whale sungguhan. Reliabilitasnya paling
rendah di antara pilar, maka bobotnya paling kecil. Order book mudah di-spoof,
jadi diperlakukan sebagai konfirmasi lemah + cek persistensi.

Komponen:
  - Order Book Imbalance : (bid_vol - ask_vol)/(bid+ask) dalam X% dari mid.
  - Derivatives          : funding & OI (lihat data/derivatives.py).
"""
from __future__ import annotations

from typing import Optional

import numpy as np
from loguru import logger

from src.data.exchange import get_exchange_manager
from src.data.derivatives import fetch_derivatives, interpret_derivatives


def order_book_imbalance(symbol: str, depth_pct: float = 0.5,
                         limit: int = 50) -> dict:
    """
    Hitung imbalance bid/ask dalam +/- depth_pct dari mid price.
    Return skor [-1,+1] (positif = tekanan beli).
    """
    try:
        ob = get_exchange_manager().fetch_order_book(symbol, limit)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"order book {symbol} gagal: {e}")
        return {"score": 0.0, "imbalance": None, "light": "⚪"}

    bids = ob.get("bids") or []
    asks = ob.get("asks") or []
    if not bids or not asks:
        return {"score": 0.0, "imbalance": None, "light": "⚪"}

    best_bid = bids[0][0]
    best_ask = asks[0][0]
    mid = (best_bid + best_ask) / 2
    # spread bid-ask sebagai % dari mid -> proxy likuiditas (dipakai liquidity gate)
    spread_pct = ((best_ask - best_bid) / mid * 100) if mid > 0 else None
    lo = mid * (1 - depth_pct / 100)
    hi = mid * (1 + depth_pct / 100)

    bid_vol = sum(p * q for p, q in bids if p >= lo)
    ask_vol = sum(p * q for p, q in asks if p <= hi)
    total = bid_vol + ask_vol
    if total == 0:
        return {"score": 0.0, "imbalance": None, "light": "⚪",
                "spread_pct": spread_pct}

    imbalance = (bid_vol - ask_vol) / total  # [-1,+1]
    # redam: order book gampang dimanipulasi -> jangan terlalu percaya
    score = float(np.clip(imbalance * 0.7, -1, 1))
    light = "🟢" if score > 0.2 else "🔴" if score < -0.2 else "🟡"
    return {
        "score": score,
        "imbalance": float(imbalance),
        "bid_vol": float(bid_vol),
        "ask_vol": float(ask_vol),
        "spread_pct": spread_pct,
        "light": light,
    }


def compute_smart_money(symbol: str) -> dict:
    """
    Gabungkan order book imbalance + derivatives jadi satu skor pilar [-1,+1].
    """
    ob = order_book_imbalance(symbol)
    deriv_raw = fetch_derivatives(symbol)
    deriv = interpret_derivatives(deriv_raw)

    # bobot internal: order book 0.5, derivatives 0.5
    score = float(np.clip(0.5 * ob["score"] + 0.5 * deriv["score"], -1, 1))

    # status teks ala "Sinyal Bandar"
    if score > 0.4:
        status = "🟢🟢 STRONG_BUY"
    elif score > 0.15:
        status = "🟢 BUY"
    elif score < -0.4:
        status = "🔴🔴 STRONG_SELL"
    elif score < -0.15:
        status = "🔴 SELL"
    else:
        status = "⚪ NEUTRAL"

    return {
        "score": score,
        "status": status,
        "orderbook": ob,
        "derivatives": deriv,
        "note": f"OB imbalance {ob.get('imbalance') or 0:+.2f} | {deriv['note']}",
    }
