import numpy as np
import pytest

from gap.bounds import bs_call, digital, fair_value, implied_vol, spread_payoff, spread_per_dollar, years
from gap.panel import fair_value_vec, implied_vol_vec


def test_spread_pays_zero_to_one():
    assert spread_payoff(99_000, 100_000, 101_000) == 0
    assert spread_payoff(100_500, 100_000, 101_000) == pytest.approx(0.5)
    assert spread_payoff(102_000, 100_000, 101_000) == 1
    assert spread_per_dollar(900.0, 400.0, 100_000, 101_000) == pytest.approx(0.5)


def test_implied_vol_round_trip_scalar_and_vector():
    s, t = 100_000.0, years(1800)
    for k, v in ((99_000, 0.4), (100_000, 0.5), (101_000, 0.6)):
        c = bs_call(s, k, t, v)
        assert implied_vol(c, s, k, t) == pytest.approx(v, abs=1e-6)
        assert implied_vol_vec(np.array([c]), s, k, t)[0] == pytest.approx(v, abs=1e-6)


def test_digital_matches_a_tight_call_spread():
    s, t = 100_000.0, years(3600)
    vol = lambda k: 0.45 + 2e-5 * (k - s) / 1000  # noqa: E731
    k, h = 100_500.0, 1.0
    spread = (bs_call(s, k - h, t, vol(k - h)) - bs_call(s, k + h, t, vol(k + h))) / (2 * h)
    assert digital(s, k, t, vol(k), 2e-8) == pytest.approx(spread, abs=1e-4)


def test_vector_fair_value_matches_scalar():
    s, t = 100_000.0, years(2400)
    c1, c2 = bs_call(s, 100_000, t, 0.50), bs_call(s, 101_000, t, 0.55)
    a = fair_value(s, 100_400, t, 100_000, c1, 101_000, c2)
    b = fair_value_vec(np.array([s]), 100_400, t, 100_000, np.array([c1]), 101_000, np.array([c2]))[0]
    assert a == pytest.approx(b, abs=1e-6)
    assert 0 < a < 1
