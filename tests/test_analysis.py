import json

import numpy as np
import pandas as pd

from sqp import config as C
from sqp.analysis import icc_anova, svy_mean


def test_itt_confidence_interval_covers_true_effect(pipeline_outputs):
    s = json.loads((C.TABLES / "summary.json").read_text())
    assert s["itt_main"]["ci_low"] <= s["true_effect"] <= s["itt_main"]["ci_high"]


def test_svy_mean_matches_hand_calculation():
    # 2 strata x 2 PSUs, made-up numbers that can be checked on paper
    df = pd.DataFrame({"y": [1, 0, 1, 1, 0, 0, 1, 0], "weight": [1, 1, 2, 2, 1, 1, 3, 3],
                       "county_code": [1, 1, 1, 1, 2, 2, 2, 2], "ea_id": list("aabbccdd")})
    r = svy_mean(df, "y")
    assert np.isclose(r["estimate"], (1 + 2 + 2 + 3) / 14)
    m = r["estimate"]; W = 14
    z = df.weight * (df.y - m) / W
    tot = z.groupby(df.ea_id).sum()
    var = 2 * ((tot["a"] - tot[["a", "b"]].mean()) ** 2 + (tot["b"] - tot[["a", "b"]].mean()) ** 2) \
        + 2 * ((tot["c"] - tot[["c", "d"]].mean()) ** 2 + (tot["d"] - tot[["c", "d"]].mean()) ** 2)
    assert np.isclose(r["se"], np.sqrt(var))


def test_icc_is_zero_without_clustering_and_one_with_identical_clusters():
    rng = np.random.default_rng(1)
    d = pd.DataFrame({"y": rng.normal(size=400), "ea_id": np.repeat(range(40), 10)})
    assert icc_anova(d, "y") < 0.1
    d2 = pd.DataFrame({"y": np.repeat(rng.normal(size=40), 10), "ea_id": np.repeat(range(40), 10)})
    assert icc_anova(d2, "y") > 0.99
