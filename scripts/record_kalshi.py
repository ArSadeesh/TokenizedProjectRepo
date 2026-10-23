#!/usr/bin/env python
"""Record Kalshi's 08:00 UTC KXBTCD order books for one morning.

    python scripts/record_kalshi.py              # today (UTC), until 08:00 UTC
    python scripts/record_kalshi.py --date 2026-10-16
"""
import argparse
import asyncio
import json
import logging
from datetime import datetime, timezone

import _path  # noqa: F401
from gap.config import DATA_DIR
from gap.recorders import kalshi
from gap.recorders.kalshi_auth import credentials_from_env
from gap.recorders.writer import JsonlWriter, raw_path
from gap.timeutil import expiry

log = logging.getLogger("record_kalshi")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", default=datetime.now(timezone.utc).date().isoformat())
    ap.add_argument("--root", default=str(DATA_DIR / "raw"))
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    day = datetime.strptime(args.date, "%Y-%m-%d").date()

    key_id, key = credentials_from_env()
    markets = kalshi.markets_for_day(kalshi.list_markets(day), day)
    meta = raw_path("kalshi", day, "markets", args.root).with_name("markets.json")
    meta.parent.mkdir(parents=True, exist_ok=True)
    meta.write_text(json.dumps(markets, indent=1))
    if not markets:
        # Kalshi pauses trading on Thursdays from 3 to 5am ET. Before the
        # November clock change that is our whole window, so nothing is listed.
        log.warning("no 08:00 UTC KXBTCD markets for %s (Thursday maintenance?)", day)
        return 0
    tickers = [m["ticker"] for m in markets]
    log.info("recording %d Kalshi markets until %s", len(tickers), expiry(day))
    with JsonlWriter(raw_path("kalshi", day, "book", args.root)) as w:
        asyncio.run(kalshi.record(tickers, expiry(day), w, key_id, key))
        log.info("saved %d messages", w.count)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
