"""
Model database (SQLAlchemy 2.0). SQLite default, siap PostgreSQL.

Tabel:
  - signals     : tiap sinyal yang dikirim (entry/tp/sl/score/snapshot analisis)
  - positions   : state machine posisi yang sedang dilacak (OPEN->TP1_HIT->...)
  - audit_logs  : catatan tiap audit tracking (harga, aksi)
  - scans       : metadata tiap scan (waktu, regime, jumlah kandidat/sinyal)
"""
from __future__ import annotations

import datetime as dt
import enum
from typing import Optional

from sqlalchemy import (
    String, Float, Integer, DateTime, Text, Enum as SAEnum, ForeignKey,
    create_engine,
)
from sqlalchemy.orm import (
    DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker,
)

from config import settings


class Base(DeclarativeBase):
    pass


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class SignalType(str, enum.Enum):
    BUY = "BUY"
    WATCHLIST = "WATCHLIST"


class PositionState(str, enum.Enum):
    OPEN = "OPEN"            # baru, belum kena apa2
    TP1_HIT = "TP1_HIT"      # TP1 tercapai, SL dinaikkan ke TP1 (locked)
    LOCKED = "LOCKED"        # profit terkunci, masih tracking ke atas
    CLOSED_TP = "CLOSED_TP"  # exit di TP (profit)
    CLOSED_SL = "CLOSED_SL"  # exit di SL (loss)
    CLOSED_LOCK = "CLOSED_LOCK"  # pullback ke TP1, profit terkunci diambil
    INVALIDATED = "INVALIDATED"  # watchlist batal (struktur rusak)


class Signal(Base):
    __tablename__ = "signals"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=_utcnow)
    symbol: Mapped[str] = mapped_column(String(40), index=True)
    exchange: Mapped[str] = mapped_column(String(20), default="binance")
    signal_type: Mapped[SignalType] = mapped_column(SAEnum(SignalType))
    score: Mapped[float] = mapped_column(Float)

    entry: Mapped[float] = mapped_column(Float)
    tp1: Mapped[float] = mapped_column(Float)
    tp2: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sl_atr: Mapped[float] = mapped_column(Float)
    sl_moderate: Mapped[float] = mapped_column(Float)
    sl_conservative: Mapped[float] = mapped_column(Float)
    rr: Mapped[float] = mapped_column(Float)  # risk:reward ke TP1

    regime: Mapped[str] = mapped_column(String(30), default="UNKNOWN")
    # JSON string snapshot analisis (indikator, pilar, smartmoney, dll)
    analysis_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pattern_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    opinion_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    position: Mapped[Optional["Position"]] = relationship(
        back_populates="signal", uselist=False
    )


class Position(Base):
    __tablename__ = "positions"

    id: Mapped[int] = mapped_column(primary_key=True)
    signal_id: Mapped[int] = mapped_column(ForeignKey("signals.id"), index=True)
    symbol: Mapped[str] = mapped_column(String(40), index=True)
    state: Mapped[PositionState] = mapped_column(
        SAEnum(PositionState), default=PositionState.OPEN, index=True
    )
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime, default=_utcnow, onupdate=_utcnow
    )

    entry: Mapped[float] = mapped_column(Float)
    tp1: Mapped[float] = mapped_column(Float)
    tp2: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    current_sl: Mapped[float] = mapped_column(Float)  # SL aktif (bisa naik)
    initial_sl: Mapped[float] = mapped_column(Float)

    peak_price: Mapped[float] = mapped_column(Float, default=0.0)
    peak_pct: Mapped[float] = mapped_column(Float, default=0.0)
    last_milestone_pct: Mapped[float] = mapped_column(Float, default=0.0)
    atr: Mapped[float] = mapped_column(Float, default=0.0)  # ATR entry utk trailing
    exit_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    realized_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    signal: Mapped["Signal"] = relationship(back_populates="position")
    audits: Mapped[list["AuditLog"]] = relationship(back_populates="position")

    @property
    def is_open(self) -> bool:
        return self.state in (
            PositionState.OPEN, PositionState.TP1_HIT, PositionState.LOCKED
        )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    position_id: Mapped[int] = mapped_column(
        ForeignKey("positions.id"), index=True
    )
    ts: Mapped[dt.datetime] = mapped_column(DateTime, default=_utcnow)
    price: Mapped[float] = mapped_column(Float)
    action: Mapped[str] = mapped_column(String(40))  # TP1_HIT, MILESTONE, LOCK...
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    position: Mapped["Position"] = relationship(back_populates="audits")


class Scan(Base):
    __tablename__ = "scans"

    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[dt.datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    regime: Mapped[str] = mapped_column(String(30), default="UNKNOWN")
    universe_count: Mapped[int] = mapped_column(Integer, default=0)
    analyzed_count: Mapped[int] = mapped_column(Integer, default=0)
    signal_count: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class BacktestRun(Base):
    __tablename__ = "backtest_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[dt.datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    symbol: Mapped[str] = mapped_column(String(40), index=True)
    timeframe: Mapped[str] = mapped_column(String(10))
    mode: Mapped[str] = mapped_column(String(20), default="single")  # single|walk
    n_trades: Mapped[int] = mapped_column(Integer, default=0)
    win_rate: Mapped[float] = mapped_column(Float, default=0.0)
    profit_factor: Mapped[float] = mapped_column(Float, default=0.0)
    expectancy: Mapped[float] = mapped_column(Float, default=0.0)
    max_drawdown: Mapped[float] = mapped_column(Float, default=0.0)
    total_return: Mapped[float] = mapped_column(Float, default=0.0)
    period_from: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    period_to: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    # JSON: metrik lengkap (outcome breakdown, per-regime, dll)
    metrics_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


# ── engine / session ───────────────────────────────────────────────
_engine = None
_Session = None


def get_engine():
    global _engine
    if _engine is None:
        kwargs = {}
        if settings.database_url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
        _engine = create_engine(settings.database_url, **kwargs)
    return _engine


def get_session_factory():
    global _Session
    if _Session is None:
        _Session = sessionmaker(bind=get_engine(), expire_on_commit=False)
    return _Session


def init_db() -> None:
    Base.metadata.create_all(get_engine())
    _auto_migrate()


def _auto_migrate() -> None:
    """
    Migrasi ringan & aman: tambah kolom yang hilang pada tabel lama via
    ALTER TABLE. create_all() tidak menambah kolom ke tabel yang sudah ada,
    jadi DB lama (sebelum kolom 'atr') perlu ini agar tidak error.
    """
    from sqlalchemy import inspect, text
    engine = get_engine()
    insp = inspect(engine)
    # kolom baru per tabel: {tabel: [(nama, definisi_sql_sqlite)]}
    wanted = {
        "positions": [("atr", "FLOAT DEFAULT 0.0")],
    }
    try:
        existing_tables = insp.get_table_names()
    except Exception:  # noqa: BLE001
        return
    with engine.begin() as conn:
        for table, cols in wanted.items():
            if table not in existing_tables:
                continue
            have = {c["name"] for c in insp.get_columns(table)}
            for name, ddl in cols:
                if name not in have:
                    conn.execute(text(
                        f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
