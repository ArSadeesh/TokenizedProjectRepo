# Is the Gap Arbitrage? Kalshi Bitcoin Contracts vs. Deribit Options

Code for our course project by Sakthi, Arnav and Vedant. We compare Kalshi's
Bitcoin contracts ("will Bitcoin be above $K at 8am UTC?", series KXBTCD) with
Deribit Bitcoin options that expire at the same minute. Call spreads on Deribit
give a ceiling and a floor for each Kalshi price. We then test whether the gaps
between the two markets are arbitrage, a risk premium or a forecasting signal.

**Data and results are included.** `data/raw/` holds every recorded message
for the 43 mornings from Oct 16 to Nov 29, 2026
## Running it

| Step | Command | Output |
| --- | --- | --- |
| Record one morning | `scripts/record_morning.sh` (or the two `record_*.py` scripts) | `data/raw/...` |
| Record every morning | add `scripts/crontab.example` with `crontab -e` | `data/raw/...` |
| Past settlement prices | `python scripts/pull_history.py --start 2026-05-01 --end 2026-11-29` | `data/history/*.csv` |
| Build panels | `python scripts/build_panels.py` | `data/panel/<settle>/<date>.parquet` |
| All results (works on the included data) | `python scripts/build_panels.py` then `python scripts/run_analysis.py --mornings 43` | `results/` |
| With Deribit's combo fee discount | `python scripts/run_analysis.py --combo` | `results/` |
| Bitcoin-settled options only | add `--settle btc` to `build_panels.py` and `run_analysis.py` | |

`--mornings` counts every morning we recorded, including the empty ones, so the
share of mornings with a trade has the right denominator.
