"""
Utilitas bersama: setup logging (UTF-8 aman di Windows) & helper kecil.
"""
from __future__ import annotations

import sys
import io

from loguru import logger

from config import settings


def _force_utf8_stdout() -> None:
    """Windows console default cp1252 -> tidak bisa cetak emoji. Paksa UTF-8."""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is None:
            continue
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # py3.7+
        except (AttributeError, ValueError):
            try:
                wrapped = io.TextIOWrapper(stream.buffer, encoding="utf-8",
                                           errors="replace")
                setattr(sys, stream_name, wrapped)
            except Exception:  # noqa: BLE001
                pass


_configured = False


def setup_logging() -> None:
    global _configured
    if _configured:
        return
    _force_utf8_stdout()
    logger.remove()
    logger.add(
        sys.stderr,
        level=settings.log_level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
               "<level>{level: <8}</level> | "
               "<cyan>{name}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
        colorize=True,
    )
    logger.add(
        "logs/bot_{time:YYYY-MM-DD}.log",
        level=settings.log_level,
        rotation="00:00",
        retention="14 days",
        encoding="utf-8",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{line} - {message}",
    )
    _configured = True


def pct(a: float, b: float) -> float:
    """Persen perubahan dari a ke b."""
    if a == 0:
        return 0.0
    return (b - a) / a * 100.0
