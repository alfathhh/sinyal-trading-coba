"""Test validasi anti-overfit & track record (tanpa jaringan)."""
import numpy as np

from src.ml.validate import bootstrap_ci, _stats
from src.ml.trackrecord import _bootstrap_ci


def test_stats_empty():
    assert _stats([])["n"] == 0


def test_stats_basic():
    s = _stats([2.0, -1.0, 3.0, -1.0])
    assert s["n"] == 4
    assert s["win_rate"] == 50.0
    # PF = (2+3)/(1+1) = 2.5
    assert s["pf"] == 2.5


def test_bootstrap_ci_positive_edge():
    # data jelas positif -> CI bawah harus > 0
    pcts = [3.0, 4.0, 2.5, 3.5, 2.0, 4.5, 3.0, 2.8, 3.2, 3.1, 2.9, 3.3]
    lo, mid, hi = bootstrap_ci(pcts, iters=500)
    assert lo > 0
    assert lo <= mid <= hi


def test_bootstrap_ci_small_sample():
    assert bootstrap_ci([1.0, 2.0]) == (0.0, 0.0, 0.0)


def test_trackrecord_bootstrap_consistency():
    pcts = [1.0, -1.0, 2.0, -0.5, 1.5, -1.0, 2.5, 0.5, -0.8, 1.2, 0.3, -0.4]
    lo, mid, hi = _bootstrap_ci(pcts, iters=500)
    assert lo <= mid <= hi
