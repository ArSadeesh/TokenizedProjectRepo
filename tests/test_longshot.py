import numpy as np
import pytest

from gap.longshot import clustered_mean, premium_by_bucket
from gap.stats import wilson_ci


def test_clustered_se_is_wider_when_groups_move_together():
    rng = np.random.default_rng(0)
    groups = np.repeat(np.arange(20), 50)
    shocks = rng.normal(0, 1, 20)[groups]
    _, se_clustered = clustered_mean(shocks + rng.normal(0, 0.1, 1000), groups)
    _, se_iid = clustered_mean(rng.normal(0, 1, 1000), np.arange(1000))
    assert se_clustered > 3 * se_iid
    assert np.isnan(clustered_mean(np.ones(5), np.zeros(5))[1])


def test_planted_long_shot_premium_is_recovered(panel):
    # synth.make_morning adds 0.9 cents below 5 cents and takes 0.9 off above 95.
    p = premium_by_bucket(panel).set_index("bucket")
    assert p.loc["1-5¢", "gap_c"] == pytest.approx(0.9, abs=0.4)
    assert p.loc["1-5¢", "ci_low_c"] > 0
    assert p.loc["95-99¢", "gap_c"] < -0.4
    assert abs(p.loc["20-80¢", "gap_c"]) < 0.4


def test_wilson_interval_from_the_report():
    lo, hi = wilson_ci(9, 43)
    assert (round(lo, 2), round(hi, 2)) == (0.11, 0.35)
    assert all(np.isnan(wilson_ci(0, 0)))
