import pytest

from gap.basis import buffer_summary, settlement_differences, shrinking_buffer
from synth import settlement_history


def test_buffer_covers_95_percent_of_days():
    k, d, m = settlement_history()
    s = buffer_summary(settlement_differences(k, d, m))
    assert s["days"] == 213
    assert s["share_over_buffer"] == pytest.approx(0.05, abs=0.02)
    assert s["buffer_usd"] % 10 == 0


def test_gap_is_about_half_the_last_half_hour_move():
    k, d, m = settlement_history()
    s = buffer_summary(settlement_differences(k, d, m))
    assert s["diff_per_dollar_of_move"] == pytest.approx(0.5, abs=0.05)
    assert s["calm_day_median_abs_diff"] < 60


def test_shrinking_buffer():
    assert shrinking_buffer(330, 0) == 330
    assert shrinking_buffer(330, 1) == 0
    assert 0 < shrinking_buffer(330, 0.5) < 330
