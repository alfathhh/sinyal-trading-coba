"""Prompt untuk Pattern Analyst & Analyst Opinion (Bahasa Indonesia, gaya Zeta)."""
from __future__ import annotations

SYSTEM_PATTERN = (
    "Kamu analis teknikal kripto berpengalaman. Tugasmu membaca POLA CHART "
    "dari ringkasan data teknikal dan menyebut pola candlestick/struktur yang "
    "relevan secara SINGKAT (maks 2 kalimat). Jujur: jika sinyal belum "
    "terkonfirmasi, katakan demikian. Jangan mengarang angka. Bahasa Indonesia."
)

SYSTEM_OPINION = (
    "Kamu analis kripto yang ringkas dan objektif. Berdasarkan ringkasan data "
    "teknikal + konteks pasar, beri OPINI (maks 3 kalimat) kenapa coin ini "
    "menarik/tidak untuk SPOT, sebut risiko utamanya. Bukan ajakan beli. "
    "Jangan mengarang data. Bahasa Indonesia."
)


def build_data_summary(res: dict) -> str:
    ind = res["indicators"]
    lv = res["levels"]
    sm = res["smart_money"]
    vol = res["volume"]
    regime = res["regime"]
    return (
        f"Coin: {res['symbol']}\n"
        f"Tipe sinyal: {res['signal_type']} | Score: {res['score']}/100\n"
        f"Regime pasar: {regime.state} ({regime.note})\n"
        f"Harga: {ind['price']:.6f}\n"
        f"EMA20/50/200: {ind['ema20']:.6f}/{ind['ema50']:.6f}/{ind['ema200']:.6f}\n"
        f"RSI14: {ind['rsi']:.1f} | MACD hist: {ind['macd_hist']:.5f} | "
        f"ADX: {ind['adx']:.1f} | ATR%: {ind['atr_pct']:.2f}\n"
        f"VWAP: {ind['vwap']:.6f}\n"
        f"Volume: {vol['note']}\n"
        f"Smart money: {sm['status']} ({sm['note']})\n"
        f"Entry {lv.entry:.6f} TP1 {lv.tp1:.6f} ({lv.tp1_pct:+.1f}%) "
        f"SL {lv.sl_atr:.6f} ({lv.sl_atr_pct:.1f}%) RR 1:{lv.rr:.2f}\n"
        f"Support: {res['sr'].get('support')} | Resistance: {res['sr'].get('resistance')}\n"
    )
