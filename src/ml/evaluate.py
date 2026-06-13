"""
Evaluasi MENYELURUH dalam satu perintah — jalankan semua uji sekaligus.

Menggabungkan:
  1. SIMULATE  : edge di sampel besar (pool banyak coin) + bootstrap CI
  2. VALIDATE  : anti-overfit (coin-split, out-of-time, bootstrap)
  3. BENCHMARK : strategi vs Buy & Hold
  (+ TRACK RECORD live bila ada posisi closed di DB)

Data OHLCV di-fetch SEKALI lalu dipakai bersama semua uji (hemat waktu & API).
Diakhiri RINGKASAN VERDICT gabungan agar mudah mengambil keputusan.

Jalankan:
  python -m src.ml.evaluate --top 40 --tf 1d --limit 2500 --warmup 120
"""
from __future__ import annotations

import argparse

from loguru import logger

from src.ml.backtest import BacktestConfig
from src.ml import simulate as sim
from src.ml import validate as val
from src.ml import benchmark as bench


def run_all(symbols, tf, limit, warmup):
    cfg = BacktestConfig()  # default = pullback + trail (hasil riset)

    # ── fetch data SEKALI, pakai bersama ──
    logger.info(f"Mengambil data {len(symbols)} coin (dipakai semua uji)...")
    cache: dict = {}
    data = sim.load_data(symbols, tf, limit, cache)
    logger.info(f"Data siap: {len(data)} coin")
    if len(data) < 6:
        print("Coin terlalu sedikit untuk evaluasi yang berarti (min 6).")
        return

    print("\n" + "#" * 64)
    print("#  EVALUASI MENYELURUH — STRATEGI DEFAULT (pullback + trail)")
    print(f"#  timeframe={tf}  coins={len(data)}  warmup={warmup}")
    print("#" * 64)

    # ── 1. SIMULATE (edge di sampel besar) ──
    sim_ev = sim.simulate(symbols, tf, limit, warmup, cfg, data)
    sim.print_sim(sim_ev, tf, len(data))

    # ── 2. VALIDATE (anti-overfit) ──
    val.run_validation(symbols, tf, limit, warmup, data=data)

    # ── 3. BENCHMARK (vs Buy & Hold) ──
    bench_res = bench.run(symbols, tf, limit, warmup, cfg, data=data)
    bench.print_benchmark(bench_res, tf)

    # ── 4. TRACK RECORD live (bila ada) ──
    print("\n" + "=" * 64)
    print("  TRACK RECORD LIVE (forward test)")
    print("=" * 64)
    try:
        from src.ml.trackrecord import compute_trackrecord
        tr = compute_trackrecord()
        if tr.get("n", 0) == 0:
            print("  Belum ada posisi live closed. Jalankan bot dulu untuk ini.")
        else:
            print(f"  n={tr['n']} WR={tr['win_rate']}% PF={tr['profit_factor']} "
                  f"exp={tr['expectancy']}% CI95=[{tr['ci95_low']:+.3f}%, "
                  f"{tr['ci95_high']:+.3f}%]")
    except Exception as e:  # noqa: BLE001
        print(f"  (track record tidak tersedia: {e})")
        tr = {"n": 0}

    # ── RINGKASAN VERDICT GABUNGAN ──
    _summary(sim_ev, bench_res, tr)


def _summary(sim_ev, bench_res, tr) -> None:
    print("\n" + "#" * 64)
    print("#  RINGKASAN VERDICT")
    print("#" * 64)

    # 1. edge histori (dari simulate bootstrap CI)
    n = sim_ev.get("n", 0)
    if n == 0:
        v_edge = "❌ tidak ada trade"
    elif n < 30:
        v_edge = f"⚠️ sampel kecil (n={n})"
    elif sim_ev["ci95_low"] > 0:
        v_edge = f"✅ edge signifikan (CI [{sim_ev['ci95_low']:+.2f},{sim_ev['ci95_high']:+.2f}])"
    elif sim_ev["ci95_high"] < 0:
        v_edge = "❌ rugi signifikan"
    else:
        v_edge = f"🟡 belum signifikan (CI [{sim_ev['ci95_low']:+.2f},{sim_ev['ci95_high']:+.2f}])"
    print(f"  Edge histori   : {v_edge}")

    # 2. vs HODL
    rows = [r for r in bench_res.get("rows", []) if r["n"] > 0]
    if rows:
        import numpy as np
        avg_s = np.mean([r["strat"] for r in rows])
        avg_h = np.mean([r["hodl"] for r in rows])
        v_hodl = ("✅ menambah nilai" if avg_s > avg_h
                  else "⚠️ kalah dari HODL (wajar di bull market)")
    else:
        v_hodl = "⚠️ tidak ada data"
    print(f"  vs Buy & Hold  : {v_hodl}")

    # 3. live
    if tr.get("n", 0) == 0:
        v_live = "⏳ belum ada data live (jalankan bot + trackrecord)"
    elif tr.get("ci95_low", 0) > 0:
        v_live = f"✅ terbukti live (n={tr['n']})"
    else:
        v_live = f"🟡 belum signifikan live (n={tr['n']})"
    print(f"  Terbukti LIVE  : {v_live}")

    print("\n  Kesimpulan: pakai strategi untuk produksi HANYA bila edge histori")
    print("  ✅/🟡 DAN track record live ✅. Histori menyaring, live membuktikan.")
    print("#" * 64)


def _main():
    from src.util import setup_logging
    setup_logging()
    ap = argparse.ArgumentParser(description="Evaluasi menyeluruh (semua uji sekaligus)")
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--symbols", default="", help="daftar coin manual, pisah koma")
    ap.add_argument("--tf", default="1d")
    ap.add_argument("--limit", type=int, default=2500)
    ap.add_argument("--warmup", type=int, default=120)
    args = ap.parse_args()

    if args.symbols:
        symbols = [s.strip() for s in args.symbols.split(",") if s.strip()]
    else:
        from src.data.universe import get_universe_symbols
        symbols = get_universe_symbols(limit=args.top)

    run_all(symbols, args.tf, args.limit, args.warmup)


if __name__ == "__main__":
    _main()
