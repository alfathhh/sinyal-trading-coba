"""
Parameter sweep — cari kombinasi parameter backtest yang ROBUST.

Robust = bagus konsisten lintas coin & lintas fold walk-forward, bukan cuma
kebetulan tinggi di satu periode (anti-overfit).

Cara kerja:
  1. ambil daftar coin (top-N universe) + cache datanya sekali (hemat fetch)
  2. untuk tiap kombinasi parameter pada grid:
       - jalankan walk-forward per coin
       - agregat metrik (rata-rata PF & expectancy, konsistensi antar-fold)
  3. skor robustness = mean(PF) ditalangi penalti variabilitas + syarat n minimum
  4. cetak & simpan ranking

Pemakaian:
  python -m src.ml.sweep --top 8 --tf 4h --limit 4000
  python -m src.ml.sweep --top 8 --quick      (grid lebih kecil)
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import datetime as dt
from typing import Dict, List, Optional

import numpy as np
from loguru import logger

from src.data.ohlcv import fetch_ohlcv_history
from src.ml.backtest import BacktestConfig, backtest_symbol


# ── grid parameter ─────────────────────────────────────────────────
GRID_FULL = {
    "atr_sl_mult": [1.5, 2.0, 2.5],
    "min_rr": [1.5, 2.0],
    "score_threshold": [0.05, 0.15, 0.25],
    "adx_min": [20.0, 25.0],
    "require_mtf": [True, False],
}

GRID_QUICK = {
    "atr_sl_mult": [1.5, 2.5],
    "min_rr": [1.5, 2.0],
    "score_threshold": [0.10, 0.25],
    "adx_min": [25.0],
    "require_mtf": [True],
}


def _grid_combos(grid: dict) -> List[dict]:
    keys = list(grid.keys())
    return [dict(zip(keys, vals)) for vals in itertools.product(*grid.values())]


def _walk_segments(df, folds: int = 4):
    seg = len(df) // folds
    return [df.iloc[f * seg:(f + 1) * seg] for f in range(folds)
            if len(df.iloc[f * seg:(f + 1) * seg]) >= 250]


def _robust_score(fold_metrics: List[dict], min_total_n: int = 20) -> dict:
    """Agregat metrik walk-forward jadi skor robustness."""
    valid = [m for m in fold_metrics if m.get("n", 0) > 0]
    total_n = sum(m["n"] for m in valid)
    if not valid or total_n < min_total_n:
        return {"robust": -999, "total_n": total_n, "mean_pf": 0,
                "mean_exp": 0, "consistency": 0, "folds_profitable": 0}
    pfs = [min(m["profit_factor"], 5) for m in valid]   # cap PF biar tak meledak
    exps = [m["expectancy"] for m in valid]
    mean_pf = float(np.mean(pfs))
    mean_exp = float(np.mean(exps))
    # konsistensi: berapa fold yang profitable (PF>1)
    folds_profitable = sum(1 for m in valid if m["profit_factor"] > 1.0)
    consistency = folds_profitable / len(valid)
    # penalti variabilitas antar fold
    pf_std = float(np.std(pfs))
    robust = (mean_pf - 1.0) * consistency - 0.3 * pf_std
    return {"robust": round(robust, 3), "total_n": total_n,
            "mean_pf": round(mean_pf, 2), "mean_exp": round(mean_exp, 2),
            "consistency": round(consistency, 2),
            "folds_profitable": folds_profitable, "folds": len(valid)}


def run_sweep(symbols: List[str], timeframe: str, limit: int,
              grid: dict, folds: int = 4) -> List[dict]:
    # cache data tiap coin sekali
    logger.info(f"Mengambil data {len(symbols)} coin...")
    data: Dict[str, object] = {}
    for sym in symbols:
        df = fetch_ohlcv_history(sym, timeframe, total=limit)
        if df is not None and len(df) >= 400:
            data[sym] = df
    if not data:
        logger.error("Tidak ada data coin yang cukup.")
        return []

    combos = _grid_combos(grid)
    logger.info(f"Menguji {len(combos)} kombinasi parameter × {len(data)} coin...")

    results = []
    for ci, params in enumerate(combos, 1):
        cfg = BacktestConfig(**params)
        per_fold: List[dict] = []
        for sym, df in data.items():
            for seg in _walk_segments(df, folds):
                r = backtest_symbol(sym, timeframe,
                                    df=seg.reset_index().set_index("timestamp"),
                                    config=cfg)
                per_fold.append(r.metrics())
        agg = _robust_score(per_fold)
        agg["params"] = params
        results.append(agg)
        logger.info(f"[{ci}/{len(combos)}] {params} -> robust={agg['robust']} "
                    f"PF={agg['mean_pf']} n={agg['total_n']} "
                    f"konsisten={agg['consistency']}")

    results.sort(key=lambda x: x["robust"], reverse=True)
    return results


def _save(results: List[dict], timeframe: str) -> str:
    os.makedirs(os.path.join("reports", "sweep"), exist_ok=True)
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S")
    path = os.path.join("reports", "sweep", f"sweep_{timeframe}_{ts}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, default=str, ensure_ascii=False)
    return path


def _main():
    from src.util import setup_logging
    setup_logging()
    ap = argparse.ArgumentParser(description="Parameter sweep backtest (robust)")
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--symbols", default="", help="daftar simbol manual, pisah koma")
    ap.add_argument("--tf", default="4h")
    ap.add_argument("--limit", type=int, default=4000)
    ap.add_argument("--folds", type=int, default=4)
    ap.add_argument("--quick", action="store_true", help="grid lebih kecil")
    args = ap.parse_args()

    if args.symbols:
        symbols = [s.strip() for s in args.symbols.split(",") if s.strip()]
    else:
        from src.data.universe import get_universe_symbols
        symbols = get_universe_symbols(limit=args.top)

    grid = GRID_QUICK if args.quick else GRID_FULL
    results = run_sweep(symbols, args.tf, args.limit, grid, folds=args.folds)
    if not results:
        return

    print(f"\n{'='*68}\n  TOP 10 PARAMETER (robust = konsisten lintas fold & coin)\n{'='*68}")
    print(f"  {'robust':>7} {'PF':>5} {'exp%':>6} {'konsisten':>9} {'n':>5}  params")
    for r in results[:10]:
        if r["robust"] == -999:
            continue
        print(f"  {r['robust']:>7} {r['mean_pf']:>5} {r['mean_exp']:>6} "
              f"{r['consistency']:>9} {r['total_n']:>5}  {r['params']}")

    best = next((r for r in results if r["robust"] != -999), None)
    if best:
        print(f"\n  ✅ TERBAIK: {best['params']}")
        print(f"     PF rata2 {best['mean_pf']}, profitable di "
              f"{best['folds_profitable']}/{best.get('folds','?')} fold, n={best['total_n']}")
        print("\n  Terapkan ke .env / config bila konsisten (consistency >= 0.6).")
    path = _save(results, args.tf)
    print(f"\n  Hasil lengkap: {path}\n{'='*68}")


if __name__ == "__main__":
    _main()
