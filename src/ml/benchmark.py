"""
Benchmark strategi vs Buy & Hold — sanity check decisive.

Pertanyaan kunci: apakah strategi mengalahkan sekadar HODL? Di bull market,
banyak "strategi" kalah dari beli-tahan. Kalau kalah, strategi tidak layak.

Juga mengukur:
  - time-in-market: % waktu posisi terbuka (strategi yang cuma exposed 20% waktu
    tapi return mirip HODL sebenarnya LEBIH baik secara risk-adjusted).
  - return per unit eksposur.

Jalankan:
  python -m src.ml.benchmark --top 20 --tf 1d --limit 2500 --warmup 120
"""
from __future__ import annotations

import argparse
from typing import Dict, List

import numpy as np
from loguru import logger

from src.data.ohlcv import fetch_ohlcv_history
from src.ml.backtest import BacktestConfig, backtest_symbol


def buy_hold_return(df, warmup: int) -> float:
    """Return % beli di bar warmup, tahan sampai akhir."""
    if df is None or len(df) <= warmup + 1:
        return 0.0
    entry = df["close"].iloc[warmup]
    exit_ = df["close"].iloc[-1]
    return (exit_ / entry - 1) * 100 if entry else 0.0


def strategy_metrics(df, tf, cfg, warmup):
    r = backtest_symbol("X", tf, df=df, config=cfg, warmup=warmup)
    trades = [t for t in r.trades if t.result_pct is not None]
    if not trades:
        return {"n": 0, "compounded": 0.0, "bars_in": 0}
    # return ter-compound (urut waktu)
    eq = 1.0
    for t in trades:
        eq *= (1 + t.result_pct / 100)
    bars_in = sum(t.bars_held for t in trades)
    return {"n": len(trades), "compounded": (eq - 1) * 100, "bars_in": bars_in}


def run(symbols: List[str], tf: str, limit: int, warmup: int,
        cfg: BacktestConfig, data: dict = None) -> dict:
    rows = []
    for s in symbols:
        df = data.get(s) if data else fetch_ohlcv_history(s, tf, total=limit)
        if df is None or len(df) < warmup + 40:
            continue
        bh = buy_hold_return(df, warmup)
        sm = strategy_metrics(df, tf, cfg, warmup)
        total_bars = len(df) - warmup
        tim = (sm["bars_in"] / total_bars * 100) if total_bars else 0
        rows.append({
            "symbol": s, "n": sm["n"],
            "strat": round(sm["compounded"], 1),
            "hodl": round(bh, 1),
            "edge": round(sm["compounded"] - bh, 1),
            "time_in_market": round(tim, 1),
        })
    return {"rows": rows}


def _main():
    from src.util import setup_logging
    setup_logging()
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--symbols", default="")
    ap.add_argument("--tf", default="1d")
    ap.add_argument("--limit", type=int, default=2500)
    ap.add_argument("--warmup", type=int, default=120)
    args = ap.parse_args()

    if args.symbols:
        symbols = [s.strip() for s in args.symbols.split(",") if s.strip()]
    else:
        from src.data.universe import get_universe_symbols
        symbols = get_universe_symbols(limit=args.top)

    cfg = BacktestConfig()  # default = pullback + trail (hasil riset)
    res = run(symbols, args.tf, args.limit, args.warmup, cfg)
    print_benchmark(res, args.tf)


def print_benchmark(res: dict, tf: str) -> None:
    rows = res["rows"]
    if not rows:
        print("Tidak ada data.")
        return

    print(f"\n{'='*72}")
    print(f"  STRATEGI vs BUY & HOLD  (tf={tf}, {len(rows)} coin)")
    print(f"{'='*72}")
    print(f"  {'coin':12}{'n':>4}{'strat%':>9}{'hodl%':>9}{'edge%':>9}{'time_in%':>10}")
    for r in sorted(rows, key=lambda x: x["edge"], reverse=True):
        print(f"  {r['symbol']:12}{r['n']:>4}{r['strat']:>9}{r['hodl']:>9}"
              f"{r['edge']:>9}{r['time_in_market']:>10}")

    # agregat
    traded = [r for r in rows if r["n"] > 0]
    if traded:
        avg_strat = np.mean([r["strat"] for r in traded])
        avg_hodl = np.mean([r["hodl"] for r in traded])
        beat = sum(1 for r in traded if r["edge"] > 0)
        avg_tim = np.mean([r["time_in_market"] for r in traded])
        print(f"\n  {'─'*68}")
        print(f"  Rata-rata strategi : {avg_strat:+.1f}%")
        print(f"  Rata-rata HODL     : {avg_hodl:+.1f}%")
        print(f"  Strategi > HODL    : {beat}/{len(traded)} coin")
        print(f"  Avg time-in-market : {avg_tim:.1f}%  "
              f"(strategi hanya exposed sebagian waktu)")
        verdict = ("✅ Strategi menambah nilai" if avg_strat > avg_hodl
                   else "⚠️ Strategi KALAH dari HODL — pertimbangkan ulang")
        if avg_tim > 0:
            rar_s = avg_strat / avg_tim
            rar_h = avg_hodl / 100
            print(f"  Return/eksposur    : strat {rar_s:.2f} vs hodl {rar_h:.2f}")
        print(f"\n  Verdict: {verdict}")
    print(f"{'='*72}")


if __name__ == "__main__":
    _main()
