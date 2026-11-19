from datetime import date

import pytest

from gap.matching import bounding_legs, fair_candidates, kalshi_strike, parse_deribit_name
from gap.recorders.kalshi import markets_for_day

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


def test_buffer_pushes_the_legs_out():
    legs = bounding_legs(100_200, STRIKES, buffer=330)
    assert legs.b <= 100_200 - 330 and legs.a2 >= 100_200 + 330
    assert bounding_legs(100_200, STRIKES, buffer=1_500) is None


def test_fair_candidates_prefer_the_straddle():
    c = fair_candidates(100_400, STRIKES)
    assert c[0] == (100_000, 101_000)
    assert (99_000, 100_000) in c and (100_000, 100_000) in c


def test_markets_matched_by_close_time_not_ticker_hour():
    # 08:00 UTC is 04 in the ticker before November 1 and 03 after.
    markets = [
        {"ticker": "KXBTCD-26OCT3004-T100000", "close_time": "2026-10-30T08:00:00Z"},
        {"ticker": "KXBTCD-26NOV0203-T100000", "close_time": "2026-11-02T08:00:00Z"},
        {"ticker": "KXBTCD-26NOV0204-T100000", "close_time": "2026-11-02T09:00:00Z"},
    ]
    assert [m["ticker"] for m in markets_for_day(markets, date(2026, 11, 2))] == ["KXBTCD-26NOV0203-T100000"]
    assert len(markets_for_day(markets, date(2026, 10, 30))) == 1
