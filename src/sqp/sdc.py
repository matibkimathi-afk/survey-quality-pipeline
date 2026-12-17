"""Stage 7: statistical disclosure control and the public-use file.

Steps
-----
1. Remove direct identifiers (names, phone numbers, household GPS, form keys).
2. Replace household, EA and enumerator IDs with random public codes.
3. Global recoding: exact age -> 10-year bands, household size -> 4 bands,
   interview date -> month, income top-coded at the 99th percentile and rounded.
4. k-anonymity on the quasi-identifiers with local suppression. A suppressed
   value is treated as matching any value (the sdcMicro convention).
5. EA coordinates are released only after random displacement (DHS method:
   up to 2 km urban, 5 km rural, 10 km for a random 1% of rural EAs), with the
   point kept inside its county.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C
from . import geo

QI = ["region", "urban", "head_sex", "age_band", "hh_size_band"]
SUPPRESS_ORDER = ["age_band", "hh_size_band", "head_sex"]   # region and urban carry the design: never suppressed

# Former provinces, by county code. With about 21 interviews per county,
# releasing county alongside age and household size would make most
# households unique, so the public file carries region instead.
REGION_BY_CODE = {**{c: "Coast" for c in range(1, 7)}, **{c: "North Eastern" for c in range(7, 10)},
                  **{c: "Eastern" for c in range(10, 18)}, **{c: "Central" for c in range(18, 23)},
                  **{c: "Rift Valley" for c in range(23, 37)}, **{c: "Western" for c in range(37, 41)},
                  **{c: "Nyanza" for c in range(41, 47)}, 47: "Nairobi"}
AGE_BINS = [15, 25, 35, 45, 55, 65, 101]
AGE_LABELS = ["15-24", "25-34", "35-44", "45-54", "55-64", "65+"]


def frequencies(df: pd.DataFrame, qi=QI) -> np.ndarray:
    """Equivalence-class size for each record, with missing values acting as wildcards."""
    out = np.zeros(len(df), dtype=int)
    vals = df[qi].astype(object).where(df[qi].notna(), None).to_numpy()
    for idx in df.groupby(["region", "urban"]).indices.values():
        block = vals[idx]
        for i_local, row in enumerate(block):
            match = np.ones(len(block), dtype=bool)
            for j, v in enumerate(row):
                if v is None:
                    continue
                col = block[:, j]
                match &= np.array([(c is None) or (c == v) for c in col])
            out[idx[i_local]] = match.sum()
    return out


def k_anonymise(df: pd.DataFrame, k: int = C.K_ANONYMITY) -> tuple[pd.DataFrame, dict]:
    df = df.copy()
    suppressed = {c: 0 for c in SUPPRESS_ORDER}
    for _ in range(50):
        f = frequencies(df)
        bad = np.where(f < k)[0]
        if len(bad) == 0:
            break
        for i in bad:
            for col in SUPPRESS_ORDER:
                if pd.notna(df.iat[i, df.columns.get_loc(col)]):
                    df.iat[i, df.columns.get_loc(col)] = np.nan
                    suppressed[col] += 1
                    break
    return df, suppressed


def displace(eas: pd.DataFrame, seed: int = C.SEED_SAMPLE + 500) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    out = eas.copy()
    max_km = np.where(out.urban == 1, C.GPS_DISPLACEMENT_KM["urban"], C.GPS_DISPLACEMENT_KM["rural"])
    rural = np.where(out.urban == 0)[0]
    far = rng.choice(rural, max(1, round(0.01 * len(rural))), replace=False)
    max_km[far] = C.GPS_DISPLACEMENT_KM["rural_1pct"]
    lat, lon = out.ea_lat.to_numpy(float), out.ea_lon.to_numpy(float)
    new_lat, new_lon = lat.copy(), lon.copy()
    for i in range(len(out)):
        for _ in range(100):
            d = rng.uniform(0, max_km[i]); a = rng.uniform(0, 2 * np.pi)
            la = lat[i] + d / 111.32 * np.cos(a)
            lo = lon[i] + d / (111.32 * np.cos(np.radians(lat[i]))) * np.sin(a)
            test = pd.DataFrame({"gps_latitude": [la], "gps_longitude": [lo], "county": [out.county.iat[i]]})
            if geo.km_outside_county(test).iat[0] == 0:
                new_lat[i], new_lon[i] = la, lo
                break
    out["lat_displaced"], out["lon_displaced"] = new_lat.round(5), new_lon.round(5)
    out["max_displacement_km"] = max_km
    return out


def run() -> dict:
    rng = np.random.default_rng(C.SEED_SAMPLE + 900)
    hh = pd.read_csv(C.CLEAN / "households_confidential.csv", dtype={"ea_id": str, "hh_id": str})

    # Risk before treatment: exact age and exact household size as quasi-identifiers
    hh["region"] = hh.county_code.map(REGION_BY_CODE)
    before = hh.assign(age_band=hh.head_age, hh_size_band=hh.hh_size)
    f_before = frequencies(before)
    # The same treatment with county kept, to show why region is released instead
    with_county = hh.assign(region=hh.county, age_band=pd.cut(hh.head_age, AGE_BINS, right=False, labels=AGE_LABELS).astype(object),
                            hh_size_band=pd.cut(hh.hh_size, [0, 2, 4, 6, 99], labels=["1-2", "3-4", "5-6", "7+"]).astype(object))
    _, supp_county = k_anonymise(with_county[QI + ["county"]].copy())

    pub = hh.drop(columns=list(C.DIRECT_IDENTIFIERS) + ["head_age_band", "pi_hh"], errors="ignore").copy()
    ea_map = {e: f"P{n:03d}" for n, e in enumerate(rng.permutation(hh.ea_id.unique()), 1)}
    en_map = {e: f"ENUM{n:02d}" for n, e in enumerate(rng.permutation(hh.enumerator_id.unique()), 1)}
    pub["ea_public_id"] = hh.ea_id.map(ea_map)
    pub["hh_public_id"] = [f"H{n:05d}" for n in rng.permutation(len(hh)) + 1]
    pub["enumerator_code"] = hh.enumerator_id.map(en_map)
    pub["interview_month"] = pd.to_datetime(hh.interview_date).dt.strftime("%Y-%m")
    pub["age_band"] = pd.cut(hh.head_age, AGE_BINS, right=False, labels=AGE_LABELS).astype(object)
    pub["hh_size_band"] = pd.cut(hh.hh_size, [0, 2, 4, 6, 99], labels=["1-2", "3-4", "5-6", "7+"]).astype(object)
    cap = hh.monthly_income_kes.quantile(C.INCOME_TOPCODE_PCTL)
    topcoded = int((hh.monthly_income_kes > cap).sum())
    pub["monthly_income_kes"] = (hh.monthly_income_kes.clip(upper=cap) / 500).round() * 500
    pub = pub.drop(columns=["ea_id", "enumerator_id", "interview_date", "head_age", "hh_size", "hh_size_band_x"],
                   errors="ignore")

    pub, suppressed = k_anonymise(pub)
    f_after = frequencies(pub)
    assert f_after.min() >= C.K_ANONYMITY

    order = ["hh_public_id", "ea_public_id", "region", "urban", "treatment", "enumerator_code",
             "interview_month", "duration_min", "head_sex", "age_band", "hh_size_band", "head_education",
             "monthly_income_kes", "uses_mobile_money", "main_income_source"] + \
            [f"fies_{j}" for j in range(1, 9)] + ["fies_score", "food_insecure"] + \
            [f"sat_{j}" for j in range(1, 7)] + ["sat_mean", "qc_fast", "qc_straightlined", "qc_enumerator_alert",
                                                 "base_weight", "nr_adjustment", "weight"]
    pub = pub[order].sort_values("hh_public_id").reset_index(drop=True)
    pub.to_csv(C.PUBLIC / "households_public.csv", index=False)

    eas = hh.drop_duplicates("ea_id")[["ea_id", "county", "urban", "ea_lat", "ea_lon"]]
    disp = displace(eas)
    true_km = geo_dist_km(disp.ea_lat, disp.ea_lon, disp.lat_displaced, disp.lon_displaced)
    eas_pub = disp.assign(ea_public_id=disp.ea_id.map(ea_map))[
        ["ea_public_id", "county", "urban", "lat_displaced", "lon_displaced"]].sort_values("ea_public_id")
    restricted = C.DATA / "restricted"
    restricted.mkdir(exist_ok=True)
    eas_pub.to_csv(restricted / "ea_locations_displaced.csv", index=False)

    report = {
        "records": len(pub),
        "sample_uniques_before": int((f_before == 1).sum()),
        "share_k_below_3_before": float((f_before < C.K_ANONYMITY).mean()),
        "min_k_after": int(f_after.min()),
        "suppressed": suppressed,
        "suppressed_if_county_released": supp_county,
        "income_topcoded": topcoded, "income_cap": float(cap),
        "max_displacement_km_observed": float(true_km.max()),
        "displacement_within_limits": bool((true_km <= disp.max_displacement_km + 0.01).all()),
    }
    write_report(report)
    return report


def geo_dist_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))


def write_report(r: dict):
    s = r["suppressed"]
    total_cells = r["records"] * len(SUPPRESS_ORDER)
    lines = [
        "# Disclosure control report",
        "",
        "_Generated by `python -m sqp.pipeline`. Simulated data._",
        "",
        "## Quasi-identifiers",
        "",
        "Geography, urban/rural, sex of head, age of head and household size: the details an outsider "
        "could plausibly know about a household and use to find it in the file.",
        "",
        "## Why the public file shows region, not county",
        "",
        f"With about 21 interviews per county, keeping county would have needed "
        f"{sum(r['suppressed_if_county_released'].values()):,} suppressed values to reach k = {C.K_ANONYMITY} "
        f"(age band suppressed for {r['suppressed_if_county_released']['age_band']:,} of {r['records']:,} households), "
        "which would make the age variable close to useless. Releasing the 8 former provinces instead "
        f"needs only {sum(s.values()):,}. County-level analysis stays possible through the restricted file.",
        "",
        "## Risk before and after",
        "",
        "| measure | before | after |",
        "|---|---:|---:|",
        f"| Records unique on the quasi-identifiers | {r['sample_uniques_before']:,} of {r['records']:,} | 0 |",
        f"| Records in a group smaller than k = {C.K_ANONYMITY} | {r['share_k_below_3_before']:.1%} | 0% |",
        f"| Smallest group size (k) | 1 | {r['min_k_after']} |",
        "",
        "## What was changed",
        "",
        "- Removed: respondent names, phone numbers, household GPS, form keys, enumerator names, free-text answers.",
        "- Replaced with random codes: household ID, EA ID, enumerator ID.",
        "- Recoded: age of head to 10-year bands; household size to 1-2 / 3-4 / 5-6 / 7+; interview date to month.",
        f"- Income: top-coded at the 99th percentile (KES {r['income_cap']:,.0f}; {r['income_topcoded']} households) "
        "and rounded to the nearest KES 500.",
        f"- Local suppression to reach k = {C.K_ANONYMITY}: age band {s['age_band']}, household size band "
        f"{s['hh_size_band']}, sex of head {s['head_sex']} values set to missing "
        f"({sum(s.values()) / total_cells:.1%} of these cells).",
        "- Geography: county replaced by region (8 former provinces).",
        f"- EA locations (restricted-access tier, `data/restricted/`): only after random displacement (urban up to 2 km, rural up to 5 km, "
        f"1% of rural EAs up to 10 km), kept inside the county. Largest displacement: "
        f"{r['max_displacement_km_observed']:.1f} km; all within limits: {r['displacement_within_limits']}.",
        "",
        "## Kept for analysis",
        "",
        "Region, public PSU codes and the weights are kept, so users can still compute design-based "
        "standard errors (using region as the stratum, which is slightly conservative).",
        "",
        "## Residual risk",
        "",
        "k-anonymity protects against linking on the listed quasi-identifiers only. Combining the "
        "public EA locations with detailed local knowledge could still narrow down a household, "
        "so the file should be released under a data-use agreement that forbids re-identification.",
        "",
    ]
    (C.DOCS / "disclosure_report.md").write_text("\n".join(lines))
