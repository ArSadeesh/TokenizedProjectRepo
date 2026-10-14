"""Deribit recorder: every BTC call that expires at 08:00 UTC, in both the
Bitcoin-settled (BTC-...) and USDC-settled (BTC_USDC-...) families, plus
Deribit's BTC-USD index. Market data is public, so no key is needed."""

from __future__ import annotations

import asyncio
import json
from datetime import date, datetime

import requests
from websockets.asyncio.client import connect

from ..config import DERIBIT_API, DERIBIT_INDEX, DERIBIT_WS
from ..timeutil import UTC, expiry, now_ms, to_ms
from .writer import JsonlWriter


def instruments_for_day(day: date, settle: str = "btc", session: requests.Session | None = None) -> list[dict]:
    """Calls expiring at 08:00 UTC on `day`. settle='btc' or 'usdc'."""
    s = session or requests.Session()
    currency = {"btc": "BTC", "usdc": "USDC"}[settle]
    r = s.get(f"{DERIBIT_API}/public/get_instruments",
              params={"currency": currency, "kind": "option", "expired": "false"}, timeout=20)
    r.raise_for_status()
    target = to_ms(expiry(day))
    prefix = "BTC-" if settle == "btc" else "BTC_USDC-"
    out = [i for i in r.json()["result"]
           if i["instrument_name"].startswith(prefix)
           and i["expiration_timestamp"] == target
           and i.get("option_type") == "call"]
    return sorted(out, key=lambda i: i["strike"])


def channels_for(instruments: list[str]) -> list[str]:
    return [f"book.{name}.none.10.100ms" for name in instruments] + [f"deribit_price_index.{DERIBIT_INDEX}"]


async def record(instruments: list[str], end: datetime, writer: JsonlWriter, url: str = DERIBIT_WS) -> None:
    """Stream until `end`."""
    end_ms = to_ms(end.astimezone(UTC))
    async with connect(url, max_size=2**24) as ws:
        await ws.send(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "public/subscribe",
                                  "params": {"channels": channels_for(instruments)}}))
        while now_ms() < end_ms:
            timeout = max(0.1, (end_ms - now_ms()) / 1000)
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
            except asyncio.TimeoutError:
                break
            writer.write(json.loads(raw))
