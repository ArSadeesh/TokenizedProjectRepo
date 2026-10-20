"""Past Kalshi data: settlement values of the 08:00 UTC contracts and trades."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import requests

from ..config import KALSHI_API, KALSHI_SERIES
from ..timeutil import expiry, parse_iso, to_ms


def _paged(session: requests.Session, url: str, params: dict, key: str) -> list[dict]:
    rows, cursor = [], None
    while True:
        if cursor:
            params["cursor"] = cursor
        r = session.get(url, params=params, timeout=30)
        r.raise_for_status()
        body = r.json()
        rows.extend(body.get(key, []))
        cursor = body.get("cursor")
        if not cursor:
            return rows


def settled_markets(start: date, end: date, session: requests.Session | None = None) -> list[dict]:
    s = session or requests.Session()
    params = {"series_ticker": KALSHI_SERIES, "status": "settled", "limit": 1000,
              "min_close_ts": to_ms(expiry(start)) // 1000 - 60,
              "max_close_ts": to_ms(expiry(end)) // 1000 + 60}
    return _paged(s, f"{KALSHI_API}/markets", params, "markets")


def settlement_values(markets: list[dict]) -> pd.DataFrame:
    """One row per day: the BRTI value Kalshi settled the 08:00 UTC contracts on.
    Every strike that day shares the same value, so we keep the first."""
    rows = []
    for m in markets:
        close, value = m.get("close_time"), m.get("expiration_value")
        if not close or value in (None, ""):
            continue
        ts = parse_iso(close)
        if ts != expiry(ts.date()):
            continue
        rows.append({"date": ts.date(), "kalshi_value": float(value)})
    df = pd.DataFrame(rows, columns=["date", "kalshi_value"])
    return df.drop_duplicates("date").sort_values("date").reset_index(drop=True)


def trades(ticker: str, day: date, session: requests.Session | None = None) -> pd.DataFrame:
    s = session or requests.Session()
    end = expiry(day)
    params = {"ticker": ticker, "limit": 1000,
              "min_ts": to_ms(end - timedelta(hours=1)) // 1000, "max_ts": to_ms(end) // 1000}
    return pd.DataFrame(_paged(s, f"{KALSHI_API}/markets/trades", params, "trades"))
