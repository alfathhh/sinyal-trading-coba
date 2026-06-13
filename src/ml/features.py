"""
Stub ML — DITUNDA sesuai keputusan desain. Arsitektur disiapkan ML-ready:
saat data sinyal live cukup terkumpul, modul ini diisi (XGBoost terkalibrasi
untuk P(TP1 hit sebelum SL), HMM regime, GARCH volatilitas).

ENABLE_ML=false di .env -> semua fungsi di sini no-op.
Backtest (src/ml/backtest.py) TIDAK bergantung pada modul ini dan tetap aktif.
"""
from __future__ import annotations

from typing import Optional

from config import settings


def is_enabled() -> bool:
    return settings.enable_ml


def predict_win_probability(features: dict) -> Optional[float]:
    """
    Placeholder. Saat ML aktif, kembalikan probabilitas sukses [0..1] terkalibrasi.
    Sekarang: None (tidak menambah baris probabilitas ke sinyal).
    """
    if not is_enabled():
        return None
    # TODO: muat model dari src/ml/store.py & inferensi.
    return None


def build_feature_vector(res: dict) -> dict:
    """
    Bangun fitur dari hasil analisis (dipakai backtest/ML kelak). Disediakan
    sekarang agar pipeline data konsisten saat ML diaktifkan.
    """
    ind = res.get("indicators", {})
    sc = res.get("score_detail")
    feats = {
        "rsi": ind.get("rsi"),
        "adx": ind.get("adx"),
        "macd_hist": ind.get("macd_hist"),
        "atr_pct": ind.get("atr_pct"),
        "score": res.get("score"),
    }
    if sc is not None:
        feats.update({f"pillar_{k}": v for k, v in sc.pillars.as_dict().items()})
    return feats
