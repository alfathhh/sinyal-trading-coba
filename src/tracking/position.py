"""
Logika state machine posisi (fungsi murni, mudah diuji & dipakai backtest).

Transisi:
  OPEN     --harga<=SL-->      CLOSED_SL
  OPEN     --harga>=TP1-->     TP1_HIT (SL dinaikkan ke TP1 = lock profit)
  TP1_HIT  --harga<=TP1(SL)--> CLOSED_LOCK (profit terkunci diambil)
  TP1_HIT  --naik +5% step-->  LOCKED (milestone, notif)
  TP1_HIT  --harga>=TP2-->     CLOSED_TP (opsional, ambil profit penuh)

Mengembalikan daftar 'event' yang harus dinotifikasikan + field update posisi.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from src.db.models import PositionState


@dataclass
class TrackEvent:
    kind: str          # TP1_HIT | MILESTONE | LOCKED | CLOSED_TP | CLOSED_SL | CLOSED_LOCK
    price: float
    profit_pct: float
    note: str = ""


def pct(entry: float, price: float) -> float:
    return (price - entry) / entry * 100 if entry else 0.0


def _weighted_realized(entry: float, tp1: float, exit_level: float,
                       tp1_partial: float) -> float:
    """Realized P&L tertimbang saat partial-exit aktif.

    Porsi `tp1_partial` dianggap terjual di TP1; sisanya keluar di `exit_level`.
    tp1_partial<=0 -> realized = pct(entry, exit_level) (perilaku lama).
    """
    if tp1_partial and tp1_partial > 0:
        return (tp1_partial * pct(entry, tp1)
                + (1 - tp1_partial) * pct(entry, exit_level))
    return pct(entry, exit_level)


def evaluate(state: str, entry: float, tp1: float, tp2: Optional[float],
             current_sl: float, peak_price: float, last_milestone_pct: float,
             price: float, milestone_step: float = 5.0,
             atr: float = 0.0, trail_atr_mult: float = 4.5,
             tp1_partial: float = 0.0) -> tuple:
    """
    Evaluasi satu tick harga terhadap posisi.
    Return (new_fields: dict, events: List[TrackEvent]).

    Setelah TP1 hit: SL dikunci minimal di TP1, lalu DI-TRAIL mengikuti peak
    sejauh trail_atr_mult×ATR (selaras hasil riset: biarkan profit berjalan
    menangkap fat-tail tren, bukan exit cepat di TP1).

    Bila tp1_partial>0 (mis. 0.5): saat TP1 hit, porsi tsb dianggap terjual
    (kunci profit) & sisanya di-trail. Realized akhir = rata-rata tertimbang
    antara profit TP1 (porsi terjual) dan harga exit sisanya.
    """
    events: List[TrackEvent] = []
    fields: dict = {}

    new_peak = max(peak_price, price)
    if new_peak != peak_price:
        fields["peak_price"] = new_peak
        fields["peak_pct"] = pct(entry, new_peak)

    p = pct(entry, price)

    if state == PositionState.OPEN.value:
        if price <= current_sl:
            fields.update(state=PositionState.CLOSED_SL.value,
                          exit_price=price, realized_pct=p)
            events.append(TrackEvent("CLOSED_SL", price, p))
        elif price >= tp1:
            # TP1 hit -> kunci SL di TP1 (lock profit), mulai trailing
            fields.update(state=PositionState.TP1_HIT.value, current_sl=tp1)
            events.append(TrackEvent("TP1_HIT", tp1, pct(entry, tp1)))

    elif state in (PositionState.TP1_HIT.value, PositionState.LOCKED.value):
        # trailing stop berbasis ATR: naikkan SL mengikuti peak, tak pernah turun
        trail_sl = current_sl
        if atr > 0:
            candidate = new_peak - trail_atr_mult * atr
            trail_sl = max(current_sl, candidate)
        # SL trailing tak boleh di bawah TP1 (profit minimal terkunci)
        trail_sl = max(trail_sl, tp1)
        if trail_sl != current_sl:
            fields["current_sl"] = trail_sl

        if price <= trail_sl:
            locked = _weighted_realized(entry, tp1, trail_sl, tp1_partial)
            fields.update(state=PositionState.CLOSED_LOCK.value,
                          exit_price=trail_sl, realized_pct=locked)
            events.append(TrackEvent("CLOSED_LOCK", trail_sl, locked,
                                     note=f"peak {pct(entry,new_peak):.1f}%"))
        elif tp2 and price >= tp2:
            full = _weighted_realized(entry, tp1, tp2, tp1_partial)
            fields.update(state=PositionState.CLOSED_TP.value,
                          exit_price=tp2, realized_pct=full)
            events.append(TrackEvent("CLOSED_TP", tp2, full))
        else:
            # milestone tiap +step%
            next_ms = last_milestone_pct + milestone_step
            if p >= next_ms:
                reached = (int(p // milestone_step)) * milestone_step
                fields["last_milestone_pct"] = reached
                fields["state"] = PositionState.LOCKED.value
                events.append(TrackEvent("MILESTONE", price, p,
                                         note=f"milestone +{reached:.0f}%"))

    return fields, events
