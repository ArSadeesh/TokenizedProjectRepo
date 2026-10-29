"""Kalshi recorder: finds the KXBTCD markets that close at 08:00 UTC and saves
every orderbook_delta and trade message for them until the close."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import date, datetime

import requests
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from ..config import KALSHI_API, KALSHI_SERIES, KALSHI_WS, KALSHI_WS_PATH
from ..timeutil import UTC, expiry, now_ms, parse_iso, to_ms
from .kalshi_auth import auth_headers
from .writer import JsonlWriter

log = logging.getLogger(__name__)


def list_markets(day: date, status: str | None = None, session: requests.Session | None = None) -> list[dict]:
    """All KXBTCD markets closing within a minute of 08:00 UTC on `day`."""
    s = session or requests.Session()
    close_s = to_ms(expiry(day)) // 1000
    params = {"series_ticker": KALSHI_SERIES, "limit": 1000,
              "min_close_ts": close_s - 60, "max_close_ts": close_s + 60}
    if status:
        params["status"] = status
    markets, cursor = [], None
    while True:
        if cursor:
            params["cursor"] = cursor
        r = s.get(f"{KALSHI_API}/markets", params=params, timeout=20)
        r.raise_for_status()
        body = r.json()
        markets.extend(body.get("markets", []))
        cursor = body.get("cursor")
        if not cursor:
            break
    return markets


def markets_for_day(markets: list[dict], day: date) -> list[dict]:
    """Keep the contracts whose close time is exactly 08:00 UTC.

    We match on the UTC close time, not the hour in the ticker, because the
    ticker uses Eastern time: the same contract is '04' before November 1
    and '03' after."""
    target = expiry(day)
    out = []
    for m in markets:
        close = m.get("close_time")
        if close and parse_iso(close) == target:
            out.append(m)
    return sorted(out, key=lambda m: m.get("floor_strike") or 0)


async def record(tickers: list[str], end: datetime, writer: JsonlWriter, key_id: str, key,
                 url: str = KALSHI_WS) -> None:
    """Stream until `end`, reconnecting with backoff if the socket drops.
    Kalshi sends a fresh snapshot after every subscribe, so a reconnect
    simply restarts the book."""
    end_ms = to_ms(end.astimezone(UTC))
    backoff = 1.0
    msg_id = 1
    while now_ms() < end_ms:
        try:
            headers = auth_headers(key_id, key, "GET", KALSHI_WS_PATH)
            async with connect(url, additional_headers=headers, ping_interval=10, max_size=2**24) as ws:
                await ws.send(json.dumps({"id": msg_id, "cmd": "subscribe",
                                          "params": {"channels": ["orderbook_delta", "trade"],
                                                     "market_tickers": tickers}}))
                msg_id += 1
                backoff = 1.0
                while now_ms() < end_ms:
                    timeout = max(0.1, (end_ms - now_ms()) / 1000)
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
                    except asyncio.TimeoutError:
                        break
                    writer.write(json.loads(raw))
        except (OSError, WebSocketException, asyncio.TimeoutError) as exc:
            log.warning("kalshi socket dropped: %s; retrying in %.0fs", exc, backoff)
            writer.write({"type": "recorder_reconnect", "error": str(exc)})
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30.0)
