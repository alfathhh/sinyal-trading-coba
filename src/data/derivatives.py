"""
Data derivatif sebagai PROXY sentimen smart money (bukan jejak whale asli).

Mengambil dari pasar futures/swap. Di jaringan yang memblokir Binance futures
(fapi.binance.com), kita pakai Gate.io USDT-perpetual yang dapat diakses.

  - funding rate    : sangat positif = long crowded (kontra-indikator)
  - open interest   : OI naik + harga naik = uang baru masuk (sehat)

Tidak semua coin punya pasar derivatif; fungsi mengembalikan None bila tak ada.
"""
from __future__ import annotations

from typing import Optional

import ccxt
from loguru import logger

# instance futures Gate.io (swap), karena Binance fapi sering diblokir ISP
_fut = None


def _get_futures():
    global _fut
    if _fut is None:
        try:
            _fut = ccxt.gate({
                "enableRateLimit": True,
                "options": {"defaultType": "swap"},
            })
            _fut.load_markets()
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Futures client gagal init: {e}")
            _fut = False
    return _fut or None


def _to_swap_symbol(spot_symbol: str) -> str:
    # "BTC/USDT" -> "BTC/USDT:USDT"
    base, quote = spot_symbol.split("/")
    return f"{base}/{quote}:{quote}"


def fetch_derivatives(spot_symbol: str) -> Optional[dict]:
    """
    Returns dict {funding_rate, open_interest} atau None.
    Nilai bisa sebagian None bila endpoint tidak tersedia.
    """
    fut = _get_futures()
    if not fut:
        return None
    sym = _to_swap_symbol(spot_symbol)
    if sym not in fut.markets:
        return None

    out: dict = {"funding_rate": None, "open_interest": None}
    try:
        fr = fut.fetch_funding_rate(sym)
        out["funding_rate"] = fr.get("fundingRate")
    except Exception:  # noqa: BLE001
        pass
    try:
        oi = fut.fetch_open_interest(sym)
        out["open_interest"] = oi.get("openInterestAmount") or oi.get("openInterestValue")
    except Exception:  # noqa: BLE001
        pass
    return out


def interpret_derivatives(deriv: Optional[dict]) -> dict:
    """
    Ubah angka mentah menjadi skor [-1,+1] + catatan teks.
    funding sangat positif -> kontra-indikator (skor negatif ringan).
    """
    if not deriv:
        return {"score": 0.0, "note": "no derivatives data", "light": "⚪"}

    score = 0.0
    notes = []
    fr = deriv.get("funding_rate")
    if fr is not None:
        if fr > 0.0005:        # long crowded
            score -= 0.4
            notes.append(f"funding tinggi {fr*100:.3f}% (long crowded)")
        elif fr < -0.0002:     # short crowded -> potensi squeeze naik
            score += 0.4
            notes.append(f"funding negatif {fr*100:.3f}% (short squeeze potensial)")
        else:
            notes.append(f"funding normal {fr*100:.3f}%")

    light = "🟢" if score > 0.15 else "🔴" if score < -0.15 else "🟡"
    return {
        "score": max(-1.0, min(1.0, score)),
        "note": "; ".join(notes) if notes else "netral",
        "light": light,
        "raw": deriv,
    }
