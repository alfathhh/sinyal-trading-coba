"""Test Fibonacci levels (retracement + extension + golden pocket) — murni."""
from src.analysis.levels_sr import fib_levels, in_golden_pocket, fib_extension


def test_fib_levels_basic():
    # leg uptrend: low=100, high=200, diff=100
    fib = fib_levels(100.0, 200.0)
    assert fib is not None
    # retracement turun dari high
    assert abs(fib["retr"][0.5] - 150.0) < 1e-6
    assert abs(fib["retr"][0.618] - 138.2) < 1e-6
    assert abs(fib["retr"][0.382] - 161.8) < 1e-6
    # semua retracement berada di antara low & high
    for r, lvl in fib["retr"].items():
        assert 100.0 <= lvl <= 200.0


def test_fib_extension_above_high():
    fib = fib_levels(100.0, 200.0)
    # extension proyeksi DI ATAS swing high
    assert abs(fib["ext"][1.618] - 261.8) < 1e-6
    assert abs(fib["ext"][1.272] - 227.2) < 1e-6
    for r, lvl in fib["ext"].items():
        assert lvl > 200.0


def test_golden_pocket_range():
    fib = fib_levels(100.0, 200.0)
    lo, hi = fib["golden_pocket"]
    # lo = 0.618 (lebih rendah), hi = 0.5 (lebih tinggi)
    assert abs(lo - 138.2) < 1e-6
    assert abs(hi - 150.0) < 1e-6
    assert lo < hi


def test_guard_invalid_leg():
    # high <= low -> None (leg tidak valid, jangan paksa)
    assert fib_levels(200.0, 100.0) is None
    assert fib_levels(150.0, 150.0) is None
    assert fib_levels(None, 200.0) is None
    assert fib_levels(100.0, None) is None


def test_in_golden_pocket():
    # golden pocket 100->200 = [138.2, 150.0]
    assert in_golden_pocket(145.0, 100.0, 200.0) is True
    assert in_golden_pocket(160.0, 100.0, 200.0) is False  # retracement dangkal
    assert in_golden_pocket(130.0, 100.0, 200.0) is False  # terlalu dalam
    # leg invalid -> selalu False
    assert in_golden_pocket(145.0, 200.0, 100.0) is False


def test_in_golden_pocket_tolerance():
    # tepat di tepi bawah (138.2); dengan tol 1% harus lolos sedikit di bawah
    assert in_golden_pocket(137.0, 100.0, 200.0, tol=0.01) is True
    assert in_golden_pocket(137.0, 100.0, 200.0, tol=0.0) is False


def test_fib_extension_backward_compat():
    # fungsi lama tetap berfungsi untuk TP2
    assert abs(fib_extension(100.0, 200.0) - 261.8) < 1e-6
    assert abs(fib_extension(100.0, 200.0, ratio=1.272) - 227.2) < 1e-6
    assert fib_extension(200.0, 100.0) is None
