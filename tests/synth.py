"""Made-up mornings for the tests: raw messages in the same shape the
recorders save, built from a known Bitcoin path and a known smile, so the
tests can check that the code recovers what we planted.

Ticks are finer than Deribit's real ones so the tests check our math, not
rounding."""

from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
from scipy.special import ndtr

from gap.timeutil import expiry, to_ms, window

SECONDS_PER_YEAR = 365 * 24 * 3600
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
K_STRIKES = [96_000.0 + 250 * i for i in range(37)]
D_STRIKES = [94_000.0 + 1000 * i for i in range(13)]


def smile(k, s):
    return 0.45 + 2.0 * np.log(np.asarray(k) / np.asarray(s)) ** 2


def call_and_digital(s, k, t):
    """True call price (USD) and true P(S_T > K) under the smile, incl. skew."""
    s, k, t = np.broadcast_arrays(np.asarray(s, float), np.asarray(k, float), np.asarray(t, float))
    vol = smile(k, s)
    slope = 4.0 * np.log(k / s) / k
    sd = vol * np.sqrt(t)
    d1 = (np.log(s / k) + 0.5 * sd * sd) / sd
    call = s * ndtr(d1) - k * ndtr(d1 - sd)
    vega = s * np.exp(-0.5 * d1 * d1) / np.sqrt(2 * np.pi) * np.sqrt(t)
    return call, np.clip(ndtr(d1 - sd) - vega * slope, 0, 1)


def deribit_name(day: date, strike: float, settle: str) -> str:
    prefix = "BTC" if settle == "btc" else "BTC_USDC"
    return f"{prefix}-{day.day}{MONTHS[day.month - 1]}{day.year % 100:02d}-{int(strike)}-C"


def kalshi_markets(day: date, strikes=K_STRIKES) -> list[dict]:
    close = expiry(day).strftime("%Y-%m-%dT%H:%M:%SZ")
    hour_et = 4 if day < date(2026, 11, 1) else 3
    tag = f"{day.year % 100:02d}{MONTHS[day.month - 1]}{day.day:02d}{hour_et:02d}"
    return [{"ticker": f"KXBTCD-{tag}-T{k:.0f}", "floor_strike": k, "strike_type": "greater",
             "close_time": close} for k in strikes]


def bitcoin_path(n: int, seed: int, s0: float = 100_000.0, vol: float = 0.5) -> np.ndarray:
    rng = np.random.default_rng(seed)
    steps = rng.normal(0, vol * math.sqrt(1 / SECONDS_PER_YEAR), n)
    return s0 * np.exp(np.cumsum(steps))


def plant_strike(path: np.ndarray, second: int) -> float:
    """A Kalshi strike more than 2% above Bitcoin, where the ceiling is cheap."""
    return min(k for k in K_STRIKES if k >= path[second] * 1.02)


def make_morning(day: date, seed: int = 0, kalshi_lag: int = 3, premium_c: float = 0.9,
                 plant: dict | None = None, settles=("btc", "usdc")) -> dict:
    """plant = {"second": t, "bid_c": b, "length": n} forces Kalshi's YES bid to
    b cents for n seconds at a strike 2% above Bitcoin (or plant['strike'])."""
    start, end = window(day)
    t0, n = to_ms(start), 3600
    s = bitcoin_path(n, seed)
    t_left = (to_ms(end) - (t0 + np.arange(n) * 1000)) / 1000 / SECONDS_PER_YEAR
    if plant and "strike" not in plant:
        plant = {**plant, "strike": plant_strike(s, plant["second"])}

    deribit = [{"recv_ms": int(t0 + i * 1000), "msg": {"jsonrpc": "2.0", "method": "subscription", "params": {
        "channel": "deribit_price_index.btc_usd",
        "data": {"timestamp": int(t0 + i * 1000), "price": round(float(s[i]), 2), "index_name": "btc_usd"}}}}
        for i in range(n)]
    every = np.arange(n)
    calls, _ = call_and_digital(s[every, None], np.array(D_STRIKES)[None, :], t_left[every, None])
    for settle in settles:
        half = 0.02 * calls + 0.05 if settle == "btc" else 0.05 * calls + 0.5   # USD
        conv = s[every, None] if settle == "btc" else 1.0
        # Fine ticks keep the mids accurate, but like Deribit nothing trades
        # below 0.0001 BTC (about $10), so far-out calls have no bid.
        tick, size = (1e-8, 5.0) if settle == "btc" else (0.01, 1.0)
        floor_px = 1e-4 if settle == "btc" else 10.0
        bid = np.floor((calls - half) / conv / tick) * tick
        ask = np.maximum(np.ceil((calls + half) / conv / tick) * tick, floor_px)
        for r, i in enumerate(every):
            t = int(t0 + i * 1000 + 5)
            for c, k in enumerate(D_STRIKES):
                name = deribit_name(day, k, settle)
                b = round(float(bid[r, c]), 8) if bid[r, c] >= floor_px else None
                deribit.append({"recv_ms": t, "msg": {"jsonrpc": "2.0", "method": "subscription", "params": {
                    "channel": f"book.{name}.none.10.100ms",
                    "data": {"timestamp": t, "instrument_name": name,
                             "bids": [[b, size]] if b else [], "asks": [[round(float(ask[r, c]), 8), size]]}}}})
    deribit.sort(key=lambda r: r["recv_ms"])

    markets = kalshi_markets(day)
    lagged = s[np.maximum(np.arange(n) - kalshi_lag, 0)]
    _, p = call_and_digital(lagged[:, None], np.array(K_STRIKES)[None, :], t_left[:, None])
    p = np.where(p < 0.05, p + premium_c / 100, np.where(p > 0.95, p - premium_c / 100, p))
    mid_c = np.clip(p * 100, 1.5, 98.5)
    bid_c = np.clip(np.floor(mid_c - 0.5), 1, 98).astype(int)
    ask_c = np.minimum(np.where(mid_c - bid_c < 0.75, bid_c + 1, bid_c + 2), 99)
    if plant:
        j = K_STRIKES.index(plant["strike"])
        rows = slice(plant["second"], plant["second"] + plant["length"])
        bid_c[rows, j], ask_c[rows, j] = plant["bid_c"], plant["bid_c"] + 2

    kalshi, seq, size = [], 0, 500
    for j, m in enumerate(markets):
        seq += 1
        kalshi.append({"recv_ms": t0 + 300, "msg": {"type": "orderbook_snapshot", "sid": 1, "seq": seq, "msg": {
            "market_ticker": m["ticker"], "yes": [[int(bid_c[0, j]), size]], "no": [[int(100 - ask_c[0, j]), size]]}}})
    for i in range(1, n):
        t = t0 + i * 1000 + 300
        for j in np.nonzero((bid_c[i] != bid_c[i - 1]) | (ask_c[i] != ask_c[i - 1]))[0]:
            for side, old, new in (("yes", bid_c[i - 1, j], bid_c[i, j]), ("no", 100 - ask_c[i - 1, j], 100 - ask_c[i, j])):
                if old == new:
                    continue
                for price, delta in ((int(old), -size), (int(new), size)):
                    seq += 1
                    kalshi.append({"recv_ms": t, "msg": {"type": "orderbook_delta", "sid": 1, "seq": seq, "msg": {
                        "market_ticker": markets[j]["ticker"], "price": price, "delta": delta, "side": side}}})
    return {"day": day, "markets": markets, "kalshi": kalshi, "deribit": deribit, "path": s, "plant": plant}


def settlement_history(days: int = 213, seed: int = 1, start: date = date(2026, 4, 30)):
    """Past settlements where the gap is half the 07:30-08:00 move plus a small index gap."""
    import pandas as pd
    rng = np.random.default_rng(seed)
    dates = [start + timedelta(days=i) for i in range(days)]
    move = rng.normal(0, 330, days)
    level = 100_000 + np.cumsum(rng.normal(0, 1500, days))
    kalshi_value = level + move
    deribit_delivery = level + move / 2 - rng.normal(0, 25, days)
    return (pd.DataFrame({"date": dates, "kalshi_value": kalshi_value}),
            pd.DataFrame({"date": dates, "deribit_delivery": deribit_delivery}),
            pd.DataFrame({"date": dates, "move_730_800": move}))
