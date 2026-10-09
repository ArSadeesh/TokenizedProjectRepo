# Is the Gap Arbitrage? Kalshi Bitcoin Contracts vs. Deribit Options

Code for our course project by Sakthi, Arnav and Vedant. We compare Kalshi's
Bitcoin contracts ("will Bitcoin be above $K at 8am UTC?", series KXBTCD) with
Deribit Bitcoin options that expire at the same minute, and test whether the
gaps between them are arbitrage, a risk premium or a forecasting signal.

**This repo holds code only.** Recorded data and results stay out of git.

## Plan

1. Recorders for Kalshi's and Deribit's order books, 07:00 to 08:00 UTC each
   morning (Milestone 1).
2. Past settlement prices from both venues, to size a settlement buffer.
3. One-second panels: Kalshi's quotes next to the Deribit call spreads that
   bound them.
4. The trade test with real bids and asks, fees, the buffer and funding
   (Milestone 2).
5. Long-shot premium and lead-lag tests.

## License

MIT
