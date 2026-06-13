"""
Modul on-chain / exchange flow — OPSIONAL, default NONAKTIF (ENABLE_ONCHAIN=false).

Saat diaktifkan + API key tersedia (Glassnode/CryptoQuant), modul ini menambah
sinyal "smart money" yang lebih asli: exchange netflow, whale tx, stablecoin
inflow. Sekarang: stub yang mengembalikan None agar pipeline tetap jalan.
"""
from __future__ import annotations

from typing import Optional

from config import settings


def is_enabled() -> bool:
    return settings.enable_onchain and bool(
        settings.glassnode_api_key or settings.cryptoquant_api_key
    )


def fetch_exchange_netflow(symbol_base: str) -> Optional[dict]:
    """Placeholder. Return None bila modul nonaktif / tidak ada key."""
    if not is_enabled():
        return None
    # TODO: integrasi Glassnode/CryptoQuant.
    return None
