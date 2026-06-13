"""
Disiplin tingkat portofolio.

  - cooldown per coin (jangan kirim ulang coin yang sama dalam N jam)
  - cap jumlah sinyal BUY aktif bersamaan
  - filter korelasi: jangan kirim banyak coin yang bergerak identik

Mencegah "watchlist jadi 30 posisi" yang semuanya jatuh bareng saat market turun.
"""
from __future__ import annotations

from typing import List

from loguru import logger

from config import settings
from src.db import repo
from src.analysis.correlation import is_redundant


def on_cooldown(symbol: str) -> bool:
    return repo.recent_signal_exists(symbol, settings.cooldown_hours)


def capacity_left() -> int:
    """Berapa slot sinyal BUY baru yang masih boleh dibuka."""
    return max(0, settings.max_open_signals - repo.count_open_positions())


def filter_candidates(candidates: List[dict]) -> List[dict]:
    """
    candidates: list dict {symbol, score, df_macro, signal_type, ...} terurut skor desc.
    Terapkan cooldown, cap, dan korelasi. Return yang lolos.
    """
    selected: List[dict] = []
    selected_dfs = []
    slots = capacity_left()

    for c in candidates:
        if c["signal_type"] == "BUY" and len(selected) >= slots:
            logger.info(f"cap posisi penuh ({slots}), skip {c['symbol']}")
            continue
        if on_cooldown(c["symbol"]):
            logger.info(f"{c['symbol']} masih cooldown, skip")
            continue
        df = c.get("df_macro")
        if df is not None and is_redundant(df, selected_dfs):
            logger.info(f"{c['symbol']} terlalu berkorelasi, skip")
            continue
        selected.append(c)
        if df is not None:
            selected_dfs.append(df)

    return selected
