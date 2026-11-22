"""Which market moves first? (report Section 4.2, Table 3)

If Kalshi's traders learned news first, Kalshi would move before Bitcoin and
Deribit and a gap would predict where they are about to go. To compare them
we turn Kalshi's prices into its best guess of where Bitcoin will end: the
level its traders treat as a coin flip, where the 'above K' price crosses 50¢.
Deribit's guess is found the same way from its fair values."""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd


def coin_flip_level(panel: pd.DataFrame, price_col: str = "kalshi_mid", scale: float = 1.0) -> pd.DataFrame:
    """For each day and second, the strike where price_col / scale crosses 0.5,
    interpolated linearly between the two strikes around the crossing."""
    out = []
    for day, g in panel.groupby("day"):
        m = g.pivot_table(index="second", columns="strike", values=price_col, aggfunc="last").sort_index(axis=1)
        strikes = m.columns.to_numpy(dtype=float)
        vals = m.to_numpy(dtype=float) / scale
        below = vals < 0.5
        j = np.argmax(below, axis=1)
        valid = below.any(axis=1) & (j > 0)
        rows = np.arange(len(vals))
        jj = np.clip(j, 1, None)
        p_hi, p_lo = vals[rows, jj - 1], vals[rows, jj]      # p_hi >= 0.5 > p_lo
        k_lo, k_hi = strikes[jj - 1], strikes[jj]
        with np.errstate(invalid="ignore", divide="ignore"):
            level = k_lo + (p_hi - 0.5) / (p_hi - p_lo) * (k_hi - k_lo)
        level = np.where(valid & np.isfinite(level), level, np.nan)
        out.append(pd.DataFrame({"day": day, "second": m.index.to_numpy(), "level": level}))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["day", "second", "level"])


def leadlag_series(panel: pd.DataFrame) -> pd.DataFrame:
    """day, second, kalshi (coin-flip level), bitcoin (index), deribit (coin-flip level)."""
    k = coin_flip_level(panel, "kalshi_mid").rename(columns={"level": "kalshi"})
    d = coin_flip_level(panel, "deribit_fair_c", scale=100.0).rename(columns={"level": "deribit"})
    idx = panel.groupby(["day", "second"], as_index=False)["index"].first().rename(columns={"index": "bitcoin"})
    s = idx.merge(k, on=["day", "second"], how="left").merge(d, on=["day", "second"], how="left")
    return s.sort_values(["day", "second"]).reset_index(drop=True)


def xcorr(x: pd.Series, y: pd.Series, max_lag: int = 10) -> pd.Series:
    """Correlation of 1-second changes in x with changes in y `lag` seconds
    later. A peak at lag +3 means y moves about 3 seconds after x."""
    dx, dy = np.diff(np.asarray(x, dtype=float)), np.diff(np.asarray(y, dtype=float))
    out = {}
    for lag in range(-max_lag, max_lag + 1):
        if lag >= 0:
            a, b = dx[: len(dx) - lag], dy[lag:]
        else:
            a, b = dx[-lag:], dy[: len(dy) + lag]
        ok = np.isfinite(a) & np.isfinite(b)
        out[lag] = np.corrcoef(a[ok], b[ok])[0, 1] if ok.sum() > 10 else np.nan
    return pd.Series(out, name="corr")


def best_lag(series: pd.DataFrame, leader: str = "bitcoin", follower: str = "kalshi", max_lag: int = 10) -> int:
    """Average the cross-correlation over mornings and return the peak lag."""
    curves = [xcorr(g[leader], g[follower], max_lag) for _, g in series.groupby("day")]
    return int(pd.concat(curves, axis=1).mean(axis=1).idxmax())


def granger_pvalue(effect: np.ndarray, cause: np.ndarray, lags: int = 5) -> float:
    """Does `cause` help predict `effect` beyond effect's own past? (Granger 1969)
    Run on 1-second changes. Returns the F-test p-value."""
    from statsmodels.tsa.stattools import grangercausalitytests
    data = np.column_stack([np.diff(effect), np.diff(cause)])
    data = data[np.all(np.isfinite(data), axis=1)]
    if len(data) < 10 * lags:
        return float("nan")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = grangercausalitytests(data, [lags])
    return float(res[lags][0]["ssr_ftest"][1])


def granger_by_morning(series: pd.DataFrame, cause: str, effect: str, lags: int = 5) -> pd.DataFrame:
    rows = []
    for day, g in series.groupby("day"):
        rows.append({"day": day, "cause": cause, "effect": effect,
                     "p_value": granger_pvalue(g[effect].to_numpy(), g[cause].to_numpy(), lags)})
    return pd.DataFrame(rows)


def information_shares(levels: np.ndarray, lags: int = 5) -> np.ndarray:
    """Hasbrouck (1995) information shares for two cointegrated price series.
    Returns a (2, 2) array: rows are the series, columns the lower and upper
    bounds from the two Cholesky orderings. Report the midpoint."""
    from statsmodels.tsa.vector_ar.vecm import VECM
    y = np.asarray(levels, dtype=float)
    y = y[np.all(np.isfinite(y), axis=1)]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = VECM(y, k_ar_diff=lags, coint_rank=1, deterministic="ci").fit()
    alpha = res.alpha[:, 0]
    psi = np.array([alpha[1], -alpha[0]])          # orthogonal to alpha
    omega = res.sigma_u
    total = psi @ omega @ psi
    shares = []
    for order in ([0, 1], [1, 0]):
        f = np.linalg.cholesky(omega[np.ix_(order, order)])
        contrib = (psi[order] @ f) ** 2 / total
        s = np.empty(2)
        s[order] = contrib
        shares.append(s)
    shares = np.array(shares).T
    return np.column_stack([shares.min(axis=1), shares.max(axis=1)])


def information_share_by_morning(series: pd.DataFrame, a: str = "kalshi", b: str = "bitcoin",
                                 lags: int = 5) -> pd.DataFrame:
    rows = []
    for day, g in series.groupby("day"):
        lv = g[[a, b]].to_numpy()
        try:
            s = information_shares(lv, lags)
        except (np.linalg.LinAlgError, ValueError):
            continue
        rows.append({"day": day, f"is_{a}": float(s[0].mean()), f"is_{b}": float(s[1].mean()),
                     f"is_{a}_low": float(s[0, 0]), f"is_{a}_high": float(s[0, 1])})
    return pd.DataFrame(rows)
