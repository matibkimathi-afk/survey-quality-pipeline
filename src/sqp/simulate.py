"""Stage 2: simulate a SurveyCTO-style export from fieldwork.

The data are synthetic. Names and phone numbers are invented and phone numbers use
the non-existent prefix +254 000 so they cannot belong to a real person.

Known problems are planted on purpose so the high-frequency checks have
something real to find (see ``PLANTED`` below). The true treatment effect is
recorded in ``data/interim/simulation_truth.json`` so the analysis can be
checked against it.
"""
from __future__ import annotations

import hashlib
import json
import uuid

import numpy as np
import pandas as pd

from . import config as C

PLANTED = {
    "speeder_enumerator": "E07",
    "straightliner_enumerator": "E19",
    "gps_off_enumerator": "E23",
    "duplicate_households": 8,
    "income_extra_zeros": 6,
    "age_typos": 7,
}

FIRST = ["Wanjiru", "Otieno", "Akinyi", "Kiprono", "Mwende", "Barasa", "Achieng", "Mutua",
         "Chebet", "Omondi", "Nekesa", "Kamau", "Halima", "Abdi", "Naliaka", "Wekesa"]
LAST = ["Njoroge", "Ochieng", "Kiptoo", "Mwangi", "Wafula", "Odhiambo", "Muthoni", "Hassan",
        "Kibet", "Atieno", "Mutiso", "Juma", "Wairimu", "Ekiru", "Lekishon", "Nyaga"]
ENUM_FIRST = ["Grace", "Brian", "Faith", "Kevin", "Mercy", "Dennis", "Joy", "Victor"]

# Free-text answers to "Main source of income: other (specify)". Includes the
# spelling variants seen in real field data.
OTHER_SPECIFY = ["boda boda", "Boda-boda rider", "bodaboda", "selling mitumba", "mitumba business",
                 "casual labour", "casual work at farms", "kibarua", "fishing", "fish monger",
                 "M-Pesa agent", "mpesa shop", "tailoring", "jua kali welding", "jua kali",
                 "hawking", "mama mboga", "remittances from son", "help from relatives",
                 "charcoal burning", "quarry work", "nothing"]

FIES_DIFFICULTY = np.array([-1.6, -1.1, -0.6, -0.2, 0.3, 0.8, 1.4, 2.0])
SAT_ITEMS = 6


def _fies(theta: np.ndarray, rng) -> np.ndarray:
    theta = np.asarray(theta, dtype=float)
    p = 1 / (1 + np.exp(-(theta[:, None] - FIES_DIFFICULTY[None, :])))
    return (rng.random(p.shape) < p).astype(int)


def simulate(sample: pd.DataFrame, households: pd.DataFrame, assignment: pd.DataFrame,
             seed: int = C.SEED_SIMULATION) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    rng = np.random.default_rng(seed + 7)
    hh = (households.merge(sample[["ea_id", "county", "county_code", "urban", "ea_lat", "ea_lon"]], on="ea_id")
                    .merge(assignment, on="ea_id"))
    n = len(hh)

    # Enumerators: 32, each covering a contiguous block of EAs.
    eas = sample.sort_values(["county_code", "ea_id"]).ea_id.tolist()
    enum_ids = [f"E{i:02d}" for i in range(1, 33)]
    ea_enum = {ea: enum_ids[i * len(enum_ids) // len(eas)] for i, ea in enumerate(eas)}
    hh["enumerator_id"] = hh.ea_id.map(ea_enum)
    hh["enumerator_name"] = hh.enumerator_id.map(
        lambda e: f"{ENUM_FIRST[int(e[1:]) % len(ENUM_FIRST)]} {LAST[int(e[1:]) % len(LAST)]}")

    # Disposition codes (simplified AAPOR): 1 complete, 2 partial, 3 refusal,
    # 4 non-contact after 3 visits, 5 vacant / not a dwelling (ineligible).
    p_disp = np.where(hh.urban.to_numpy()[:, None] == 1,
                      [0.80, 0.03, 0.07, 0.08, 0.02], [0.89, 0.02, 0.03, 0.04, 0.02])
    u = rng.random(n)[:, None]
    hh["disposition"] = (u > p_disp.cumsum(axis=1)).sum(axis=1) + 1

    # Household characteristics
    urban = hh.urban.to_numpy()
    hh["hh_size"] = np.clip(rng.poisson(np.where(urban == 1, 3.2, 4.6)) + 1, 1, 15)
    hh["head_sex"] = np.where(rng.random(n) < 0.33, 2, 1)          # 1 male, 2 female
    hh["head_age"] = np.clip(rng.normal(44, 14, n), 18, 95).round().astype(int)
    hh["head_education"] = rng.choice([0, 1, 2, 3, 4], n, p=[0.12, 0.38, 0.30, 0.12, 0.08])
    log_inc = np.asarray(np.log(np.where(urban == 1, 24000, 12000)) + 0.18 * hh.head_education + rng.normal(0, 0.7, n), dtype=float)
    hh["monthly_income_kes"] = (np.exp(log_inc) / 100).round() * 100
    hh["uses_mobile_money"] = (rng.random(n) < np.where(urban == 1, 0.93, 0.76)).astype(int)
    hh["main_income_source"] = rng.choice([1, 2, 3, 4, 96], n, p=[0.30, 0.25, 0.18, 0.12, 0.15])
    hh["other_specify_text"] = np.where(hh.main_income_source == 96, rng.choice(OTHER_SPECIFY, n), "")

    # Food insecurity (FIES, 8 yes/no items) from a Rasch model, with both
    # potential outcomes simulated so the true effect is known.
    ea_effect = pd.Series(rng.normal(0, 0.45, len(sample)), index=sample.ea_id)
    theta0 = (0.2 - 0.55 * (log_inc - log_inc.mean()) - 0.3 * urban
              + 0.08 * (hh.hh_size.to_numpy() - 4) + hh.ea_id.map(ea_effect).to_numpy()
              + rng.normal(0, 1.0, n))
    shift = -0.55
    y0 = _fies(theta0, np.random.default_rng(seed + 11))
    y1 = _fies(theta0 + shift, np.random.default_rng(seed + 11))
    treat = hh.treatment.to_numpy()
    fies = np.where(treat[:, None] == 1, y1, y0)
    for j in range(8):
        hh[f"fies_{j + 1}"] = fies[:, j]

    # Service satisfaction grid (1-5), used for the straight-lining check.
    sat = np.clip(np.round(rng.normal(3.4, 0.9, (n, 1)) + rng.normal(0, 0.8, (n, SAT_ITEMS))), 1, 5).astype(int)
    natural_straight = rng.random(n) < 0.04
    sat[natural_straight] = sat[natural_straight, :1]
    for j in range(SAT_ITEMS):
        hh[f"sat_{j + 1}"] = sat[:, j]

    # Timing: fieldwork 2-20 November 2026
    day = rng.integers(0, 19, n)
    start = (pd.Timestamp("2026-11-02 08:00") + pd.to_timedelta(day, "D")
             + pd.to_timedelta(rng.integers(0, 9 * 60, n), "m"))
    duration = np.clip(rng.normal(42, 9, n), 18, 120)
    hh["starttime"] = start
    hh["duration_sec"] = (duration * 60).round().astype(int)

    # GPS: within ~500 m of the EA centre, with ordinary accuracy noise
    hh["gps_latitude"] = (hh.ea_lat + rng.normal(0, 0.004, n)).round(6)
    hh["gps_longitude"] = (hh.ea_lon + rng.normal(0, 0.004, n)).round(6)
    hh["gps_accuracy"] = np.clip(rng.lognormal(np.log(9), 0.5, n), 3, 80).round(1)

    # ---- Planted quality problems ---------------------------------------
    e = hh.enumerator_id
    sp = (e == PLANTED["speeder_enumerator"]) & (rng.random(n) < 0.55)
    hh.loc[sp, "duration_sec"] = rng.integers(7 * 60, 14 * 60, sp.sum())

    sl = (e == PLANTED["straightliner_enumerator"]) & (rng.random(n) < 0.65)
    for j in range(1, SAT_ITEMS):
        hh.loc[sl, f"sat_{j + 1}"] = hh.loc[sl, "sat_1"]

    go = (e == PLANTED["gps_off_enumerator"]) & (rng.random(n) < 0.5)
    hh.loc[go, ["gps_latitude", "gps_longitude"]] = [-1.2864, 36.8172]   # Nairobi CBD office
    hh.loc[go, "gps_accuracy"] = rng.uniform(120, 900, go.sum()).round(1)

    completes = hh.index[hh.disposition == 1]
    typo_inc = rng.choice(completes, PLANTED["income_extra_zeros"], replace=False)
    hh.loc[typo_inc, "monthly_income_kes"] *= 100
    typo_age = rng.choice(completes.difference(typo_inc), PLANTED["age_typos"], replace=False)
    hh.loc[typo_age, "head_age"] = rng.choice([4, 7, 444, 999], PLANTED["age_typos"])

    # Non-completes: substantive questions are blank
    substantive = (["hh_size", "head_sex", "head_age", "head_education", "monthly_income_kes",
                    "uses_mobile_money", "main_income_source", "other_specify_text"]
                   + [f"fies_{j}" for j in range(1, 9)] + [f"sat_{j}" for j in range(1, SAT_ITEMS + 1)])
    nc = hh.disposition != 1
    hh[substantive] = hh[substantive].astype(object)
    hh.loc[nc, substantive] = None
    hh.loc[nc, "duration_sec"] = rng.integers(60, 300, nc.sum())
    hh["consent"] = np.where(hh.disposition.isin([1, 2]), 1, np.where(hh.disposition == 3, 0, None))

    hh["respondent_name"] = [f"{rng.choice(FIRST)} {rng.choice(LAST)}" for _ in range(n)]
    hh.loc[hh.disposition.isin([4, 5]), "respondent_name"] = None
    hh["phone_number"] = [f"+254 000 {rng.integers(100, 999)} {rng.integers(100, 999)}" for _ in range(n)]
    hh.loc[hh.disposition != 1, "phone_number"] = None

    # Duplicate submissions: the same household uploaded twice, the second
    # time a day later with one corrected value.
    dup_src = rng.choice(completes.difference(typo_inc).difference(typo_age), PLANTED["duplicate_households"], replace=False)
    dups = hh.loc[dup_src].copy()
    dups["starttime"] = dups.starttime + pd.Timedelta(days=1)
    dups["hh_size"] = dups.hh_size.astype(int) + 1
    hh = pd.concat([hh, dups], ignore_index=True)

    n = len(hh)
    urng = np.random.default_rng(seed + 99)
    hh["KEY"] = [f"uuid:{uuid.UUID(bytes=urng.bytes(16), version=4)}" for _ in range(n)]
    hh["endtime"] = hh.starttime + pd.to_timedelta(hh.duration_sec, "s")
    hh["SubmissionDate"] = hh.endtime + pd.to_timedelta(urng.integers(5, 600, n), "m")
    hh["formdef_version"] = "2611011200"
    hh["deviceid"] = hh.enumerator_id.map(
        lambda x: "collect:" + hashlib.sha1(x.encode()).hexdigest()[:12])

    cols = (["SubmissionDate", "starttime", "endtime", "deviceid", "formdef_version", "KEY",
             "enumerator_id", "enumerator_name", "county", "ea_id", "hh_id", "dwelling_no",
             "disposition", "consent", "respondent_name", "phone_number",
             "gps_latitude", "gps_longitude", "gps_accuracy", "duration_sec"] + substantive)
    export = hh[cols].sort_values("SubmissionDate").reset_index(drop=True)
    for c in ("SubmissionDate", "starttime", "endtime"):
        export[c] = pd.to_datetime(export[c]).dt.strftime("%b %d, %Y %I:%M:%S %p")

    # Field-team responses to the HFC queries: the extra-zero incomes were
    # confirmed as entry errors during back-checks, and true ages recovered.
    true_age = rng.integers(25, 75, len(typo_age))
    corrections = pd.concat([
        pd.DataFrame({"hh_id": hh.loc[typo_inc, "hh_id"], "variable": "monthly_income_kes",
                      "old_value": hh.loc[typo_inc, "monthly_income_kes"],
                      "new_value": hh.loc[typo_inc, "monthly_income_kes"] / 100,
                      "source": "back-check call: enumerator typed two extra zeros"}),
        pd.DataFrame({"hh_id": hh.loc[typo_age[:4], "hh_id"], "variable": "head_age",
                      "old_value": hh.loc[typo_age[:4], "head_age"], "new_value": true_age[:4],
                      "source": "back-check visit: age confirmed with household head"}),
    ], ignore_index=True)

    s0, s1 = y0.sum(1), y1.sum(1)
    elig = (hh.disposition.iloc[: len(y0)] == 1).to_numpy()
    truth = {
        "true_ate_fies_score_sample_completes": float((s1 - s0)[elig].mean()),
        "latent_shift": shift,
        "planted": PLANTED,
        "note": "Average of individual (Y1 - Y0) over completed interviews; used to check the ITT estimate.",
    }
    return export, corrections, truth


def run(sampling_out: dict) -> pd.DataFrame:
    export, corrections, truth = simulate(sampling_out["sample"], sampling_out["households"],
                                          sampling_out["assignment"])
    C.RAW.mkdir(parents=True, exist_ok=True)
    export.to_csv(C.RAW / "survey_export.csv", index=False)
    corrections.to_csv(C.RAW / "field_corrections.csv", index=False)
    (C.INTERIM / "simulation_truth.json").write_text(json.dumps(truth, indent=2))
    return export
