"""
Pengirim Telegram. Mendukung DRY_RUN (cetak ke log, tidak benar2 kirim).

Memakai python-telegram-bot (async Bot). Disediakan wrapper sinkron sederhana
agar mudah dipanggil dari scheduler/job sinkron.
"""
from __future__ import annotations

import asyncio
from typing import Optional

from loguru import logger

from config import settings

_bot = None


def _get_bot():
    global _bot
    if _bot is None:
        if not settings.telegram_bot_token:
            return None
        from telegram import Bot
        _bot = Bot(token=settings.telegram_bot_token)
    return _bot


async def _send_async(text: str, chat_id: Optional[str] = None) -> bool:
    bot = _get_bot()
    if bot is None:
        logger.warning("TELEGRAM_BOT_TOKEN kosong — tidak bisa kirim")
        return False
    cid = chat_id or settings.telegram_chat_id
    if not cid:
        logger.warning("TELEGRAM_CHAT_ID kosong — tidak bisa kirim")
        return False
    try:
        await bot.send_message(
            chat_id=cid, text=text, parse_mode="HTML",
            disable_web_page_preview=True,
        )
        return True
    except Exception as e:  # noqa: BLE001
        logger.error(f"Gagal kirim Telegram: {e}")
        return False


def send_message(text: str, chat_id: Optional[str] = None) -> bool:
    """Kirim pesan (sinkron). Hormati DRY_RUN."""
    if settings.dry_run:
        logger.info("[DRY_RUN] pesan Telegram:\n" + text)
        return True
    try:
        return asyncio.run(_send_async(text, chat_id))
    except RuntimeError:
        # bila sudah ada event loop berjalan
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(_send_async(text, chat_id))
        finally:
            loop.close()
