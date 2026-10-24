from datetime import date

import pytest

from gap.matching import bounding_legs, kalshi_strike, parse_deribit_name

STRIKES = [98_000.0, 99_000.0, 100_000.0, 101_000.0, 102_000.0]


def test_parse_both_option_families():
    o = parse_deribit_name("BTC-16OCT26-100000-C")
    assert (o.settle, o.expiry, o.strike, o.kind) == ("btc", date(2026, 10, 16), 100_000, "C")
    u = parse_deribit_name("BTC_USDC-3NOV26-98500-C")
    assert (u.settle, u.expiry, u.strike) == ("usdc", date(2026, 11, 3), 98_500)
    with pytest.raises(ValueError):
        parse_deribit_name("BTC-PERPETUAL")


def test_kalshi_strike_from_fields_or_ticker():
    assert kalshi_strike({"floor_strike": 100_250, "strike_type": "greater"}) == 100_250
    assert kalshi_strike({"ticker": "KXBTCD-26OCT1604-T100249.99"}) == pytest.approx(100_249.99)


def test_ceiling_below_and_floor_above():
    legs = bounding_legs(100_400, STRIKES)
    assert (legs.a, legs.b) == (99_000, 100_000)
    assert (legs.a2, legs.b2) == (101_000, 102_000)
    assert legs.ceiling_width == legs.floor_width == 1_000
