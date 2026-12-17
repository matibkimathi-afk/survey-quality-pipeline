import pandas as pd

from sqp import config as C
from sqp import sampling


def test_sample_two_eas_per_county_and_valid_probabilities():
    frame = sampling.build_frame()
    sample = sampling.draw_sample(frame)
    assert (sample.groupby("county").size() == C.EAS_PER_COUNTY).all()
    assert sample.pi_ea.between(0, 1).all()
    assert sample.ea_id.is_unique


def test_base_weights_reproduce_county_totals():
    """Self-weighting design: weights of the full take sum exactly to listed households."""
    frame = sampling.build_frame()
    sample = sampling.draw_sample(frame)
    est = (sample.base_weight * C.HOUSEHOLDS_PER_EA).groupby(sample.county).sum()
    true = frame.groupby("county").households_listed.sum()
    pd.testing.assert_series_equal(est.sort_index(), true.sort_index().astype(float), check_names=False)


def test_randomisation_is_balanced_within_county_and_reproducible():
    sample = sampling.draw_sample(sampling.build_frame())
    a1, a2 = sampling.randomise(sample), sampling.randomise(sample)
    pd.testing.assert_frame_equal(a1, a2)
    arms = a1.merge(sample[["ea_id", "county"]]).groupby("county").treatment.sum()
    assert (arms == 1).all()


def test_household_selection_within_listing():
    sample = sampling.draw_sample(sampling.build_frame())
    hh = sampling.select_households(sample).merge(sample[["ea_id", "households_listed"]])
    assert hh.dwelling_no.between(1, hh.households_listed).all()
    assert hh.hh_id.is_unique
