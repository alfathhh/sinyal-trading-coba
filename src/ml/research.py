"""
Harness riset: backtest banyak coin dengan SATU config, evaluasi agregat.
Dipakai untuk iterasi improve (caching data agar cepat).

Tidak dipakai produksi — alat eksperimen. Jalankan:
  python -m src.ml.research --top 20 --tf 4h --limit 5000
"""
from __future__ import annotations

import argparse
from typing import Dict, List, Optional

import numpy as np
from loguru import logger

from src.data.ohlcv import fetch_ohlcv_history
from src.ml.backtest import BacktestConfig, backtest_symbol

# cache global data OHLCV agar tidak fetch berulang antar-config
_DATA_CACHE: Dict[tuple, object] = {}


def load_data(symbols: List[str], tf: str, limit: int) -> Dict[str, object]:
    out = {}
    for s in symbols:
        key = (s, tf, limit)
        if key not in _DATA_CACHE:
            df = fetch_ohlcv_history(s, tf, total=limit)
            _DATA_CACHE[key] = df if (df is not None and len(df) >= 400) else None
        if _DATA_CACHE[key] is not None:
            out[s] = _DATA_CACHE[key]
    return out


def walk_segments(df, folds: int = 4, min_len: int = 250):
    seg = len(df) // folds
    return [df.iloc[f * seg:(f + 1) * seg] for f in range(folds)
            if len(df.iloc[f * seg:(f + 1) * seg]) >= min_len]


def evaluate_config(data: Dict[str, object], tf: str, cfg: BacktestConfig,
                    folds: int = 4, warmup: int = 210) -> dict:
    """Backtest semua coin (full + per-fold), agregat metrik."""
    per_coin = []
    all_trades_pct = []
    fold_pfs = []
    regime_agg: Dict[str, list] = {}

    for sym, df in data.items():
        # full-period
        r = backtest_symbol(sym, tf, df=df, config=cfg, warmup=warmup)
        m = r.metrics()
        if m["n"] > 0:
            per_coin.append(m)
            all_trades_pct.extend(t.result_pct for t in r.trades
                                  if t.result_pct is not None)
            for rg, d in m.get("by_regime", {}).items():
                regime_agg.setdefault(rg, []).append(d)
        # walk-forward folds
        for seg in walk_segments(df, folds, min_len=warmup + 30):
            rf = backtest_symbol(sym, tf,
                                 df=seg.reset_index().set_index("timestamp"),
                                 config=cfg, warmup=warmup)
            mf = rf.metrics()
            if mf["n"] >= 3:
                fold_pfs.append(mf["profit_factor"])

    n_total = len(all_trades_pct)
    if n_total == 0:
        return {"n": 0, "verdict": "NO TRADES"}

    wins = [x for x in all_trades_pct if x > 0]
    losses = [x for x in all_trades_pct if x <= 0]
    gross_w = sum(wins); gross_l = -sum(losses)
    pf = gross_w / gross_l if gross_l > 0 else 999
    expectancy = float(np.mean(all_trades_pct))
    win_rate = len(wins) / n_total * 100

    capped = [min(p, 5) for p in fold_pfs]
    fold_consistency = (sum(1 for p in fold_pfs if p > 1.0) / len(fold_pfs)
                        if fold_pfs else 0)

    # ringkasan per regime (rata-rata expectancy & WR)
    regime_summary = {}
    for rg, lst in regime_agg.items():
        ns = sum(d["n"] for d in lst)
        regime_summary[rg] = {
            "n": ns,
            "avg_wr": round(float(np.mean([d["win_rate"] for d in lst])), 1),
            "avg_exp": round(float(np.mean([d["expectancy"] for d in lst])), 2),
        }

    return {
        "n": n_total,
        "coins_traded": len(per_coin),
        "win_rate": round(win_rate, 1),
        "profit_factor": round(pf, 2),
        "expectancy": round(expectancy, 3),
        "avg_win": round(float(np.mean(wins)), 2) if wins else 0,
        "avg_loss": round(float(np.mean(losses)), 2) if losses else 0,
        "fold_consistency": round(fold_consistency, 2),
        "fold_count": len(fold_pfs),
        "by_regime": regime_summary,
    }


def print_eval(label: str, ev: dict) -> None:
    print(f"\n{'─'*60}\n  {label}")
    if ev.get("n", 0) == 0:
        print("    (tidak ada trade)")
        return
    print(f"    trades={ev['n']} coins={ev['coins_traded']} "
          f"WR={ev['win_rate']}% PF={ev['profit_factor']} "
          f"exp={ev['expectancy']}%")
    print(f"    avg_win=+{ev['avg_win']}% avg_loss={ev['avg_loss']}% "
          f"| fold_consistency={ev['fold_consistency']} ({ev['fold_count']} folds)")
    if ev.get("by_regime"):
        for rg, d in sorted(ev["by_regime"].items()):
            print(f"      {rg:12} n={d['n']:4} WR={d['avg_wr']}% exp={d['avg_exp']}%")


def _main():
    from src.util import setup_logging
    setup_logging()
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--tf", default="4h")
    ap.add_argument("--limit", type=int, default=5000)
    ap.add_argument("--experiment", default="baseline",
                    help="baseline | configs")
    ap.add_argument("--warmup", type=int, default=210)
    args = ap.parse_args()

    from src.data.universe import get_universe_symbols
    symbols = get_universe_symbols(limit=args.top)
    data = load_data(symbols, args.tf, args.limit)
    logger.info(f"Data siap: {len(data)} coin")

    if args.experiment == "baseline":
        ev = evaluate_config(data, args.tf, BacktestConfig(), warmup=args.warmup)
        print_eval(f"BASELINE (default) tf={args.tf} coins={len(data)}", ev)
        return

    # experiment: bandingkan banyak config
    candidates = build_candidates()
    ranked = []
    for label, cfg in candidates:
        ev = evaluate_config(data, args.tf, cfg, warmup=args.warmup)
        ev["_label"] = label
        ev["_cfg"] = cfg
        ranked.append(ev)
        print_eval(label, ev)

    traded = [e for e in ranked if e.get("n", 0) >= 30]
    traded.sort(key=lambda e: (e["fold_consistency"], e["profit_factor"]),
                reverse=True)
    print(f"\n{'='*60}\n  RANKING (by fold_consistency, lalu PF)\n{'='*60}")
    for e in traded[:8]:
        print(f"  {e['_label']:32} PF={e['profit_factor']} "
              f"WR={e['win_rate']}% cons={e['fold_consistency']} n={e['n']}")


def build_candidates():
    """Daftar config kandidat untuk eksperimen (di-edit saat iterasi).

    Fokus: swing Daily (arah yang terbukti). Day-trading/intraday sengaja TIDAK
    dipakai — riset menunjukkan edge ada di timeframe tinggi, bukan intraday.
    """
    out = []
    regimes3 = ("BULL_TREND", "BULL_WEAK", "RANGING")
    # finetune sekitar sweet spot daily: adx 16-18, rsi 50, trail 3.5-4.5
    for adx in (16.0, 18.0):
        for trail in (3.5, 4.5):
            out.append((f"adx{adx}_tr{trail}", BacktestConfig(
                entry_mode="pullback", exit_mode="trail",
                trail_atr_mult=trail, pullback_near_ema=0.05,
                pullback_rsi_max=50.0, adx_min=adx,
                allowed_regimes=regimes3, atr_sl_mult=2.0,
                score_threshold=0.0, require_mtf=True)))
    return out


if __name__ == "__main__":
    _main()
