"""
Backtest engine — BUKAN ML. Simulasi event-driven untuk memvalidasi strategi
& menyetel bobot heuristik. Mengukur win-rate, profit factor, expectancy,
max drawdown per setup.

Prinsip anti-bias:
  - NO LOOKAHEAD : indikator pada bar t hanya memakai data <= t.
  - NEXT-BAR FILL: entry & exit dieksekusi pada bar BERIKUTNYA (open), bukan
    pada bar sinyal.
  - FEE + SLIPPAGE: dipotong di entry & exit.
  - INTRABAR KONSERVATIF: bila satu bar menyentuh TP dan SL sekaligus,
    diasumsikan SL kena lebih dulu (pesimistis).
  - WALK-FORWARD  : util split periode train/test bergeser (lihat walk_forward()).

Catatan: backtest ini menilai LOGIKA ENTRY sederhana berbasis skor heuristik
pada satu timeframe (default 4h) memakai indikator + level ATR/SR. Ini cukup
untuk validasi & tuning, bukan replika persis seluruh pipeline multi-TF live.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np
import pandas as pd
from loguru import logger

from src.data.ohlcv import fetch_ohlcv_df, fetch_ohlcv_history
from src.analysis.indicators import ema, atr as atr_series
from config import settings as _settings


FEE_PCT = 0.001      # 0.1% taker per sisi
SLIPPAGE_PCT = 0.0005  # 0.05%

# cache histori BTC daily untuk BTC macro gate (dihitung sekali per proses)
_BTC_REGIME_CACHE: dict = {}


def _backtest_pillar_weights() -> dict:
    """Bobot pilar untuk backtest, DITURUNKAN dari bobot live (settings).

    Backtest tidak punya pilar smartmoney (order book/derivatives tak tersedia
    historis), jadi 4 pilar sisanya (trend/momentum/volume/location) dinormalisasi
    ulang agar jumlah = 1.0. Ini menjaga backtest SELARAS live: ubah bobot di
    .env -> backtest ikut. Keterbatasan jujur: kontribusi smartmoney (≈15% di
    live) tidak tervalidasi backtest.
    """
    w = _settings.pillar_weights
    base = {k: w[k] for k in ("trend", "momentum", "volume", "location")}
    total = sum(base.values()) or 1.0
    return {k: v / total for k, v in base.items()}


_BT_W = _backtest_pillar_weights()


def clear_btc_regime_cache() -> None:
    _BTC_REGIME_CACHE.clear()


def btc_allow_series(index: pd.Index, limit_days: int = 1300) -> pd.Series:
    """
    Boolean Series 'BTC mengizinkan sinyal baru?' selaras dengan `index` coin,
    TANPA lookahead. Meniru gate makro detect_regime live: bot live MENOLAK
    sinyal alt baru saat BTC bear / structure-break / volatilitas ekstrem.

    Catatan: Fear&Greed tidak tersedia historis, jadi gate ini hanya memakai
    struktur harga BTC (ema50/200, ATR%, swing-low). Cukup untuk menyelaraskan
    efek dominan: tidak entry saat BTC jatuh.
    """
    df = _BTC_REGIME_CACHE.get("btc_daily")
    if df is None:
        df = fetch_ohlcv_history("BTC/USDT", "1d", total=limit_days)
        _BTC_REGIME_CACHE["btc_daily"] = df
    if df is None or len(df) < 200:
        # tak bisa menilai -> jangan blokir (fail-open, sama seperti UNKNOWN live)
        return pd.Series(True, index=index)

    close = df["close"]
    e50 = ema(close, 50)
    e200 = ema(close, 200)
    atr_pct = atr_series(df, 14) / close * 100
    recent_low = df["low"].rolling(20).min()
    structure_break = (close < recent_low * 1.002) & (close < e200)
    bear = (close < e50) & (e50 < e200)
    high_vol = atr_pct > 6.0
    block = (bear | structure_break) | (high_vol & (bear | structure_break))
    allow = ~block
    # pakai bar harian yang SUDAH closed (shift 1), lalu ffill ke index coin
    allow = allow.shift(1).reindex(index, method="ffill")
    return allow.fillna(False).astype(bool)


@dataclass
class Trade:
    entry_time: pd.Timestamp
    entry: float
    exit_time: Optional[pd.Timestamp] = None
    exit: Optional[float] = None
    result_pct: Optional[float] = None
    outcome: str = ""        # TP1 | TP2 | SL | OPEN
    bars_held: int = 0
    regime: str = "UNKNOWN"  # regime lokal coin saat entry


@dataclass
class BacktestResult:
    symbol: str
    timeframe: str
    trades: List[Trade] = field(default_factory=list)

    def metrics(self) -> dict:
        closed = [t for t in self.trades if t.result_pct is not None]
        n = len(closed)
        base = {"symbol": self.symbol, "timeframe": self.timeframe}
        if n == 0:
            base.update({"n": 0, "win_rate": 0, "profit_factor": 0,
                         "expectancy": 0, "max_drawdown": 0, "total_return": 0,
                         "outcomes": {}, "by_regime": {}})
            return base
        wins = [t.result_pct for t in closed if t.result_pct > 0]
        losses = [t.result_pct for t in closed if t.result_pct <= 0]
        gross_win = sum(wins)
        gross_loss = -sum(losses)
        pf = gross_win / gross_loss if gross_loss > 0 else float("inf")
        # equity curve & max drawdown (compounding sederhana)
        equity = np.cumprod([1 + t.result_pct / 100 for t in closed])
        peak = np.maximum.accumulate(equity)
        dd = ((equity - peak) / peak).min() * 100 if len(equity) else 0
        total_return = (equity[-1] - 1) * 100 if len(equity) else 0

        # breakdown hasil per tipe exit (TP1/TP2/SL)
        outcomes: dict = {}
        for o in ("TP2", "TP1", "SL"):
            grp = [t for t in closed if t.outcome == o]
            if grp:
                outcomes[o] = {
                    "count": len(grp),
                    "pct_of_total": round(len(grp) / n * 100, 1),
                    "avg_pct": round(float(np.mean([t.result_pct for t in grp])), 2),
                }

        # breakdown per regime lokal coin saat entry
        by_regime: dict = {}
        regimes = sorted({t.regime for t in closed})
        for rg in regimes:
            grp = [t for t in closed if t.regime == rg]
            gw = [t.result_pct for t in grp if t.result_pct > 0]
            gl = -sum(t.result_pct for t in grp if t.result_pct <= 0)
            pf_rg = (sum(gw) / gl) if gl > 0 else float("inf")
            by_regime[rg] = {
                "n": len(grp),
                "win_rate": round(len(gw) / len(grp) * 100, 1),
                "profit_factor": round(pf_rg, 2) if pf_rg != float("inf") else 999,
                "expectancy": round(float(np.mean([t.result_pct for t in grp])), 2),
            }

        times = [t.entry_time for t in closed]
        base.update({
            "n": n,
            "win_rate": round(len(wins) / n * 100, 1),
            "profit_factor": round(pf, 2) if pf != float("inf") else 999,
            "expectancy": round(float(np.mean([t.result_pct for t in closed])), 2),
            "avg_win": round(float(np.mean(wins)), 2) if wins else 0,
            "avg_loss": round(float(np.mean(losses)), 2) if losses else 0,
            "max_drawdown": round(float(dd), 1),
            "total_return": round(float(total_return), 1),
            "avg_bars": round(float(np.mean([t.bars_held for t in closed])), 1),
            "period_from": str(min(times)) if times else None,
            "period_to": str(max(times)) if times else None,
            "outcomes": outcomes,
            "by_regime": by_regime,
        })
        return base


@dataclass
class BacktestConfig:
    """Parameter yang bisa di-tuning.

    SATU SUMBER: semua default DITURUNKAN dari `settings` (.env). Artinya hasil
    sweep cukup ditulis ke .env, lalu `evaluate`/`simulate`/`backtest` otomatis
    memakai parameter itu — tak perlu edit kode. CLI flag backtest tetap bisa
    override per-run untuk A/B test (lihat _main).

    DEFAULT live = hasil riset iteratif: entry 'pullback' + exit 'trail' (kunci
    TP1 lalu trailing ATR). Edge terkonsentrasi pada major di kondisi trending.
    """
    atr_sl_mult: float = field(default_factory=lambda: _settings.atr_sl_multiplier)
    min_rr: float = field(default_factory=lambda: _settings.min_rr)
    score_threshold: float = field(default_factory=lambda: _settings.bt_score_threshold)
    adx_min: float = field(default_factory=lambda: _settings.adx_min)
    rsi_low: float = field(default_factory=lambda: _settings.rsi_low)
    rsi_high: float = field(default_factory=lambda: _settings.rsi_high)
    tp1_atr_mult: float = field(default_factory=lambda: _settings.tp1_atr_mult)
    tp2_atr_mult: float = field(default_factory=lambda: _settings.tp2_atr_mult)
    require_mtf: bool = field(default_factory=lambda: _settings.require_mtf)
    allowed_regimes: tuple = field(default_factory=lambda: _settings.allowed_regimes_tuple)
    btc_gate: bool = field(default_factory=lambda: _settings.btc_gate)
    fib_confluence: bool = field(default_factory=lambda: _settings.fib_confluence)
    entry_mode: str = field(default_factory=lambda: _settings.entry_mode)
    pullback_rsi_max: float = field(default_factory=lambda: _settings.pullback_rsi_max)
    pullback_near_ema: float = field(default_factory=lambda: _settings.pullback_near_ema)
    exit_mode: str = field(default_factory=lambda: _settings.exit_mode)
    trail_atr_mult: float = field(default_factory=lambda: _settings.trail_atr_multiplier)
    tp1_partial: float = field(default_factory=lambda: _settings.tp1_partial_pct)
    # bobot pilar (smartmoney di-skip backtest); diturunkan dari bobot live lalu
    # dinormalisasi tanpa smartmoney -> backtest selaras live.
    w_trend: float = field(default_factory=lambda: _BT_W["trend"])
    w_momentum: float = field(default_factory=lambda: _BT_W["momentum"])
    w_volume: float = field(default_factory=lambda: _BT_W["volume"])
    w_location: float = field(default_factory=lambda: _BT_W["location"])


def _precompute_swings(df: pd.DataFrame, left: int = 3, right: int = 3):
    """
    Precompute swing high/low + indeks KONFIRMASI (j+right) agar tidak lookahead.
    Return list (confirm_pos, price, is_high) terurut confirm_pos.
    """
    highs = df["high"].values
    lows = df["low"].values
    n = len(df)
    events = []
    for i in range(left, n - right):
        wh = highs[i - left:i + right + 1]
        wl = lows[i - left:i + right + 1]
        if highs[i] == wh.max() and wh.argmax() == left:
            events.append((i + right, float(highs[i]), True))
        if lows[i] == wl.min() and wl.argmin() == left:
            events.append((i + right, float(lows[i]), False))
    events.sort(key=lambda e: e[0])
    return events


def _nearest_sr(events, upto_pos: int, price: float):
    """Support terdekat (<price) & resistance terdekat (>price) dari pivot
    yang sudah TERKONFIRMASI sampai upto_pos. Juga swing low terdekat, plus
    swing low & high TERAKHIR (untuk leg Fibonacci, selaras live)."""
    support = None; resistance = None; recent_low = None
    last_swing_low = None; last_swing_high = None
    for confirm_pos, lvl, is_high in events:
        if confirm_pos > upto_pos:
            break
        if is_high:
            last_swing_high = lvl
        else:
            last_swing_low = lvl
        if lvl < price:
            if support is None or lvl > support:
                support = lvl
            if not is_high:
                recent_low = lvl if recent_low is None or lvl > recent_low else recent_low
        elif lvl > price:
            if resistance is None or lvl < resistance:
                resistance = lvl
    return support, resistance, recent_low, last_swing_low, last_swing_high


def _regime_from_row(row) -> str:
    """Klasifikasi regime lokal dari baris precomputed (vektorized-friendly)."""
    price = row["close"]; e50 = row["ema50"]; e200 = row["ema200"]
    if row["atr_pct"] > 8:
        return "HIGH_VOL"
    if price > e50 > e200:
        return "BULL_TREND" if row["adx"] > 25 else "BULL_WEAK"
    if price < e50 < e200:
        return "BEAR"
    return "RANGING"


def backtest_symbol(symbol: str, timeframe: str = "4h", limit: int = 1000,
                    warmup: int = 210, atr_sl_mult: float = 2.0,
                    df: Optional[pd.DataFrame] = None,
                    config: Optional[BacktestConfig] = None) -> BacktestResult:
    from src.ml.fast_indicators import precompute, resample_ema_score

    cfg = config or BacktestConfig(atr_sl_mult=atr_sl_mult)
    if df is None:
        df = (fetch_ohlcv_history(symbol, timeframe, total=limit)
              if limit > 1000 else fetch_ohlcv_df(symbol, timeframe, limit))
    res = BacktestResult(symbol=symbol, timeframe=timeframe)
    warmup = min(warmup, max(60, int(len(df) * 0.4)) if df is not None else warmup)
    if df is None or len(df) < warmup + 20:
        return res

    # ── precompute sekali (O(n)) ──
    pf = precompute(df)
    # konfirmasi MTF: skor EMA pada TF lebih tinggi (resample), shift utk no-lookahead
    higher_rule = {"1h": "4h", "4h": "1D", "15m": "1h", "1d": "1W"}.get(timeframe, "1D")
    mtf = resample_ema_score(df, higher_rule)
    swings = _precompute_swings(df)

    # BTC macro gate (selaras live): array boolean per-bar 'BTC izinkan sinyal?'
    if cfg.btc_gate:
        btc_allow = btc_allow_series(df.index).values
    else:
        btc_allow = np.ones(len(df), dtype=bool)

    cols = {c: pf[c].values for c in pf.columns}
    o = df["open"].values; hi = df["high"].values; lo = df["low"].values
    idx = df.index

    in_trade = False
    trade: Optional[Trade] = None
    pending: Optional[dict] = None

    for i in range(warmup, len(df) - 1):
        if in_trade and trade:
            trade.bars_held += 1
            if cfg.exit_mode == "trail":
                # fase 1 (sebelum TP1): SL awal. Saat high>=TP1 -> lock & mulai trail.
                if not pending.get("tp1_hit"):
                    if lo[i] <= pending["sl"]:
                        _close(res, trade, pending["sl"], idx[i], "SL"); in_trade = False; trade = None; continue
                    if hi[i] >= pending["tp1"]:
                        pending["tp1_hit"] = True
                        # kunci SL di TP1, mulai trailing dari high
                        pending["sl"] = pending["tp1"]
                        pending["peak"] = hi[i]
                else:
                    # trailing: naikkan stop mengikuti peak - trail_atr
                    pending["peak"] = max(pending["peak"], hi[i])
                    trail = pending["peak"] - cfg.trail_atr_mult * pending["atr"]
                    pending["sl"] = max(pending["sl"], trail)
                    if lo[i] <= pending["sl"]:
                        _close(res, trade, pending["sl"], idx[i], "TP1",
                               tp1=pending["tp1"], partial=cfg.tp1_partial); in_trade = False; trade = None; continue
                continue
            else:
                if lo[i] <= pending["sl"]:
                    _close(res, trade, pending["sl"], idx[i], "SL"); in_trade = False; trade = None; continue
                if hi[i] >= pending["tp2"]:
                    _close(res, trade, pending["tp2"], idx[i], "TP2"); in_trade = False; trade = None; continue
                if hi[i] >= pending["tp1"]:
                    _close(res, trade, pending["tp1"], idx[i], "TP1"); in_trade = False; trade = None; continue
                continue

        # ── evaluasi sinyal di bar i (data <= i, no lookahead) ──
        price = cols["close"][i]
        if np.isnan(cols["ema200"][i]) or np.isnan(cols["atr"][i]):
            continue

        # regime filter
        row = {k: cols[k][i] for k in ("close", "ema50", "ema200", "adx", "atr_pct")}
        regime = _regime_from_row(row)
        if regime not in cfg.allowed_regimes:
            continue

        # BTC macro gate (seperti live): tolak entry saat BTC bear/structure-break
        if not btc_allow[i]:
            continue

        # gate kondisi indikator umum
        if cols["adx"][i] < cfg.adx_min:
            continue
        if cfg.require_mtf and mtf.iloc[i] <= 0:
            continue
        # struktur uptrend wajib (EMA stack) untuk kedua mode
        if not (cols["ema20"][i] > cols["ema50"][i] and price > cols["ema50"][i]):
            continue

        if cfg.entry_mode == "pullback":
            # beli DIP dalam uptrend: harga dekat/di bawah EMA20, RSI cooling,
            # dan ada tanda rebound (close > open bar ini).
            ema20 = cols["ema20"][i]
            near = price <= ema20 * (1 + cfg.pullback_near_ema) and price >= ema20 * (1 - cfg.pullback_near_ema * 1.5)
            rsi_cool = cols["rsi"][i] <= cfg.pullback_rsi_max
            rebound = cols["close"][i] > o[i]  # candle hijau (pemulihan)
            if not (near and rsi_cool and rebound):
                continue
        else:
            # breakout: beli kekuatan (harga > EMA20, RSI dalam window)
            if not (cfg.rsi_low <= cols["rsi"][i] <= cfg.rsi_high):
                continue
            if not (price > cols["ema20"][i]):
                continue

        # ── skor pilar tergabung (sama gaya live) ──
        support, resistance, recent_low, sw_low, sw_high = _nearest_sr(swings, i, price)
        loc = _location_score(price, cols["vwap"][i], support, resistance,
                              sw_low, sw_high, cfg.fib_confluence)
        combined = (cfg.w_trend * cols["pillar_trend"][i] +
                    cfg.w_momentum * cols["pillar_momentum"][i] +
                    cfg.w_volume * cols["s_volume"][i] +
                    cfg.w_location * loc)
        if combined < cfg.score_threshold:
            continue

        # ── levels ──
        atr_v = cols["atr"][i]
        sl = price - cfg.atr_sl_mult * atr_v
        if recent_low and recent_low < price:
            sl = max(sl, recent_low * 0.997)
        tp1 = resistance if (resistance and resistance > price * 1.01) else price + cfg.tp1_atr_mult * atr_v
        tp2 = price + cfg.tp2_atr_mult * atr_v
        risk = price - sl
        if risk <= 0:
            continue
        if (tp1 - price) / risk < cfg.min_rr:
            continue

        entry_p = o[i + 1] * (1 + SLIPPAGE_PCT)
        pending = {"sl": sl, "tp1": tp1, "tp2": tp2, "atr": atr_v,
                   "tp1_hit": False, "peak": entry_p}
        trade = Trade(entry_time=idx[i + 1], entry=entry_p, regime=regime)
        in_trade = True

    return res


def _location_score(price, vwap_v, support, resistance,
                    swing_low=None, swing_high=None, fib_confluence=True) -> float:
    score = 0.0
    if support and resistance and resistance > support:
        pos = (price - support) / (resistance - support)
        score += float(np.clip(1 - 2 * pos, -1, 1)) * 0.6
    if vwap_v and not np.isnan(vwap_v):
        score += 0.25 if price < vwap_v * 1.005 else -0.15
    # konfluensi Fibonacci golden pocket (boost kecil, SAMA dgn live)
    if fib_confluence:
        from src.analysis.levels_sr import golden_pocket_boost
        score += golden_pocket_boost(price, swing_low, swing_high)
    return float(np.clip(score, -1, 1))


def _close(res: "BacktestResult", trade: "Trade", level: float,
           when, outcome: str, tp1: Optional[float] = None,
           partial: float = 0.0) -> None:
    exit_p = level * (1 - SLIPPAGE_PCT)
    trade.exit = exit_p
    trade.exit_time = when
    if partial and partial > 0 and tp1 is not None:
        # porsi `partial` terjual di TP1, sisanya di `level`. Slippage tiap fill,
        # fee 2 sisi (1 buy + 1 sell agregat) seperti exit tunggal.
        tp1_p = tp1 * (1 - SLIPPAGE_PCT)
        gross = (partial * (tp1_p / trade.entry - 1)
                 + (1 - partial) * (exit_p / trade.entry - 1)) * 100
        trade.result_pct = gross - 2 * FEE_PCT * 100
    else:
        trade.result_pct = (exit_p / trade.entry - 1) * 100 - 2 * FEE_PCT * 100
    trade.outcome = outcome
    res.trades.append(trade)



def walk_forward(symbol: str, timeframe: str = "4h", limit: int = 1500,
                 folds: int = 4, config: Optional[BacktestConfig] = None) -> List[dict]:
    """
    Walk-forward sederhana: bagi data ke `folds` segmen berurutan, jalankan
    backtest per segmen (out-of-sample bergeser). Mengembalikan metrik per fold.
    """
    df = fetch_ohlcv_history(symbol, timeframe, total=limit)
    if df is None or len(df) < 400:
        return []
    seg = len(df) // folds
    out = []
    for f in range(folds):
        part = df.iloc[f * seg:(f + 1) * seg]
        if len(part) < 250:
            continue
        r = backtest_symbol(symbol, timeframe,
                            df=part.reset_index().set_index("timestamp"),
                            config=config)
        m = r.metrics()
        m["fold"] = f + 1
        out.append(m)
    return out


def _main():
    from src.util import setup_logging
    from src.ml.report import print_report, save_report, save_walk_report
    setup_logging()
    ap = argparse.ArgumentParser(description="Backtest engine (heuristik)")
    ap.add_argument("--symbol", default="BTC/USDT")
    ap.add_argument("--tf", default="4h")
    ap.add_argument("--limit", type=int, default=6000)
    ap.add_argument("--walk", action="store_true", help="mode walk-forward")
    ap.add_argument("--top", type=int, default=0,
                    help="backtest N coin teratas dari universe (abaikan --symbol)")
    ap.add_argument("--no-save", action="store_true", help="jangan simpan hasil")
    # ── parameter tuning (override .env per-run untuk A/B test) ──
    # Default None = pakai nilai dari .env (settings). Hanya override bila diisi.
    ap.add_argument("--atr-mult", type=float, default=None, help="SL = harga - n×ATR")
    ap.add_argument("--min-rr", type=float, default=None)
    ap.add_argument("--score-th", type=float, default=None, help="ambang skor pilar")
    ap.add_argument("--adx-min", type=float, default=None)
    ap.add_argument("--rsi-low", type=float, default=None)
    ap.add_argument("--rsi-high", type=float, default=None)
    ap.add_argument("--trail-mult", type=float, default=None, help="jarak trailing stop ×ATR")
    ap.add_argument("--entry-mode", default=None, choices=["pullback", "breakout"])
    ap.add_argument("--exit-mode", default=None, choices=["trail", "fixed"])
    ap.add_argument("--no-mtf", action="store_true", help="matikan konfirmasi MTF")
    ap.add_argument("--no-btc-gate", action="store_true",
                    help="matikan BTC macro gate (uji edge alt independen dari BTC)")
    ap.add_argument("--no-fib", action="store_true",
                    help="matikan konfluensi Fibonacci golden pocket (A/B test)")
    ap.add_argument("--tp1-partial", type=float, default=None,
                    help="porsi jual di TP1 (0.5=50%), trail sisanya. 0=nonaktif")
    ap.add_argument("--regimes", default=None,
                    help="regime yang diizinkan, pisah koma")
    args = ap.parse_args()

    # mulai dari default .env (settings), lalu override hanya flag yang diisi
    cfg = BacktestConfig()
    if args.atr_mult is not None:
        cfg.atr_sl_mult = args.atr_mult
    if args.min_rr is not None:
        cfg.min_rr = args.min_rr
    if args.score_th is not None:
        cfg.score_threshold = args.score_th
    if args.adx_min is not None:
        cfg.adx_min = args.adx_min
    if args.rsi_low is not None:
        cfg.rsi_low = args.rsi_low
    if args.rsi_high is not None:
        cfg.rsi_high = args.rsi_high
    if args.trail_mult is not None:
        cfg.trail_atr_mult = args.trail_mult
    if args.entry_mode is not None:
        cfg.entry_mode = args.entry_mode
    if args.exit_mode is not None:
        cfg.exit_mode = args.exit_mode
    if args.tp1_partial is not None:
        cfg.tp1_partial = args.tp1_partial
    if args.regimes is not None:
        cfg.allowed_regimes = tuple(r.strip() for r in args.regimes.split(",") if r.strip())
    # flag negasi: hanya menonaktifkan bila diberikan
    if args.no_mtf:
        cfg.require_mtf = False
    if args.no_btc_gate:
        cfg.btc_gate = False
    if args.no_fib:
        cfg.fib_confluence = False

    # daftar simbol yang akan diuji
    if args.top > 0:
        from src.data.universe import get_universe_symbols
        symbols = get_universe_symbols(limit=args.top)
        logger.info(f"Backtest {len(symbols)} coin teratas")
    else:
        symbols = [args.symbol]

    all_metrics = []
    for sym in symbols:
        if args.walk:
            folds = walk_forward(sym, args.tf, limit=max(args.limit, 1500), config=cfg)
            print(f"\nWalk-forward {sym} {args.tf}:")
            for m in folds:
                print(f"  fold {m['fold']}: n={m['n']} WR={m['win_rate']}% "
                      f"PF={m['profit_factor']} exp={m['expectancy']}% "
                      f"DD={m['max_drawdown']}%")
            if not args.no_save and folds:
                save_walk_report(folds, sym, args.tf)
        else:
            r = backtest_symbol(sym, args.tf, args.limit, config=cfg)
            m = r.metrics()
            print_report(m, mode="single")
            all_metrics.append(m)
            if not args.no_save:
                save_report(m, mode="single")

    # ringkasan agregat bila multi-coin
    if len(all_metrics) > 1:
        traded = [m for m in all_metrics if m.get("n")]
        print(f"\n{'='*56}\n  RINGKASAN {len(traded)}/{len(all_metrics)} coin "
              f"menghasilkan trade")
        traded.sort(key=lambda x: x.get("profit_factor", 0), reverse=True)
        for m in traded:
            print(f"    {m['symbol']:14} n={m['n']:3} WR={m['win_rate']}% "
                  f"PF={m['profit_factor']} ret={m['total_return']}%")
        print(f"{'='*56}")


if __name__ == "__main__":
    _main()
