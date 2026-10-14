#!/usr/bin/env python
"""Record Deribit's 08:00 UTC BTC call books (Bitcoin- and USDC-settled) and
the BTC-USD index for one morning.

    python scripts/record_deribit.py                     # both families
    python scripts/record_deribit.py --settle btc        # Bitcoin-settled only
"""
import argparse
import asyncio
import json
import logging
from datetime import datetime, timezone

import _path  # noqa: F401
from gap.config import DATA_DIR, SETTLES
from gap.recorders import deribit
from gap.recorders.writer import JsonlWriter, raw_path
from gap.timeutil import expiry

log = logging.getLogger("record_deribit")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", default=datetime.now(timezone.utc).date().isoformat())
    ap.add_argument("--settle", nargs="+", choices=SETTLES, default=list(SETTLES))
    ap.add_argument("--root", default=str(DATA_DIR / "raw"))
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    day = datetime.strptime(args.date, "%Y-%m-%d").date()

    names = []
    for settle in args.settle:
        inst = deribit.instruments_for_day(day, settle)
        meta = raw_path("deribit", day, "x", args.root).with_name(f"instruments_{settle}.json")
        meta.parent.mkdir(parents=True, exist_ok=True)
        meta.write_text(json.dumps(inst, indent=1))
        names += [i["instrument_name"] for i in inst]
        log.info("%d %s calls expire at %s", len(inst), settle, expiry(day))
    with JsonlWriter(raw_path("deribit", day, "book", args.root)) as w:
        asyncio.run(deribit.record(names, expiry(day), w))
        log.info("saved %d messages", w.count)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
