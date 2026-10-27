import pandas as pd

from gap.quality import clean_mask, stale_kalshi, two_sided


def _panel(bid, ask, index):
    n = len(bid)
    return pd.DataFrame({"day": pd.Timestamp("2026-10-16"), "ticker": "T", "second": range(n),
                         "kalshi_bid": bid, "kalshi_ask": ask, "index": index})


def test_crossed_or_missing_quotes_are_dropped():
    p = _panel([0.4, 0.5, None], [0.45, 0.5, 0.6], [1e5] * 3)
    assert two_sided(p).tolist() == [True, False, False]


def test_quote_left_behind_by_bitcoin_is_stale():
    index = [100_000 + 5 * i for i in range(40)]       # +0.2% over 40 s
    p = _panel([0.4] * 40, [0.42] * 40, index)
    s = stale_kalshi(p)
    assert not s.iloc[:29].any() and s.iloc[-1]
    calm = _panel([0.4] * 40, [0.42] * 40, [100_000] * 40)
    assert not stale_kalshi(calm).any()
    assert clean_mask(calm).all()
