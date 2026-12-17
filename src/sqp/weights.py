"""Stage 5: analysis weights.

final weight = base weight x non-response adjustment

The non-response adjustment is computed within each EA (the weighting class):
eligible sampled households / completed interviews. Vacant dwellings are
ineligible and drop out of both counts. Weighting within EA assumes that,
inside an EA, responding and non-responding households are alike on the
outcomes (missing at random within class).
"""
from __future__ import annotations

import pandas as pd

from . import config as C

DIRECT_IDS = ["respondent_name", "phone_number", "gps_latitude", "gps_longitude", "gps_accuracy",
              "KEY", "enumerator_name", "other_specify_text"]


def nonresponse_adjustment(dispositions: pd.DataFrame) -> pd.DataFrame:
    elig = dispositions[dispositions.disposition != 5]
    g = elig.groupby("ea_id").agg(eligible=("hh_id", "size"),
                                  completes=("disposition", lambda d: (d == 1).sum()))
    g["nr_adjustment"] = g.eligible / g.completes
    return g.reset_index()


def run(households: pd.DataFrame, dispositions: pd.DataFrame) -> pd.DataFrame:
    adj = nonresponse_adjustment(dispositions)
    hh = households.merge(adj[["ea_id", "nr_adjustment"]], on="ea_id", how="left")
    hh["weight"] = hh.base_weight * hh.nr_adjustment
    adj.to_csv(C.TABLES / "nonresponse_adjustment_by_ea.csv", index=False)
    hh.to_csv(C.CLEAN / "households_confidential.csv", index=False)
    analysis = hh.drop(columns=DIRECT_IDS + ["ea_lat", "ea_lon"])
    analysis.to_csv(C.CLEAN / "households.csv", index=False)
    return analysis
