import json

import numpy as np
import pandas as pd

from sqp import config as C
from sqp import clean, sdc
from sqp.simulate import PLANTED


def test_hfc_finds_every_planted_problem(pipeline_outputs):
    flags = pd.read_csv(C.TABLES / "hfc_flags.csv")
    top = lambda check: flags[flags.check == check].enumerator_id.value_counts().idxmax()
    assert top("too_fast") == PLANTED["speeder_enumerator"]
    assert top("straightlined_grid") == PLANTED["straightliner_enumerator"]
    assert top("gps_outside_county") == PLANTED["gps_off_enumerator"]
    assert flags[flags.check == "duplicate_household"].hh_id.nunique() == PLANTED["duplicate_households"]
    assert (flags.check == "income_outlier").sum() == PLANTED["income_extra_zeros"]
    assert (flags.check == "age_out_of_range").sum() == PLANTED["age_typos"]


def test_clean_file_has_one_row_per_household_and_no_bad_values(pipeline_outputs):
    hh = pd.read_csv(C.CLEAN / "households.csv", dtype={"hh_id": str})
    assert hh.hh_id.is_unique
    assert hh.head_age.dropna().between(*C.AGE_RANGE).all()
    assert hh.fies_score.between(0, 8).all()
    for col in ("respondent_name", "phone_number", "gps_latitude"):
        assert col not in hh.columns


def test_other_specify_coding():
    assert clean.code_other("Boda-boda rider") == 5
    assert clean.code_other("selling mitumba") == 3
    assert clean.code_other("kibarua") == 4
    assert clean.code_other("something unusual") == 96


def test_public_file_meets_k_anonymity_and_has_no_identifiers(pipeline_outputs):
    pub = pd.read_csv(C.PUBLIC / "households_public.csv")
    assert not set(C.DIRECT_IDENTIFIERS) & set(pub.columns)
    assert "county" not in pub.columns and "head_age" not in pub.columns
    assert sdc.frequencies(pub).min() >= C.K_ANONYMITY
    conf = pd.read_csv(C.CLEAN / "households_confidential.csv")
    assert pub.monthly_income_kes.max() <= conf.monthly_income_kes.quantile(C.INCOME_TOPCODE_PCTL) + 250


def test_displacement_stays_within_limits(pipeline_outputs):
    conf = pd.read_csv(C.CLEAN / "households_confidential.csv", dtype={"ea_id": str}).drop_duplicates("ea_id")
    disp = sdc.displace(conf[["ea_id", "county", "urban", "ea_lat", "ea_lon"]])
    km = sdc.geo_dist_km(disp.ea_lat, disp.ea_lon, disp.lat_displaced, disp.lon_displaced)
    assert (km <= disp.max_displacement_km + 0.01).all()
    assert (km > 0).mean() > 0.95
