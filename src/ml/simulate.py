"""
Simulasi / training berkelanjutan di data histori.

Tujuan: mengatasi masalah SAMPEL KECIL dengan MENGGABUNGKAN trade dari banyak
coin sekaligus menjadi satu pool besar, lalu evaluasi statistik (bootstrap CI,
per-regime, equity). Makin banyak coin → makin besar n → CI makin sempit →
makin bisa disimpulkan apakah edge nyata.

Catatan jujur: data histori bersifat STATIS — menjalankan ulang backtest yang
sama tidak menambah informasi baru. Karena itu "run terus-terusan" di sini
berarti:
  - default: satu sesi simulasi menyeluruh atas universe besar (maksimalkan n).
  - --loop : ulang berkala (berguna saat candle baru terbentuk / data ter-update,
             dan untuk memantau drift hasil dari waktu ke waktu).

Hasil tiap sesi disimpan ke reports/sim/ (JSON) + ringkas ke DB backtest_runs.

Jalankan:
  python -m src.ml.simulate --top 80 --tf 1d --limit 2500 --warmup 120
  python -m src.ml.simulate --top 80 --tf 4h --limit 6000 --loop --every 3600
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import time
from typing import Dict, List, Optional

import numpy as np
from loguru import logger

from src.data.ohlcv import fetch_ohlcv_history
from src.ml.backtest import BacktestConfig, backtest_symbol


REPORT_DIR = os.path.join("reports", "sim")


def _bootstrap_ci(pcts: List[float], iters: int = 3000, seed: int = 7):
    if len(pcts) < 10:
        return (0.0, 0.0, 0.0)
    rng = np.random.default_rng(seed)
    arr = np.array(pcts)
    means = [rng.choice(arr, size=len(arr), replace=True).mean()
             for _ in range(iters)]
    return (round(float(np.percentile(means, 2.5)), 3),
            round(float(np.mean(means)), 3),
            round(float(np.percentile(means, 97.5)), 3))


def load_data(symbols: List[str], tf: str, limit: int,
              cache: Dict[tuple, object]) -> Dict[str, object]:
    out = {}
    for s in symbols:
        key = (s, tf, limit)
        if key not in cache:
            try:
                df = fetch_ohlcv_history(s, tf, total=limit)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"fetch {s} gagal: {e}")
                df = None
            cache[key] = df if (df is not None and len(df) >= 400) else None
        if cache[key] is not None:
            out[s] = cache[key]
    return out


def simulate(symbols: List[str], tf: str, limit: int, warmup: int,
             cfg: BacktestConfig, data: Dict[str, object]) -> dict:
    """Backtest semua coin, gabungkan semua trade jadi satu pool, evaluasi."""
    all_trades: List[float] = []
    per_coin = []
    regime_pool: Dict[str, List[float]] = {}
    coin_returns = []

    for sym, df in data.items():
        r = backtest_symbol(sym, tf, df=df, config=cfg, warmup=warmup)
        trades = [t for t in r.trades if t.result_pct is not None]
        if not trades:
            continue
        pcts = [t.result_pct for t in trades]
        all_trades.extend(pcts)
        for t in trades:
            regime_pool.setdefault(t.regime, []).append(t.result_pct)
        eq = 1.0
        for p in pcts:
            eq *= (1 + p / 100)
        coin_ret = (eq - 1) * 100
        coin_returns.append((sym, len(pcts), coin_ret))
        per_coin.append({"symbol": sym, "n": len(pcts),
                         "return": round(coin_ret, 1)})

    n = len(all_trades)
    if n == 0:
        return {"n": 0}

    wins = [x for x in all_trades if x > 0]
    losses = [x for x in all_trades if x <= 0]
    gl = -sum(losses)
    pf = (sum(wins) / gl) if gl > 0 else 999
    lo, mid, hi = _bootstrap_ci(all_trades)

    regime_summary = {}
    for rg, lst in regime_pool.items():
        w = [x for x in lst if x > 0]
        regime_summary[rg] = {
            "n": len(lst),
            "win_rate": round(len(w) / len(lst) * 100, 1),
            "expectancy": round(float(np.mean(lst)), 3),
        }

    profitable_coins = sum(1 for _, _, ret in coin_returns if ret > 0)

    return {
        "n": n,
        "coins_traded": len(per_coin),
        "win_rate": round(len(wins) / n * 100, 1),
        "profit_factor": round(pf, 2) if pf != 999 else 999,
        "expectancy": round(float(np.mean(all_trades)), 3),
        "avg_win": round(float(np.mean(wins)), 2) if wins else 0,
        "avg_loss": round(float(np.mean(losses)), 2) if losses else 0,
        "ci95_low": lo, "ci95_mid": mid, "ci95_high": hi,
        "profitable_coins": profitable_coins,
        "by_regime": regime_summary,
        "top_coins": sorted(per_coin, key=lambda x: x["return"], reverse=True)[:8],
        "worst_coins": sorted(per_coin, key=lambda x: x["return"])[:5],
    }


def print_sim(ev: dict, tf: str, n_universe: int, iteration: int = 1) -> None:
    ts = dt.datetime.now().strftime("%H:%M:%S")
    print(f"\n{'='*64}")
    print(f"  SIMULASI #{iteration}  tf={tf}  universe={n_universe}  [{ts}]")
    print(f"{'='*64}")
    if ev.get("n", 0) == 0:
        print("  Tidak ada trade.")
        return
    print(f"  Total trade  : {ev['n']}  (dari {ev['coins_traded']} coin)")
    print(f"  Win rate     : {ev['win_rate']}%")
    print(f"  Profit factor: {ev['profit_factor']}")
    print(f"  Expectancy   : {ev['expectancy']}% / trade")
    print(f"  Avg win/loss : +{ev['avg_win']}% / {ev['avg_loss']}%")
    print(f"  Coin profit  : {ev['profitable_coins']}/{ev['coins_traded']}")
    print(f"  Bootstrap CI95 expectancy: [{ev['ci95_low']:+.3f}%, {ev['ci95_high']:+.3f}%]")
    if ev.get("by_regime"):
        print("  Per-regime:")
        for rg, d in sorted(ev["by_regime"].items()):
            print(f"    {rg:12} n={d['n']:4} WR={d['win_rate']}% exp={d['expectancy']:+.3f}%")
    # verdict berbasis signifikansi
    if ev["n"] < 30:
        verdict = "⚠️ SAMPEL KECIL"
    elif ev["ci95_low"] > 0:
        verdict = "✅ EDGE SIGNIFIKAN (CI bawah > 0)"
    elif ev["ci95_high"] < 0:
        verdict = "❌ RUGI SIGNIFIKAN"
    else:
        verdict = "🟡 BELUM SIGNIFIKAN (CI melewati 0)"
    print(f"\n  Verdict: {verdict}")
    print(f"{'='*64}")


def save_sim(ev: dict, tf: str) -> Optional[str]:
    if ev.get("n", 0) == 0:
        return None
    os.makedirs(REPORT_DIR, exist_ok=True)
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S")
    path = os.path.join(REPORT_DIR, f"sim_{tf}_{ts}.json")
    payload = dict(ev); payload["tf"] = tf
    payload["generated_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, default=str, ensure_ascii=False)
    try:
        from src.db import repo
        repo.ensure_db()
        repo.save_backtest({**ev, "symbol": "POOL", "timeframe": tf,
                            "total_return": ev.get("expectancy", 0)},
                           mode="simulate")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"simpan DB gagal: {e}")
    return path


def _main():
    from src.util import setup_logging
    setup_logging()
    ap = argparse.ArgumentParser(description="Simulasi/training di data histori")
    ap.add_argument("--top", type=int, default=80)
    ap.add_argument("--tf", default="1d")
    ap.add_argument("--limit", type=int, default=2500)
    ap.add_argument("--warmup", type=int, default=120)
    ap.add_argument("--loop", action="store_true", help="ulang berkala")
    ap.add_argument("--every", type=int, default=3600, help="detik antar iterasi (loop)")
    ap.add_argument("--iterations", type=int, default=0, help="batas iterasi (0=tak terbatas)")
    args = ap.parse_args()

    from src.data.universe import get_universe_symbols
    symbols = get_universe_symbols(limit=args.top)
    cfg = BacktestConfig()  # default = pullback+trail (hasil riset)
    cache: Dict[tuple, object] = {}

    it = 0
    while True:
        it += 1
        data = load_data(symbols, args.tf, args.limit, cache if args.loop else {})
        logger.info(f"[sim #{it}] data siap: {len(data)} coin")
        ev = simulate(symbols, args.tf, args.limit, args.warmup, cfg, data)
        print_sim(ev, args.tf, len(data), iteration=it)
        path = save_sim(ev, args.tf)
        if path:
            logger.info(f"hasil disimpan: {path}")
        if not args.loop:
            break
        if args.iterations and it >= args.iterations:
            break
        # refresh data dari exchange tiap iterasi (candle baru bisa muncul)
        cache.clear()
        logger.info(f"tidur {args.every}s sebelum iterasi berikutnya...")
        time.sleep(args.every)


if __name__ == "__main__":
    _main()
