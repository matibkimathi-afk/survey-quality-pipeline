"""Stage 4: cleaning, recoding and the codebook.

Every change to a value is written to ``data/clean/cleaning_log.csv`` with the
rule that caused it, so the clean file can be traced back to the raw export.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from . import config as C
from . import geo

INCOME_SOURCE = {1: "Farming / livestock", 2: "Salaried employment", 3: "Own business / trade",
                 4: "Casual labour", 5: "Transport (boda boda)", 6: "Fishing",
                 7: "Artisan / jua kali", 8: "Transfers / remittances", 9: "No income", 96: "Other"}

# Keyword rules for coding "other, specify" answers. Ordered: first match wins.
OTHER_RULES = [
    (r"boda", 5),
    (r"fish", 6),
    (r"mitumba|hawk|mama mboga|m-?pesa|shop|business", 3),
    (r"casual|kibarua|quarry", 4),
    (r"tailor|jua ?kali|weld|charcoal", 7),
    (r"remittance|relative|help from|son\b", 8),
    (r"^nothing$|^none$", 9),
]

LABELS = {
    "hh_id": "Household ID (EA ID + dwelling number)",
    "ea_id": "Enumeration area ID (primary sampling unit)",
    "county": "County (stratum)",
    "county_code": "County code (KNBS order)",
    "urban": "EA is urban (1) or rural (0)",
    "treatment": "Randomised arm of the household's EA: 1 treatment, 0 control",
    "enumerator_id": "Enumerator code",
    "interview_date": "Date of interview",
    "duration_min": "Interview length in minutes",
    "hh_size": "Number of household members",
    "head_sex": "Sex of household head: 1 male, 2 female",
    "head_age": "Age of household head in years",
    "head_education": "Education of head: 0 none, 1 primary, 2 secondary, 3 TVET/college, 4 university",
    "monthly_income_kes": "Total household income last month (KES)",
    "uses_mobile_money": "Any member used mobile money in the last 30 days (1 yes)",
    "main_income_source": "Main income source, with 'other' answers coded (see value labels)",
    "fies_score": "Food Insecurity Experience Scale raw score (0-8)",
    "food_insecure": "Moderate or severe food insecurity (FIES score >= 4)",
    "sat_mean": "Mean of six service-satisfaction items (1-5)",
    "head_age_band": "Age of head in 5-year bands",
    "hh_size_band": "Household size, 7+ grouped",
    "qc_fast": "Interview shorter than the minimum duration",
    "qc_straightlined": "All satisfaction items identical",
    "qc_enumerator_alert": "Interview by an enumerator flagged in HFCs",
    "base_weight": "Inverse of the household selection probability",
    "weight": "Final analysis weight (base weight x non-response adjustment)",
}


def code_other(text: str) -> int:
    t = (text or "").strip().lower()
    for pattern, code in OTHER_RULES:
        if re.search(pattern, t):
            return code
    return 96


def _parse_time(s):
    return pd.to_datetime(s, format="%b %d, %Y %I:%M:%S %p")


def clean(raw: pd.DataFrame, corrections: pd.DataFrame, sample: pd.DataFrame,
          assignment: pd.DataFrame, enum_alerts: list[str]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    log = []
    df = raw.copy()
    df["submitted_at"] = _parse_time(df.SubmissionDate)

    # 1. Duplicates: keep the latest submission for each household
    df = df.sort_values("submitted_at")
    dropped = df[df.hh_id.duplicated(keep="last")]
    for _, r in dropped.iterrows():
        log.append((r.hh_id, "submission", r.KEY, "dropped", "duplicate household: kept latest submission"))
    df = df.drop_duplicates("hh_id", keep="last").copy()

    # 2. Apply the field team's confirmed corrections
    for _, c in corrections.iterrows():
        m = df.hh_id == c.hh_id
        if m.any():
            df.loc[m, c.variable] = c.new_value
            log.append((c.hh_id, c.variable, c.old_value, c.new_value, c.source))

    num = ["hh_size", "head_sex", "head_age", "head_education", "monthly_income_kes", "uses_mobile_money",
           "main_income_source"] + [f"fies_{j}" for j in range(1, 9)] + [f"sat_{j}" for j in range(1, 7)]
    df[num] = df[num].apply(pd.to_numeric, errors="coerce")

    # 3. Out-of-range ages that could not be confirmed become missing
    bad = (df.disposition == 1) & ~df.head_age.between(*C.AGE_RANGE) & df.head_age.notna()
    for _, r in df[bad].iterrows():
        log.append((r.hh_id, "head_age", r.head_age, "missing", "out of range and not confirmed by back-check"))
    df.loc[bad, "head_age"] = np.nan

    # 4. GPS captured away from the household (>2 km outside its county) is set missing
    far = geo.km_outside_county(df) > 2
    for _, r in df[far].iterrows():
        log.append((r.hh_id, "gps", f"{r.gps_latitude},{r.gps_longitude}", "missing", "GPS more than 2 km outside assigned county"))
    df.loc[far, ["gps_latitude", "gps_longitude"]] = np.nan

    # 5. Code 'other, specify' answers
    oth = df.main_income_source == 96
    df.loc[oth, "main_income_source"] = df.loc[oth, "other_specify_text"].map(code_other)
    recoded = oth & (df.main_income_source != 96)
    log.append(("(all)", "main_income_source", f"{int(oth.sum())} 'other' answers",
                f"{int(recoded.sum())} recoded", "keyword rules in clean.OTHER_RULES"))

    # 6. Derived variables and quality flags
    df["interview_date"] = _parse_time(df.starttime).dt.date
    df["duration_min"] = (df.duration_sec / 60).round(1)
    fies = [f"fies_{j}" for j in range(1, 9)]
    sat = [f"sat_{j}" for j in range(1, 7)]
    df["fies_score"] = df[fies].sum(axis=1, min_count=8)
    df["food_insecure"] = (df.fies_score >= 4).astype("Int64").where(df.fies_score.notna())
    df["sat_mean"] = df[sat].mean(axis=1)
    df["qc_fast"] = ((df.duration_min < C.MIN_DURATION_MIN) & (df.disposition == 1)).astype(int)
    df["qc_straightlined"] = (df[sat].nunique(axis=1) == 1).astype(int).where(df.disposition == 1, 0)
    df["qc_enumerator_alert"] = df.enumerator_id.isin(enum_alerts).astype(int)
    age = df.head_age
    df["head_age_band"] = (pd.cut(age, bins=list(range(15, 101, 5)), right=False,
                                  labels=[f"{a}-{a + 4}" for a in range(15, 100, 5)]).astype(str)
                           .replace("nan", np.nan))
    df["hh_size_band"] = df.hh_size.clip(upper=7).map(lambda x: np.nan if pd.isna(x) else ("7+" if x >= 7 else str(int(x))))

    # 7. Attach design variables and the treatment assignment
    design = sample[["ea_id", "county_code", "urban", "pi_hh", "base_weight", "ea_lat", "ea_lon"]]
    df = df.merge(design, on="ea_id", how="left").merge(assignment, on="ea_id", how="left")
    assert df.base_weight.notna().all(), "household from an EA that is not in the sample"

    dispositions = df[["hh_id", "ea_id", "county", "county_code", "urban", "disposition", "base_weight", "treatment"]].copy()
    keep = ["hh_id", "ea_id", "county", "county_code", "urban", "treatment", "enumerator_id", "interview_date",
            "duration_min", "respondent_name", "phone_number", "gps_latitude", "gps_longitude", "gps_accuracy",
            "KEY", "enumerator_name", "other_specify_text", "ea_lat", "ea_lon",
            "hh_size", "head_sex", "head_age", "head_education", "monthly_income_kes", "uses_mobile_money",
            "main_income_source", *fies, "fies_score", "food_insecure", *sat, "sat_mean",
            "head_age_band", "hh_size_band", "qc_fast", "qc_straightlined", "qc_enumerator_alert",
            "pi_hh", "base_weight"]
    households = df.loc[df.disposition == 1, keep].reset_index(drop=True)
    log = pd.DataFrame(log, columns=["hh_id", "variable", "old_value", "new_value", "rule"])
    return households, dispositions, log


def codebook(df: pd.DataFrame) -> str:
    rows = []
    for col in df.columns:
        s = df[col]
        if pd.api.types.is_numeric_dtype(s) and s.notna().any():
            rng = f"{s.min():,.4g} to {s.max():,.4g}"
        else:
            vals = s.dropna().astype(str).unique()
            rng = ", ".join(sorted(vals)[:6]) + (" ..." if len(vals) > 6 else "")
        rows.append({"variable": col, "label": LABELS.get(col, ""), "type": str(s.dtype),
                     "missing": int(s.isna().sum()), "values / range": rng})
    tbl = pd.DataFrame(rows).to_markdown(index=False)
    src = "\n".join(f"| {k} | {v} |" for k, v in INCOME_SOURCE.items())
    return ("# Codebook: analysis file `data/clean/households.csv`\n\n_Generated automatically from the data._\n\n"
            f"{tbl}\n\n## Value labels: main_income_source\n\n| code | label |\n|---:|:---|\n{src}\n\n"
            "## FIES items\n\nfies_1 to fies_8 follow the FAO Food Insecurity Experience Scale order, from "
            "'worried about not having enough food' (1) to 'went a whole day without eating' (8). 1 = yes.\n")


def run(enum_alerts: list[str]) -> dict:
    raw = pd.read_csv(C.RAW / "survey_export.csv", dtype={"ea_id": str, "hh_id": str})
    corrections = pd.read_csv(C.RAW / "field_corrections.csv", dtype={"hh_id": str})
    sample = pd.read_csv(C.INTERIM / "sampled_eas.csv", dtype={"ea_id": str})
    assignment = pd.read_csv(C.INTERIM / "treatment_assignment.csv", dtype={"ea_id": str})
    households, dispositions, log = clean(raw, corrections, sample, assignment, enum_alerts)
    households.to_csv(C.CLEAN / "households_confidential.csv", index=False)
    dispositions.to_csv(C.CLEAN / "dispositions.csv", index=False)
    log.to_csv(C.CLEAN / "cleaning_log.csv", index=False)
    return {"households": households, "dispositions": dispositions, "log": log}
