"""Geospatial helpers: GPS-in-county checks and county maps."""
from __future__ import annotations

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from . import config as C


def counties() -> gpd.GeoDataFrame:
    return gpd.read_file(C.COUNTIES_GEOJSON)


def county_of_points(df: pd.DataFrame, lat="gps_latitude", lon="gps_longitude") -> pd.Series:
    """Return the county each GPS point falls in (None if outside Kenya or missing)."""
    pts = gpd.GeoDataFrame(df[[lat, lon]].copy(),
                           geometry=gpd.points_from_xy(df[lon], df[lat]), crs="EPSG:4326")
    joined = gpd.sjoin(pts, counties()[["county", "geometry"]], how="left", predicate="within")
    joined = joined[~joined.index.duplicated()]
    return joined["county"].reindex(df.index)


def km_outside_county(df: pd.DataFrame, lat="gps_latitude", lon="gps_longitude",
                      county_col="county") -> pd.Series:
    """Distance in km from each GPS point to the boundary of its assigned county (0 if inside)."""
    shapes = counties().to_crs(epsg=21037).set_index("county").geometry   # Arc 1960 / UTM 37S, metres
    pts = gpd.GeoSeries(gpd.points_from_xy(df[lon], df[lat]), index=df.index, crs="EPSG:4326").to_crs(epsg=21037)
    dist = [shapes[c].distance(p) / 1000 if (c in shapes.index and p is not None and not p.is_empty) else float("nan")
            for c, p in zip(df[county_col], pts)]
    return pd.Series(dist, index=df.index)


def choropleth(values: pd.DataFrame, column: str, title: str, path, label: str,
               fmt="{:.0%}", cmap="Oranges", note: str | None = None):
    """Draw a county map. ``values`` needs a ``county`` column."""
    g = counties().merge(values, on="county", how="left")
    fig, ax = plt.subplots(figsize=(7, 8))
    g.plot(column=column, ax=ax, cmap=cmap, edgecolor="white", linewidth=0.6, legend=True,
           missing_kwds={"color": "#e5e5e5", "label": "No data"},
           legend_kwds={"label": label, "shrink": 0.6})
    ax.set_axis_off()
    ax.set_title(title, fontsize=12, loc="left")
    if note:
        fig.text(0.02, 0.02, note, fontsize=8, color="#555555", wrap=True)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
