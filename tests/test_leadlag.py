from gap import leadlag


def test_kalshi_lags_by_the_planted_three_seconds(panel):
    s = leadlag.leadlag_series(panel)
    assert leadlag.best_lag(s, "bitcoin", "kalshi") == 3


def test_granger_runs_one_way(panel):
    s = leadlag.leadlag_series(panel)
    fwd = leadlag.granger_by_morning(s, "bitcoin", "kalshi", 5)
    back = leadlag.granger_by_morning(s, "kalshi", "bitcoin", 5)
    assert (fwd["p_value"] < 0.05).all()
    assert (back["p_value"] < 0.05).sum() <= 1


def test_kalshi_information_share_is_small(panel):
    s = leadlag.leadlag_series(panel)
    shares = leadlag.information_share_by_morning(s, "kalshi", "bitcoin", 5)
    assert len(shares) == 3
    assert (shares["is_kalshi_low"] <= shares["is_kalshi_high"]).all()
    assert shares["is_kalshi"].mean() < 0.5


def test_coin_flip_level_tracks_bitcoin(panel):
    s = leadlag.leadlag_series(panel).dropna(subset=["kalshi"])
    assert (s["kalshi"] - s["bitcoin"]).abs().median() < 250
