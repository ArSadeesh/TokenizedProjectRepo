import pytest

from gap.config import CostParams
from gap.fees import deribit_option_fee, funding_cost, kalshi_fee, spread_fee


def test_kalshi_fee_examples():
    assert kalshi_fee(0.50, 100) == pytest.approx(1.75)
    assert kalshi_fee(0.50, 1) == pytest.approx(0.02)     # 1.75 cents rounds up
    assert kalshi_fee(0.03, 100) == pytest.approx(0.21)   # 0.2037 rounds up
    assert kalshi_fee(0.50, 0) == 0


def test_deribit_fee_is_capped_for_cheap_options():
    # 0.0003 BTC at $100k is $30 per BTC, but 12.5% of a $40 option is $5.
    assert deribit_option_fee(40.0, 0.1, 100_000) == pytest.approx(0.5)
    assert deribit_option_fee(1_000.0, 0.1, 100_000) == pytest.approx(3.0)


def test_combo_waives_the_cheaper_leg():
    plain = spread_fee(1_000.0, 40.0, 0.1, 100_000)
    combo = spread_fee(1_000.0, 40.0, 0.1, 100_000, CostParams(deribit_combo_discount=True))
    assert plain == pytest.approx(3.5)
    assert combo == pytest.approx(3.0)


def test_funding_cost():
    assert funding_cost(1_000.0, 365 * 24 * 3600) == pytest.approx(40.0)
    assert funding_cost(1_000.0, -5) == 0
