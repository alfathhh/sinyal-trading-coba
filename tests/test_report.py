"""Test pelaporan backtest (verdict & penyimpanan) — tanpa jaringan."""
import os
import tempfile

from src.ml import report


def test_verdict_small_sample():
    assert "SAMPEL KECIL" in report._verdict({"n": 5, "profit_factor": 3, "expectancy": 2})


def test_verdict_layak():
    assert "LAYAK" in report._verdict({"n": 50, "profit_factor": 1.8, "expectancy": 1.2})


def test_verdict_tidak_layak():
    v = report._verdict({"n": 40, "profit_factor": 0.5, "expectancy": -1.0})
    assert "TIDAK LAYAK" in v


def test_verdict_marginal():
    v = report._verdict({"n": 30, "profit_factor": 1.1, "expectancy": 0.2})
    assert "MARGINAL" in v


def test_save_report_writes_json_and_csv(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "REPORT_DIR", str(tmp_path))
    monkeypatch.setattr(report, "SUMMARY_CSV", str(tmp_path / "summary.csv"))
    # cegah tulis DB di test
    monkeypatch.setattr("src.db.repo.save_backtest", lambda *a, **k: 1, raising=False)
    monkeypatch.setattr("src.db.repo.ensure_db", lambda *a, **k: None, raising=False)

    m = {"symbol": "BTC/USDT", "timeframe": "4h", "n": 25, "win_rate": 60,
         "profit_factor": 1.8, "expectancy": 1.0, "total_return": 15,
         "max_drawdown": -8, "period_from": "2024", "period_to": "2026",
         "outcomes": {}, "by_regime": {}}
    paths = report.save_report(m, mode="single")
    assert os.path.exists(paths["json"])
    assert os.path.exists(paths["csv"])
