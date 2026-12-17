"""Load the raw export into DuckDB and build the SQL models in ``sql/`` in order."""
from __future__ import annotations

import duckdb
import pandas as pd

from . import config as C


def build(raw_csv=None) -> duckdb.DuckDBPyConnection:
    raw_csv = raw_csv or C.RAW / "survey_export.csv"
    if C.DB_PATH.exists():
        C.DB_PATH.unlink()
    con = duckdb.connect(str(C.DB_PATH))
    params = {"raw_csv": str(raw_csv).replace("'", "''"),
              "min_duration": C.MIN_DURATION_MIN,
              "max_accuracy": C.GPS_MAX_ACCURACY_M}
    for path in sorted(C.SQL.glob("*.sql")):
        sql = path.read_text()
        for k, v in params.items():          # simple {placeholder} substitution
            sql = sql.replace("{" + k + "}", str(v))
        con.execute(sql)
    return con


def table(con: duckdb.DuckDBPyConnection, name: str) -> pd.DataFrame:
    return con.execute(f"SELECT * FROM {name}").df()
