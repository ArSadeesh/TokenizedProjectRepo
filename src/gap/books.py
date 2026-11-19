"""Rebuild best bid and ask from raw recorder messages, then sample once a second.

Kalshi only publishes bids, for YES and for NO. Buying YES means hitting the
best NO bid, so the YES ask is $1 minus the best NO bid."""

from __future__ import annotations

from typing import Iterable

import numpy as np
import pandas as pd

QUOTE_COLS = ["bid", "ask", "bid_size", "ask_size"]


def _cents(level, dollars_key: bool) -> tuple[float, float]:
    price, qty = level[0], level[1]
    p = float(price) * 100 if dollars_key else float(price)
    return round(p, 4), float(qty)


class KalshiBook:
    def __init__(self) -> None:
        self.yes: dict[float, float] = {}
        self.no: dict[float, float] = {}
        self.valid = False

    def snapshot(self, body: dict) -> None:
        self.yes, self.no = {}, {}
        for side, store in (("yes", self.yes), ("no", self.no)):
            dollars = f"{side}_dollars" in body
            for level in body.get(f"{side}_dollars" if dollars else side, []) or []:
                p, q = _cents(level, dollars)
                if q > 0:
                    store[p] = q
        self.valid = True

    def delta(self, body: dict) -> None:
        store = self.yes if body["side"] == "yes" else self.no
        if "price_dollars" in body:
            p = round(float(body["price_dollars"]) * 100, 4)
        else:
            p = float(body["price"])
        q = store.get(p, 0.0) + float(body["delta"])
        if q > 0:
            store[p] = q
        else:
            store.pop(p, None)

    def best(self) -> tuple[float, float, float, float]:
        """(yes_bid, yes_ask, bid_size, ask_size) in dollars; NaN if a side is empty."""
        if not self.valid:
            return (np.nan,) * 4
        bid = max(self.yes) if self.yes else np.nan
        no_bid = max(self.no) if self.no else np.nan
        ask = 100 - no_bid if self.no else np.nan
        return (bid / 100 if self.yes else np.nan, ask / 100 if self.no else np.nan,
                self.yes.get(bid, np.nan) if self.yes else np.nan,
                self.no.get(no_bid, np.nan) if self.no else np.nan)


def kalshi_quotes(records: Iterable[dict]) -> pd.DataFrame:
    """One row per book change: recv_ms, ticker, bid, ask, bid_size, ask_size.
    A gap in Kalshi's sequence numbers or a reconnect makes every book
    invalid until its next snapshot."""
    books: dict[str, KalshiBook] = {}
    last_seq: dict[int, int] = {}
    rows = []
    for rec in records:
        msg, t = rec["msg"], rec["recv_ms"]
        kind = msg.get("type")
        if kind == "recorder_reconnect":
            for b in books.values():
                b.valid = False
            last_seq.clear()
            continue
        if kind not in ("orderbook_snapshot", "orderbook_delta"):
            continue
        sid, seq = msg.get("sid"), msg.get("seq")
        if sid is not None and seq is not None:
            if sid in last_seq and seq != last_seq[sid] + 1 and kind == "orderbook_delta":
                for b in books.values():
                    b.valid = False
            last_seq[sid] = seq
        body = msg["msg"]
        ticker = body["market_ticker"]
        book = books.setdefault(ticker, KalshiBook())
        if kind == "orderbook_snapshot":
            book.snapshot(body)
        elif book.valid:
            book.delta(body)
        rows.append((t, ticker, *book.best()))
    return pd.DataFrame(rows, columns=["recv_ms", "ticker", *QUOTE_COLS])


def deribit_quotes(records: Iterable[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns (option quotes, index). Option prices stay in the option's own
    currency: BTC for BTC-... and USDC for BTC_USDC-... Amounts are in BTC."""
    quotes, index = [], []
    for rec in records:
        msg, t = rec["msg"], rec["recv_ms"]
        if msg.get("method") != "subscription":
            continue
        params = msg.get("params", {})
        channel, data = params.get("channel", ""), params.get("data", {})
        if channel.startswith("deribit_price_index"):
            index.append((t, float(data["price"])))
        elif channel.startswith("book."):
            bids, asks = data.get("bids") or [], data.get("asks") or []
            quotes.append((t, data["instrument_name"],
                           float(bids[0][0]) if bids else np.nan, float(asks[0][0]) if asks else np.nan,
                           float(bids[0][1]) if bids else np.nan, float(asks[0][1]) if asks else np.nan))
    return (pd.DataFrame(quotes, columns=["recv_ms", "instrument", *QUOTE_COLS]),
            pd.DataFrame(index, columns=["recv_ms", "index"]))


def sample_seconds(df: pd.DataFrame, key: str | None, cols: list[str], start_s: int, end_s: int) -> pd.DataFrame:
    """Last value at or before each whole second in [start_s, end_s)."""
    seconds = np.arange(start_s, end_s)
    if df.empty:
        return pd.DataFrame(columns=["second"] + ([key] if key else []) + cols)
    d = df.copy()
    d["second"] = d["recv_ms"] // 1000
    groups = d.groupby(key) if key else [(None, d)]
    out = []
    for k, g in groups:
        # Carry whole quotes forward, not single fields: an empty side must
        # stay empty, not inherit an old price.
        g = g.sort_values("recv_ms", kind="stable").drop_duplicates("second", keep="last")
        g = g.set_index("second")[cols].reindex(seconds, method="ffill")
        g.index.name = "second"
        g = g.reset_index()
        if key:
            g.insert(1, key, k)
        out.append(g)
    return pd.concat(out, ignore_index=True)
