"""
Signal generator — orkestrasi analisis satu coin menjadi keputusan sinyal.

Alur per coin:
  1. ambil OHLCV multi-TF
  2. hitung indikator (trigger/setup/macro), volume, volume profile, S/R
  3. smart money (order book + derivatives)
  4. scoring 5-pilar × gate (pakai regime yang sudah dihitung sekali untuk semua)
  5. tentukan tipe sinyal: BUY vs WATCHLIST vs skip (berdasarkan skor & lokasi)
  6. hitung levels (Entry/TP/SL); jika R:R < min -> skip
  7. return dict kandidat siap difilter portofolio & dikirim

Filosofi: SELEKTIF. Banyak coin akan menghasilkan None (tidak layak) — itu wajar.
"""
from __future__ import annotations

from typing import Optional

from loguru import logger

from config import settings
from src.data.ohlcv import fetch_multi_tf
from src.analysis.indicators import compute_indicators
from src.analysis.volume import compute_volume
from src.analysis.volume_profile import volume_profile
from src.analysis.levels_sr import nearest_levels, fib_levels
from src.analysis.smartmoney import compute_smart_money
from src.signals.scoring import compute_score
from src.signals.levels import compute_levels
from src.signals import risk


def _spread_pct(ind_trigger: dict, smart: dict) -> Optional[float]:
    """Spread bid-ask (%) dari order book yang sudah di-fetch smart money.
    Dipakai liquidity gate di scoring (spread lebar = tidak likuid -> skor ×0)."""
    ob = smart.get("orderbook", {})
    return ob.get("spread_pct")


def analyze_symbol(symbol: str, regime, base: str = "") -> Optional[dict]:
    tfs = fetch_multi_tf(symbol)
    df_macro = tfs.get(settings.tf_macro)
    df_setup = tfs.get(settings.tf_setup)
    df_trigger = tfs.get(settings.tf_trigger)

    if df_trigger is None or len(df_trigger) < 60:
        return None

    ind_trigger = compute_indicators(df_trigger)
    if not ind_trigger.get("valid"):
        return None
    ind_setup = compute_indicators(df_setup) if df_setup is not None else {"valid": False, "scores": {}}
    ind_macro = compute_indicators(df_macro) if df_macro is not None else {"valid": False, "scores": {}}

    price = ind_trigger["price"]
    atr_value = ind_trigger["atr"]
    atr_pct = ind_trigger["atr_pct"]

    # filter volatilitas ekstrem lebih awal
    if not risk.acceptable_volatility(atr_pct):
        logger.debug(f"{symbol} ATR% {atr_pct:.1f} terlalu liar, skip")
        return None

    vol_res = compute_volume(df_trigger)
    vp = volume_profile(df_trigger)
    sr = nearest_levels(df_trigger, price,
                        extra_levels=[vp.get("poc")] if vp.get("valid") else None)
    smart = compute_smart_money(symbol)

    score_res = compute_score(
        price=price,
        ind_trigger=ind_trigger, ind_setup=ind_setup, ind_macro=ind_macro,
        volume_res=vol_res, location_sr=sr, location_vp=vp,
        smart_money=smart, regime=regime,
        spread_pct=_spread_pct(ind_trigger, smart),
    )

    score = score_res.score

    # ── tentukan tipe sinyal ──
    if score < settings.score_threshold_watch:
        return None

    # momentum kuat untuk TP2: ADX tinggi + volume mendukung
    strong_momentum = ind_trigger["adx"] > 28 and vol_res.get("score", 0) > 0.2

    # ── deteksi setup entry sesuai mode (selaras hasil riset) ──
    ema20 = ind_trigger.get("ema20")
    ema50 = ind_trigger.get("ema50")
    rsi_val = ind_trigger.get("rsi", 50)
    # struktur uptrend wajib untuk semua mode
    uptrend = ema20 and ema50 and price > ema50 and ema20 > ema50

    support = sr.get("support")
    near_support = support and (price - support) / price < 0.03

    if settings.entry_mode == "pullback":
        # beli DIP dalam uptrend: harga dekat EMA20, RSI cooling, DAN ada tanda
        # rebound (candle terakhir hijau: close > open). Syarat rebound ini
        # menyelaraskan entry live dengan backtest (hindari "pisau jatuh" — dip
        # yang masih meluncur turun).
        near_ema = ema20 and abs(price - ema20) / price <= settings.pullback_near_ema
        rsi_cool = rsi_val <= settings.pullback_rsi_max
        last_open = float(df_trigger["open"].iloc[-1])
        rebound = price > last_open
        is_buy_setup = (uptrend and near_ema and rsi_cool and rebound
                        and score >= settings.score_threshold_buy)
    else:
        # breakout (logika lama): skor tinggi & dekat support
        is_buy_setup = score >= settings.score_threshold_buy and (near_support or score >= 85)

    if is_buy_setup:
        signal_type = "BUY"
    else:
        signal_type = "WATCHLIST"

    levels = compute_levels(
        price=price, atr_value=atr_value, sr=sr, vp=vp,
        swing_low=sr.get("recent_swing_low"),
        swing_high=sr.get("recent_swing_high"),
        strong_momentum=strong_momentum,
        is_watchlist=(signal_type == "WATCHLIST"),
    )
    if levels is None:
        logger.debug(f"{symbol} gagal syarat R:R, skip")
        return None

    fib = fib_levels(sr.get("recent_swing_low"), sr.get("recent_swing_high"))

    return {
        "symbol": symbol,
        "base": base,
        "signal_type": signal_type,
        "score": score,
        "score_detail": score_res,
        "levels": levels,
        "indicators": ind_trigger,
        "volume": vol_res,
        "volume_profile": vp,
        "sr": sr,
        "fib": fib,
        "smart_money": smart,
        "regime": regime,
        "strong_momentum": strong_momentum,
        "df_macro": df_macro,
    }
