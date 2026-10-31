"""How often Kalshi sits outside the Deribit range (report Table 2)."""

from __future__ import annotations

import numpy as np
import pandas as pd


BUCKETS = ["Under 5¢ or over 95¢", "5 to 20¢ or 80 to 95¢", "20 to 80¢"]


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
