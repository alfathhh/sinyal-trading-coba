"""
Formatter pesan Telegram — gaya Zeta AI, diadaptasi untuk kripto spot.

Menghasilkan teks (HTML parse mode) untuk:
  - sinyal BUY / WATCHLIST lengkap
  - no-trade report (saat regime RISK_OFF)
  - notifikasi tracking (TP1 hit, milestone, lock)
"""
from __future__ import annotations

from typing import Optional


def fmt_price(p: Optional[float]) -> str:
    if p is None:
        return "-"
    if p >= 1000:
        return f"${p:,.2f}"
    if p >= 1:
        return f"${p:,.4f}"
    if p >= 0.01:
        return f"${p:.5f}"
    return f"${p:.8f}".rstrip("0")


def fmt_qty(q: Optional[float]) -> str:
    """Format jumlah koin (qty) adaptif terhadap besarnya angka."""
    if q is None:
        return "-"
    if q >= 1000:
        return f"{q:,.0f}"
    if q >= 1:
        return f"{q:,.3f}".rstrip("0").rstrip(".")
    return f"{q:.6f}".rstrip("0").rstrip(".")


def fmt_pnl(usd: Optional[float]) -> str:
    """Format P&L nominal (USD) dengan tanda eksplisit, mis. +$15.33 / -$10.00."""
    if usd is None:
        return "-"
    sign = "+" if usd >= 0 else "-"
    return f"{sign}${abs(usd):,.2f}"


def tv_link(symbol: str, exchange: str = "BINANCE") -> str:
    pair = symbol.replace("/", "")
    return f"https://www.tradingview.com/chart/?symbol={exchange}:{pair}"


def format_signal(res: dict) -> str:
    sym = res["symbol"]
    base = res.get("base") or sym.split("/")[0]
    st = res["signal_type"]
    score = res["score"]
    lv = res["levels"]
    ind = res["indicators"]
    vol = res["volume"]
    sm = res["smart_money"]
    regime = res["regime"]
    lights = ind["lights"]
    fib = res.get("fib")

    header = "🟢 BUY" if st == "BUY" else "👀 WATCHLIST"
    lines = []
    # banner warning saat regime tidak aman tapi override aktif
    if res.get("danger_override"):
        lines += [
            f"🚨🚨 <b>WARNING — SINYAL LAWAN ARAH PASAR</b> 🚨🚨",
            f"Regime saat ini <b>{regime.state}</b> (TIDAK aman untuk beli).",
            f"BTC sedang lemah → ~80% alt cenderung ikut turun.",
            f"Ini sinyal berisiko TINGGI. Kecilkan size, SL ketat, "
            f"siap salah. Kamu yang putuskan.",
            f"━━━━━━━━━━━━━━━━━━━━━━",
            f"",
        ]
    # saran position sizing berbasis risiko (bila equity diset di .env).
    # qty dipakai untuk menampilkan TP/SL dalam NOMINAL (USD), bukan persentase.
    from src.signals.risk import position_size
    ps = position_size(lv.entry, lv.sl_atr)
    qty = ps["qty"] if ps else None

    def _lvl(target: float) -> str:
        """Baris level: nominal P&L bila qty diketahui, else fallback persentase."""
        if qty is not None:
            return f"{fmt_price(target)} ({fmt_pnl((target - lv.entry) * qty)})"
        return f"{fmt_price(target)} ({(target - lv.entry) / lv.entry * 100:+.1f}%)"

    lines += [
        f"🪙 <b>CRYPTO SPOT SIGNAL</b> 🪙",
        f"",
        f"Coin: <b>{sym}</b>",
        f"Signal: <b>{header}</b>  |  Score: <b>{score}/100</b>",
        f"🧭 Regime: {regime.light} {regime.state}",
        f"",
        f"💵 Entry: <b>{fmt_price(lv.entry)}</b>",
        f"🎯 TP1: {_lvl(lv.tp1)}",
    ]
    if lv.tp2:
        lines.append(f"🎯 TP2 (Fibo 1.618): {_lvl(lv.tp2)}")
    lines += [
        f"🛡️ Stop Loss:",
        f"  → Default (ATR): {_lvl(lv.sl_atr)}",
        f"  → Moderat: {_lvl(lv.sl_moderate)}",
        f"  → Konservatif: {_lvl(lv.sl_conservative)}",
        f"⚖️ Risk/Reward: 1 : {lv.rr:.2f}",
    ]
    if ps:
        lines += [
            f"💰 <b>Saran Sizing</b> (risiko {ps['risk_pct']:.1f}% = "
            f"${ps['risk_usd']:,.2f}):",
            f"  → Beli ~{fmt_qty(ps['qty'])} {base} "
            f"(≈${ps['notional_usd']:,.2f})"
            + ("  ⚠️ dibatasi modal" if ps.get("capped") else ""),
        ]
    lines += [
        f"",
    ]
    # Fibonacci (zona dip & target) — display only, sebagai konteks
    if fib:
        gp_lo, gp_hi = fib["golden_pocket"]
        lines += [
            f"📐 <b>Fibonacci</b> (swing terakhir):",
            f"  Golden Pocket: {fmt_price(gp_lo)} – {fmt_price(gp_hi)} ← zona dip",
            f"  Ekstensi 1.618: {fmt_price(fib['ext'][1.618])}",
            f"",
        ]
    lines += [
        f"📊 <b>Technical Conclusion:</b>",
        f"- MACD: {ind['macd']:.4f} (Sig {ind['macd_signal']:.4f}) {lights['macd']}",
        f"- RSI (14): {ind['rsi']:.1f} {lights['rsi']}",
        f"- EMA 20/50: {fmt_price(ind['ema20'])} / {fmt_price(ind['ema50'])} {lights['ema']}",
        f"- VWAP: {fmt_price(ind['vwap'])} {lights['vwap']}",
        f"- ADX: {ind['adx']:.1f} {lights['adx']}",
        f"- ATR (Volatilitas): {ind['atr_pct']:.2f}% {lights['atr']}",
        f"",
        f"📈 <b>Volume:</b> {vol['note']} {vol['light']}",
        f"🏦 <b>Smart Money Flow:</b> {sm['status']}",
        f"   {sm['note']}",
    ]

    # sentiment fear&greed bila ada di regime
    if regime.fear_greed is not None:
        lines.append(f"😨 Fear & Greed: {regime.fear_greed}")

    # pattern & opinion LLM bila tersedia
    if res.get("pattern_text"):
        lines += ["", f"👁️ <b>Pattern Analyst:</b>", res["pattern_text"]]
    if res.get("opinion_text"):
        lines += ["", f"💡 <b>Analyst Opinion:</b>", res["opinion_text"]]

    # backtest stat bila tersedia
    if res.get("backtest_note"):
        lines += ["", f"📊 {res['backtest_note']}"]

    if st == "WATCHLIST":
        lines += ["",
                  "⚠️ <i>WATCHLIST: pasang BUY LIMIT di Entry, tunggu pullback. "
                  "Batal jika support tembus / BTC breakdown.</i>"]

    lines += [
        "",
        f"🔗 <a href=\"{tv_link(sym)}\">Chart TradingView</a>",
        "",
        "🤖 <i>Bukan ajakan beli. DYOR. Selalu pasang Stop Loss.</i>",
    ]
    return "\n".join(lines)


def format_no_trade(regime, universe_count: int, analyzed: int) -> str:
    return "\n".join([
        "🪙 <b>CRYPTO SPOT — MARKET UPDATE</b> 🪙",
        "",
        f"🧭 Regime: {regime.light} <b>{regime.state}</b>",
        f"{regime.note}",
        "",
        "📭 <b>Tidak ada sinyal BUY.</b>",
        f"Dari {universe_count} coin likuid, {analyzed} dianalisis — "
        "kondisi pasar belum mendukung entry spot yang sehat.",
        "",
        "💡 <i>Di pasar turun, menahan diri (jaga modal / cash) adalah keputusan "
        "yang valid. Bot akan kabari saat setup berkualitas muncul.</i>",
        "",
        "🤖 Powered by Crypto Spot Signal Bot",
    ])


# ── notifikasi tracking ────────────────────────────────────────────
def format_tp1_hit(symbol: str, entry: float, tp1: float, profit_pct: float,
                   partial_pct: float = 0.0) -> str:
    lines = [
        "🏆 <b>SIGNAL CONFIRMED — PROFIT!</b> 🏆",
        f"Coin: <b>{symbol}</b>",
        f"Status: ✅ TP1 HIT",
        f"Entry: {fmt_price(entry)} → TP1: {fmt_price(tp1)}",
        f"Profit: <b>+{profit_pct:.1f}%</b>",
    ]
    if partial_pct and partial_pct > 0:
        lines += [
            f"💸 Saran: jual <b>{partial_pct*100:.0f}%</b> posisi di sini "
            f"(kunci profit), trail sisanya.",
            f"🛡️ SL sisa dinaikkan ke {fmt_price(tp1)}.",
            "",
            "Profit sebagian sudah di tangan. Sistem lanjut tracking sisanya.",
        ]
    else:
        lines += [
            f"🛡️ SL dinaikkan ke {fmt_price(tp1)} (lock profit +{profit_pct:.1f}%)",
            "",
            "Posisi sekarang GUARANTEED PROFIT. Sistem lanjut tracking target lebih tinggi.",
        ]
    return "\n".join(lines)


def format_milestone(symbol: str, profit_pct: float, locked_at: float,
                     locked_pct: float) -> str:
    return "\n".join([
        "📈 <b>PROFIT TERUS NAIK!</b> 📈",
        f"Coin: <b>{symbol}</b>",
        f"Profit Sekarang: <b>+{profit_pct:.1f}%</b>",
        f"🛡️ SL terkunci di {fmt_price(locked_at)} (+{locked_pct:.1f}%)",
    ])


def format_locked(symbol: str, entry: float, exit_price: float,
                  locked_pct: float, peak_price: float, peak_pct: float) -> str:
    return "\n".join([
        "🔒 <b>PROFIT TERKUNCI!</b> 🔒",
        f"Coin: <b>{symbol}</b>",
        f"Entry: {fmt_price(entry)} → Exit: {fmt_price(exit_price)}",
        f"Profit Terkunci: <b>+{locked_pct:.1f}%</b>",
        f"Peak Tertinggi: {fmt_price(peak_price)} (+{peak_pct:.1f}%)",
    ])


def format_stopped(symbol: str, entry: float, exit_price: float,
                   loss_pct: float) -> str:
    return "\n".join([
        "🛑 <b>STOP LOSS</b> 🛑",
        f"Coin: <b>{symbol}</b>",
        f"Entry: {fmt_price(entry)} → Exit: {fmt_price(exit_price)}",
        f"Hasil: <b>{loss_pct:.1f}%</b>",
        "",
        "<i>Disiplin SL menjaga modal untuk peluang berikutnya.</i>",
    ])
