* ============================================================================
* replicate_main_results.do
* Re-estimates the headline results in Stata from the analysis file written by
* the Python pipeline (data/clean/households.csv).
*
* Run from the repository root:   do stata/replicate_main_results.do
* Tested logic mirrors src/sqp/analysis.py. Requires Stata 15 or later.
* ============================================================================
version 15
clear all
set more off

import delimited "data/clean/households.csv", clear stringcols(_all)
destring county_code urban treatment hh_size head_sex head_age head_education ///
    monthly_income_kes uses_mobile_money fies_score food_insecure weight, replace

* ---- Survey design: strata = county, PSU = EA, final weight -----------------
svyset ea_id [pweight = weight], strata(county_code) singleunit(centered)

* ---- 1. Headline estimates (compare: outputs/tables/national_estimates.csv) --
svy: mean food_insecure uses_mobile_money fies_score
estat effects                                   // design effects
svy, subpop(if urban == 1): mean food_insecure  // domain estimate, not a subset
svy, subpop(if urban == 0): mean food_insecure

* ---- 2. Balance (compare: outputs/tables/balance_table.csv) -----------------
gen female_head = head_sex == 2
foreach v of varlist hh_size head_age female_head urban uses_mobile_money {
    regress `v' i.treatment i.county_code [pweight = weight], vce(cluster ea_id)
}

* ---- 3. ITT effect (compare: outputs/tables/itt_results.csv) ----------------
regress fies_score i.treatment i.county_code [pweight = weight], vce(cluster ea_id)
regress fies_score i.treatment i.county_code, vce(cluster ea_id)
regress food_insecure i.treatment i.county_code [pweight = weight], vce(cluster ea_id)

* ---- 4. Intra-cluster correlation (control arm) -----------------------------
loneway fies_score ea_id if treatment == 0
