"""The one-second panel: one row per Kalshi strike per second, with Kalshi's
quotes, Deribit's bounds (plain and buffered) and Deribit's fair value."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
from scipy.special import ndtr

from .books import QUOTE_COLS, sample_seconds
from .config import DEFAULT_COSTS, CostParams
from .matching import bounding_legs, fair_candidates, kalshi_strike, parse_deribit_name
from .timeutil import expiry, to_ms, window

SECONDS_PER_YEAR = 365 * 24 * 3600
FAIR_MIN_SECONDS = 300      # implied vols are unstable in the last five minutes
FAIR_MIN_TIME_VALUE = 1.0   # USD; below this an implied vol is mostly rounding


def _bs_call_vec(s, k, t, vol):
    sd = vol * np.sqrt(t)
    d1 = (np.log(s / k) + 0.5 * sd * sd) / sd
    return s * ndtr(d1) - k * ndtr(d1 - sd)


def implied_vol_vec(price, s, k, t, iters: int = 60):
    """Bisection on whole arrays; NaN where the price is outside no-arbitrage limits."""
    price, s, k, t = (np.asarray(x, dtype=float) for x in (price, s, k, t))
    lo, hi = np.full(price.shape, 1e-4), np.full(price.shape, 10.0)
    ok = np.isfinite(price) & (price > np.maximum(s - k, 0) + 1e-9) & (price < s)
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        high = _bs_call_vec(s, k, t, mid) > price
        hi = np.where(high, mid, hi)
        lo = np.where(high, lo, mid)
    return np.where(ok, 0.5 * (lo + hi), np.nan)


def fair_from_vols(s, k, t, k1, v1, k2, v2):
    """P(S_T > K) from implied vols at two strikes: a straight-line smile
    through them, plus the skew term (Breeden-Litzenberger). With k1 == k2
    the smile is flat."""
    slope = (v2 - v1) / (k2 - k1) if k2 != k1 else np.zeros_like(np.asarray(v1, dtype=float))
    vol = v1 + slope * (k - k1)
    sd = vol * np.sqrt(t)
    with np.errstate(invalid="ignore", divide="ignore"):
        d1 = (np.log(s / k) + 0.5 * sd * sd) / sd
        vega = s * np.exp(-0.5 * d1 * d1) / np.sqrt(2 * np.pi) * np.sqrt(t)
        p = ndtr(d1 - sd) - vega * slope
    return np.where(np.isfinite(p) & (vol > 0), np.clip(p, 0, 1), np.nan)


def fair_value_vec(s, k, t, k1, c1, k2, c2):
    """Vectorized bounds.fair_value, from call prices."""
    return fair_from_vols(s, k, t, k1, implied_vol_vec(c1, s, k1, t), k2, implied_vol_vec(c2, s, k2, t))


def _legs_frame(usd: dict, size: dict, legs, suffix: str, n: int) -> dict:
    """Tradeable prices for the two spreads. A call nobody bids for counts as
    a $0 sale in the ceiling (buying call a alone still caps Kalshi's price)
    and leaves the floor untradeable."""
    cols = {}
    if legs is None:
        for c in ("ceil_width", "ca_ask", "cb_bid", "ceil_buy", "ceil_depth",
                  "floor_width", "fa_bid", "fb_ask", "floor_sell", "floor_depth"):
            cols[c + suffix] = np.full(n, np.nan)
        return cols
    a, b, a2, b2 = legs.a, legs.b, legs.a2, legs.b2
    cols["ceil_width" + suffix] = np.full(n, b - a)
    cols["ca_ask" + suffix] = usd["ask"][a].to_numpy()
    quoted_b = usd["ask"][b].notna().to_numpy()
    cols["cb_bid" + suffix] = np.where(quoted_b, usd["bid"][b].fillna(0).to_numpy(), np.nan)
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
    mid = (usd["bid"] + usd["ask"]) / 2               # two-sided quotes only, for implied vols
    paper = (usd["bid"].fillna(0) + usd["ask"]) / 2    # no bid counts as $0, for the on-paper range
    strikes = sorted(piv["bid"].columns)
    t_years = (to_ms(expiry(day)) // 1000 - seconds.to_numpy()) / SECONDS_PER_YEAR
    s_arr = idx.to_numpy()
    k_arr = np.array(strikes, dtype=float)
    intrinsic = np.maximum(s_arr[:, None] - k_arr[None, :], 0)
    fair_mid = mid[strikes].where(mid[strikes].to_numpy() - intrinsic >= FAIR_MIN_TIME_VALUE)
    iv = pd.DataFrame(implied_vol_vec(fair_mid.to_numpy(), s_arr[:, None], k_arr[None, :], t_years[:, None]),
                      index=seconds, columns=strikes)

    ks = sample_seconds(kalshi_q, "ticker", QUOTE_COLS, s0, s1)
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
        cols["ceil_mid"] = ((paper[legs.a] - paper[legs.b]) / legs.ceiling_width).to_numpy()
        cols["floor_mid"] = ((paper[legs.a2] - paper[legs.b2]) / legs.floor_width).to_numpy()
        cols.update(_legs_frame(usd, piv, legs, "", n))
        cols.update(_legs_frame(usd, piv, bounding_legs(k, strikes, costs.buffer_usd), "_buf", n))
        fair = np.full(n, np.nan)
        for k1, k2 in fair_candidates(k, strikes):
            f = 100 * fair_from_vols(s_arr, k, t_years, k1, iv[k1].to_numpy(), k2, iv[k2].to_numpy())
            fair = np.where(np.isnan(fair), f, fair)
        cols["deribit_fair_c"] = np.where(t_years * SECONDS_PER_YEAR >= FAIR_MIN_SECONDS, fair, np.nan)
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
