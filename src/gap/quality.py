"""Quote checks applied before any second can count as a trade."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import DEFAULT_COSTS, CostParams


def two_sided(panel: pd.DataFrame) -> pd.Series:
    """Kalshi has a bid and an ask, they are not crossed, and every Deribit
    leg we need has prices on the side we would trade."""
    ok = panel["kalshi_bid"].notna() & panel["kalshi_ask"].notna() & (panel["kalshi_bid"] < panel["kalshi_ask"])
    for col in ("ca_ask", "cb_bid", "fa_bid", "fb_ask"):
        if col in panel:
            ok &= panel[col].notna()
    return ok


def stale_kalshi(panel: pd.DataFrame, costs: CostParams = DEFAULT_COSTS) -> pd.Series:
    """True where a Kalshi quote has not changed for `stale_seconds` while
    Bitcoin moved more than `stale_move`. Such a quote is probably resting
    and not being managed, so trading against it is not realistic."""
    out = pd.Series(False, index=panel.index)
    for _, g in panel.sort_values("second").groupby(["day", "ticker"], sort=False):
        quote = g[["kalshi_bid", "kalshi_ask"]].to_numpy()
        changed = np.r_[True, np.any(quote[1:] != quote[:-1], axis=1)]
        block = np.cumsum(changed)
        first_sec = g["second"].groupby(block).transform("first").to_numpy()
        first_idx = g["index"].groupby(block).transform("first").to_numpy()
        age = g["second"].to_numpy() - first_sec
        move = np.abs(g["index"].to_numpy() / first_idx - 1)
        out.loc[g.index] = (age >= costs.stale_seconds) & (move > costs.stale_move)
    return out


def clean_mask(panel: pd.DataFrame, costs: CostParams = DEFAULT_COSTS) -> pd.Series:
    return two_sided(panel) & ~stale_kalshi(panel, costs)
