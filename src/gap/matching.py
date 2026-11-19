"""Matching Kalshi strikes to the Deribit strikes around them."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime

from .timeutil import UTC

_MONTHS = {m: i for i, m in enumerate(
    ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], start=1)}
_NAME = re.compile(r"^BTC(?P<usdc>_USDC)?-(?P<d>\d{1,2})(?P<m>[A-Z]{3})(?P<y>\d{2})-(?P<k>\d+(?:d\d+)?)-(?P<cp>[CP])$")


@dataclass(frozen=True)
class Option:
    name: str
    settle: str        # 'btc' or 'usdc'
    expiry: date
    strike: float
    kind: str          # 'C' or 'P'


def parse_deribit_name(name: str) -> Option:
    """'BTC-16OCT26-100000-C' or 'BTC_USDC-16OCT26-100000-C'."""
    m = _NAME.match(name)
    if not m:
        raise ValueError(f"not a BTC option name: {name}")
    day = date(2000 + int(m["y"]), _MONTHS[m["m"]], int(m["d"]))
    strike = float(m["k"].replace("d", "."))
    return Option(name, "usdc" if m["usdc"] else "btc", day, strike, m["cp"])


def kalshi_strike(market: dict) -> float:
    """The dollar level K in 'Bitcoin above K at 8am'.

    Kalshi's 'greater' contracts pay if the value is above floor_strike.
    For 'greater_or_equal' we shift by a cent so both read as 'above K'."""
    strike = market.get("floor_strike")
    if strike is None:
        m = re.search(r"-T(\d+(?:\.\d+)?)$", market.get("ticker", ""))
        if not m:
            raise ValueError(f"no strike for {market.get('ticker')}")
        strike = m.group(1)
    strike = float(strike)
    if market.get("strike_type") == "greater_or_equal":
        strike -= 0.01
    return strike


@dataclass(frozen=True)
class Legs:
    """Ceiling spread (a < b <= K) and floor spread (K <= a2 < b2)."""
    a: float
    b: float
    a2: float
    b2: float

    @property
    def ceiling_width(self) -> float:
        return self.b - self.a

    @property
    def floor_width(self) -> float:
        return self.b2 - self.a2


def bounding_legs(k: float, strikes: list[float], buffer: float = 0.0) -> Legs | None:
    """Nearest call spreads below and above K. With a settlement buffer the
    ceiling must end at least `buffer` below K and the floor start at least
    `buffer` above it, so the trade still pays when the two settlement
    prices disagree by up to `buffer` dollars."""
    s = sorted(set(strikes))
    below = [x for x in s if x <= k - buffer]
    above = [x for x in s if x >= k + buffer]
    if len(below) < 2 or len(above) < 2:
        return None
    return Legs(below[-2], below[-1], above[0], above[1])


def fair_candidates(k: float, strikes: list[float], singles: int = 2) -> list[tuple[float, float]]:
    """Strike pairs for the fair value, best first: the two either side of K,
    then the two just below, then the two just above, then single strikes
    (a flat smile) nearest K first. Near 8am a call more than a few hundred
    dollars out of the money often has no bid, so the panel falls back down
    this list second by second."""
    s = sorted(set(strikes))
    lo = [x for x in s if x <= k]
    hi = [x for x in s if x > k]
    pairs = []
    if lo and hi:
        pairs.append((lo[-1], hi[0]))
    if len(lo) >= 2:
        pairs.append((lo[-2], lo[-1]))
    if len(hi) >= 2:
        pairs.append((hi[0], hi[1]))
    for x in sorted(s, key=lambda x: abs(x - k))[:singles]:
        pairs.append((x, x))
    return pairs


def close_time(market: dict) -> datetime:
    return datetime.fromisoformat(market["close_time"].replace("Z", "+00:00")).astimezone(UTC)
