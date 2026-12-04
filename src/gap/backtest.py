"""The trade test (report Section 2.2) and what each cost removes (Figure 2).

A second counts as a trade only if it passes five rules:
  1. the Kalshi strike is more than 1% from Bitcoin's price,
  2. both books have fresh two-sided quotes (quality.clean_mask),
  3. Kalshi's bid is above the cost of buying the ceiling spread (sell Kalshi,
     buy the spread) or Kalshi's ask is below what the floor spread sells for
     (buy Kalshi, sell the spread),
  4. size is the thinnest leg, rounded down to whole 0.1 BTC Deribit lots,
  5. a run of back-to-back profitable seconds counts once, at its first second,
     and every trade is held to 8am.
Costs are then added one at a time and a trade counts only if it still
makes money after all of them."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import DEFAULT_COSTS, CostParams
from .quality import clean_mask

STAGES = ["bidask", "fees", "buffer", "funding"]
STAGE_LABELS = {"bidask": "Real bid and ask", "fees": "Fees", "buffer": "Settlement buffer",
                "funding": "Funding, collateral"}
BUCKETS = ["Under 5¢ or over 95¢", "5 to 20¢ or 80 to 95¢", "20 to 80¢"]
SECONDS_PER_YEAR = 365 * 24 * 3600


def price_bucket(p: pd.Series) -> pd.Series:
    cheap = np.minimum(p, 1 - p)
    return pd.Series(np.select([cheap < 0.05, cheap < 0.20], BUCKETS[:2], BUCKETS[2]), index=p.index)


def outside_share(panel: pd.DataFrame) -> pd.DataFrame:
    """Table 2: share of seconds where Kalshi's midpoint is outside the
    Deribit range (above the ceiling or below the floor), by price bucket."""
    p = panel.dropna(subset=["kalshi_mid", "ceil_mid", "floor_mid"])
    outside = (p["kalshi_mid"] > p["ceil_mid"]) | (p["kalshi_mid"] < p["floor_mid"])
    above_ceiling = p["kalshi_mid"] > p["ceil_mid"]
    out = (pd.DataFrame({"bucket": price_bucket(p["kalshi_mid"]), "outside": outside, "above": above_ceiling})
           .groupby("bucket")
           .agg(seconds=("outside", "size"), share_outside=("outside", "mean"),
                share_above_ceiling=("above", "mean")))
    return out.reindex(BUCKETS).reset_index()


def _kalshi_fee_vec(price, contracts, rate):
    return np.ceil(rate * contracts * price * (1 - price) * 100 - 1e-9) / 100


def _deribit_leg_fee_vec(price_usd, amount, index, costs):
    return np.minimum(costs.deribit_rate_btc * index, costs.deribit_cap * price_usd) * amount


def evaluate(panel: pd.DataFrame, stage: str, costs: CostParams = DEFAULT_COSTS,
             clean: pd.Series | None = None) -> pd.DataFrame:
    """Every candidate trade second at a given cost stage, both sides, with net profit."""
    if stage not in STAGES:
        raise ValueError(stage)
    sfx = "_buf" if stage in ("buffer", "funding") else ""
    base = clean if clean is not None else clean_mask(panel, costs)
    base = base & (panel["moneyness"].abs() > costs.min_moneyness)
    out = []
    sides = {
        "sell_kalshi": dict(edge=panel["kalshi_bid"] - panel["ceil_buy" + sfx], width=panel["ceil_width" + sfx],
                            depth=panel["ceil_depth" + sfx], ksize=panel["kalshi_bid_size"],
                            kprice=panel["kalshi_bid"], leg1=panel["ca_ask" + sfx], leg2=panel["cb_bid" + sfx]),
        "buy_kalshi": dict(edge=panel["floor_sell" + sfx] - panel["kalshi_ask"], width=panel["floor_width" + sfx],
                           depth=panel["floor_depth" + sfx], ksize=panel["kalshi_ask_size"],
                           kprice=panel["kalshi_ask"], leg1=panel["fa_bid" + sfx], leg2=panel["fb_ask" + sfx]),
    }
    for side, v in sides.items():
        ok = base & v["edge"].notna() & v["width"].notna() & (v["edge"] > 0)
        if not ok.any():
            continue
        d = {k: x[ok].to_numpy(dtype=float) for k, x in v.items()}
        lots = np.floor(np.fmin(d["depth"], d["ksize"] / d["width"]) / costs.deribit_lot_btc + 1e-9)
        amount = lots * costs.deribit_lot_btc
        contracts = amount * d["width"]
        gross = d["edge"] * contracts
        fees = np.zeros_like(gross)
        if stage != "bidask":
            index = panel.loc[ok, "index"].to_numpy(dtype=float)
            f1 = _deribit_leg_fee_vec(d["leg1"], amount, index, costs)
            f2 = _deribit_leg_fee_vec(d["leg2"], amount, index, costs)
            deribit = np.maximum(f1, f2) if costs.deribit_combo_discount else f1 + f2
            fees = _kalshi_fee_vec(d["kprice"], contracts, costs.kalshi_taker_rate) + deribit
        funding = np.zeros_like(gross)
        if stage == "funding":
            secs = panel.loc[ok, "seconds_left"].to_numpy(dtype=float)
            funding = contracts * costs.annual_rate * secs / SECONDS_PER_YEAR
        net = gross - fees - funding
        out.append(pd.DataFrame({
            "day": panel.loc[ok, "day"].to_numpy(), "ticker": panel.loc[ok, "ticker"].to_numpy(),
            "second": panel.loc[ok, "second"].to_numpy(), "side": side, "contracts": contracts,
            "edge": d["edge"], "gross": gross, "fees": fees, "funding": funding, "net": net,
            "kalshi_price": d["kprice"]}))
    if not out:
        return pd.DataFrame(columns=["day", "ticker", "second", "side", "contracts", "edge",
                                     "gross", "fees", "funding", "net", "kalshi_price"])
    return pd.concat(out, ignore_index=True)


def chances(trades: pd.DataFrame) -> pd.DataFrame:
    """Profitable seconds collapsed so a run of back-to-back seconds on the
    same strike and side counts once, at its first second."""
    t = trades[(trades["net"] > 0) & (trades["contracts"] > 0)]
    if t.empty:
        return t
    t = t.sort_values(["day", "ticker", "side", "second"])
    new_run = t.groupby(["day", "ticker", "side"])["second"].diff().ne(1)
    return t[new_run.to_numpy()].reset_index(drop=True)


def waterfall(panel: pd.DataFrame, costs: CostParams = DEFAULT_COSTS) -> pd.DataFrame:
    """Figure 2: trade chances and total profit left as each cost is added."""
    clean = clean_mask(panel, costs)
    rows, prev = [], None
    for stage in STAGES:
        c = chances(evaluate(panel, stage, costs, clean))
        n = len(c)
        rows.append({"stage": stage, "label": STAGE_LABELS[stage], "chances": n,
                     "removed": None if prev is None else prev - n, "profit_usd": round(float(c["net"].sum()), 2),
                     "mornings": int(c["day"].nunique()) if n else 0})
        prev = n
    return pd.DataFrame(rows)


def final_chances(panel: pd.DataFrame, costs: CostParams = DEFAULT_COSTS) -> pd.DataFrame:
    return chances(evaluate(panel, "funding", costs))
