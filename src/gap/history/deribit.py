"""Past Deribit data: daily 08:00 UTC delivery prices, and one-minute
BTC-PERPETUAL bars to measure how much Bitcoin moved from 07:30 to 08:00."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import requests

from ..config import DERIBIT_API, DERIBIT_INDEX
from ..timeutil import expiry, to_ms, twap_start


def delivery_prices(start: date, end: date, session: requests.Session | None = None) -> pd.DataFrame:
    s = session or requests.Session()
    rows, offset = [], 0
    while True:
        r = s.get(f"{DERIBIT_API}/public/get_delivery_prices",
                  params={"index_name": DERIBIT_INDEX, "offset": offset, "count": 1000}, timeout=30)
        r.raise_for_status()
        result = r.json()["result"]
        batch = result.get("data", [])
        rows.extend(batch)
        offset += len(batch)
        oldest = pd.to_datetime(batch[-1]["date"]).date() if batch else start
        if not batch or offset >= result.get("records_total", 0) or oldest <= start:
            break
    df = pd.DataFrame(rows).rename(columns={"delivery_price": "deribit_delivery"})
    if df.empty:
        return pd.DataFrame(columns=["date", "deribit_delivery"])
    df["date"] = pd.to_datetime(df["date"]).dt.date
    df = df[(df["date"] >= start) & (df["date"] <= end)]
    return df[["date", "deribit_delivery"]].sort_values("date").reset_index(drop=True)


def minute_bars(day: date, instrument: str = "BTC-PERPETUAL",
                session: requests.Session | None = None) -> pd.DataFrame:
    s = session or requests.Session()
    r = s.get(f"{DERIBIT_API}/public/get_tradingview_chart_data",
              params={"instrument_name": instrument, "resolution": "1",
                      "start_timestamp": to_ms(twap_start(day)) - 60_000,
                      "end_timestamp": to_ms(expiry(day))}, timeout=30)
    r.raise_for_status()
    res = r.json()["result"]
    return pd.DataFrame({"ts": res.get("ticks", []), "close": res.get("close", [])})


def half_hour_moves(start: date, end: date, session: requests.Session | None = None) -> pd.DataFrame:
    """Bitcoin's move from 07:30 to 08:00 UTC each day, in dollars."""
    s = session or requests.Session()
    rows, day = [], start
    while day <= end:
        bars = minute_bars(day, session=s)
        if len(bars) >= 2:
            rows.append({"date": day, "move_730_800": float(bars["close"].iloc[-1] - bars["close"].iloc[0])})
        day += timedelta(days=1)
    return pd.DataFrame(rows, columns=["date", "move_730_800"])
