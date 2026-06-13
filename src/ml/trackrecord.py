"""
Track record — statistik dari sinyal LIVE yang sudah terealisasi (forward test).

Ini sumber kebenaran TERKUAT & TAK BISA DI-OVERFIT: hasil nyata dari sinyal yang
benar-benar dikirim bot seiring waktu (berjalan di DRY_RUN/produksi).

Membaca tabel positions yang sudah closed (CLOSED_TP/CLOSED_SL/CLOSED_LOCK),
menghitung WR / Profit Factor / Expectancy + bootstrap CI 95%.

Jalankan:
  python -m src.ml.trackrecord
"""
from __future__ import annotations

from typing import List

import numpy as np
from sqlalchemy import select

from src.db.models import Position, PositionState, get_session_factory
from src.db import repo


_CLOSED = (PositionState.CLOSED_TP, PositionState.CLOSED_SL,
           PositionState.CLOSED_LOCK)


def _closed_positions() -> List[Position]:
    repo.ensure_db()
    Session = get_session_factory()
    s = Session()
    try:
        stmt = select(Position).where(Position.state.in_(_CLOSED))
        return list(s.execute(stmt).scalars().all())
    finally:
        s.close()


def _bootstrap_ci(pcts: List[float], iters: int = 2000, seed: int = 7):
    if len(pcts) < 10:
        return (0.0, 0.0, 0.0)
    rng = np.random.default_rng(seed)
    arr = np.array(pcts)
    means = [rng.choice(arr, size=len(arr), replace=True).mean()
             for _ in range(iters)]
    return (round(float(np.percentile(means, 2.5)), 3),
            round(float(np.mean(means)), 3),
            round(float(np.percentile(means, 97.5)), 3))


def compute_trackrecord() -> dict:
    positions = _closed_positions()
    pcts = [p.realized_pct for p in positions if p.realized_pct is not None]
    n = len(pcts)
    if n == 0:
        return {"n": 0}

    wins = [x for x in pcts if x > 0]
    losses = [x for x in pcts if x <= 0]
    gl = -sum(losses)
    pf = (sum(wins) / gl) if gl > 0 else 999
    lo, mid, hi = _bootstrap_ci(pcts)

    # breakdown per outcome state
    by_state = {}
    for st in _CLOSED:
        grp = [p.realized_pct for p in positions
               if p.state == st and p.realized_pct is not None]
        if grp:
            by_state[st.value] = {"n": len(grp),
                                  "avg": round(float(np.mean(grp)), 2)}

    return {
        "n": n,
        "win_rate": round(len(wins) / n * 100, 1),
        "profit_factor": round(pf, 2) if pf != 999 else 999,
        "expectancy": round(float(np.mean(pcts)), 3),
        "avg_win": round(float(np.mean(wins)), 2) if wins else 0,
        "avg_loss": round(float(np.mean(losses)), 2) if losses else 0,
        "ci95_low": lo, "ci95_mid": mid, "ci95_high": hi,
        "by_state": by_state,
    }


def print_trackrecord() -> None:
    tr = compute_trackrecord()
    print(f"\n{'='*60}\n  TRACK RECORD — sinyal live terealisasi (forward test)\n{'='*60}")
    if tr["n"] == 0:
        print("  Belum ada posisi yang closed.")
        print("  Jalankan bot (scan + track) dahulu untuk mengumpulkan data.")
        print(f"{'='*60}")
        return
    print(f"  Jumlah trade : {tr['n']}")
    print(f"  Win rate     : {tr['win_rate']}%")
    print(f"  Profit factor: {tr['profit_factor']}")
    print(f"  Expectancy   : {tr['expectancy']}% / trade")
    print(f"  Avg win/loss : +{tr['avg_win']}% / {tr['avg_loss']}%")
    print(f"  Bootstrap CI95 expectancy: [{tr['ci95_low']:+.3f}%, {tr['ci95_high']:+.3f}%]")
    if tr["by_state"]:
        print("  Breakdown exit:")
        for st, d in tr["by_state"].items():
            print(f"    {st:12}: {d['n']:4}x  avg {d['avg']:+.2f}%")

    # verdict berdasar signifikansi & jumlah sampel
    if tr["n"] < 30:
        verdict = "⚠️ SAMPEL KECIL — kumpulkan lebih banyak (target n>=30-50)"
    elif tr["ci95_low"] > 0:
        verdict = "✅ EDGE TERBUKTI LIVE — CI bawah > 0"
    elif tr["ci95_high"] < 0:
        verdict = "❌ RUGI SIGNIFIKAN — evaluasi ulang strategi"
    else:
        verdict = "🟡 BELUM SIGNIFIKAN — CI melewati 0, lanjut kumpulkan data"
    print(f"\n  Verdict: {verdict}")
    print(f"{'='*60}")


if __name__ == "__main__":
    from src.util import setup_logging
    setup_logging()
    print_trackrecord()
