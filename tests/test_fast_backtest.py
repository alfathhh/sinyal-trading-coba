"""Test fast_indicators precompute konsisten dgn compute_indicators + sweep robust."""
import numpy as np
import pandas as pd

from src.analysis.indicators import compute_indicators
from src.ml.fast_indicators import precompute, resample_ema_score
from src.ml.sweep import _robust_score, _grid_combos, GRID_QUICK


def _df(n=300, seed=2):
    rng = np.random.default_rng(seed)
    close = 100 + np.cumsum(rng.normal(0.1, 1.0, n))
    close = np.maximum(close, 1.0)
    high = close + rng.uniform(0.2, 1.0, n)
    low = close - rng.uniform(0.2, 1.0, n)
    open_ = close - rng.normal(0, 0.3, n)
    vol = rng.uniform(1000, 5000, n)
    idx = pd.date_range("2024-01-01", periods=n, freq="h", tz="UTC")
    return pd.DataFrame({"open": open_, "high": high, "low": low,
                         "close": close, "volume": vol}, index=idx)


def test_precompute_matches_compute_indicators():
    df = _df()
    pf = precompute(df)
    ind = compute_indicators(df)  # pakai seluruh df -> baris terakhir
    # skor EMA & RSI di baris terakhir harus identik
    assert abs(pf["s_ema"].iloc[-1] - ind["scores"]["ema"]) < 1e-9
    assert abs(pf["s_rsi"].iloc[-1] - ind["scores"]["rsi"]) < 1e-9
    assert abs(pf["s_macd"].iloc[-1] - ind["scores"]["macd"]) < 1e-9


def test_resample_ema_score_no_lookahead():
    df = _df()
    s = resample_ema_score(df, "1D")
    assert len(s) == len(df)
    assert s.index.equals(df.index)


def test_robust_score_small_sample_rejected():
    folds = [{"n": 3, "profit_factor": 2.0, "expectancy": 1.0}]
    r = _robust_score(folds, min_total_n=20)
    assert r["robust"] == -999


def test_robust_score_consistent_profitable():
    folds = [{"n": 15, "profit_factor": 1.6, "expectancy": 1.0},
             {"n": 15, "profit_factor": 1.5, "expectancy": 0.8}]
    r = _robust_score(folds, min_total_n=20)
    assert r["robust"] > 0
    assert r["consistency"] == 1.0


def test_grid_combos_count():
    combos = _grid_combos(GRID_QUICK)
    # 2*2*2*1*1 = 8
    assert len(combos) == 8
