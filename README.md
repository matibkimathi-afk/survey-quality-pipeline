# Survey Quality Pipeline: from sample design to public-use data

**A reproducible Python pipeline that takes a household survey from the sample draw to a safe public data release, with the quality checks a survey team runs every day of fieldwork.**

[![tests](https://github.com/matibkimathi-afk/survey-quality-pipeline/actions/workflows/tests.yml/badge.svg)](https://github.com/matibkimathi-afk/survey-quality-pipeline/actions/workflows/tests.yml)

The scenario: a cash-transfer programme is evaluated with a national household survey across Kenya's 47 counties. Enumeration areas (EAs) are randomised to treatment or control, and food insecurity is measured with the FAO Food Insecurity Experience Scale (FIES).

> **All data are simulated.** Names and phone numbers are invented, and phone numbers use the non-existent prefix `+254 000`. Because the data are simulated, the true programme effect is known, so the pipeline can check that its own estimate recovers it. County boundaries come from public IEBC-derived shapefiles.

## Results at a glance

| | |
|---|---|
| **Sample** | 94 EAs in 47 counties, 1,128 households, 972 completed interviews |
| **Response rate (AAPOR RR1)** | 87.9%; refusals 4.6%; contact rate 95.1% |
| **Problems caught by the daily checks** | All six planted problems: a speeding enumerator, a straight-lining enumerator, GPS captured at an office, duplicate uploads, income typos, impossible ages |
| **Food insecurity (moderate or severe)** | 56.7% (95% CI 51.1–62.4%); urban 42.5%, rural 63.3%; design effect 3.1 |
| **Programme effect (ITT)** | −0.78 FIES points (95% CI −1.07 to −0.49), close to the true −0.74 |
| **Power** | ICC 0.10; minimum detectable effect 0.50 FIES points (0.25 SD) |
| **Disclosure control** | 805 of 972 households were unique before treatment; the public file meets 3-anonymity |

![ITT estimates against the true effect](outputs/figures/itt_estimates.png)

## Pipeline

```
 sampling frame ─▶ 1. sample + randomise ─▶ 2. fieldwork export (SurveyCTO format)
                                                       │
                     DuckDB SQL models ◀───────────────┘
                            │
 3. high-frequency checks ─▶ 4. cleaning + codebook ─▶ 5. weights ─▶ 6. analysis + maps
                                                                         │
                                                       7. disclosure control ─▶ public-use file
```

| Stage | What it does | Output |
|---|---|---|
| 1. Sampling ([`sampling.py`](src/sqp/sampling.py)) | Stratified two-stage design: 2 EAs per county by systematic PPS, then 12 households per EA by systematic sampling. EA-level randomisation stratified by county. Base weights and power calculation. | [`docs/sampling_memo.md`](docs/sampling_memo.md) |
| 2. Fieldwork ([`simulate.py`](src/sqp/simulate.py)) | A SurveyCTO-style export with paradata (timestamps, duration, GPS, device ID) and AAPOR disposition codes. Known quality problems are planted on purpose. | `data/raw/survey_export.csv` |
| 3. High-frequency checks ([`hfc.py`](src/sqp/hfc.py), [`sql/`](sql)) | DuckDB staging and mart models, then checks for duplicates, consent and skip logic, speeding, straight-lining, GPS accuracy, GPS outside the county (point-in-polygon), ranges and robust-z outliers. Includes enumerator dashboards and AAPOR outcome rates. | [`docs/hfc_report.md`](docs/hfc_report.md), `outputs/tables/hfc_flags.csv` |
| 4. Cleaning ([`clean.py`](src/sqp/clean.py)) | Resolves duplicates, applies back-check corrections from a log, recodes "other, specify" answers with keyword rules (147 answers), derives indicators and generates the codebook. Every value change is written to a cleaning log. | [`docs/codebook.md`](docs/codebook.md), `data/clean/cleaning_log.csv` |
| 5. Weights ([`weights.py`](src/sqp/weights.py)) | Base weight × non-response adjustment within EA (vacant dwellings excluded as ineligible). | `data/clean/households.csv` |
| 6. Analysis ([`analysis.py`](src/sqp/analysis.py)) | Design-based means with Taylor-linearised SEs and domain estimation, design effects, balance table, ITT with county fixed effects and EA-clustered SEs, sensitivity checks, ICC and MDE, county maps. | `outputs/tables/`, `outputs/figures/` |
| 7. Disclosure control ([`sdc.py`](src/sqp/sdc.py)) | Removes direct identifiers; scrambles IDs; recodes age, household size and dates; top-codes income; applies k-anonymity with local suppression; displaces EA coordinates DHS-style. | [`docs/disclosure_report.md`](docs/disclosure_report.md), `data/public/` |

## Decisions worth explaining

**Speeding interviews were flagged, not deleted.** Enumerator E07 completed 60% of interviews in under 15 minutes. Dropping them would bias the sample toward the areas that other enumerators covered. Instead, the interviews carry a quality flag, and the effect is re-estimated without them as a sensitivity check. The estimate barely moves (−0.76 vs −0.78).

**Corrections come from the field, not from the analyst.** Six incomes were 100 times too large. They were changed only after a back-check call confirmed the typo, and the change is recorded in `field_corrections.csv`. Ages that could not be confirmed were set to missing rather than guessed.

**GPS checks separate boundary noise from real problems.** Points less than 2 km outside the county are logged for information. Points far away are flagged for action: all 20 came from one enumerator who recorded GPS at the Nairobi office.

**Sub-groups are estimated as domains.** Taking the urban rows and running the estimator on them alone would drop design information and understate the standard errors. Here, urban/rural estimates keep the full design.

**The public file shows region, not county.** With about 21 interviews per county, keeping county would have needed age to be suppressed for 835 of 972 households to reach k = 3. Releasing the 8 former provinces needs far less suppression. County-level work stays possible through the restricted tier.

## County maps

| Food insecurity | Response rate |
|---|---|
| ![](outputs/figures/map_food_insecurity.png) | ![](outputs/figures/map_response_rate.png) |

With two EAs per county, county figures are illustrative. The design is powered for national and urban/rural estimates.

## Reproduce

```bash
pip install -r requirements.txt
make all     # runs all seven stages (a few seconds)
make test    # 12 tests, including: weights sum to county totals, HFCs find every planted problem,
             # public file is 3-anonymous, ITT confidence interval covers the true effect
```

Seeds for the simulation, the sample and the randomisation are separate and set in [`config.py`](src/sqp/config.py), so the randomisation can be redrawn without changing the sample.

The Stata do-file [`stata/replicate_main_results.do`](stata/replicate_main_results.do) re-estimates the headline results (`svy` means, balance, ITT and ICC) from the same analysis file.

## Repository layout

```
src/sqp/          pipeline code (one module per stage)
sql/              DuckDB staging and mart models
stata/            Stata replication of the main results
tests/            pytest suite
data/raw/         simulated SurveyCTO export + field corrections log
data/clean/       analysis file, dispositions, cleaning log (confidential file is git-ignored)
data/public/      public-use household file (de-identified, 3-anonymous)
data/restricted/  displaced EA coordinates (restricted-access tier)
docs/             sampling memo, HFC report, codebook, disclosure report (all generated)
outputs/          tables and figures (all generated)
```

## Limitations

- The data are simulated, so real fieldwork will raise problems not modelled here: translation issues, enumerator collusion, and seasonality.
- Non-response is adjusted within EA only. A real survey would also calibrate to census totals (post-stratification or raking).
- Disclosure risk is measured with k-anonymity on five quasi-identifiers. A full assessment would add individual risk measures (for example sdcMicro's) and an intruder test.

**Tools:** Python (pandas, DuckDB, GeoPandas, statsmodels, SciPy, matplotlib, pytest), SQL, Stata, GitHub Actions.

**Author:** Benson Mati Kimathi · [GitHub](https://github.com/matibkimathi-afk)
