from datetime import date, datetime, timezone

from gap.timeutil import expiry, from_ms, parse_iso, seconds_to_expiry, to_ms, twap_start, window


def test_expiry_is_8am_utc_on_both_sides_of_the_clock_change():
    for d in (date(2026, 10, 30), date(2026, 11, 2)):
        assert expiry(d) == datetime(d.year, d.month, d.day, 8, tzinfo=timezone.utc)


def test_window_and_twap():
    start, end = window(date(2026, 10, 16))
    assert (end - start).total_seconds() == 3600
    assert (end - twap_start(date(2026, 10, 16))).total_seconds() == 1800


def test_ms_round_trip():
    t = parse_iso("2026-10-16T07:15:00Z")
    assert from_ms(to_ms(t)) == t
    assert seconds_to_expiry(t) == 45 * 60
