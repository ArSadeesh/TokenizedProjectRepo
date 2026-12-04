import numpy as np
import pytest

from gap import backtest
from gap.config import CostParams


def test_planted_trade_survives_every_cost(panel, mornings):
    plant = mornings[0]["plant"]
    final = backtest.final_chances(panel)
    hit = final[final["ticker"].str.endswith(f"T{plant['strike']:.0f}")]
    assert len(hit) == 1
    assert hit["side"].iloc[0] == "sell_kalshi"
    assert hit["net"].iloc[0] > 0
    # Nothing else in the made-up data is a real arbitrage.
    assert len(final) == 1


def test_trades_come_in_whole_deribit_lots(panel):
    t = backtest.evaluate(panel, "fees")
    t = t[t["contracts"] > 0]
    # 0.1 BTC on a $1,000-wide spread is 100 Kalshi contracts.
    assert np.allclose(t["contracts"] % 100, 0)


def test_waterfall_has_every_stage_and_fees_bite(panel):
    wf = backtest.waterfall(panel)
    assert wf["stage"].tolist() == backtest.STAGES
    assert wf["chances"].iloc[0] > wf["chances"].iloc[-1] >= 1
    assert wf["profit_usd"].iloc[-1] <= wf["profit_usd"].iloc[0]


def test_combo_discount_never_lowers_profit(panel):
    plain = backtest.evaluate(panel, "fees")
    combo = backtest.evaluate(panel, "fees", CostParams(deribit_combo_discount=True))
    assert combo["net"].sum() >= plain["net"].sum()


def test_strikes_near_the_index_are_skipped(panel):
    t = backtest.evaluate(panel, "bidask")
    m = panel.set_index(["day", "ticker", "second"])["moneyness"]
    assert (m.loc[list(zip(t["day"], t["ticker"], t["second"]))].abs() > 0.01).all()


def test_long_shots_break_the_range_on_paper(panel):
    out = backtest.outside_share(panel).set_index("bucket")
    assert out.loc[backtest.BUCKETS[0], "share_outside"] > out.loc[backtest.BUCKETS[2], "share_outside"]


def test_unknown_stage_raises(panel):
    with pytest.raises(ValueError):
        backtest.evaluate(panel.head(), "taxes")
