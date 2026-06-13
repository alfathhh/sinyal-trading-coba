"""Test konsistensi konfluensi Fibonacci: live (scoring) == backtest."""
from src.analysis.levels_sr import golden_pocket_boost, FIB_GP_BOOST
from src.signals import scoring
from src.ml import backtest


def test_boost_helper_values():
    # di golden pocket (100->200 = [138.2,150]) -> boost; di luar -> 0
    assert golden_pocket_boost(145.0, 100.0, 200.0) == FIB_GP_BOOST
    assert golden_pocket_boost(180.0, 100.0, 200.0) == 0.0
    # leg invalid -> 0
    assert golden_pocket_boost(145.0, 200.0, 100.0) == 0.0


def test_live_location_pillar_boosts_in_gp(monkeypatch):
    # bandingkan skor location dgn & tanpa fib_confluence pada harga di GP
    ind = {"vwap": 1000.0}  # vwap tinggi -> netralkan komponen lain seragam
    vp = {"valid": False}
    sr = {"support": 100.0, "resistance": 200.0,
          "recent_swing_low": 100.0, "recent_swing_high": 200.0}
    price = 145.0  # di golden pocket

    monkeypatch.setattr(scoring.settings, "fib_confluence", True)
    with_fib = scoring._location_pillar(price, ind, sr, vp)
    monkeypatch.setattr(scoring.settings, "fib_confluence", False)
    no_fib = scoring._location_pillar(price, ind, sr, vp)

    assert with_fib > no_fib
    assert abs((with_fib - no_fib) - FIB_GP_BOOST) < 1e-9


def test_backtest_location_score_matches_live_boost():
    # boost backtest harus identik nilainya dgn live (fungsi helper sama)
    args = dict(price=145.0, vwap_v=1000.0, support=100.0, resistance=200.0,
                swing_low=100.0, swing_high=200.0)
    on = backtest._location_score(**args, fib_confluence=True)
    off = backtest._location_score(**args, fib_confluence=False)
    assert abs((on - off) - FIB_GP_BOOST) < 1e-9
