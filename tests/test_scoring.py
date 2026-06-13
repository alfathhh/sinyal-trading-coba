"""Test scoring engine (compute_score) — murni, tanpa jaringan.

Fokus: gate multiplikatif (regime/liquidity/mtf) berperilaku benar, termasuk
liquidity gate yang baru diaktifkan (spread lebar -> skor ~0).
"""
from config import settings
from src.analysis.regime import RegimeResult
from src.signals.scoring import compute_score


def _regime(state="RISK_ON", mult=1.1):
    return RegimeResult(state=state, score_multiplier=mult,
                        allow_new_signals=True, structure_break=False,
                        fear_greed=50, note="", light="🟢")


def _inputs(**over):
    base = dict(
        price=100.0,
        ind_trigger={"scores": {"ema": 0.8, "adx": 0.6, "macd": 0.5, "rsi": 0.6},
                     "rsi": 55, "vwap": 99.0},
        ind_setup={"valid": True, "scores": {"ema": 0.5}},
        ind_macro={"valid": True, "scores": {"ema": 0.5}},
        volume_res={"score": 0.4},
        location_sr={"support": 95.0, "resistance": 110.0},
        location_vp={"valid": True, "val": 96.0, "vah": 106.0, "poc": 100.0},
        smart_money={"score": 0.3},
        regime=_regime(),
    )
    base.update(over)
    return base


def test_liquidity_gate_kills_score_on_wide_spread():
    """Spread > max_spread_pct -> liquidity gate 0 -> skor jatuh ke dasar."""
    wide = settings.max_spread_pct + 1.0
    res = compute_score(spread_pct=wide, **_inputs())
    assert res.gates["liquidity"] == 0.0
    # raw gated jadi 0 -> mapping (0+0.2)/1.2*100 ~= 16.7 (jauh di bawah watch 60)
    assert res.score < settings.score_threshold_watch


def test_liquidity_gate_pass_on_tight_spread():
    res = compute_score(spread_pct=0.01, **_inputs())
    assert res.gates["liquidity"] == 1.0
    assert res.score > 0


def test_regime_multiplier_lowers_score():
    strong = compute_score(spread_pct=0.01, **_inputs(regime=_regime("RISK_ON", 1.1)))
    weak = compute_score(spread_pct=0.01, **_inputs(regime=_regime("RISK_OFF", 0.2)))
    assert weak.score < strong.score
    assert weak.gates["regime"] == 0.2


def test_mtf_gate_penalizes_unaligned():
    aligned = compute_score(spread_pct=0.01, **_inputs())
    unaligned = compute_score(
        spread_pct=0.01,
        **_inputs(ind_macro={"valid": True, "scores": {"ema": -0.5}}))
    assert unaligned.gates["mtf"] == 0.7
    assert aligned.gates["mtf"] == 1.0
    assert unaligned.score < aligned.score


def test_score_bounded_0_100():
    res = compute_score(spread_pct=0.01, **_inputs())
    assert 0 <= res.score <= 100
