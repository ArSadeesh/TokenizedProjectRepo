"""Everything in the report's tables and figures, from the one-second panels."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import backtest, basis, figures, leadlag, longshot
from .config import DEFAULT_COSTS, CostParams
from .stats import wilson_ci


def load_panels(folder: Path) -> pd.DataFrame:
    files = sorted(Path(folder).glob("*.parquet"))
    if not files:
        return pd.DataFrame()
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)


def analyze(panel: pd.DataFrame, costs: CostParams = DEFAULT_COSTS, mornings_recorded: int | None = None,
            leadlag_lags: int = 5) -> dict:
    """All results for one family of Deribit options (Bitcoin- or USDC-settled)."""
    out = {"outside": backtest.outside_share(panel), "waterfall": backtest.waterfall(panel, costs)}
    trades = backtest.final_chances(panel, costs)
    out["trades"] = trades
    out["longshot"] = longshot.premium_by_bucket(panel)

    series = leadlag.leadlag_series(panel)
    lag_rows = []
    for (cause, effect) in (("bitcoin", "kalshi"), ("kalshi", "bitcoin")):
        lag_rows.append(leadlag.granger_by_morning(series, cause, effect, leadlag_lags))
    granger = pd.concat(lag_rows, ignore_index=True)
    shares = leadlag.information_share_by_morning(series, "kalshi", "bitcoin", leadlag_lags)
    by_morning = granger.pivot(index="day", columns=["cause"], values="p_value")
    by_morning.columns = [f"granger_p_{c}_to_other" for c in by_morning.columns]
    by_morning = by_morning.reset_index().merge(shares, on="day", how="left")
    out["leadlag"] = by_morning

    n = mornings_recorded if mornings_recorded is not None else int(panel["day"].nunique())
    k = int(trades["day"].nunique()) if len(trades) else 0
    lo, hi = wilson_ci(k, n)
    ls = out["longshot"].set_index("bucket")
    outside = out["outside"].set_index("bucket")
    sig = lambda c: int((granger[granger["cause"] == c]["p_value"] < 0.05).sum())  # noqa: E731
    out["summary"] = {
        "mornings": n,
        "trades_after_all_costs": int(len(trades)),
        "profit_after_all_costs_usd": round(float(trades["net"].sum()), 2) if len(trades) else 0.0,
        "profit_per_morning_cents": round(100 * float(trades["net"].sum()) / n, 1) if n and len(trades) else 0.0,
        "mornings_with_trade": k,
        "share_mornings_with_trade": round(k / n, 3) if n else float("nan"),
        "wilson_95_low": round(lo, 3), "wilson_95_high": round(hi, 3),
        "outside_share_longshots": round(float(outside.loc[backtest.BUCKETS[0], "share_outside"]), 4),
        "longshot_gap_1_5c": float(ls.loc["1-5¢", "gap_c"]),
        "longshot_ci_1_5c": [float(ls.loc["1-5¢", "ci_low_c"]), float(ls.loc["1-5¢", "ci_high_c"])],
        "longshot_gap_95_99c": float(ls.loc["95-99¢", "gap_c"]),
        "kalshi_lag_behind_bitcoin_s": leadlag.best_lag(series, "bitcoin", "kalshi"),
        "kalshi_lag_behind_deribit_s": leadlag.best_lag(series.dropna(subset=["deribit"]), "deribit", "kalshi"),
        "granger_bitcoin_to_kalshi_mornings": sig("bitcoin"),
        "granger_kalshi_to_bitcoin_mornings": sig("kalshi"),
        "info_share_kalshi": round(float(shares["is_kalshi"].mean()), 3) if len(shares) else float("nan"),
    }
    return out


def settlement_study(history_dir: Path) -> dict | None:
    h = Path(history_dir)
    k, d, m = h / "kalshi_settlements.csv", h / "deribit_delivery.csv", h / "btc_moves.csv"
    if not (k.exists() and d.exists()):
        return None
    read = lambda p: pd.read_csv(p, parse_dates=["date"]).assign(date=lambda x: x["date"].dt.date)  # noqa: E731
    diffs = basis.settlement_differences(read(k), read(d), read(m) if m.exists() else None)
    return basis.buffer_summary(diffs)


def compare_settles(btc: dict, usdc: dict) -> pd.DataFrame:
    """Table 4: the same tests with Bitcoin-settled and USDC-settled options."""
    rows = [
        ("Kalshi outside the range, long shots", "outside_share_longshots", lambda v: f"{100 * v:.1f}%"),
        ("Profit left after every cost", "profit_after_all_costs_usd", lambda v: f"${v:,.0f}"),
        ("Mornings with a trade", "mornings_with_trade", None),
        ("Long-shot gap at 1 to 5¢", "longshot_gap_1_5c", lambda v: f"{v:+.1f}¢"),
        ("Kalshi's lag behind the options", "kalshi_lag_behind_deribit_s", lambda v: f"about {v} seconds"),
    ]
    out = []
    for label, key, fmt in rows:
        if key == "mornings_with_trade":
            b = f"at most {btc[key]} of {btc['mornings']}"
            u = f"at most {usdc[key]} of {usdc['mornings']}"
        else:
            b, u = fmt(btc[key]), fmt(usdc[key])
        out.append({"": label, "Bitcoin-settled options": b, "USDC-settled options": u})
    return pd.DataFrame(out)


def _jsonable(x):
    if isinstance(x, dict):
        return {k: _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return None if np.isnan(x) else float(x)
    return x


def write_results(results: dict, out_dir: Path, draw: bool = True) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    summary = {}
    if results.get("settlement"):
        (out / "settlement_buffer.json").write_text(json.dumps(_jsonable(results["settlement"]), indent=2))
        summary["settlement"] = results["settlement"]
    for settle, r in results.get("by_settle", {}).items():
        sfx = "" if settle == "btc" else f"_{settle}"
        r["outside"].to_csv(out / f"table2_outside_share{sfx}.csv", index=False)
        r["waterfall"].to_csv(out / f"figure2_waterfall{sfx}.csv", index=False)
        r["trades"].to_csv(out / f"trades{sfx}.csv", index=False)
        r["longshot"].to_csv(out / f"figure3_longshot{sfx}.csv", index=False)
        r["leadlag"].to_csv(out / f"table3_leadlag_by_morning{sfx}.csv", index=False)
        if draw and settle == "btc":
            figures.waterfall(r["waterfall"], out / "figure2_waterfall.png")
            figures.longshot(r["longshot"], out / "figure3_longshot.png")
        summary[settle] = r["summary"]
    if "table4" in results:
        results["table4"].to_csv(out / "table4_usdc_comparison.csv", index=False)
    (out / "summary.json").write_text(json.dumps(_jsonable(summary), indent=2))
