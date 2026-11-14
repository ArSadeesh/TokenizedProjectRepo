"""Settlement differences (report Section 2.1).

Kalshi settles on a 60-second average of CF Benchmarks' BRTI, Deribit on a
07:30-08:00 UTC average of its own index. The difference is mostly timing:
if Bitcoin trends during the last half hour, Deribit's average lags the
final minute by about half the move. The rest is the two indexes using
slightly different exchanges."""

from __future__ import annotations

import numpy as np
import pandas as pd


def settlement_differences(kalshi: pd.DataFrame, deribit: pd.DataFrame,
                           moves: pd.DataFrame | None = None) -> pd.DataFrame:
    """kalshi: date, kalshi_value. deribit: date, deribit_delivery.
    moves (optional): date, move_730_800."""
    d = kalshi.merge(deribit, on="date", how="inner")
    d["diff"] = d["kalshi_value"] - d["deribit_delivery"]
    if moves is not None:
        d = d.merge(moves, on="date", how="left")
    return d.sort_values("date").reset_index(drop=True)


def buffer_summary(diffs: pd.DataFrame, coverage: float = 0.95, round_to: float = 10.0) -> dict:
    """Standard deviation of the difference and the size that covered
    `coverage` of days. The buffer is that size, rounded to $10."""
    x = diffs["diff"].dropna().to_numpy()
    q = float(np.quantile(np.abs(x), coverage))
    out = {"days": int(len(x)), "sd": round(float(np.std(x, ddof=1)), 1),
           "abs_quantile": round(q, 1), "coverage": coverage,
           "buffer_usd": float(round(q / round_to) * round_to),
           "share_over_buffer": round(float(np.mean(np.abs(x) > round(q / round_to) * round_to)), 4)}
    if "move_730_800" in diffs and diffs["move_730_800"].notna().any():
        out.update(timing_breakdown(diffs))
    return out


def timing_breakdown(diffs: pd.DataFrame) -> dict:
    """Calm days (smallest quarter of 07:30-08:00 moves) show the index gap
    alone; on other days the gap grows with the move."""
    d = diffs.dropna(subset=["diff", "move_730_800"]).copy()
    d["abs_move"] = d["move_730_800"].abs()
    calm = d["abs_move"] <= d["abs_move"].quantile(0.25)
    rest = d[~calm & (d["abs_move"] > 0)]
    slope = float(np.polyfit(rest["move_730_800"], rest["diff"], 1)[0]) if len(rest) > 2 else float("nan")
    return {"calm_day_median_abs_diff": round(float(d.loc[calm, "diff"].abs().median()), 1),
            "diff_per_dollar_of_move": round(slope, 3)}


def shrinking_buffer(full_buffer: float, elapsed_fraction: float) -> float:
    """A buffer that shrinks as Deribit's average fills in after 07:30.
    The unknown part of the average shrinks with the time left; we scale by
    its square root, as for a random walk. Used only as a robustness check:
    it can bring back at most the trades the flat buffer removed."""
    f = min(max(elapsed_fraction, 0.0), 1.0)
    return full_buffer * np.sqrt(1.0 - f)
