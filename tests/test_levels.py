"""Test kalkulasi level (Entry/TP/SL/RR) — tanpa jaringan."""
from src.signals.levels import compute_levels
from src.signals import risk


def test_levels_basic_rr():
    sr = {"support": 95.0, "resistance": 112.0, "resistance_list": [112.0, 120.0],
          "recent_swing_low": 94.0, "recent_swing_high": 108.0}
    vp = {"valid": True, "poc": 100.0, "val": 96.0, "vah": 106.0}
    lv = compute_levels(price=100.0, atr_value=2.0, sr=sr, vp=vp,
                        swing_low=94.0, swing_high=108.0,
                        strong_momentum=True, is_watchlist=False)
    assert lv is not None
    assert lv.tp1 > lv.entry
    assert lv.sl_atr < lv.entry
    assert lv.rr >= 1.5
    # 3 opsi SL ada
    assert lv.sl_moderate < lv.entry and lv.sl_conservative < lv.entry


def test_levels_rejects_bad_rr():
    # resistance sangat dekat, SL jauh -> RR < 1.5 -> None
    sr = {"support": 80.0, "resistance": 100.5, "resistance_list": [100.5],
          "recent_swing_low": 80.0, "recent_swing_high": 99.0}
    vp = {"valid": False}
    lv = compute_levels(price=100.0, atr_value=5.0, sr=sr, vp=vp,
                        swing_low=80.0, swing_high=99.0,
                        strong_momentum=False, is_watchlist=False)
    assert lv is None


def test_tp2_only_when_strong_momentum():
    sr = {"support": 95.0, "resistance": 112.0, "resistance_list": [112.0, 130.0],
          "recent_swing_low": 94.0, "recent_swing_high": 108.0}
    vp = {"valid": True, "poc": 100.0, "val": 96.0, "vah": 106.0}
    weak = compute_levels(100.0, 2.0, sr, vp, 94.0, 108.0,
                          strong_momentum=False, is_watchlist=False)
    assert weak is not None and weak.tp2 is None


def test_risk_helpers():
    assert risk.acceptable_volatility(5.0) is True
    assert risk.acceptable_volatility(20.0) is False


def test_position_size_basic():
    ps = risk.position_size(100.0, 95.0, equity_usd=1000.0, risk_pct=1.0)
    assert ps is not None
    # risiko $10 / jarak $5 -> qty 2.0, notional $200
    assert ps["risk_usd"] == 10.0
    assert abs(ps["qty"] - 2.0) < 1e-9
    assert ps["notional_usd"] == 200.0
    assert ps["capped"] is False


def test_position_size_caps_notional_at_equity():
    # SL sangat dekat -> notional > equity -> dibatasi ke equity (spot no leverage)
    ps = risk.position_size(100.0, 99.9, equity_usd=1000.0, risk_pct=1.0)
    assert ps is not None
    assert ps["notional_usd"] == 1000.0
    assert ps["capped"] is True


def test_position_size_disabled_when_no_equity():
    assert risk.position_size(100.0, 95.0, equity_usd=0.0, risk_pct=1.0) is None
    # SL >= entry tidak valid
    assert risk.position_size(100.0, 100.0, equity_usd=1000.0, risk_pct=1.0) is None
