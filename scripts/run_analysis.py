#!/usr/bin/env python
"""Every table and figure in the report, from data/panel and data/history.

    python scripts/run_analysis.py            # both option families
    python scripts/run_analysis.py --combo    # with Deribit's combo fee discount
    python scripts/run_analysis.py --settle btc

Writes results/ (see README for which file backs which table)."""
import argparse
from pathlib import Path

import _path  # noqa: F401
from gap.config import DATA_DIR, RESULTS_DIR, SETTLES, CostParams
from gap.report import analyze, compare_settles, load_panels, settlement_study, write_results


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--panels", default=str(DATA_DIR / "panel"))
    ap.add_argument("--history", default=str(DATA_DIR / "history"))
    ap.add_argument("--out", default=str(RESULTS_DIR))
    ap.add_argument("--settle", nargs="+", choices=SETTLES, default=list(SETTLES))
    ap.add_argument("--combo", action="store_true", help="waive the cheaper Deribit leg (combo orders)")
    ap.add_argument("--mornings", type=int, default=None,
                    help="mornings recorded, including empty ones (default: mornings with a panel)")
    args = ap.parse_args()
    costs = CostParams(deribit_combo_discount=args.combo)

    results = {"settlement": settlement_study(Path(args.history)), "by_settle": {}}
    for settle in args.settle:
        panel = load_panels(Path(args.panels) / settle)
        if panel.empty:
            print(f"no panels for {settle}")
            continue
        results["by_settle"][settle] = analyze(panel, costs, args.mornings)
        s = results["by_settle"][settle]["summary"]
        print(f"{settle}: {s['trades_after_all_costs']} trades, ${s['profit_after_all_costs_usd']:,.0f}, "
              f"{s['mornings_with_trade']}/{s['mornings']} mornings "
              f"(95% CI {s['wilson_95_low']:.0%} to {s['wilson_95_high']:.0%})")
    if {"btc", "usdc"} <= results["by_settle"].keys():
        results["table4"] = compare_settles(results["by_settle"]["btc"]["summary"],
                                            results["by_settle"]["usdc"]["summary"])
    write_results(results, Path(args.out))
    print(f"results written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
