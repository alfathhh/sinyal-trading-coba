"""
Repository: fungsi akses data tingkat tinggi di atas model SQLAlchemy.
Menyembunyikan detail session dari kode pemanggil.
"""
from __future__ import annotations

import datetime as dt
import json
from contextlib import contextmanager
from typing import Iterator, Optional

from sqlalchemy import select

from src.db.models import (
    Signal, Position, AuditLog, Scan, BacktestRun,
    SignalType, PositionState,
    get_session_factory, init_db,
)


@contextmanager
def session_scope() -> Iterator:
    Session = get_session_factory()
    s = Session()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def ensure_db() -> None:
    init_db()


# ── signals ────────────────────────────────────────────────────────
def create_signal(data: dict, analysis: dict | None = None,
                   pattern: str | None = None,
                   opinion: str | None = None) -> int:
    """Simpan sinyal + buat posisi tracking (jika BUY). Return signal id."""
    with session_scope() as s:
        sig = Signal(
            symbol=data["symbol"],
            exchange=data.get("exchange", "binance"),
            signal_type=SignalType(data["signal_type"]),
            score=data["score"],
            entry=data["entry"],
            tp1=data["tp1"],
            tp2=data.get("tp2"),
            sl_atr=data["sl_atr"],
            sl_moderate=data["sl_moderate"],
            sl_conservative=data["sl_conservative"],
            rr=data["rr"],
            regime=data.get("regime", "UNKNOWN"),
            analysis_json=json.dumps(analysis, default=str) if analysis else None,
            pattern_text=pattern,
            opinion_text=opinion,
        )
        s.add(sig)
        s.flush()  # dapatkan sig.id

        # BUY -> langsung buka posisi tracking. WATCHLIST -> belum.
        if sig.signal_type == SignalType.BUY:
            pos = Position(
                signal_id=sig.id,
                symbol=sig.symbol,
                state=PositionState.OPEN,
                entry=sig.entry,
                tp1=sig.tp1,
                tp2=sig.tp2,
                current_sl=sig.sl_atr,
                initial_sl=sig.sl_atr,
                peak_price=sig.entry,
                atr=data.get("atr", 0.0),
            )
            s.add(pos)
        return sig.id


def recent_signal_exists(symbol: str, within_hours: int) -> bool:
    """Cek cooldown: apakah ada sinyal coin ini dalam N jam terakhir."""
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=within_hours)
    with session_scope() as s:
        stmt = select(Signal).where(
            Signal.symbol == symbol, Signal.created_at >= cutoff
        )
        return s.execute(stmt).first() is not None


# ── positions ──────────────────────────────────────────────────────
def get_open_positions() -> list[Position]:
    with session_scope() as s:
        stmt = select(Position).where(
            Position.state.in_([
                PositionState.OPEN, PositionState.TP1_HIT, PositionState.LOCKED
            ])
        )
        return list(s.execute(stmt).scalars().all())


def count_open_positions() -> int:
    return len(get_open_positions())


def update_position(pos_id: int, **fields) -> None:
    with session_scope() as s:
        pos = s.get(Position, pos_id)
        if not pos:
            return
        for k, v in fields.items():
            setattr(pos, k, v)


def add_audit(pos_id: int, price: float, action: str,
              note: str | None = None) -> None:
    with session_scope() as s:
        s.add(AuditLog(position_id=pos_id, price=price,
                       action=action, note=note))


# ── scans ──────────────────────────────────────────────────────────
def record_scan(regime: str, universe_count: int, analyzed_count: int,
                signal_count: int, note: str | None = None) -> None:
    with session_scope() as s:
        s.add(Scan(regime=regime, universe_count=universe_count,
                   analyzed_count=analyzed_count, signal_count=signal_count,
                   note=note))


# ── backtest ───────────────────────────────────────────────────────
def save_backtest(metrics: dict, mode: str = "single") -> int:
    """Simpan hasil backtest ke DB. Return id."""
    with session_scope() as s:
        run = BacktestRun(
            symbol=metrics.get("symbol", "?"),
            timeframe=metrics.get("timeframe", "?"),
            mode=mode,
            n_trades=metrics.get("n", 0),
            win_rate=metrics.get("win_rate", 0.0),
            profit_factor=metrics.get("profit_factor", 0.0),
            expectancy=metrics.get("expectancy", 0.0),
            max_drawdown=metrics.get("max_drawdown", 0.0),
            total_return=metrics.get("total_return", 0.0),
            period_from=str(metrics.get("period_from") or ""),
            period_to=str(metrics.get("period_to") or ""),
            metrics_json=json.dumps(metrics, default=str),
        )
        s.add(run)
        s.flush()
        return run.id
