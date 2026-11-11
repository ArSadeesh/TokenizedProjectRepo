"""Is the leftover gap noise or a long-shot premium? (report Section 4.1, Figure 3)

If the gaps were noise, Kalshi would be too expensive about as often as too
cheap and the average would be about zero. We average Kalshi's midpoint minus
the middle of Deribit's range at the same strike, by Kalshi price."""

from __future__ import annotations

import numpy as np
import pandas as pd

FINE_BUCKETS = [(0.01, 0.05, "1-5¢"), (0.05, 0.20, "5-20¢"), (0.20, 0.80, "20-80¢"),
                (0.80, 0.95, "80-95¢"), (0.95, 0.99, "95-99¢")]


def fine_bucket(p: pd.Series) -> pd.Series:
    labels = pd.Series(pd.NA, index=p.index, dtype="object")
    for lo, hi, name in FINE_BUCKETS:
        labels[(p >= lo) & (p < hi)] = name
    return labels


def premium_by_bucket(panel: pd.DataFrame, fair_col: str = "deribit_center_c") -> pd.DataFrame:
    p = panel.dropna(subset=["kalshi_mid", fair_col])
    gap = p["kalshi_mid"] * 100 - p[fair_col]
    bucket = fine_bucket(p["kalshi_mid"])
    rows = []
    for _, _, name in FINE_BUCKETS:
        m = (bucket == name).to_numpy()
        if not m.any():
            rows.append({"bucket": name, "seconds": 0, "mornings": 0, "gap_c": np.nan,
                         "se_c": np.nan, "ci_low_c": np.nan, "ci_high_c": np.nan})
            continue
        x = gap.to_numpy()[m]
        mean, se = float(x.mean()), float(x.std(ddof=1) / np.sqrt(len(x)))
        rows.append({"bucket": name, "seconds": int(m.sum()), "mornings": int(p["day"][m].nunique()),
                     "gap_c": round(mean, 3), "se_c": round(se, 3),
                     "ci_low_c": round(mean - 1.96 * se, 3), "ci_high_c": round(mean + 1.96 * se, 3)})
    return pd.DataFrame(rows)
