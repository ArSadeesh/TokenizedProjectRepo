#!/usr/bin/env python
"""Pull past settlement prices for the settlement-buffer study (Section 2.1).

    python scripts/pull_history.py --start 2026-05-01 --end 2026-11-29

Writes data/history/kalshi_settlements.csv, deribit_delivery.csv and
btc_moves.csv (Bitcoin's move from 07:30 to 08:00 UTC each day)."""
import argparse
from datetime import datetime
from pathlib import Path

import requests

import _path  # noqa: F401
from gap.config import DATA_DIR
from gap.history import deribit, kalshi


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--out", default=str(DATA_DIR / "history"))
    args = ap.parse_args()
    start = datetime.strptime(args.start, "%Y-%m-%d").date()
    end = datetime.strptime(args.end, "%Y-%m-%d").date()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    s = requests.Session()

    k = kalshi.settlement_values(kalshi.settled_markets(start, end, s))
    k.to_csv(out / "kalshi_settlements.csv", index=False)
    d = deribit.delivery_prices(start, end, s)
    d.to_csv(out / "deribit_delivery.csv", index=False)
    m = deribit.half_hour_moves(start, end, s)
    m.to_csv(out / "btc_moves.csv", index=False)
    print(f"kalshi {len(k)} days, deribit {len(d)} days, moves {len(m)} days -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
