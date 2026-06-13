"""
Kalkulasi level: Entry, TP1, TP2, dan 3 opsi Stop Loss.

Logika (sesuai desain):
  Entry  : zona konfluen — dekat support/EMA/POC. Untuk BUY pakai harga kini bila
           sudah dekat support; untuk WATCHLIST gunakan level support sebagai
           limit entry (tunggu pullback).
  SL     : STRUKTURAL dulu (di bawah swing low / support) lalu bandingkan ATR;
           ambil yang lebih masuk akal. + opsi moderat (-5%) & konservatif (-3%).
  TP1    : resistance struktural terdekat (realistis).
  TP2    : Fibonacci extension 1.618 ATAU resistance besar berikutnya — hanya
           bila momentum kuat (di-handle generator).
  R:R    : (TP1 - Entry) / (Entry - SL_default). Wajib >= MIN_RR.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Optional

from config import settings


@dataclass
class Levels:
    entry: float
    tp1: float
    tp2: Optional[float]
    sl_atr: float          # default (struktural/ATR)
    sl_moderate: float     # -5%
    sl_conservative: float # -3%
    rr: float              # risk:reward ke TP1 dgn sl_atr
    tp1_pct: float
    tp2_pct: Optional[float]
    sl_atr_pct: float

    def to_dict(self) -> dict:
        return asdict(self)


def _pct(entry: float, target: float) -> float:
    return (target - entry) / entry * 100 if entry else 0.0


def compute_levels(price: float, atr_value: float, sr: dict,
                   vp: dict, swing_low: Optional[float],
                   swing_high: Optional[float],
                   strong_momentum: bool,
                   is_watchlist: bool) -> Optional[Levels]:
    """
    Bangun level. Return None jika tidak memenuhi syarat R:R minimum.
    """
    if price <= 0 or atr_value <= 0:
        return None

    support = sr.get("support")
    resistance = sr.get("resistance")
    poc = vp.get("poc") if vp.get("valid") else None

    # ── Entry ──
    if is_watchlist and support:
        # tunggu pullback ke support (sedikit di atas support)
        entry = support * 1.002
    else:
        entry = price

    # ── Stop Loss struktural ──
    # kandidat struktural: di bawah swing low / support terdekat
    struct_ref = None
    candidates = [x for x in (swing_low, support) if x and x < entry]
    if candidates:
        struct_ref = max(candidates)  # support terdekat di bawah entry
    sl_struct = struct_ref * 0.997 if struct_ref else None

    # kandidat ATR
    sl_atr_based = entry - settings.atr_sl_multiplier * atr_value

    # ambil yang lebih masuk akal: gunakan struktural jika tidak terlalu jauh
    if sl_struct is not None:
        # jika struktural lebih ketat dari ATR (lebih dekat ke entry), pakai
        # struktural; jika terlalu jauh (> 2.5x ATR), batasi pakai ATR
        if sl_struct >= sl_atr_based - 0.5 * atr_value:
            sl_default = sl_struct
        else:
            sl_default = sl_atr_based
    else:
        sl_default = sl_atr_based

    sl_default = min(sl_default, entry * 0.985)  # minimal -1.5% supaya tidak nempel
    sl_moderate = entry * 0.95
    sl_conservative = entry * 0.97

    # ── Take Profit ──
    # TP1 = resistance struktural terdekat; fallback ke 1.5x ATR di atas entry
    if resistance and resistance > entry * 1.01:
        tp1 = resistance
    else:
        tp1 = entry + 1.5 * atr_value
        if poc and poc > entry:
            tp1 = min(tp1, poc) if poc > entry * 1.01 else tp1

    # TP2 hanya jika momentum kuat
    tp2 = None
    if strong_momentum:
        from src.analysis.levels_sr import fib_extension
        fib = fib_extension(swing_low, swing_high) if swing_low and swing_high else None
        next_res = None
        rlist = sr.get("resistance_list") or []
        above_tp1 = [r for r in rlist if r > tp1 * 1.005]
        if above_tp1:
            next_res = above_tp1[0]
        cands = [x for x in (fib, next_res) if x and x > tp1]
        if cands:
            tp2 = min(cands)

    # ── R:R ──
    risk = entry - sl_default
    reward = tp1 - entry
    if risk <= 0 or reward <= 0:
        return None
    rr = reward / risk
    if rr < settings.min_rr:
        return None

    return Levels(
        entry=entry, tp1=tp1, tp2=tp2,
        sl_atr=sl_default, sl_moderate=sl_moderate,
        sl_conservative=sl_conservative,
        rr=rr,
        tp1_pct=_pct(entry, tp1),
        tp2_pct=_pct(entry, tp2) if tp2 else None,
        sl_atr_pct=_pct(entry, sl_default),
    )
