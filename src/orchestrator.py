"""
Orchestrator — menjalankan satu siklus SCAN penuh.

Alur:
  1. deteksi regime sekali (dipakai semua coin)
  2. jika regime tidak mengizinkan sinyal baru -> kirim no-trade report & selesai
  3. bangun universe (coin likuid)
  4. analisis tiap coin -> kumpulkan kandidat (skor >= ambang)
  5. urutkan skor desc, terapkan filter portofolio (cooldown/cap/korelasi)
  6. enrich top kandidat dengan LLM (pattern + opinion)
  7. simpan ke DB + kirim Telegram

Juga menyediakan run_tracking() & run_regime_check() untuk scheduler.
"""
from __future__ import annotations

from typing import List

from loguru import logger

from config import settings
from src.db import repo
from src.data.universe import build_universe
from src.data.ohlcv import clear_cache
from src.analysis.regime import detect_regime
from src.signals.generator import analyze_symbol
from src.signals import portfolio
from src.analysis.llm.router import get_router
from src.notify import telegram
from src.notify.formatter import format_signal, format_no_trade
from src.tracking.tracker import audit_positions


def run_scan(max_coins: int | None = None) -> dict:
    repo.ensure_db()
    regime = detect_regime()
    logger.info(f"[scan] regime={regime.state} allow={regime.allow_new_signals}")

    universe = build_universe(limit=max_coins)
    universe_count = len(universe)

    # ── regime gate ──
    danger_override = False
    if not regime.allow_new_signals:
        if settings.override_regime_gate:
            # tetap lanjut TAPI mode bahaya: warning + batasi jumlah sinyal
            danger_override = True
            logger.warning(
                f"[scan] regime {regime.state} TIDAK aman, tapi OVERRIDE aktif "
                f"— lanjut dengan warning (maks {settings.override_max_signals} sinyal)"
            )
        else:
            telegram.send_message(format_no_trade(regime, universe_count, 0))
            repo.record_scan(regime.state, universe_count, 0, 0,
                             note="no-trade (regime gate)")
            clear_cache()  # lepas memori OHLCV (penting untuk VPS RAM kecil)
            return {"regime": regime.state, "signals": 0, "analyzed": 0,
                    "universe": universe_count}

    # ── analisis tiap coin (paralel, I/O-bound) ──
    candidates: List[dict] = []
    analyzed = 0
    workers = max(1, settings.scan_workers)

    def _analyze_one(row: dict) -> dict | None:
        try:
            return analyze_symbol(row["symbol"], regime, base=row["base"])
        except Exception as e:  # noqa: BLE001
            logger.warning(f"analyze {row['symbol']} error: {e}")
            return None

    if workers == 1:
        for row in universe:
            analyzed += 1
            res = _analyze_one(row)
            if res:
                res["danger_override"] = danger_override
                candidates.append(res)
    else:
        from concurrent.futures import ThreadPoolExecutor, as_completed
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futures = {ex.submit(_analyze_one, row): row for row in universe}
            for fut in as_completed(futures):
                analyzed += 1
                res = fut.result()
                if res:
                    res["danger_override"] = danger_override
                    candidates.append(res)

    candidates.sort(key=lambda c: c["score"], reverse=True)
    logger.info(f"[scan] {len(candidates)} kandidat dari {analyzed} dianalisis")

    # ── filter portofolio ──
    selected = portfolio.filter_candidates(candidates)
    # saat mode bahaya, batasi jumlah sinyal lebih ketat
    if danger_override:
        selected = selected[:settings.override_max_signals]

    # ── enrich LLM hanya untuk yang terpilih (top kandidat) ──
    router = get_router()
    router.reset_budget()

    sent = 0
    for res in selected:
        try:
            res = router.enrich(res)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"LLM enrich {res['symbol']} gagal: {e}")

        lv = res["levels"]
        data = {
            "symbol": res["symbol"], "exchange": settings.primary_exchange,
            "signal_type": res["signal_type"], "score": res["score"],
            "entry": lv.entry, "tp1": lv.tp1, "tp2": lv.tp2,
            "sl_atr": lv.sl_atr, "sl_moderate": lv.sl_moderate,
            "sl_conservative": lv.sl_conservative, "rr": lv.rr,
            "regime": regime.state,
            "atr": res["indicators"].get("atr", 0.0),
        }
        analysis_snapshot = {
            "pillars": res["score_detail"].pillars.as_dict(),
            "gates": res["score_detail"].gates,
            "volume": res["volume"].get("note"),
            "smart_money": res["smart_money"].get("status"),
        }
        try:
            repo.create_signal(data, analysis=analysis_snapshot,
                               pattern=res.get("pattern_text"),
                               opinion=res.get("opinion_text"))
        except Exception as e:  # noqa: BLE001
            logger.error(f"simpan sinyal {res['symbol']} gagal: {e}")
            continue
        telegram.send_message(format_signal(res))
        sent += 1

    note = "danger-override (regime tidak aman)" if danger_override else None
    repo.record_scan(regime.state, universe_count, analyzed, sent, note=note)
    clear_cache()  # lepas memori OHLCV (penting untuk VPS RAM kecil)
    logger.info(f"[scan] selesai: {sent} sinyal terkirim"
                + (" [MODE BAHAYA]" if danger_override else ""))
    return {"regime": regime.state, "signals": sent, "analyzed": analyzed,
            "universe": universe_count, "danger_override": danger_override}


def run_tracking() -> int:
    repo.ensure_db()
    # cek structure break untuk pengetatan
    regime = detect_regime()
    n = audit_positions(tighten=regime.structure_break)
    logger.info(f"[tracking] {n} event diproses (tighten={regime.structure_break})")
    return n


def run_regime_check() -> dict:
    regime = detect_regime()
    logger.info(f"[regime] {regime.state} — {regime.note}")
    return regime.to_dict()
