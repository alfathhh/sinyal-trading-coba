"""
Tracker — auditor posisi terbuka (dijalankan tiap 10 menit oleh scheduler).

Untuk tiap posisi OPEN/TP1_HIT/LOCKED:
  - ambil harga terkini (ticker)
  - evaluasi state machine (position.evaluate)
  - persist perubahan + catat audit
  - kirim notifikasi Telegram sesuai event

Juga menerima sinyal "structure break" dari regime untuk mengetatkan SL.
"""
from __future__ import annotations

from loguru import logger

from config import settings
from src.data.exchange import get_exchange_manager
from src.db import repo
from src.db.models import PositionState
from src.tracking.position import evaluate
from src.notify import telegram
from src.notify.formatter import (
    format_tp1_hit, format_milestone, format_locked, format_stopped,
)


def _current_price(symbol: str) -> float | None:
    try:
        t = get_exchange_manager().fetch_ticker(symbol)
        return float(t.get("last") or t.get("close"))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"harga {symbol} gagal: {e}")
        return None


def audit_positions(tighten: bool = False) -> int:
    """
    Audit semua posisi terbuka. tighten=True (mis. saat BTC structure break)
    akan menaikkan SL ke harga kini bila sudah profit untuk mengamankan.
    Return jumlah event yang diproses.
    """
    positions = repo.get_open_positions()
    if not positions:
        return 0

    n_events = 0
    for pos in positions:
        price = _current_price(pos.symbol)
        if price is None:
            continue

        fields, events = evaluate(
            state=pos.state.value if hasattr(pos.state, "value") else pos.state,
            entry=pos.entry, tp1=pos.tp1, tp2=pos.tp2,
            current_sl=pos.current_sl, peak_price=pos.peak_price,
            last_milestone_pct=pos.last_milestone_pct, price=price,
            atr=getattr(pos, "atr", 0.0) or 0.0,
            trail_atr_mult=settings.trail_atr_multiplier,
            tp1_partial=settings.tp1_partial_pct,
        )

        # pengetatan saat structure break: jika profit, naikkan SL mendekati harga
        if tighten and pos.state in (PositionState.TP1_HIT, PositionState.LOCKED):
            tight_sl = max(pos.current_sl, price * 0.985)
            if tight_sl > pos.current_sl:
                fields["current_sl"] = tight_sl
                repo.add_audit(pos.id, price, "TIGHTEN_SL",
                               f"structure break: SL -> {tight_sl:.6f}")

        if fields:
            repo.update_position(pos.id, **fields)

        for ev in events:
            n_events += 1
            repo.add_audit(pos.id, ev.price, ev.kind, ev.note)
            _notify(pos, ev)

    return n_events


def _notify(pos, ev) -> None:
    if ev.kind == "TP1_HIT":
        msg = format_tp1_hit(pos.symbol, pos.entry, pos.tp1, ev.profit_pct,
                             partial_pct=settings.tp1_partial_pct)
    elif ev.kind == "MILESTONE":
        msg = format_milestone(pos.symbol, ev.profit_pct, pos.tp1,
                               (pos.tp1 - pos.entry) / pos.entry * 100)
    elif ev.kind == "CLOSED_LOCK":
        msg = format_locked(pos.symbol, pos.entry, ev.price, ev.profit_pct,
                            pos.peak_price, pos.peak_pct)
    elif ev.kind == "CLOSED_TP":
        msg = format_locked(pos.symbol, pos.entry, ev.price, ev.profit_pct,
                            pos.peak_price, pos.peak_pct)
    elif ev.kind == "CLOSED_SL":
        msg = format_stopped(pos.symbol, pos.entry, ev.price, ev.profit_pct)
    else:
        return
    telegram.send_message(msg)
    logger.info(f"[track] {pos.symbol} {ev.kind} @ {ev.price} ({ev.profit_pct:+.1f}%)")
