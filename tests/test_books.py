import numpy as np
import pandas as pd

from gap.books import KalshiBook, deribit_quotes, kalshi_quotes, sample_seconds


def _snap(seq, yes, no, ticker="T"):
    return {"recv_ms": seq * 1000, "msg": {"type": "orderbook_snapshot", "sid": 1, "seq": seq,
                                           "msg": {"market_ticker": ticker, "yes": yes, "no": no}}}


def _delta(seq, price, delta, side, ticker="T"):
    return {"recv_ms": seq * 1000, "msg": {"type": "orderbook_delta", "sid": 1, "seq": seq,
                                           "msg": {"market_ticker": ticker, "price": price,
                                                   "delta": delta, "side": side}}}


def test_yes_ask_comes_from_the_best_no_bid():
    b = KalshiBook()
    b.snapshot({"yes": [[40, 10], [42, 5]], "no": [[55, 7], [50, 3]]})
    assert b.best() == (0.42, 0.45, 5, 7)
    b.delta({"side": "yes", "price": 42, "delta": -5})
    assert b.best()[0] == 0.40


def test_dollar_fields_are_read_too():
    b = KalshiBook()
    b.snapshot({"yes_dollars": [["0.0300", 100]], "no_dollars": [["0.9600", 50]]})
    assert np.allclose(b.best(), (0.03, 0.04, 100, 50))


def test_sequence_gap_blanks_the_book_until_the_next_snapshot():
    q = kalshi_quotes([_snap(1, [[40, 10]], [[55, 10]]), _delta(3, 41, 5, "yes"),
                       _snap(4, [[41, 10]], [[55, 10]])])
    assert q["bid"].iloc[0] == 0.40
    assert q["bid"].iloc[1:-1].isna().all()
    assert q["bid"].iloc[-1] == 0.41


def test_empty_side_is_not_filled_from_an_old_quote():
    recs = [{"recv_ms": t, "msg": {"method": "subscription", "params": {
        "channel": "book.BTC-16OCT26-101000-C.none.10.100ms",
        "data": {"instrument_name": "BTC-16OCT26-101000-C", "bids": bids, "asks": [[0.0002, 1]]}}}}
        for t, bids in ((1_000, [[0.0001, 1]]), (2_000, []))]
    q, _ = deribit_quotes(recs)
    s = sample_seconds(q, "instrument", ["bid", "ask"], 1, 4)
    assert s["bid"].iloc[0] == 0.0001
    assert s["bid"].iloc[1:].isna().all()          # bid pulled, stays pulled
    assert (s["ask"] == 0.0002).all()


def test_sample_seconds_forward_fills_quiet_seconds():
    df = pd.DataFrame({"recv_ms": [1_200, 1_900, 4_100], "bid": [1.0, 2.0, 3.0]})
    s = sample_seconds(df, None, ["bid"], 1, 6)
    assert s["bid"].tolist() == [2.0, 2.0, 2.0, 3.0, 3.0]
