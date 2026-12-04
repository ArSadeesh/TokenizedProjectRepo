"""Fees and the cost of money tied up until 8am."""

from __future__ import annotations

import math

from .config import DEFAULT_COSTS, CostParams

SECONDS_PER_YEAR = 365 * 24 * 3600


def kalshi_fee(price: float, contracts: float, rate: float = DEFAULT_COSTS.kalshi_taker_rate) -> float:
    """Taker fee in dollars for one order: rate x C x P x (1 - P), rounded up
    to the next cent (Kalshi fee schedule, July 2026)."""
    if contracts <= 0:
        return 0.0
    raw = rate * contracts * price * (1 - price)
    return math.ceil(raw * 100 - 1e-9) / 100


def deribit_option_fee(price_usd: float, amount_btc: float, index: float,
                       costs: CostParams = DEFAULT_COSTS) -> float:
    """Per option leg, in dollars: the smaller of 0.0003 BTC per BTC and
    12.5% of the option's price. Same rule for BTC- and USDC-settled options."""
    per_btc = min(costs.deribit_rate_btc * index, costs.deribit_cap * price_usd)
    return per_btc * amount_btc


def spread_fee(price_long_usd: float, price_short_usd: float, amount_btc: float, index: float,
               costs: CostParams = DEFAULT_COSTS) -> float:
    """Both legs of a call spread. Deribit's combo orders waive the cheaper leg."""
    f1 = deribit_option_fee(price_long_usd, amount_btc, index, costs)
    f2 = deribit_option_fee(price_short_usd, amount_btc, index, costs)
    return max(f1, f2) if costs.deribit_combo_discount else f1 + f2


def funding_cost(capital_usd: float, seconds: float, costs: CostParams = DEFAULT_COSTS) -> float:
    return capital_usd * costs.annual_rate * max(seconds, 0) / SECONDS_PER_YEAR
