"""
Universe builder: ambil semua pair spot ber-quote USDT, lalu filter:
  - volume 24h >= MIN_QUOTE_VOLUME_USD (likuiditas)
  - exclude stablecoin (USDC/USDT/DAI/...), wrapped, dan leveraged token (UP/DOWN/3L/3S/BULL/BEAR)
  - exclude spread bid-ask terlalu lebar (opsional, dicek saat analisis)

Mengembalikan daftar simbol terurut berdasarkan volume (likuid dulu).
"""
from __future__ import annotations

import re
from typing import List

from loguru import logger

from config import settings
from src.data.exchange import get_exchange_manager

# stablecoin / fiat-pegged base yang tidak masuk akal di-trade vs USDT
_STABLE_BASES = {
    "USDC", "USDT", "BUSD", "TUSD", "DAI", "FDUSD", "USDP", "USDD",
    "GUSD", "EURT", "EUR", "PYUSD", "USTC", "USDE", "FRAX", "USD1",
    "EURI", "AEUR", "XUSD", "USDG",
}

# tokenized commodity (emas dsb) — bukan kripto, pergerakan beda
_COMMODITY_BASES = {"XAUT", "PAXG", "XAU"}

# pola leveraged / wrapped token yang harus dibuang
_LEVERAGED_RE = re.compile(r"(\d+(L|S)|UP|DOWN|BULL|BEAR)$", re.IGNORECASE)


def _is_excluded(base: str) -> bool:
    b = base.upper()
    if b in _STABLE_BASES or b in _COMMODITY_BASES:
        return True
    if _LEVERAGED_RE.search(base):
        return True
    return False


def build_universe(limit: int | None = None) -> List[dict]:
    """
    Returns list of dict: {symbol, base, quote, quote_volume, last}
    terurut volume desc.
    """
    mgr = get_exchange_manager()
    ex = mgr.primary
    markets = ex.load_markets()
    tickers = ex.fetch_tickers()

    quote = settings.quote_asset.upper()
    rows: List[dict] = []

    for symbol, m in markets.items():
        if not m.get("spot"):
            continue
        if not m.get("active", True):
            continue
        if (m.get("quote") or "").upper() != quote:
            continue
        base = (m.get("base") or "").upper()
        if _is_excluded(base):
            continue

        t = tickers.get(symbol)
        if not t:
            continue
        qv = t.get("quoteVolume")
        if qv is None:
            # beberapa exchange pakai 'info' berbeda
            qv = (t.get("info") or {}).get("quoteVolume")
        try:
            qv = float(qv) if qv is not None else 0.0
        except (TypeError, ValueError):
            qv = 0.0

        if qv < settings.min_quote_volume_usd:
            continue

        rows.append({
            "symbol": symbol,
            "base": base,
            "quote": quote,
            "quote_volume": qv,
            "last": t.get("last"),
        })

    rows.sort(key=lambda r: r["quote_volume"], reverse=True)
    if limit:
        rows = rows[:limit]

    logger.info(
        f"Universe: {len(rows)} coin lolos filter "
        f"(vol>= ${settings.min_quote_volume_usd:,.0f})"
    )
    return rows


def get_universe_symbols(limit: int | None = None) -> List[str]:
    return [r["symbol"] for r in build_universe(limit)]
