"""
Market Regime — filter makro paling penting untuk spot (long-only).

~80% altcoin bergerak searah BTC, jadi kondisi BTC menentukan boleh-tidaknya
mencari sinyal beli alt. Modul ini mengklasifikasikan 5 state + mendeteksi
"structure break" (BTC tembus support kunci) yang harus membekukan sinyal baru.

Input gratis:
  - BTC/USDT OHLCV (1d + 4h)
  - Fear & Greed Index (alternative.me)
  - (opsional) BTC dominance via proxy; di sini fokus pada struktur BTC

State:
  RISK_ON      : BTC bull sehat -> sinyal alt normal
  BTC_BULL     : BTC kuat tapi alt belum tentu -> perketat alt
  RANGING      : sideways, ADX rendah -> hanya skor sangat tinggi
  RISK_OFF     : BTC bearish -> stop sinyal BUY alt, watchlist only
  HIGH_VOL     : volatilitas/ketakutan ekstrem -> skip kecuali bounce jelas
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Optional

import httpx
import numpy as np
from loguru import logger

from src.data.ohlcv import fetch_ohlcv_df
from src.analysis.indicators import ema, adx, atr, rsi


@dataclass
class RegimeResult:
    state: str
    score_multiplier: float       # pengali skor sinyal alt [0..1.1]
    allow_new_signals: bool
    structure_break: bool
    fear_greed: Optional[int]
    note: str
    light: str

    def to_dict(self) -> dict:
        return {
            "state": self.state,
            "score_multiplier": self.score_multiplier,
            "allow_new_signals": self.allow_new_signals,
            "structure_break": self.structure_break,
            "fear_greed": self.fear_greed,
            "note": self.note,
            "light": self.light,
        }


_FNG_CACHE: dict = {"ts": None, "value": None}


def fetch_fear_greed() -> Optional[int]:
    """Ambil Fear & Greed Index (cache 1 jam)."""
    now = dt.datetime.now(dt.timezone.utc)
    if _FNG_CACHE["ts"] and (now - _FNG_CACHE["ts"]).total_seconds() < 3600:
        return _FNG_CACHE["value"]
    try:
        r = httpx.get("https://api.alternative.me/fng/?limit=1", timeout=15)
        val = int(r.json()["data"][0]["value"])
        _FNG_CACHE.update({"ts": now, "value": val})
        return val
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Fear&Greed gagal: {e}")
        return None


def detect_regime(btc_symbol: str = "BTC/USDT") -> RegimeResult:
    df_d = fetch_ohlcv_df(btc_symbol, "1d")
    df_4h = fetch_ohlcv_df(btc_symbol, "4h")
    fng = fetch_fear_greed()

    if df_d is None or len(df_d) < 60:
        return RegimeResult("UNKNOWN", 0.5, False, False, fng,
                            "data BTC tidak cukup", "⚪")

    close = df_d["close"]
    price = float(close.iloc[-1])
    ema50 = ema(close, 50).iloc[-1]
    ema200 = ema(close, 200).iloc[-1] if len(close) >= 200 else ema(close, 100).iloc[-1]
    adx_d = adx(df_d, 14).iloc[-1]
    atr_d = atr(df_d, 14).iloc[-1]
    atr_pct = atr_d / price * 100
    rsi_d = rsi(close, 14).iloc[-1]

    # struktur: swing low 20-hari
    recent_low = float(df_d["low"].iloc[-20:].min())
    prev_low = float(df_d["low"].iloc[-40:-20].min()) if len(df_d) >= 40 else recent_low

    # ── deteksi structure break: harga tembus di bawah swing low & ema200 ──
    structure_break = bool((price < recent_low * 1.002) and (price < ema200))

    # ── volatilitas ekstrem ──
    high_vol = bool(atr_pct > 6.0 or (fng is not None and fng <= 10))

    # ── klasifikasi ──
    bull = price > ema50 and ema50 > ema200
    bear = price < ema50 and ema50 < ema200
    trending = adx_d > 25

    if high_vol and (bear or structure_break):
        state = "HIGH_VOL"
        mult = 0.15
        allow = False
    elif bear or structure_break:
        state = "RISK_OFF"
        mult = 0.2
        allow = False
    elif bull and trending:
        # BTC bull kuat. Bedakan alt-friendly vs BTC-only via momentum harian.
        if 45 <= rsi_d <= 70:
            state = "RISK_ON"
            mult = 1.1
        else:
            state = "BTC_BULL"
            mult = 0.8
        allow = True
    elif bull:
        state = "RISK_ON"
        mult = 1.0
        allow = True
    else:
        state = "RANGING"
        mult = 0.6
        allow = True

    fng_txt = f"F&G {fng}" if fng is not None else "F&G n/a"
    light = {"RISK_ON": "🟢", "BTC_BULL": "🟢", "RANGING": "🟡",
             "RISK_OFF": "🔴", "HIGH_VOL": "🔴"}.get(state, "⚪")
    note = (f"BTC ${price:,.0f} {'> ' if price>ema200 else '< '}EMA200 | "
            f"ADX {adx_d:.0f} | ATR {atr_pct:.1f}% | {fng_txt}"
            + (" | ⚠️ STRUCTURE BREAK" if structure_break else ""))

    logger.info(f"Regime: {state} (mult={mult}) — {note}")
    return RegimeResult(state, mult, allow, structure_break, fng, note, light)
