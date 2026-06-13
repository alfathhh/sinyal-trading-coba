"""Test portfolio filter (cooldown / cap / korelasi) — mock repo & korelasi."""
import src.signals.portfolio as pf


def _cand(symbol, score, signal_type="BUY"):
    return {"symbol": symbol, "score": score, "signal_type": signal_type,
            "df_macro": None}


def test_cooldown_skips_symbol(monkeypatch):
    monkeypatch.setattr(pf.repo, "count_open_positions", lambda: 0)
    monkeypatch.setattr(pf, "is_redundant", lambda df, others: False)
    monkeypatch.setattr(pf.repo, "recent_signal_exists",
                        lambda sym, hours: sym == "AAA/USDT")
    out = pf.filter_candidates([_cand("AAA/USDT", 90), _cand("BBB/USDT", 80)])
    syms = [c["symbol"] for c in out]
    assert "AAA/USDT" not in syms
    assert "BBB/USDT" in syms


def test_cap_limits_buy(monkeypatch):
    # 6 posisi terbuka, max 8 -> hanya 2 BUY baru boleh
    monkeypatch.setattr(pf.repo, "count_open_positions", lambda: 6)
    monkeypatch.setattr(pf.settings, "max_open_signals", 8)
    monkeypatch.setattr(pf, "is_redundant", lambda df, others: False)
    monkeypatch.setattr(pf.repo, "recent_signal_exists", lambda sym, hours: False)
    cands = [_cand(f"C{i}/USDT", 90 - i) for i in range(5)]
    out = pf.filter_candidates(cands)
    assert len(out) == 2


def test_correlation_skip(monkeypatch):
    monkeypatch.setattr(pf.repo, "count_open_positions", lambda: 0)
    monkeypatch.setattr(pf.repo, "recent_signal_exists", lambda sym, hours: False)
    # tandai redundant jika sudah ada minimal 1 terpilih
    monkeypatch.setattr(pf, "is_redundant", lambda df, others: len(others) >= 1)
    cands = [dict(symbol=f"D{i}/USDT", score=90 - i, signal_type="BUY",
                  df_macro=object()) for i in range(3)]
    out = pf.filter_candidates(cands)
    assert len(out) == 1  # sisanya dianggap redundan
