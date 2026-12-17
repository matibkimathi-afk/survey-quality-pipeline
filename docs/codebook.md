# Codebook: analysis file `data/clean/households.csv`

_Generated automatically from the data._

| variable            | label                                                                           | type    |   missing | values / range                                                             |
|:--------------------|:--------------------------------------------------------------------------------|:--------|----------:|:---------------------------------------------------------------------------|
| hh_id               | Household ID (EA ID + dwelling number)                                          | str     |         0 | 010041-003, 010041-027, 010041-050, 010041-074, 010041-098, 010041-122 ... |
| ea_id               | Enumeration area ID (primary sampling unit)                                     | str     |         0 | 010041, 010118, 020023, 020049, 030006, 030086 ...                         |
| county              | County (stratum)                                                                | str     |         0 | Baringo, Bomet, Bungoma, Busia, Elgeyo-Marakwet, Embu ...                  |
| county_code         | County code (KNBS order)                                                        | int64   |         0 | 1 to 47                                                                    |
| urban               | EA is urban (1) or rural (0)                                                    | int64   |         0 | 0 to 1                                                                     |
| treatment           | Randomised arm of the household's EA: 1 treatment, 0 control                    | int64   |         0 | 0 to 1                                                                     |
| enumerator_id       | Enumerator code                                                                 | str     |         0 | E01, E02, E03, E04, E05, E06 ...                                           |
| interview_date      | Date of interview                                                               | object  |         0 | 2026-11-02, 2026-11-03, 2026-11-04, 2026-11-05, 2026-11-06, 2026-11-07 ... |
| duration_min        | Interview length in minutes                                                     | float64 |         0 | 7.4 to 65.5                                                                |
| hh_size             | Number of household members                                                     | float64 |         0 | 1 to 13                                                                    |
| head_sex            | Sex of household head: 1 male, 2 female                                         | float64 |         0 | 1 to 2                                                                     |
| head_age            | Age of household head in years                                                  | float64 |         3 | 18 to 85                                                                   |
| head_education      | Education of head: 0 none, 1 primary, 2 secondary, 3 TVET/college, 4 university | float64 |         0 | 0 to 4                                                                     |
| monthly_income_kes  | Total household income last month (KES)                                         | float64 |         0 | 1,600 to 3.094e+05                                                         |
| uses_mobile_money   | Any member used mobile money in the last 30 days (1 yes)                        | float64 |         0 | 0 to 1                                                                     |
| main_income_source  | Main income source, with 'other' answers coded (see value labels)               | float64 |         0 | 1 to 9                                                                     |
| fies_1              |                                                                                 | float64 |         0 | 0 to 1                                                                     |
| fies_2              |                                                                                 | float64 |         0 | 0 to 1                                                                     |
| fies_3              |                                                                                 | float64 |         0 | 0 to 1                                                                     |
| fies_4              |                                                                                 | float64 |         0 | 0 to 1                                                                     |
| fies_5              |                                                                                 | float64 |         0 | 0 to 1                                                                     |
| fies_6              |                                                                                 | float64 |         0 | 0 to 1                                                                     |
| fies_7              |                                                                                 | float64 |         0 | 0 to 1                                                                     |
| fies_8              |                                                                                 | float64 |         0 | 0 to 1                                                                     |
| fies_score          | Food Insecurity Experience Scale raw score (0-8)                                | float64 |         0 | 0 to 8                                                                     |
| food_insecure       | Moderate or severe food insecurity (FIES score >= 4)                            | Int64   |         0 | 0 to 1                                                                     |
| sat_1               |                                                                                 | float64 |         0 | 1 to 5                                                                     |
| sat_2               |                                                                                 | float64 |         0 | 1 to 5                                                                     |
| sat_3               |                                                                                 | float64 |         0 | 1 to 5                                                                     |
| sat_4               |                                                                                 | float64 |         0 | 1 to 5                                                                     |
| sat_5               |                                                                                 | float64 |         0 | 1 to 5                                                                     |
| sat_6               |                                                                                 | float64 |         0 | 1 to 5                                                                     |
| sat_mean            | Mean of six service-satisfaction items (1-5)                                    | float64 |         0 | 1 to 5                                                                     |
| head_age_band       | Age of head in 5-year bands                                                     | str     |         3 | 15-19, 20-24, 25-29, 30-34, 35-39, 40-44 ...                               |
| hh_size_band        | Household size, 7+ grouped                                                      | str     |         0 | 1, 2, 3, 4, 5, 6 ...                                                       |
| qc_fast             | Interview shorter than the minimum duration                                     | int64   |         0 | 0 to 1                                                                     |
| qc_straightlined    | All satisfaction items identical                                                | int64   |         0 | 0 to 1                                                                     |
| qc_enumerator_alert | Interview by an enumerator flagged in HFCs                                      | int64   |         0 | 0 to 1                                                                     |
| pi_hh               |                                                                                 | float64 |         0 | 0.0009274 to 0.004296                                                      |
| base_weight         | Inverse of the household selection probability                                  | float64 |         0 | 232.8 to 1,078                                                             |
| nr_adjustment       |                                                                                 | float64 |         0 | 1 to 1.714                                                                 |
| weight              | Final analysis weight (base weight x non-response adjustment)                   | float64 |         0 | 237.5 to 1,190                                                             |

## Value labels: main_income_source

| code | label |
|---:|:---|
| 1 | Farming / livestock |
| 2 | Salaried employment |
| 3 | Own business / trade |
| 4 | Casual labour |
| 5 | Transport (boda boda) |
| 6 | Fishing |
| 7 | Artisan / jua kali |
| 8 | Transfers / remittances |
| 9 | No income |
| 96 | Other |

## FIES items

fies_1 to fies_8 follow the FAO Food Insecurity Experience Scale order, from 'worried about not having enough food' (1) to 'went a whole day without eating' (8). 1 = yes.
