"""
Entrypoint Crypto Spot Signal Bot.

Mode:
  python -m src.main run          -> jalankan scheduler 24/7 (scan 4x/hari,
                                     tracking 10m, regime 30m)
  python -m src.main scan         -> satu kali scan (uji)
  python -m src.main track        -> satu kali audit posisi
  python -m src.main regime       -> cek regime sekarang
  python -m src.main test-telegram-> kirim pesan uji ke Telegram

Hormati DRY_RUN di .env (default true) — saat true, pesan dicetak ke log,
tidak benar2 dikirim ke Telegram.
"""
from __future__ import annotations

import argparse
import sys

from loguru import logger

from config import settings
from src.util import setup_logging


def _start_scheduler() -> None:
    from apscheduler.schedulers.blocking import BlockingScheduler
    from apscheduler.triggers.cron import CronTrigger
    from apscheduler.triggers.interval import IntervalTrigger
    from src.orchestrator import run_scan, run_tracking, run_regime_check

    sched = BlockingScheduler(timezone=settings.timezone)

    # Scan 4x/hari pada jam yang dikonfigurasi (mis. 7,13,19,1 WIB)
    for hour in settings.scan_hours_list:
        sched.add_job(
            run_scan,
            CronTrigger(hour=hour, minute=0, second=settings.scan_buffer_seconds,
                        timezone=settings.timezone),
            id=f"scan_{hour}", misfire_grace_time=300, coalesce=True,
        )

    # Tracking tiap N menit
    sched.add_job(
        run_tracking,
        IntervalTrigger(minutes=settings.tracking_interval_minutes),
        id="tracking", misfire_grace_time=120, coalesce=True,
    )

    # Regime tiap N menit
    sched.add_job(
        run_regime_check,
        IntervalTrigger(minutes=settings.regime_interval_minutes),
        id="regime", misfire_grace_time=120, coalesce=True,
    )

    logger.info(
        f"Scheduler start | scan jam {settings.scan_hours_list} {settings.timezone} "
        f"| tracking {settings.tracking_interval_minutes}m "
        f"| regime {settings.regime_interval_minutes}m "
        f"| DRY_RUN={settings.dry_run}"
    )
    try:
        sched.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler dihentikan.")


def main() -> None:
    setup_logging()
    ap = argparse.ArgumentParser(description="Crypto Spot Signal Bot")
    ap.add_argument("command",
                    choices=["run", "scan", "track", "regime", "test-telegram",
                             "trackrecord", "demo-signal"],
                    help="aksi yang dijalankan")
    ap.add_argument("--max-coins", type=int, default=None,
                    help="batasi jumlah coin (uji cepat)")
    args = ap.parse_args()

    if args.command == "run":
        _start_scheduler()
    elif args.command == "scan":
        from src.orchestrator import run_scan
        result = run_scan(max_coins=args.max_coins)
        logger.info(f"Hasil scan: {result}")
    elif args.command == "track":
        from src.orchestrator import run_tracking
        run_tracking()
    elif args.command == "regime":
        from src.orchestrator import run_regime_check
        run_regime_check()
    elif args.command == "test-telegram":
        from src.notify import telegram
        ok = telegram.send_message("✅ <b>Test</b> — Crypto Spot Signal Bot terhubung.")
        logger.info(f"test-telegram: {'OK' if ok else 'GAGAL'}")
    elif args.command == "trackrecord":
        from src.ml.trackrecord import print_trackrecord
        print_trackrecord()
    elif args.command == "demo-signal":
        from src.notify.demo import send_demo
        send_demo()


if __name__ == "__main__":
    main()
