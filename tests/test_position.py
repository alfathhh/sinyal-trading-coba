"""Test state machine posisi (fungsi murni, tanpa jaringan)."""
from src.tracking.position import evaluate, pct
from src.db.models import PositionState


def test_pct():
    assert pct(100, 110) == 10.0
    assert pct(0, 110) == 0.0


def test_stop_loss_path():
    fields, events = evaluate(
        PositionState.OPEN.value, entry=100, tp1=110, tp2=125,
        current_sl=94, peak_price=100, last_milestone_pct=0, price=93)
    assert fields["state"] == PositionState.CLOSED_SL.value
    assert events[0].kind == "CLOSED_SL"
    assert events[0].profit_pct < 0


def test_tp1_hit_locks_sl():
    fields, events = evaluate(
        PositionState.OPEN.value, entry=100, tp1=110, tp2=125,
        current_sl=94, peak_price=100, last_milestone_pct=0, price=111)
    assert fields["state"] == PositionState.TP1_HIT.value
    assert fields["current_sl"] == 110  # SL dinaikkan ke TP1
    assert events[0].kind == "TP1_HIT"


def test_milestone_after_tp1():
    fields, events = evaluate(
        PositionState.TP1_HIT.value, entry=100, tp1=110, tp2=125,
        current_sl=110, peak_price=111, last_milestone_pct=10, price=116)
    assert any(e.kind == "MILESTONE" for e in events)


def test_pullback_to_tp1_locks_profit():
    fields, events = evaluate(
        PositionState.LOCKED.value, entry=100, tp1=110, tp2=125,
        current_sl=110, peak_price=121, last_milestone_pct=20, price=109)
    assert fields["state"] == PositionState.CLOSED_LOCK.value
    assert events[0].kind == "CLOSED_LOCK"
    assert events[0].profit_pct == 10.0  # terkunci di TP1


def test_tp2_full_profit():
    fields, events = evaluate(
        PositionState.TP1_HIT.value, entry=100, tp1=110, tp2=125,
        current_sl=110, peak_price=120, last_milestone_pct=15, price=126)
    assert fields["state"] == PositionState.CLOSED_TP.value
    assert events[0].kind == "CLOSED_TP"


def test_peak_tracking():
    fields, _ = evaluate(
        PositionState.OPEN.value, entry=100, tp1=110, tp2=125,
        current_sl=94, peak_price=100, last_milestone_pct=0, price=105)
    assert fields["peak_price"] == 105


def test_trailing_atr_raises_sl():
    # setelah TP1, dgn ATR: SL di-trail ke peak - mult*ATR (tak pernah < TP1)
    fields, events = evaluate(
        PositionState.TP1_HIT.value, entry=100, tp1=110, tp2=200,
        current_sl=110, peak_price=130, last_milestone_pct=25, price=125,
        atr=2.0, trail_atr_mult=4.5)
    # trail_sl = max(110, 130 - 9) = 121
    assert fields["current_sl"] == 121
    assert not any(e.kind.startswith("CLOSED") for e in events)


def test_trailing_atr_exit_locks_bigger_profit():
    # harga jatuh ke trailing stop -> exit kunci profit lebih besar dari TP1
    fields, events = evaluate(
        PositionState.LOCKED.value, entry=100, tp1=110, tp2=200,
        current_sl=121, peak_price=130, last_milestone_pct=25, price=120,
        atr=2.0, trail_atr_mult=4.5)
    assert fields["state"] == PositionState.CLOSED_LOCK.value
    assert events[0].profit_pct == 21.0  # terkunci di 121, bukan cuma 10 di TP1


def test_partial_exit_weighted_realized_on_lock():
    # partial 0.5: porsi terjual di TP1 (+10%), sisanya keluar di trail 121 (+21%)
    # realized = 0.5*10 + 0.5*21 = 15.5
    fields, events = evaluate(
        PositionState.LOCKED.value, entry=100, tp1=110, tp2=200,
        current_sl=121, peak_price=130, last_milestone_pct=25, price=120,
        atr=2.0, trail_atr_mult=4.5, tp1_partial=0.5)
    assert fields["state"] == PositionState.CLOSED_LOCK.value
    assert abs(events[0].profit_pct - 15.5) < 1e-9


def test_partial_exit_weighted_realized_on_tp2():
    # partial 0.5: TP1 (+10%) & TP2 (+25%) -> realized = 0.5*10 + 0.5*25 = 17.5
    fields, events = evaluate(
        PositionState.TP1_HIT.value, entry=100, tp1=110, tp2=125,
        current_sl=110, peak_price=120, last_milestone_pct=15, price=126,
        tp1_partial=0.5)
    assert fields["state"] == PositionState.CLOSED_TP.value
    assert abs(events[0].profit_pct - 17.5) < 1e-9


def test_partial_exit_disabled_matches_full():
    # tp1_partial=0 (default) -> perilaku lama: realized penuh di exit level
    fields, events = evaluate(
        PositionState.LOCKED.value, entry=100, tp1=110, tp2=200,
        current_sl=121, peak_price=130, last_milestone_pct=25, price=120,
        atr=2.0, trail_atr_mult=4.5, tp1_partial=0.0)
    assert events[0].profit_pct == 21.0
