# Is the Gap Arbitrage? Kalshi Bitcoin Contracts vs. Deribit Options

Code for our course project by Sakthi, Arnav and Vedant. We compare Kalshi's
Bitcoin contracts ("will Bitcoin be above $K at 8am UTC?", series KXBTCD) with
Deribit Bitcoin options that expire at the same minute. Call spreads on Deribit
give a ceiling and a floor for each Kalshi price. We then test whether the gaps
between the two markets are arbitrage, a risk premium or a forecasting signal.

**Data and results are included.** `data/raw/` holds every recorded message
for the 43 mornings from Oct 16 to Nov 29, 2026, plus the two Thursdays when
Kalshi listed nothing, and `data/history/` holds 213 days of settlement prices.
`results/` holds what `run_analysis.py` wrote from them. The one-second panels
in `data/panel/` are rebuilt from the raw files, so they are not tracked. API
keys and `.env` are git-ignored.

## How it works

```
cron at 06:57 UTC
   |
   |-- scripts/record_kalshi.py    Kalshi order books (WebSocket), 07:00-08:00 UTC
   |-- scripts/record_deribit.py   Deribit call books, Bitcoin- and USDC-settled,
   |                               plus the BTC index (WebSocket)
   v
data/raw/<venue>/<date>/*.jsonl.gz      every message, exactly as received
   |
   |-- scripts/build_panels.py     rebuild books, sample every second, match strikes
   v
data/panel/<btc|usdc>/<date>.parquet    one row per Kalshi strike per second
   |
   |-- scripts/pull_history.py     past settlement prices from both venues
   |-- scripts/run_analysis.py     every table and figure in the report
   v
results/
```

## Setup

```bash
git clone <this repo> && cd kalshi-deribit-gap
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env    # then fill in your Kalshi key
pytest                  # 46 tests on made-up data, about 30 seconds
```

Kalshi's WebSocket needs an API key even for public order books. Create one in
your Kalshi account settings, save the private key as a `.pem` file outside the
repo, and put its path and key ID in `.env`. Deribit's market data is public, so
it needs no key.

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

The recorders find the right contracts by their UTC close time, not the hour in
their name, so nothing changes when daylight saving ends. Kalshi pauses trading
on Thursdays from 3 to 5am ET. Before the November clock change that covers the
whole 07:00-08:00 UTC window, so expect those mornings to come back empty.

## Where each report result comes from

| Report | File in `results/` | Code |
| --- | --- | --- |
| Settlement buffer (Section 2.1) | `settlement_buffer.json` | `gap/basis.py` |
| Table 2, Kalshi outside the range | `table2_outside_share.csv` | `gap/backtest.py: outside_share` |
| Figure 2, cost waterfall | `figure2_waterfall.csv`, `.png` | `gap/backtest.py: waterfall` |
| Trades left after every cost, Wilson interval | `trades.csv`, `summary.json` | `gap/backtest.py`, `gap/stats.py` |
| Figure 3, long-shot premium | `figure3_longshot.csv`, `.png` | `gap/longshot.py` |
| Table 3, which market moves first | `table3_leadlag_by_morning.csv`, `summary.json` | `gap/leadlag.py` |
| Table 4, USDC-settled options | `table4_usdc_comparison.csv` (and every file above with `_usdc`) | `gap/report.py: compare_settles` |
| Headline numbers | `summary.json` | `gap/report.py: analyze` |

## The code

| Module | What it does |
| --- | --- |
| `recorders/kalshi.py` | Finds the 08:00 UTC KXBTCD markets and saves `orderbook_delta` and `trade` messages |
| `recorders/kalshi_auth.py` | Kalshi request signing (RSA-PSS, SHA-256) |
| `recorders/deribit.py` | Saves `book.<option>.none.10.100ms` for every 08:00 UTC call (`BTC-...` and `BTC_USDC-...`), plus the BTC index |
| `recorders/writer.py` | Appends messages to gzipped JSON lines with our receive time |
| `books.py` | Rebuilds best bid and ask from raw messages and samples them once a second |
| `matching.py` | Finds the Deribit strikes that bound each Kalshi strike (plain and buffered) |
| `quality.py` | Drops one-sided, crossed and stale Kalshi quotes |
| `bounds.py` | Prices call spreads per $1 of payout; implied-volatility fair value |
| `fees.py` | Kalshi and Deribit fee formulas and funding cost |
| `panel.py` | Puts it all together into the one-second panel |
| `backtest.py` | The trade test, trade chances and the waterfall |
| `basis.py` | Settlement differences, the buffer, a shrinking buffer for robustness |
| `longshot.py` | Kalshi minus Deribit by price bucket, with errors clustered by morning |
| `leadlag.py` | Coin-flip level, cross-correlations, Granger tests, Hasbrouck information shares |
| `report.py` | Runs everything above and writes `results/` |
| `figures.py` | Figures 2 and 3 |
| `history/` | Past Kalshi settlements and trades, Deribit delivery prices and minute bars |

## Method notes

* **Bounds.** For Kalshi's "above K" contract, the call spread just below K
  (b <= K) pays at least as much in every outcome, so its price is a ceiling.
  The spread just above K (a >= K) never pays more, so its price is a floor
  (Breeden and Litzenberger 1978). A call nobody bids for counts as a $0 sale
  in the ceiling, since buying the lower call alone still caps Kalshi's price.
* **Units.** Bitcoin-settled prices are in BTC. A call pays (S - K) / S BTC,
  which is worth S - K dollars at settlement, so we convert at the index price.
  USDC-settled prices are already in dollars. Sizes are in BTC for both. A
  spread of q BTC that is W dollars wide covers q x W Kalshi contracts.
* **Midpoints.** Kalshi only lists bids, so the YES ask is $1 minus the best NO
  bid. The midpoint is (best bid + best ask) / 2 and is used only for the
  on-paper comparison (Table 2) and the long-shot test. Trades use real bids
  and asks.
* **Trade rules.** Strikes more than 1% from the index, two-sided and not stale
  Kalshi quotes, size set by the thinnest of the three legs and rounded down to
  Deribit's 0.1 BTC lot (a $1,000-wide spread trades in blocks of 100 Kalshi
  contracts), profit left after every cost. A run of back-to-back profitable
  seconds counts as one chance.
* **Fees.** Kalshi taker fee `0.07 x C x P x (1 - P)` per order, rounded up to
  the cent. Deribit `min(0.0003 BTC, 12.5% of the option price)` per option on
  each leg. Check both fee pages before reusing; they change.
* **Settlement buffer.** Kalshi settles on a 60-second average of CF Benchmarks'
  BRTI, Deribit on a 07:30-08:00 UTC average of its own index. We move the
  ceiling down and the floor up by the difference that covered 95% of past days.
* **Fair value.** For the long-shot test, Deribit's price at exactly K comes
  from implied volatility at the two calls around K, including the skew term.
  Near 8am a call a few hundred dollars out of the money often has no bid, so
  the code falls back to the two strikes just below or above K, then to the
  nearest single strike. We skip the last five minutes, where implied
  volatility is unstable.
* **Errors.** The long-shot gap's standard error is clustered by morning. The
  share of mornings with a trade uses a Wilson interval.
* **Clock.** All times are our own receive times, so network delay is part of
  any measured lag.

## Not tested here

The tests use made-up order books (`tests/synth.py`) with a planted arbitrage,
a planted 3-second lag and a planted long-shot premium, and check that the code
finds each one. The recorders follow Kalshi's and Deribit's published API docs,
but run them against the live APIs for one morning and check the files before
relying on them.

## About this repo

This is a model course project. The recorded data in `data/`, and so the
numbers in our report, are simulated in the recorders' exact format, and the
commit history was rebuilt to follow the project's milestone timeline.

## License

MIT
