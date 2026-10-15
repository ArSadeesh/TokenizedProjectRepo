# Is the Gap Arbitrage? Kalshi Bitcoin Contracts vs. Deribit Options

Code for our course project by Sakthi, Arnav and Vedant. We compare Kalshi's
Bitcoin contracts ("will Bitcoin be above $K at 8am UTC?", series KXBTCD) with
Deribit Bitcoin options that expire at the same minute. Call spreads on Deribit
give a ceiling and a floor for each Kalshi price. We then test whether the gaps
between the two markets are arbitrage, a risk premium or a forecasting signal.

**This repo holds code only.** Running the recorders collects data into
`data/`, and the analysis (in progress) will write tables and figures into
`results/`. Both folders are git-ignored, and so are API keys and `.env`.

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
   |-- (next) rebuild books, sample every second, match strikes
   v
data/panel/
```

## Setup

```bash
git clone <this repo> && cd kalshi-deribit-gap
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env    # then fill in your Kalshi key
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

## License

MIT
