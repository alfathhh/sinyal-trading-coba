"""
Validasi anti-overfit — TIDAK mencari parameter baru, tapi MENGUJI apakah
parameter yang dipilih benar-benar punya edge atau cuma kebetulan/overfit.

Tiga uji:
  1. COIN-SPLIT       : pilih config terbaik di set coin "train", lalu uji di set
                        coin "test" yang DISJOINT. Degradasi besar = overfit.
  2. OUT-OF-TIME      : sisihkan periode terakhir (holdout) yang TIDAK dipakai
                        saat memilih; bandingkan in-sample vs holdout.
  3. BOOTSTRAP CI     : resample trade untuk cek apakah expectancy secara
                        statistik > 0 (CI bawah > 0) atau cuma hoki.

Prinsip: keputusan dibuat di train/in-sample; angka yang dipercaya dari
test/holdout. Jika test ≈ train → robust. Jika test jauh < train → overfit.

Jalankan:
  python -m src.ml.validate --top 30 --tf 1d --limit 2500 --warmup 120
"""
from __future__ import annotations

import argparse
from typing import Dict, List, Optional

import numpy as np
from loguru import logger

from src.data.ohlcv import fetch_ohlcv_history
from src.ml.backtest import BacktestConfig, backtest_symbol


# ── kandidat config SEDIKIT (anti-overfit: minim derajat kebebasan) ─
def candidate_configs() -> List[tuple]:
    regimes3 = ("BULL_TREND", "BULL_WEAK", "RANGING")
    out = []
    for adx in (16.0, 18.0, 20.0):
        for trail in (3.5, 4.5):
            out.append((f"adx{adx}_tr{trail}", BacktestConfig(
                entry_mode="pullback", exit_mode="trail", trail_atr_mult=trail,
                pullback_near_ema=0.05, pullback_rsi_max=50.0, adx_min=adx,
                allowed_regimes=regimes3, atr_sl_mult=2.0,
                score_threshold=0.0, require_mtf=True)))
    return out


def _collect_trades(symbols, data, tf, cfg, warmup, time_slice=None) -> List[float]:
    """Kumpulkan result_pct semua trade untuk set coin tertentu.
    time_slice: (frac_start, frac_end) untuk potong periode (out-of-time)."""
    pcts = []
    for s in symbols:
        df = data.get(s)
        if df is None:
            continue
        if time_slice:
            a, b = time_slice
            df = df.iloc[int(len(df) * a):int(len(df) * b)]
            if len(df) < warmup + 40:
                continue
            df = df.reset_index().set_index("timestamp")
        r = backtest_symbol(s, tf, df=df, config=cfg, warmup=warmup)
        pcts.extend(t.result_pct for t in r.trades if t.result_pct is not None)
    return pcts


def _stats(pcts: List[float]) -> dict:
    n = len(pcts)
    if n == 0:
        return {"n": 0, "expectancy": 0, "pf": 0, "win_rate": 0}
    wins = [x for x in pcts if x > 0]
    gl = -sum(x for x in pcts if x <= 0)
    pf = (sum(wins) / gl) if gl > 0 else 999
    return {"n": n, "expectancy": round(float(np.mean(pcts)), 3),
            "pf": round(pf, 2), "win_rate": round(len(wins) / n * 100, 1)}


def bootstrap_ci(pcts: List[float], iters: int = 2000,
                 seed: int = 7) -> tuple:
    """CI 95% untuk mean expectancy via bootstrap. Return (low, mid, high)."""
    if len(pcts) < 10:
        return (0.0, 0.0, 0.0)
    rng = np.random.default_rng(seed)
    arr = np.array(pcts)
    means = [rng.choice(arr, size=len(arr), replace=True).mean()
             for _ in range(iters)]
    return (round(float(np.percentile(means, 2.5)), 3),
            round(float(np.mean(means)), 3),
            round(float(np.percentile(means, 97.5)), 3))


def load(symbols, tf, limit) -> Dict[str, object]:
    out = {}
    for s in symbols:
        df = fetch_ohlcv_history(s, tf, total=limit)
        if df is not None and len(df) >= 400:
            out[s] = df
    return out


def run_validation(symbols, tf, limit, warmup, data=None):
    if data is None:
        data = load(symbols, tf, limit)
    traded_syms = list(data.keys())
    logger.info(f"Data siap: {len(traded_syms)} coin")
    if len(traded_syms) < 6:
        print("Coin terlalu sedikit untuk split yang berarti.")
        return

    # split coin train/test (deterministik: ganjil/genap by sorted index)
    traded_syms.sort()
    train = traded_syms[::2]
    test = traded_syms[1::2]

    configs = candidate_configs()

    # 1) pilih config terbaik DI TRAIN (by expectancy, syarat n>=20)
    print(f"\n{'='*64}\n  1) COIN-SPLIT  (train={len(train)} coin, test={len(test)} coin)\n{'='*64}")
    best = None
    for label, cfg in configs:
        tr = _stats(_collect_trades(train, data, tf, cfg, warmup))
        marker = ""
        if tr["n"] >= 20 and (best is None or tr["expectancy"] > best[2]["expectancy"]):
            best = (label, cfg, tr)
            marker = "  <- kandidat terbaik (train)"
        print(f"  {label:16} train: n={tr['n']:4} exp={tr['expectancy']:+.3f}% "
              f"PF={tr['pf']} WR={tr['win_rate']}%{marker}")

    if not best:
        print("\n  Tidak ada config dgn sampel cukup (n>=20) di train.")
        return
    blabel, bcfg, btr = best

    # evaluasi config terpilih DI TEST (data coin yang tak dipakai memilih)
    te = _stats(_collect_trades(test, data, tf, bcfg, warmup))
    print(f"\n  Config terpilih: {blabel}")
    print(f"    TRAIN : n={btr['n']} exp={btr['expectancy']:+.3f}% PF={btr['pf']} WR={btr['win_rate']}%")
    print(f"    TEST  : n={te['n']} exp={te['expectancy']:+.3f}% PF={te['pf']} WR={te['win_rate']}%")
    degr = btr["expectancy"] - te["expectancy"]
    if te["n"] < 10:
        verdict1 = "⚠️ sampel test kecil, belum konklusif"
    elif te["expectancy"] > 0 and degr < abs(btr["expectancy"]) * 0.6:
        verdict1 = "✅ ROBUST — edge bertahan di coin baru"
    elif te["expectancy"] > 0:
        verdict1 = "🟡 MELEMAH tapi masih positif"
    else:
        verdict1 = "❌ OVERFIT — edge hilang di coin baru"
    print(f"    Verdict: {verdict1}")

    # 2) OUT-OF-TIME: pakai SEMUA coin, banding 70% awal vs 30% akhir (holdout)
    print(f"\n{'='*64}\n  2) OUT-OF-TIME HOLDOUT (config {blabel})\n{'='*64}")
    insample = _stats(_collect_trades(traded_syms, data, tf, bcfg, warmup, (0.0, 0.7)))
    holdout = _stats(_collect_trades(traded_syms, data, tf, bcfg, warmup, (0.7, 1.0)))
    print(f"  IN-SAMPLE (awal 70%): n={insample['n']} exp={insample['expectancy']:+.3f}% PF={insample['pf']}")
    print(f"  HOLDOUT  (akhir 30%): n={holdout['n']} exp={holdout['expectancy']:+.3f}% PF={holdout['pf']}")
    if holdout["n"] < 10:
        verdict2 = "⚠️ sampel holdout kecil"
    elif holdout["expectancy"] > 0:
        verdict2 = "✅ edge bertahan di periode baru"
    else:
        verdict2 = "❌ edge hilang di periode baru (overfit waktu / regime shift)"
    print(f"  Verdict: {verdict2}")

    # 3) BOOTSTRAP CI pada SEMUA trade config terpilih
    print(f"\n{'='*64}\n  3) BOOTSTRAP CI 95% expectancy (config {blabel})\n{'='*64}")
    all_pcts = _collect_trades(traded_syms, data, tf, bcfg, warmup)
    lo, mid, hi = bootstrap_ci(all_pcts)
    print(f"  n={len(all_pcts)}  expectancy mean={mid:+.3f}%  CI95=[{lo:+.3f}%, {hi:+.3f}%]")
    if lo > 0:
        verdict3 = "✅ SIGNIFIKAN — CI bawah > 0, edge bukan kebetulan"
    elif hi < 0:
        verdict3 = "❌ negatif signifikan — strategi rugi"
    else:
        verdict3 = "🟡 TIDAK SIGNIFIKAN — CI melewati 0, bisa jadi hoki"
    print(f"  Verdict: {verdict3}")

    print(f"\n{'='*64}\n  KESIMPULAN\n{'='*64}")
    print(f"  Coin-split : {verdict1}")
    print(f"  Out-of-time: {verdict2}")
    print(f"  Bootstrap  : {verdict3}")
    print(f"\n  Pakai config '{blabel}' HANYA jika ketiganya tidak ❌.")
    print(f"{'='*64}")


def _main():
    from src.util import setup_logging
    setup_logging()
    ap = argparse.ArgumentParser(description="Validasi anti-overfit")
    ap.add_argument("--top", type=int, default=30)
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
    run_validation(symbols, args.tf, args.limit, args.warmup)


if __name__ == "__main__":
    _main()
