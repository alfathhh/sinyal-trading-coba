"""
Scoring engine — HYBRID.

Internal: 5 pilar independen (anti double-count), tiap pilar diberi skor
kontinu [-1,+1], lalu digabung berbobot menjadi skor mentah, dikali GATE
multiplikatif (regime / R:R / likuiditas). Hasil akhir dipetakan ke 0..100.

Pilar:
  trend       : EMA stack + ADX + struktur MTF
  momentum    : MACD + RSI (kontekstual regime)
  volume      : RVOL/OBV/CVD
  location    : posisi harga vs S/R, VWAP, value area (beli dekat support = bagus)
  smartmoney  : order book + derivatives

Gate multiplikatif (bisa menjatuhkan skor ~0):
  regime_gate   : pengali dari RegimeResult.score_multiplier
  rr_gate       : 0 jika R:R < min (di-handle di levels), di sini soft-check
  liquidity_gate: 0 jika spread terlalu lebar

Tampilan tetap pakai "lampu" (lihat indicators/volume), scoring ini internal.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional

import numpy as np

from config import settings


# ── konstanta pemetaan skor mentah -> 0..100 ──────────────────────────
# Skor mentah ber-gate ada di rentang [-1, +1] tapi untuk long hanya sisi
# positif yang relevan. Kita geser & skalakan agar:
#   gated = -SCORE_OFFSET (=-0.2)  -> 0   (skor mentah cukup negatif = buang)
#   gated = +1.0                   -> 100 (maksimal bullish)
# Pemetaan: clip((gated + 0.2) / 1.2, 0, 1) * 100.
# Offset 0.2 memberi "zona mati" kecil di sekitar nol agar sinyal netral/lemah
# tidak langsung dapat skor menengah; divisor 1.2 = (1.0 + offset) menormalkan
# puncak ke 100.
SCORE_MAP_OFFSET = 0.2
SCORE_MAP_DIVISOR = 1.0 + SCORE_MAP_OFFSET  # 1.2


@dataclass
class PillarScores:
    trend: float = 0.0
    momentum: float = 0.0
    volume: float = 0.0
    location: float = 0.0
    smartmoney: float = 0.0

    def as_dict(self) -> Dict[str, float]:
        return {"trend": self.trend, "momentum": self.momentum,
                "volume": self.volume, "location": self.location,
                "smartmoney": self.smartmoney}


@dataclass
class ScoreResult:
    score: float                  # 0..100
    raw: float                    # -1..+1 sebelum gate->100
    pillars: PillarScores
    gates: Dict[str, float]
    mtf_aligned: bool
    note: str = ""
    details: dict = field(default_factory=dict)


def _trend_pillar(ind_trigger: dict, ind_setup: dict, ind_macro: dict) -> tuple:
    """Gabungan EMA/ADX dari TF trigger + konfirmasi setup & macro."""
    s_trig = ind_trigger["scores"]
    trend = 0.6 * s_trig["ema"] + 0.4 * s_trig["adx"]

    # konfirmasi MTF: setup (4h) & macro (1d) harus mendukung
    setup_bull = ind_setup["scores"]["ema"] > 0 if ind_setup.get("valid") else False
    macro_bull = ind_macro["scores"]["ema"] > 0 if ind_macro.get("valid") else False
    aligned = setup_bull and macro_bull

    if not macro_bull:
        trend *= 0.3        # macro bearish: tekan keras
    elif not setup_bull:
        trend *= 0.6
    else:
        trend = min(1.0, trend * 1.1)

    return float(np.clip(trend, -1, 1)), aligned


def _momentum_pillar(ind_trigger: dict, regime_state: str) -> float:
    s = ind_trigger["scores"]
    rsi_val = ind_trigger["rsi"]
    mom = 0.6 * s["macd"] + 0.4 * s["rsi"]

    # interpretasi RSI per-regime: oversold = peluang beli HANYA di rezim bull
    if rsi_val < 35:
        if regime_state in ("RISK_ON", "BTC_BULL"):
            mom += 0.25     # dip buy di uptrend
        else:
            mom -= 0.15     # pisau jatuh di downtrend
    if rsi_val > 78:
        mom -= 0.3          # overbought: jangan kejar
    return float(np.clip(mom, -1, 1))


def _location_pillar(price: float, ind_trigger: dict, sr: dict, vp: dict) -> float:
    """Beli dekat support / di bawah value area = skor tinggi. Overextended = rendah.

    Konfluensi Fibonacci: bila harga di golden pocket (0.5–0.618) dari leg swing
    terakhir, beri boost KECIL (penguat, bukan pemicu). Diaktifkan via
    settings.fib_confluence (selaras backtest)."""
    score = 0.0
    support = sr.get("support")
    resistance = sr.get("resistance")
    vwap = ind_trigger.get("vwap")

    # jarak ke support (dekat support = bagus untuk entry)
    if support and resistance and resistance > support:
        pos = (price - support) / (resistance - support)  # 0=di support,1=di resistance
        score += float(np.clip(1 - 2 * pos, -1, 1)) * 0.5
    # vs VWAP
    if vwap:
        score += 0.25 if price < vwap * 1.005 else -0.15
    # vs value area (POC)
    if vp.get("valid"):
        val, vah = vp["val"], vp["vah"]
        if price < val:
            score += 0.25       # di bawah value area = murah
        elif price > vah:
            score -= 0.25       # di atas value area = mahal
    # konfluensi Fibonacci golden pocket (boost kecil)
    if settings.fib_confluence:
        from src.analysis.levels_sr import golden_pocket_boost
        score += golden_pocket_boost(price, sr.get("recent_swing_low"),
                                     sr.get("recent_swing_high"))
    return float(np.clip(score, -1, 1))


def compute_score(
    price: float,
    ind_trigger: dict,
    ind_setup: dict,
    ind_macro: dict,
    volume_res: dict,
    location_sr: dict,
    location_vp: dict,
    smart_money: dict,
    regime,                       # RegimeResult
    spread_pct: Optional[float] = None,
) -> ScoreResult:
    w = settings.pillar_weights

    trend, aligned = _trend_pillar(ind_trigger, ind_setup, ind_macro)
    momentum = _momentum_pillar(ind_trigger, regime.state)
    volume = volume_res.get("score", 0.0)
    location = _location_pillar(price, ind_trigger, location_sr, location_vp)
    smartmoney = smart_money.get("score", 0.0)

    pillars = PillarScores(trend, momentum, volume, location, smartmoney)

    raw = (w["trend"] * trend + w["momentum"] * momentum +
           w["volume"] * volume + w["location"] * location +
           w["smartmoney"] * smartmoney)

    # ── gate multiplikatif ──
    regime_gate = regime.score_multiplier
    liquidity_gate = 1.0
    if spread_pct is not None and spread_pct > settings.max_spread_pct:
        liquidity_gate = 0.0
    mtf_gate = 1.0 if aligned else 0.7

    gated = raw * regime_gate * liquidity_gate * mtf_gate

    # map [-1,+1] -> [0,100] (hanya sisi positif yang relevan untuk long)
    score100 = float(np.clip((gated + SCORE_MAP_OFFSET) / SCORE_MAP_DIVISOR, 0, 1) * 100)

    return ScoreResult(
        score=round(score100, 1),
        raw=round(gated, 3),
        pillars=pillars,
        gates={"regime": regime_gate, "liquidity": liquidity_gate,
               "mtf": mtf_gate},
        mtf_aligned=aligned,
        note=f"raw={raw:.2f} regime×{regime_gate} mtf×{mtf_gate}",
        details={"pillar_weights": w},
    )
