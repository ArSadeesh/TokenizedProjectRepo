"""Call-spread bounds per $1 of payout, and Deribit's fair value at exactly K.

Buying a call at a and selling one at b, divided by (b - a), pays 0 below a,
1 above b and rises in a straight line in between. If b <= K this spread pays
at least as much as Kalshi's "above K" in every outcome, so its price is a
ceiling on Kalshi's. If a >= K it never pays more, so its price is a floor
(Breeden and Litzenberger 1978)."""

from __future__ import annotations

import math

import numpy as np
from scipy.optimize import brentq
from scipy.stats import norm

SECONDS_PER_YEAR = 365 * 24 * 3600


def spread_per_dollar(price_low_usd, price_high_usd, low: float, high: float):
    """Price of the (low, high) call spread per $1 of maximum payout."""
    return (np.asarray(price_low_usd) - np.asarray(price_high_usd)) / (high - low)


def spread_payoff(s, low: float, high: float):
    """Payoff at expiry per $1, for checking the bounds."""
    return np.clip((np.asarray(s, dtype=float) - low) / (high - low), 0.0, 1.0)


def years(seconds: float) -> float:
    return max(seconds, 1e-9) / SECONDS_PER_YEAR


def bs_call(s: float, k: float, t: float, vol: float) -> float:
    """Undiscounted Black-Scholes call in dollars (rates do not matter over an hour)."""
    if t <= 0 or vol <= 0:
        return max(s - k, 0.0)
    sd = vol * math.sqrt(t)
    d1 = (math.log(s / k) + 0.5 * sd * sd) / sd
    return s * norm.cdf(d1) - k * norm.cdf(d1 - sd)


def implied_vol(price: float, s: float, k: float, t: float) -> float:
    intrinsic = max(s - k, 0.0)
    if not np.isfinite(price) or price <= intrinsic + 1e-9 or price >= s:
        return float("nan")
    try:
        return brentq(lambda v: bs_call(s, k, t, v) - price, 1e-4, 10.0, xtol=1e-8)
    except ValueError:
        return float("nan")


def digital(s: float, k: float, t: float, vol: float, dvol_dk: float = 0.0) -> float:
    """P(S_T > K) implied by a smile: N(d2) minus vega times the skew."""
    sd = vol * math.sqrt(t)
    d1 = (math.log(s / k) + 0.5 * sd * sd) / sd
    vega = s * norm.pdf(d1) * math.sqrt(t)
    return float(np.clip(norm.cdf(d1 - sd) - vega * dvol_dk, 0.0, 1.0))


def fair_value(s: float, k: float, t: float, k1: float, c1: float, k2: float, c2: float) -> float:
    """Deribit's price for 'above K', using the calls at k1 <= K < k2.
    Implied volatility is interpolated in strike, and its slope is the skew
    term. Returns a probability (multiply by 100 for cents)."""
    v1, v2 = implied_vol(c1, s, k1, t), implied_vol(c2, s, k2, t)
    if not (np.isfinite(v1) and np.isfinite(v2)):
        return float("nan")
    slope = (v2 - v1) / (k2 - k1)
    vol = v1 + slope * (k - k1)
    if vol <= 0:
        return float("nan")
    return digital(s, k, t, vol, slope)
