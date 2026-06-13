"""
Wrapper CCXT untuk akses data exchange (read-only).
Binance sebagai sumber utama, Bitget sebagai fallback.

Catatan: untuk data publik (OHLCV, ticker, order book) API key TIDAK wajib.
Key hanya menaikkan rate-limit. Kita TIDAK pernah menempatkan order — bot ini
murni penghasil sinyal, eksekusi tetap manual oleh user.
"""
from __future__ import annotations

import random
import time
from typing import Optional

import ccxt
from loguru import logger

from config import settings


class ExchangeClient:
    """Pembungkus satu exchange CCXT dengan retry sederhana & rate-limit."""

    def __init__(self, name: str):
        self.name = name
        self.client = self._build(name)
        self._markets: Optional[dict] = None

    def _build(self, name: str):
        params = {"enableRateLimit": True, "timeout": 20000}
        # kredensial opsional
        if name == "binance":
            if settings.binance_api_key:
                params["apiKey"] = settings.binance_api_key
                params["secret"] = settings.binance_api_secret
            # hanya muat pasar spot (futures fapi.binance.com sering diblokir)
            params["options"] = {"defaultType": "spot", "fetchMarkets": ["spot"]}
        elif name == "bitget":
            if settings.bitget_api_key:
                params["apiKey"] = settings.bitget_api_key
                params["secret"] = settings.bitget_api_secret
                params["password"] = settings.bitget_api_password
            params["options"] = {"defaultType": "spot"}
        klass = getattr(ccxt, name)
        client = klass(params)

        # Beberapa jaringan (mis. ISP Indonesia) memblokir api.binance.com.
        # Arahkan ke mirror data publik resmi data-api.binance.vision yang
        # menyajikan endpoint /api/v3/* identik (read-only, tanpa trading).
        if name == "binance" and settings.binance_use_data_mirror:
            mirror = "https://data-api.binance.vision/api/v3"
            try:
                client.urls["api"]["public"] = mirror
            except Exception:  # noqa: BLE001
                logger.warning("Gagal set mirror binance.vision")
        return client

    # ── util retry ─────────────────────────────────────────────────
    def _retry(self, fn, *args, retries: int = 3, **kwargs):
        last_err = None
        for attempt in range(retries):
            try:
                return fn(*args, **kwargs)
            except ccxt.RateLimitExceeded as e:
                wait = 2 ** attempt + random.uniform(0, 0.5)
                logger.warning(f"[{self.name}] rate limit, tunggu {wait:.1f}s")
                time.sleep(wait)
                last_err = e
            except ccxt.NetworkError as e:
                wait = 1 + attempt + random.uniform(0, 0.5)
                logger.warning(f"[{self.name}] network error: {e}; retry {wait:.1f}s")
                time.sleep(wait)
                last_err = e
            except Exception as e:  # noqa: BLE001
                last_err = e
                logger.error(f"[{self.name}] error {fn.__name__}: {e}")
                break
        if last_err:
            raise last_err

    # ── public API ─────────────────────────────────────────────────
    def load_markets(self, reload: bool = False) -> dict:
        if self._markets is None or reload:
            self._markets = self._retry(self.client.load_markets, reload)
        return self._markets

    def fetch_tickers(self) -> dict:
        return self._retry(self.client.fetch_tickers)

    def fetch_ohlcv(self, symbol: str, timeframe: str, limit: int = 300) -> list:
        return self._retry(self.client.fetch_ohlcv, symbol, timeframe, None, limit)

    def fetch_order_book(self, symbol: str, limit: int = 50) -> dict:
        return self._retry(self.client.fetch_order_book, symbol, limit)

    def fetch_ticker(self, symbol: str) -> dict:
        return self._retry(self.client.fetch_ticker, symbol)

    def has_symbol(self, symbol: str) -> bool:
        try:
            return symbol in self.load_markets()
        except Exception:  # noqa: BLE001
            return False


class ExchangeManager:
    """Mengelola primary + secondary dengan fallback otomatis."""

    def __init__(self):
        self.primary = ExchangeClient(settings.primary_exchange)
        self.secondary: Optional[ExchangeClient] = None
        try:
            self.secondary = ExchangeClient(settings.secondary_exchange)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Secondary exchange gagal init: {e}")

    def _with_fallback(self, method: str, symbol: str, *args, **kwargs):
        # coba primary dulu, jika simbol tak ada / error -> secondary
        try:
            if self.primary.has_symbol(symbol):
                return getattr(self.primary, method)(symbol, *args, **kwargs)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"primary {method}({symbol}) gagal: {e}")
        if self.secondary and self.secondary.has_symbol(symbol):
            logger.info(f"fallback ke {self.secondary.name} untuk {symbol}")
            return getattr(self.secondary, method)(symbol, *args, **kwargs)
        raise ValueError(f"Simbol {symbol} tidak tersedia di exchange manapun")

    def fetch_ohlcv(self, symbol: str, timeframe: str, limit: int = 300) -> list:
        return self._with_fallback("fetch_ohlcv", symbol, timeframe, limit)

    def fetch_order_book(self, symbol: str, limit: int = 50) -> dict:
        return self._with_fallback("fetch_order_book", symbol, limit)

    def fetch_ticker(self, symbol: str) -> dict:
        return self._with_fallback("fetch_ticker", symbol)


_manager: Optional[ExchangeManager] = None


def get_exchange_manager() -> ExchangeManager:
    global _manager
    if _manager is None:
        _manager = ExchangeManager()
    return _manager
