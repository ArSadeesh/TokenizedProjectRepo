#!/usr/bin/env python
"""Rebuild the books from raw messages and write one-second panels.

    python scripts/build_panels.py                 # every recorded morning
    python scripts/build_panels.py --settle btc    # Bitcoin-settled only

Writes data/panel/<settle>/<date>.parquet."""
import argparse
import json
from datetime import datetime
from pathlib import Path

import _path  # noqa: F401
from gap.books import deribit_quotes, kalshi_quotes
from gap.config import DATA_DIR, SETTLES
from gap.panel import build_panel
from gap.recorders.writer import read_jsonl


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", default=str(DATA_DIR / "raw"))
    ap.add_argument("--out", default=str(DATA_DIR / "panel"))
    ap.add_argument("--settle", nargs="+", choices=SETTLES, default=list(SETTLES))
    args = ap.parse_args()
    raw, out = Path(args.raw), Path(args.out)

    days = sorted(p.name for p in (raw / "kalshi").iterdir() if p.is_dir()) if (raw / "kalshi").exists() else []
    for name in days:
        day = datetime.strptime(name, "%Y-%m-%d").date()
        kdir, ddir = raw / "kalshi" / name, raw / "deribit" / name
        markets = json.loads((kdir / "markets.json").read_text()) if (kdir / "markets.json").exists() else []
        if not markets or not (kdir / "book.jsonl.gz").exists() or not (ddir / "book.jsonl.gz").exists():
            print(f"{name}: skipped (no markets or missing files)")
            continue
        kq = kalshi_quotes(read_jsonl(kdir / "book.jsonl.gz"))
        dq, iq = deribit_quotes(read_jsonl(ddir / "book.jsonl.gz"))
        for settle in args.settle:
            panel = build_panel(day, markets, kq, dq, iq, settle)
            if panel.empty:
                print(f"{name} {settle}: empty")
                continue
            path = out / settle / f"{name}.parquet"
            path.parent.mkdir(parents=True, exist_ok=True)
            panel.to_parquet(path, index=False)
            print(f"{name} {settle}: {len(panel):,} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
