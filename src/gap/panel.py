"""The one-second panel: one row per Kalshi strike per second, with Kalshi's
quotes and Deribit's bounds (plain and buffered)."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from .books import QUOTE_COLS, sample_seconds
from .config import DEFAULT_COSTS, CostParams
from .matching import bounding_legs, kalshi_strike, parse_deribit_name
from .timeutil import expiry, to_ms, window

SECONDS_PER_YEAR = 365 * 24 * 3600


def _legs_frame(prefix_cols: dict, usd: dict, size: dict, legs, suffix: str, n: int) -> dict:
    cols = {}
    if legs is None:
        for c in ("ceil_width", "ca_ask", "cb_bid", "ceil_buy", "ceil_depth",
                  "floor_width", "fa_bid", "fb_ask", "floor_sell", "floor_depth"):
            cols[c + suffix] = np.full(n, np.nan)
        return cols
    a, b, a2, b2 = legs.a, legs.b, legs.a2, legs.b2
    cols["ceil_width" + suffix] = np.full(n, b - a)
    cols["ca_ask" + suffix] = usd["ask"][a].to_numpy()
    cols["cb_bid" + suffix] = usd["bid"][b].to_numpy()
    cols["ceil_buy" + suffix] = (cols["ca_ask" + suffix] - cols["cb_bid" + suffix]) / (b - a)
    cols["ceil_depth" + suffix] = np.fmin(size["ask_size"][a].to_numpy(), size["bid_size"][b].to_numpy())
    cols["floor_width" + suffix] = np.full(n, b2 - a2)
    cols["fa_bid" + suffix] = usd["bid"][a2].to_numpy()
    cols["fb_ask" + suffix] = usd["ask"][b2].to_numpy()
    cols["floor_sell" + suffix] = (cols["fa_bid" + suffix] - cols["fb_ask" + suffix]) / (b2 - a2)
    cols["floor_depth" + suffix] = np.fmin(size["bid_size"][a2].to_numpy(), size["ask_size"][b2].to_numpy())
    return cols


def build_panel(day: date, markets: list[dict], kalshi_q: pd.DataFrame, deribit_q: pd.DataFrame,
                index_q: pd.DataFrame, settle: str = "btc", costs: CostParams = DEFAULT_COSTS) -> pd.DataFrame:
    start, end = window(day)
    s0, s1 = to_ms(start) // 1000, to_ms(end) // 1000
    idx = sample_seconds(index_q, None, ["index"], s0, s1).set_index("second")["index"]
    seconds = idx.index

    names = [n for n in deribit_q["instrument"].unique()]
    keep = {}
    for n in names:
        try:
            o = parse_deribit_name(n)
        except ValueError:
            continue
        if o.settle == settle and o.expiry == day and o.kind == "C":
            keep[n] = o.strike
    if not keep or idx.isna().all():
        return pd.DataFrame()
    dq = deribit_q[deribit_q["instrument"].isin(keep)]
    ds = sample_seconds(dq, "instrument", QUOTE_COLS, s0, s1)
    ds["strike"] = ds["instrument"].map(keep)
    piv = {c: ds.pivot(index="second", columns="strike", values=c).reindex(seconds) for c in QUOTE_COLS}
    conv = idx if settle == "btc" else pd.Series(1.0, index=seconds)
    usd = {c: piv[c].mul(conv, axis=0) for c in ("bid", "ask")}
    mid = (usd["bid"] + usd["ask"]) / 2
    strikes = sorted(piv["bid"].columns)

    ks = sample_seconds(kalshi_q, "ticker", QUOTE_COLS, s0, s1)
    s_arr = idx.to_numpy()
    frames = []
    for m in markets:
        k = kalshi_strike(m)
        legs = bounding_legs(k, strikes)
        if legs is None:
            continue
        g = ks[ks["ticker"] == m["ticker"]].set_index("second").reindex(seconds)
        n = len(seconds)
        cols = {
            "second": seconds.to_numpy(), "ticker": m["ticker"], "strike": k, "index": s_arr,
            "kalshi_bid": g["bid"].to_numpy(), "kalshi_ask": g["ask"].to_numpy(),
            "kalshi_bid_size": g["bid_size"].to_numpy(), "kalshi_ask_size": g["ask_size"].to_numpy(),
        }
        cols["kalshi_mid"] = (cols["kalshi_bid"] + cols["kalshi_ask"]) / 2
        cols["ceil_mid"] = ((mid[legs.a] - mid[legs.b]) / legs.ceiling_width).to_numpy()
        cols["floor_mid"] = ((mid[legs.a2] - mid[legs.b2]) / legs.floor_width).to_numpy()
        cols.update(_legs_frame(cols, usd, piv, legs, "", n))
        cols.update(_legs_frame(cols, usd, piv, bounding_legs(k, strikes, costs.buffer_usd), "_buf", n))
        cols["deribit_center_c"] = 100 * (cols["ceil_mid"] + cols["floor_mid"]) / 2
        frames.append(pd.DataFrame(cols))
    if not frames:
        return pd.DataFrame()
    panel = pd.concat(frames, ignore_index=True)
    panel.insert(0, "day", pd.Timestamp(day))
    panel["settle"] = settle
    panel["moneyness"] = panel["strike"] / panel["index"] - 1
    panel["seconds_left"] = to_ms(expiry(day)) // 1000 - panel["second"]
    return panel
