"""
Kirim SINYAL CONTOH ke Telegram untuk uji tampilan — tanpa menunggu market.

Berguna saat pertama setup: pastikan format pesan, emoji, dan link tampil benar
di Telegram-mu. Data di sini DUMMY (contoh), bukan sinyal asli.
"""
from __future__ import annotations

from loguru import logger

from src.analysis.regime import RegimeResult
from src.signals.levels import Levels
from src.notify.formatter import format_signal
from src.notify import telegram


def _sample_signal() -> dict:
    regime = RegimeResult(
        state="RISK_ON", score_multiplier=1.1, allow_new_signals=True,
        structure_break=False, fear_greed=52,
        note="BTC bull, F&G 52", light="🟢",
    )
    lv = Levels(
        entry=2.45, tp1=2.68, tp2=2.95, sl_atr=2.30,
        sl_moderate=2.3275, sl_conservative=2.3765, rr=2.1,
        tp1_pct=9.4, tp2_pct=20.4, sl_atr_pct=-6.1,
    )
    return {
        "symbol": "INJ/USDT", "base": "INJ",
        "signal_type": "BUY", "score": 82.0,
        "levels": lv,
        "indicators": {
            "macd": 0.0123, "macd_signal": 0.0098, "rsi": 48.4,
            "ema20": 2.41, "ema50": 2.33, "vwap": 2.38,
            "adx": 31.2, "atr_pct": 4.1,
            "lights": {"macd": "🟢", "rsi": "🟡", "ema": "🟢",
                       "vwap": "🟢", "adx": "🟢", "atr": "🟡"},
        },
        "volume": {"note": "RVOL 2.4x | OBV ↑ | CVD +", "light": "🟢"},
        "smart_money": {"status": "🟢🟢 STRONG_BUY",
                        "note": "OB imbalance +0.42 | funding normal 0.011%"},
        "regime": regime,
        "pattern_text": "[CONTOH] Pullback ke EMA20 dalam uptrend, RSI cooling.",
        "opinion_text": "[CONTOH] Ini sinyal DUMMY untuk uji tampilan, bukan rekomendasi nyata.",
        "backtest_note": "Backtest setup ini: WR 64% | PF 1.9 | n=210",
    }


def send_demo() -> bool:
    """Kirim satu sinyal contoh ke Telegram (hormati DRY_RUN)."""
    msg = "🧪 <b>[DEMO / CONTOH SINYAL]</b> 🧪\n" + format_signal(_sample_signal())
    ok = telegram.send_message(msg)
    logger.info(f"demo-signal: {'terkirim' if ok else 'GAGAL'}")
    return ok
