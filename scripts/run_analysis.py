#!/usr/bin/env python
"""First look at the panels: how often Kalshi sits outside the Deribit range
(by price bucket), the cost waterfall, and the settlement buffer.

    python scripts/run_analysis.py
"""
import argparse
from pathlib import Path

import pandas as pd

import _path  # noqa: F401
from gap import backtest, basis
from gap.config import DATA_DIR


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--panels", default=str(DATA_DIR / "panel" / "btc"))
    ap.add_argument("--history", default=str(DATA_DIR / "history"))
    args = ap.parse_args()

    files = sorted(Path(args.panels).glob("*.parquet"))
    panel = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    print(f"{len(files)} mornings, {len(panel):,} rows")
    print(backtest.outside_share(panel).to_string(index=False))
    print(backtest.waterfall(panel).to_string(index=False))

    h = Path(args.history)
    if (h / "kalshi_settlements.csv").exists():
        read = lambda p: pd.read_csv(p, parse_dates=["date"]).assign(date=lambda x: x["date"].dt.date)  # noqa: E731
        diffs = basis.settlement_differences(read(h / "kalshi_settlements.csv"), read(h / "deribit_delivery.csv"))
        print(basis.buffer_summary(diffs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
