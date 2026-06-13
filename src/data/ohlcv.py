"""
Pengambilan & caching OHLCV multi-timeframe.

Mengubah hasil CCXT (list of [ts, o, h, l, c, v]) menjadi pandas DataFrame
dengan index waktu UTC. Menyediakan helper untuk mengambil semua timeframe
sekaligus (1d/4h/1h/15m) untuk satu simbol.

Cache in-memory sederhana dengan TTL agar scan tidak fetch berulang.
"""
from __future__ import annotations

import time
from typing import Dict, Optional

import pandas as pd
from loguru import logger

from config import settings
from src.data.exchange import get_exchange_manager

_COLUMNS = ["timestamp", "open", "high", "low", "close", "volume"]

# cache: key=(symbol, tf) -> (fetched_at, DataFrame)
_cache: Dict[tuple, tuple] = {}
_CACHE_TTL = 60  # detik


def _ttl_ok(symbol: str, tf: str) -> Optional[pd.DataFrame]:
    item = _cache.get((symbol, tf))
    if item and (time.time() - item[0]) < _CACHE_TTL:
        return item[1]
    return None


def fetch_ohlcv_df(symbol: str, timeframe: str, limit: int | None = None,
                   use_cache: bool = True) -> pd.DataFrame:
    """Ambil OHLCV satu timeframe sebagai DataFrame (index = datetime UTC)."""
    limit = limit or settings.ohlcv_limit
    if use_cache:
        cached = _ttl_ok(symbol, timeframe)
        if cached is not None:
            return cached

    mgr = get_exchange_manager()
    raw = mgr.fetch_ohlcv(symbol, timeframe, limit)
    if not raw:
        return pd.DataFrame(columns=_COLUMNS).set_index("timestamp")

    df = pd.DataFrame(raw, columns=_COLUMNS)
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    df = df.set_index("timestamp")
    for c in ["open", "high", "low", "close", "volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna()

    # buang candle terakhir jika belum close? -> kita pertahankan, caller yang
    # memutuskan (scan dijalankan setelah candle close + buffer).
    _cache[(symbol, timeframe)] = (time.time(), df)
    return df


def fetch_multi_tf(symbol: str, timeframes: list[str] | None = None,
                   limit: int | None = None) -> Dict[str, pd.DataFrame]:
    """Ambil beberapa timeframe sekaligus untuk satu simbol.

    Default = TF yang dipakai generator (macro/setup/trigger). tf_timing (1h)
    TIDAK ditarik karena generator live tidak memakainya — menghemat 1 request
    OHLCV per coin (signifikan saat scan ratusan coin).
    """
    if timeframes is None:
        timeframes = [
            settings.tf_macro, settings.tf_setup, settings.tf_trigger,
        ]
    out: Dict[str, pd.DataFrame] = {}
    for tf in timeframes:
        try:
            out[tf] = fetch_ohlcv_df(symbol, tf, limit)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"OHLCV {symbol} {tf} gagal: {e}")
            out[tf] = pd.DataFrame(columns=_COLUMNS)
    return out


def clear_cache() -> None:
    _cache.clear()


def fetch_ohlcv_history(symbol: str, timeframe: str, total: int = 5000,
                        max_pages: int = 20) -> pd.DataFrame:
    """
    Ambil histori panjang via paginasi (untuk backtest 'data maksimal').
    Menggabungkan beberapa request 1000-candle ke belakang menggunakan `since`.
    """
    mgr = get_exchange_manager()
    ex = mgr.primary
    tf_ms = ex.client.parse_timeframe(timeframe) * 1000
    now = ex.client.milliseconds()
    since = now - tf_ms * total

    all_rows: list = []
    page_limit = 1000
    cursor = since
    for _ in range(max_pages):
        # fetch_ohlcv wrapper tidak menerima 'since'; gunakan client langsung
        try:
            batch = ex.client.fetch_ohlcv(symbol, timeframe, since=cursor,
                                          limit=page_limit)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"history {symbol} {timeframe} page gagal: {e}")
            break
        if not batch:
            break
        all_rows.extend(batch)
        last_ts = batch[-1][0]
        if last_ts <= cursor or len(batch) < page_limit:
            cursor = last_ts + tf_ms
            if last_ts >= now - tf_ms:
                break
        cursor = last_ts + tf_ms
        if cursor >= now:
            break

    if not all_rows:
        return pd.DataFrame(columns=_COLUMNS).set_index("timestamp")

    df = pd.DataFrame(all_rows, columns=_COLUMNS).drop_duplicates("timestamp")
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    df = df.set_index("timestamp").sort_index()
    for c in ["open", "high", "low", "close", "volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.dropna()
