"""Stage 6: design-based estimates, balance check, ITT effect and power."""
from __future__ import annotations

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

from . import config as cfg
from . import geo
from .sampling import minimum_detectable_effect


def svy_mean(df: pd.DataFrame, y: str, w="weight", strata="county_code", psu="ea_id",
             domain: pd.Series | None = None) -> dict:
    """Weighted mean with a Taylor-linearised standard error.

    PSUs are treated as drawn with replacement within strata, the usual
    approximation used by Stata's ``svy`` and R's ``survey`` package.
    Sub-groups are estimated as domains: households outside the domain keep
    their PSU but contribute zero, so the variance still reflects the full
    design (subsetting the data first would understate it).
    """
    d = df[[y, w, strata, psu]].copy()
    d["in_dom"] = 1.0 if domain is None else domain.astype(float).to_numpy()
    d = d[d[y].notna() | (d.in_dom == 0)]
    d["wd"] = d[w] * d.in_dom
    yv = d[y].fillna(0)
    W = d.wd.sum()
    mean = (d.wd * yv).sum() / W
    d["z"] = d.wd * (yv - mean) / W
    psu_tot = d.groupby([strata, psu]).z.sum().reset_index()
    var = 0.0
    for _, g in psu_tot.groupby(strata):
        n_h = len(g)
        if n_h > 1:
            var += n_h / (n_h - 1) * ((g.z - g.z.mean()) ** 2).sum()
    se = np.sqrt(var)
    inside = d[d.in_dom == 1]
    n = len(inside)
    var_srs = (inside.wd * (inside[y] - mean) ** 2).sum() / W / n     # design effect vs simple random sample
    n_psu, n_strata = len(psu_tot), psu_tot[strata].nunique()
    t = stats.t.ppf(0.975, n_psu - n_strata)
    return {"estimate": mean, "se": se, "ci_low": mean - t * se, "ci_high": mean + t * se,
            "deff": var / var_srs if var_srs > 0 else np.nan, "n": n}


def icc_anova(df: pd.DataFrame, y: str, cluster="ea_id") -> float:
    """One-way ANOVA estimator of the intra-cluster correlation."""
    d = df[[y, cluster]].dropna()
    groups = d.groupby(cluster)[y]
    k, N = groups.ngroups, len(d)
    n0 = (N - (groups.size() ** 2).sum() / N) / (k - 1)
    msb = (groups.size() * (groups.mean() - d[y].mean()) ** 2).sum() / (k - 1)
    msw = ((d[y] - groups.transform("mean")) ** 2).sum() / (N - k)
    return max(0.0, (msb - msw) / (msb + (n0 - 1) * msw))


def balance_table(df: pd.DataFrame) -> pd.DataFrame:
    d = df.assign(female_head=(df.head_sex == 2).astype(float),
                  post_secondary=(df.head_education >= 3).astype(float))
    rows = []
    for var, label in [("hh_size", "Household size"), ("head_age", "Age of head"),
                       ("female_head", "Female-headed household"), ("post_secondary", "Head has post-secondary education"),
                       ("urban", "Urban EA"), ("uses_mobile_money", "Uses mobile money")]:
        m = smf.wls(f"{var} ~ treatment + C(county_code)", data=d.dropna(subset=[var]),
                    weights=d.dropna(subset=[var]).weight).fit(
            cov_type="cluster", cov_kwds={"groups": d.dropna(subset=[var]).ea_id.astype("category").cat.codes})
        rows.append({"variable": label,
                     "control_mean": d.loc[d.treatment == 0, var].mean(),
                     "treatment_mean": d.loc[d.treatment == 1, var].mean(),
                     "difference": m.params["treatment"], "p_value": m.pvalues["treatment"]})
    return pd.DataFrame(rows)


def itt(df: pd.DataFrame, y: str, weighted=True) -> dict:
    groups = df.ea_id.astype("category").cat.codes
    mod = (smf.wls(f"{y} ~ treatment + C(county_code)", data=df, weights=df.weight) if weighted
           else smf.ols(f"{y} ~ treatment + C(county_code)", data=df))
    fit = mod.fit(cov_type="cluster", cov_kwds={"groups": groups})
    ci = fit.conf_int().loc["treatment"]
    return {"estimate": fit.params["treatment"], "se": fit.bse["treatment"], "p_value": fit.pvalues["treatment"],
            "ci_low": ci[0], "ci_high": ci[1], "n": int(fit.nobs), "clusters": int(groups.nunique())}


def run() -> dict:
    df = pd.read_csv(cfg.CLEAN / "households.csv", dtype={"ea_id": str, "hh_id": str})
    truth = json.loads((cfg.INTERIM / "simulation_truth.json").read_text())

    # 1. Headline estimates: weighted vs unweighted
    est = []
    for y, label in [("food_insecure", "Moderate or severe food insecurity"),
                     ("uses_mobile_money", "Uses mobile money"), ("fies_score", "Mean FIES score (0-8)")]:
        r = svy_mean(df, y)
        est.append({"indicator": label, **r, "unweighted": df[y].mean()})
        for u, name in [(1, "urban"), (0, "rural")]:
            r = svy_mean(df, y, domain=df.urban == u)
            est.append({"indicator": f"{label}: {name}", **r, "unweighted": df.loc[df.urban == u, y].mean()})
    est = pd.DataFrame(est)
    est.to_csv(cfg.TABLES / "national_estimates.csv", index=False)

    county = (df.groupby("county").apply(lambda g: pd.Series(
        {"food_insecure": np.average(g.food_insecure, weights=g.weight), "completes": len(g)}), include_groups=False)
              .reset_index())
    county.to_csv(cfg.TABLES / "county_estimates.csv", index=False)

    # 2. Balance and ITT
    bal = balance_table(df)
    bal.to_csv(cfg.TABLES / "balance_table.csv", index=False)
    clean_q = df[(df.qc_fast == 0) & (df.qc_enumerator_alert == 0)]
    models = {
        "Weighted, all completes (main)": itt(df, "fies_score"),
        "Unweighted": itt(df, "fies_score", weighted=False),
        "Excluding flagged interviews": itt(clean_q, "fies_score"),
        "Outcome: food insecure (0/1)": itt(df, "food_insecure"),
    }
    itt_tbl = pd.DataFrame([{"model": k, **v} for k, v in models.items()])
    itt_tbl.to_csv(cfg.TABLES / "itt_results.csv", index=False)

    # 3. Power: ICC from the control arm, MDE for this design
    ctrl = df[df.treatment == 0]
    icc = icc_anova(ctrl, "fies_score")
    sd = ctrl.fies_score.std()
    m_bar = df.groupby("ea_id").size().mean()
    mde = minimum_detectable_effect(df.ea_id.nunique(), m_bar, icc, sd)

    # 4. Figures
    fig, ax = plt.subplots(figsize=(7, 3.6))
    t = itt_tbl.iloc[:3][::-1]
    ax.errorbar(t.estimate, range(len(t)), xerr=[t.estimate - t.ci_low, t.ci_high - t.estimate],
                fmt="o", color="#1f3a5f", capsize=4, lw=2)
    ax.axvline(truth["true_ate_fies_score_sample_completes"], color="#c0392b", ls="--", lw=1.5,
               label="True effect (known from simulation)")
    ax.axvline(0, color="#999999", lw=1)
    ax.set_yticks(range(len(t)), t.model)
    ax.set_xlabel("Effect on FIES score (95% CI, SEs clustered by EA)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.35, -0.22), fontsize=8, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(cfg.FIGURES / "itt_estimates.png", dpi=150)
    plt.close(fig)

    geo.choropleth(county, "food_insecure", "Moderate or severe food insecurity by county",
                   cfg.FIGURES / "map_food_insecurity.png", "Share of households (weighted)",
                   note="Simulated data. Each county has only 2 sampled EAs, so county figures are "
                        "illustrative; the design supports national and urban/rural estimates.")
    rr = pd.read_csv(cfg.TABLES / "response_rates.csv")
    geo.choropleth(rr[rr.county != "ALL COUNTIES"], "rr1", "Response rate (AAPOR RR1) by county",
                   cfg.FIGURES / "map_response_rate.png", "RR1", cmap="Blues")

    summary = {
        "n_completes": int(len(df)), "n_eas": int(df.ea_id.nunique()),
        "food_insecure_weighted": float(est.iloc[0].estimate), "food_insecure_ci": [float(est.iloc[0].ci_low), float(est.iloc[0].ci_high)],
        "food_insecure_unweighted": float(est.iloc[0].unweighted), "deff_food_insecure": float(est.iloc[0].deff),
        "itt_main": {k: float(v) for k, v in models["Weighted, all completes (main)"].items()},
        "true_effect": truth["true_ate_fies_score_sample_completes"],
        "icc_fies": icc, "sd_fies": float(sd), "mde_fies": float(mde), "avg_cluster_size": float(m_bar),
        "min_balance_p_value": float(bal.p_value.min()),
    }
    (cfg.TABLES / "summary.json").write_text(json.dumps(summary, indent=2))
    return {"estimates": est, "itt": itt_tbl, "balance": bal, "summary": summary}
