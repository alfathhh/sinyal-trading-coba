"""
Pelaporan & penyimpanan hasil backtest.

Menyimpan ke 3 tempat:
  - JSON  : reports/backtest/<symbol>_<tf>_<timestamp>.json  (lengkap)
  - CSV   : reports/backtest/summary.csv  (append, untuk bandingkan antar waktu)
  - DB    : tabel backtest_runs (via repo.save_backtest)

Juga mencetak ringkasan informatif ke terminal (breakdown outcome & per-regime).
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
from typing import List

from loguru import logger

REPORT_DIR = os.path.join("reports", "backtest")
SUMMARY_CSV = os.path.join(REPORT_DIR, "summary.csv")


def _ensure_dir() -> None:
    os.makedirs(REPORT_DIR, exist_ok=True)


def _verdict(m: dict) -> str:
    """Penilaian cepat layak/tidaknya strategi pada coin ini."""
    n = m.get("n", 0)
    pf = m.get("profit_factor", 0)
    exp = m.get("expectancy", 0)
    if n < 20:
        return "⚠️  SAMPEL KECIL — belum signifikan (butuh n>=20)"
    if pf >= 1.5 and exp > 0:
        return "✅ LAYAK — profit factor sehat"
    if pf >= 1.0 and exp > 0:
        return "🟡 MARGINAL — sedikit profit, hati-hati"
    return "❌ TIDAK LAYAK — rugi pada periode ini"


def print_report(m: dict, mode: str = "single") -> None:
    print(f"\n{'='*56}")
    print(f"  BACKTEST {m.get('symbol')} {m.get('timeframe')}  [{mode}]")
    print(f"{'='*56}")
    if not m.get("n"):
        print("  Tidak ada trade pada periode ini.")
        return
    print(f"  Periode      : {m.get('period_from')}  ->  {m.get('period_to')}")
    print(f"  Jumlah trade : {m['n']}")
    print(f"  Win rate     : {m['win_rate']}%")
    print(f"  Profit factor: {m['profit_factor']}")
    print(f"  Expectancy   : {m['expectancy']}% / trade")
    print(f"  Avg win/loss : +{m['avg_win']}% / {m['avg_loss']}%")
    print(f"  Total return : {m['total_return']}%")
    print(f"  Max drawdown : {m['max_drawdown']}%")
    print(f"  Avg holding  : {m['avg_bars']} bar")

    if m.get("outcomes"):
        print(f"\n  Breakdown exit:")
        for o, d in m["outcomes"].items():
            print(f"    {o:4}: {d['count']:3}x ({d['pct_of_total']}%)  "
                  f"avg {d['avg_pct']:+.2f}%")

    if m.get("by_regime"):
        print(f"\n  Per-regime (kondisi coin saat entry):")
        for rg, d in m["by_regime"].items():
            print(f"    {rg:12}: n={d['n']:3}  WR={d['win_rate']}%  "
                  f"PF={d['profit_factor']}  exp={d['expectancy']:+.2f}%")

    print(f"\n  Verdict: {_verdict(m)}")
    print(f"{'='*56}")


def save_report(m: dict, mode: str = "single") -> dict:
    """Simpan ke JSON + CSV + DB. Return path file JSON."""
    _ensure_dir()
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S")
    safe_sym = m.get("symbol", "x").replace("/", "")
    json_path = os.path.join(REPORT_DIR, f"{safe_sym}_{m.get('timeframe')}_{ts}.json")

    payload = dict(m)
    payload["mode"] = mode
    payload["generated_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, default=str, ensure_ascii=False)

    # CSV summary (append)
    cols = ["generated_at", "symbol", "timeframe", "mode", "n", "win_rate",
            "profit_factor", "expectancy", "total_return", "max_drawdown",
            "period_from", "period_to"]
    new_file = not os.path.exists(SUMMARY_CSV)
    with open(SUMMARY_CSV, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        if new_file:
            w.writeheader()
        w.writerow(payload)

    # DB
    try:
        from src.db import repo
        repo.ensure_db()
        repo.save_backtest(m, mode=mode)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Simpan backtest ke DB gagal: {e}")

    logger.info(f"Hasil backtest disimpan: {json_path}")
    return {"json": json_path, "csv": SUMMARY_CSV}


def save_walk_report(folds: List[dict], symbol: str, timeframe: str) -> dict:
    """Simpan hasil walk-forward (agregat + per-fold)."""
    _ensure_dir()
    valid = [f for f in folds if f.get("n")]
    agg = {
        "symbol": symbol, "timeframe": timeframe,
        "n": sum(f["n"] for f in valid),
        "win_rate": round(sum(f["win_rate"] for f in valid) / len(valid), 1) if valid else 0,
        "profit_factor": round(sum(f["profit_factor"] for f in valid) / len(valid), 2) if valid else 0,
        "expectancy": round(sum(f["expectancy"] for f in valid) / len(valid), 2) if valid else 0,
        "max_drawdown": min((f["max_drawdown"] for f in valid), default=0),
        "folds": folds,
    }
    return save_report(agg, mode="walk")
