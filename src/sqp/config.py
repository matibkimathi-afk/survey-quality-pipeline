"""Project settings. Every number that shapes the design lives here, so a reviewer can find it."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW = DATA / "raw"
INTERIM = DATA / "interim"
CLEAN = DATA / "clean"
PUBLIC = DATA / "public"
EXTERNAL = DATA / "external"
OUTPUTS = ROOT / "outputs"
FIGURES = OUTPUTS / "figures"
TABLES = OUTPUTS / "tables"
DOCS = ROOT / "docs"
SQL = ROOT / "sql"
DB_PATH = DATA / "survey.duckdb"
COUNTIES_GEOJSON = EXTERNAL / "kenya_counties.geojson"

# Seeds: one for the simulation, one for the sample draw, one for randomisation.
# Kept separate so the randomisation can be re-run without changing the sample.
SEED_SIMULATION = 20261217
SEED_SAMPLE = 4471
SEED_RANDOMISATION = 9032

# Sample design: stratified two-stage cluster sample.
# Strata = 47 counties. Stage 1: enumeration areas (EAs) drawn with probability
# proportional to size (PPS). Stage 2: fixed take of households per EA,
# drawn by systematic sampling from the EA listing.
EAS_PER_COUNTY = 2
HOUSEHOLDS_PER_EA = 12

# Randomisation: within each county, one sampled EA is assigned to treatment
# and one to control (cluster randomisation, stratified by county).
# The simulated programme lowers latent food insecurity; the true effect on the
# FIES score is computed in simulate.py and saved to data/interim/simulation_truth.json.

# High-frequency check thresholds
MIN_DURATION_MIN = 15          # interviews shorter than this are flagged as too fast
MAX_DURATION_MIN = 150
SPEEDER_SHARE_ALERT = 0.20     # enumerators with >20% fast interviews are flagged
STRAIGHTLINE_SHARE_ALERT = 0.30
GPS_MAX_ACCURACY_M = 50
OUTLIER_Z = 4                  # robust z-score (median/MAD) cut-off on log income
AGE_RANGE = (15, 100)

# Disclosure control
K_ANONYMITY = 3
QUASI_IDENTIFIERS = ["county", "urban", "head_sex", "head_age_band", "hh_size_band"]
INCOME_TOPCODE_PCTL = 0.99
GPS_DISPLACEMENT_KM = {"urban": 2.0, "rural": 5.0, "rural_1pct": 10.0}

DIRECT_IDENTIFIERS = ["respondent_name", "phone_number", "gps_latitude",
                      "gps_longitude", "gps_accuracy", "hh_id", "KEY",
                      "enumerator_name", "other_specify_text"]


def ensure_dirs():
    for d in (RAW, INTERIM, CLEAN, PUBLIC, FIGURES, TABLES, DOCS):
        d.mkdir(parents=True, exist_ok=True)
