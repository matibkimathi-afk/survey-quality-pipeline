"""Stage 1: sampling frame, two-stage sample draw and cluster randomisation.

Design
------
* Strata: Kenya's 47 counties.
* Stage 1: ``EAS_PER_COUNTY`` enumeration areas per county, drawn by systematic
  PPS (probability proportional to the number of listed households).
* Stage 2: ``HOUSEHOLDS_PER_EA`` households per EA, drawn by systematic
  sampling from the EA household listing.

With PPS at stage 1 and a fixed take at stage 2, every household in a county
has the same selection probability, so the design is self-weighting within
county:  pi_hh = (a * M_i / M_h) * (m / M_i) = a * m / M_h.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point

from . import config as C

# Rough urban share used only to simulate the frame (not official statistics).
URBAN_SHARE = {"Nairobi": 1.0, "Mombasa": 0.9, "Kisumu": 0.5, "Nakuru": 0.45,
               "Kiambu": 0.6, "Machakos": 0.35, "Kajiado": 0.4, "Uasin Gishu": 0.4}


def _random_point_in(poly, rng, max_tries=5000) -> Point:
    minx, miny, maxx, maxy = poly.bounds
    for _ in range(max_tries):
        p = Point(rng.uniform(minx, maxx), rng.uniform(miny, maxy))
        if poly.contains(p):
            return p
    return poly.representative_point()


def load_counties() -> gpd.GeoDataFrame:
    return gpd.read_file(C.COUNTIES_GEOJSON)


def build_frame(counties: gpd.GeoDataFrame | None = None, seed: int = C.SEED_SIMULATION) -> pd.DataFrame:
    """Simulate an EA-level sampling frame: one row per enumeration area.

    This stands in for a census cartography frame, which is not public.
    """
    rng = np.random.default_rng(seed)
    counties = load_counties() if counties is None else counties
    rows = []
    for _, c in counties.iterrows():
        n_eas = int(rng.integers(40, 160))
        urban_share = URBAN_SHARE.get(c.county, float(rng.uniform(0.08, 0.35)))
        for j in range(n_eas):
            urban = rng.random() < urban_share
            size = int(np.clip(rng.lognormal(np.log(160 if urban else 110), 0.45), 30, 600))
            pt = _random_point_in(c.geometry, rng)
            rows.append({
                "ea_id": f"{int(c.county_code):02d}{j + 1:04d}",
                "county": c.county,
                "county_code": int(c.county_code),
                "urban": int(urban),
                "households_listed": size,
                "ea_lat": round(pt.y, 6),
                "ea_lon": round(pt.x, 6),
            })
    return pd.DataFrame(rows)


def draw_sample(frame: pd.DataFrame, seed: int = C.SEED_SAMPLE,
                a: int = C.EAS_PER_COUNTY, m: int = C.HOUSEHOLDS_PER_EA) -> pd.DataFrame:
    """Systematic PPS selection of ``a`` EAs per county, with inclusion probabilities and base weights."""
    rng = np.random.default_rng(seed)
    picked = []
    for county, g in frame.sort_values(["county_code", "ea_id"]).groupby("county", sort=False):
        g = g.copy()
        total = g.households_listed.sum()
        interval = total / a
        start = rng.uniform(0, interval)
        points = start + interval * np.arange(a)
        cum = g.households_listed.cumsum().to_numpy()
        idx = np.searchsorted(cum, points, side="right")
        sel = g.iloc[idx].copy()
        if sel.ea_id.duplicated().any():
            raise ValueError(f"An EA in {county} is larger than the sampling interval; treat it as certainty.")
        sel["county_households"] = total
        sel["pi_ea"] = a * sel.households_listed / total
        sel["pi_hh_within_ea"] = m / sel.households_listed
        sel["pi_hh"] = sel.pi_ea * sel.pi_hh_within_ea
        sel["base_weight"] = 1 / sel.pi_hh
        picked.append(sel)
    sample = pd.concat(picked, ignore_index=True)
    assert (sample.pi_ea <= 1).all(), "PPS probability above 1"
    return sample


def select_households(sample: pd.DataFrame, seed: int = C.SEED_SAMPLE,
                      m: int = C.HOUSEHOLDS_PER_EA) -> pd.DataFrame:
    """Systematic selection of ``m`` dwelling numbers from each EA listing."""
    rng = np.random.default_rng(seed + 1)
    rows = []
    for _, ea in sample.iterrows():
        k = ea.households_listed / m
        start = rng.uniform(0, k)
        dwellings = np.floor(start + k * np.arange(m)).astype(int) + 1
        for d in dwellings:
            rows.append({"ea_id": ea.ea_id, "hh_id": f"{ea.ea_id}-{d:03d}", "dwelling_no": int(d)})
    return pd.DataFrame(rows)


def randomise(sample: pd.DataFrame, seed: int = C.SEED_RANDOMISATION) -> pd.DataFrame:
    """Cluster randomisation stratified by county: one treatment and one control EA per county."""
    rng = np.random.default_rng(seed)
    out = []
    for _, g in sample.sort_values(["county_code", "ea_id"]).groupby("county_code", sort=True):
        arms = np.array([1] * (len(g) // 2) + [0] * (len(g) - len(g) // 2))
        rng.shuffle(arms)
        out.append(pd.DataFrame({"ea_id": g.ea_id.to_numpy(), "treatment": arms}))
    return pd.concat(out, ignore_index=True)


def minimum_detectable_effect(n_clusters: int, m: int, icc: float, sd: float,
                              p_treat: float = 0.5, alpha: float = 0.05, power: float = 0.8) -> float:
    """MDE for a cluster-randomised trial (Bloom 1995), normal approximation."""
    from scipy.stats import norm
    mult = norm.ppf(1 - alpha / 2) + norm.ppf(power)
    return mult * sd * np.sqrt((icc + (1 - icc) / m) / (p_treat * (1 - p_treat) * n_clusters))


def run() -> dict:
    C.ensure_dirs()
    frame = build_frame()
    sample = draw_sample(frame)
    households = select_households(sample)
    assignment = randomise(sample)
    frame.to_csv(C.INTERIM / "sampling_frame.csv", index=False)
    sample.to_csv(C.INTERIM / "sampled_eas.csv", index=False)
    households.to_csv(C.INTERIM / "sampled_households.csv", index=False)
    assignment.to_csv(C.INTERIM / "treatment_assignment.csv", index=False)
    return {"frame": frame, "sample": sample, "households": households, "assignment": assignment}
