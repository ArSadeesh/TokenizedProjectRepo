"""Deribit recorder: every BTC call that expires at 08:00 UTC, in both the
Bitcoin-settled (BTC-...) and USDC-settled (BTC_USDC-...) families, plus
Deribit's BTC-USD index. Market data is public, so no key is needed."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import date, datetime

import requests
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from ..config import DERIBIT_API, DERIBIT_INDEX, DERIBIT_WS
from ..timeutil import UTC, expiry, now_ms, to_ms
from .writer import JsonlWriter

log = logging.getLogger(__name__)

BATCH = 100  # channels per subscribe call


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
    """Stream until `end`. Deribit drops idle connections, so we turn on its
    heartbeat and answer every test_request."""
    end_ms = to_ms(end.astimezone(UTC))
    channels = channels_for(instruments)
    backoff = 1.0
    msg_id = 1
    while now_ms() < end_ms:
        try:
            async with connect(url, ping_interval=None, max_size=2**24) as ws:
                await ws.send(json.dumps({"jsonrpc": "2.0", "id": msg_id, "method": "public/set_heartbeat",
                                          "params": {"interval": 10}}))
                msg_id += 1
                for i in range(0, len(channels), BATCH):
                    await ws.send(json.dumps({"jsonrpc": "2.0", "id": msg_id, "method": "public/subscribe",
                                              "params": {"channels": channels[i:i + BATCH]}}))
                    msg_id += 1
                backoff = 1.0
                while now_ms() < end_ms:
                    timeout = max(0.1, (end_ms - now_ms()) / 1000)
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
                    except asyncio.TimeoutError:
                        break
                    msg = json.loads(raw)
                    if msg.get("method") == "heartbeat":
                        if msg.get("params", {}).get("type") == "test_request":
                            await ws.send(json.dumps({"jsonrpc": "2.0", "id": msg_id, "method": "public/test",
                                                      "params": {}}))
                            msg_id += 1
                        continue
                    writer.write(msg)
        except (OSError, WebSocketException, asyncio.TimeoutError) as exc:
            log.warning("deribit socket dropped: %s; retrying in %.0fs", exc, backoff)
            writer.write({"type": "recorder_reconnect", "error": str(exc)})
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30.0)
