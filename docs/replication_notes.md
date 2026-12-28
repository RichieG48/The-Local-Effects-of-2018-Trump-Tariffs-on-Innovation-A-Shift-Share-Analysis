# Replication notes

This file records how each result in the dissertation maps to the code, how the
refactored pipeline was checked against the original results, and known caveats.

## Provenance

The original analysis was done interactively in a single notebook, which was not run
top to bottom: some cells depended on variables defined only in commented-out cells, and
the estimation sample was overwritten midway. The refactored pipeline makes both
estimation samples explicit:

| Sample | N | Definition | Used for |
|---|---:|---|---|
| `industry_main.parquet` | 333 | Tradable NAICS-6 industries with shocks, markups and all four NBER-CES controls | Every table except the trade pre-trends |
| `industry_pre_nber.parquet` | 361 | Tradable NAICS-6 industries with shocks and markups (before the NBER-CES merge) | 2013–2017 trade pre-trend table |

The effects on patenting (`shiftshare.reduced_form`) use 2,290 counties and the 333 industries. The other
industry-level regressions are WLS with weights `s_n`. Standard errors are clustered by NAICS-3 industry (21
clusters).

## December 2026 revision

The version submitted in May 2026 is at commit `55fd57d`, where the code reproduces its numbers.

| Item | Submitted | Revised |
|---|---|---|
| Estimator | Aggregated outcome regressed on the shock `g_n` | Aggregated outcome regressed on aggregated exposure, instrumented by `g_n` |
| Main result, 2021–23 vs 2017 | β = 3.125 (SE 42.233) | β = 225.57 (SE 1882.63); 1 SD of exposure = 0.44 (3.71) |
| Retaliation, 2021–23 vs 2017 | β = 37.937 (SE 33.638) | β = 105.47 (SE 1498.26); 1 SD = 0.16 (2.33) |
| Second window, 2018–20 vs 2014–17 | not reported | U.S. tariffs 0.69 (0.90), retaliation 0.50 (0.71) per SD |
| Patenting pre-trend | U.S. tariffs only, HC1 errors | U.S. tariffs and retaliation, clustered errors |
| Null-imposed CI | Grid around the Wald test, so equal to the asymptotic CI | Score test with the variance computed under the null |
| Table 2.1, Panel B | Did not match the data | Estimation sample, population-weighted |
| Table 5.2 | N = 333 | N = 361 |

**Why the estimator changed.** For the county regression ΔY = βZ + controls, the coefficient is
Σ s_n g_n Ȳ_n / Σ s_n g_n Z̄_n, where Ȳ and Z̄ are the residualised outcome and exposure averaged by industry.
Regressing Ȳ_n on g_n divides the same numerator by the variance of g_n instead, which is much larger than the
variance of county exposure. The equivalence also requires the sum of exposure shares and the share-weighted
industry controls to be among the county controls. Stage 3 checks that the county and industry estimates agree.

## Thesis → code

| Thesis item | Output | Specification |
|---|---|---|
| Descriptive statistics, 1/HHI = 137.15 | `descriptive_statistics_table.tex` | Panel A: industry variables, main sample, unweighted. Panel B: 2,290 estimation counties, population-weighted |
| Tariff exposure maps | `map_protective.pdf`, `map_retaliatory.pdf` | County `Tw0tr` and `Rw0tr` from Fajgelbaum et al. (2020) |
| Political targeting | `political_targeting.pdf` | LOWESS of `Tw0tr` and `Rw0tr` on 2016 GOP vote share, unweighted (see caveat 2) |
| First stage, λ = −1.007 (p = 0.117) | `first_stage_regression.tex` | Δ log imports 2017→2019 on tariff + markups + NBER-CES controls, main sample (see caveat 1) |
| Main result | `regression.tex` | `reduced_form` on the tariff shock, both windows |
| Retaliation | `retaliation_shock_regression.tex` | `reduced_form` on the retaliation shock, both windows |
| Patenting pre-trend | `pre_trend_regression.tex` | `reduced_form` on the 2014–2017 change, both shocks |
| Trade pre-trends | `pre_trend_trade_regression.tex` | Mean monthly Δ log import value / quantity / unit value 2013–2017 on tariff, **N = 361** sample |
| Balance tests | `balance_tests.tex` | Each of markups and the four NBER-CES controls on tariff |
| Null-imposed CIs | `null_imposed_CI.tex` | `reduced_form`, both shocks and windows, with and without Cottonwood County, MN |

Supplementary (not in the thesis): `supp_trade_pretrends_2017.tex`,
`supp_pac_falsification.tex`, `bhj_binscatter.pdf`, `first_stage_avp.pdf`,
`national_heartbeat.png`, `innovation_distribution.png`.

## Verification of the September 2026 refactor

This section describes the refactor of the submitted code (commit `55fd57d`), before the December 2026
revision. The refactored pipeline was run from the raw data and compared with the tables produced
by the original notebook (kept locally in `archive/`).

- **Every number is identical** in `regression.tex`, `retaliation_shock_regression.tex`,
  `first_stage_regression.tex`, `pre_trend_regression.tex`,
  `pre_trend_trade_regression.tex` and `balance_tests.tex` (coefficients, standard errors,
  R², F-statistics, N).
- Intermediate checkpoints match the notebook: share matrix 3193 counties × 978
  industries (3192 with ≥90% coverage), 2951 patent county names → 2325 FIPS counties,
  2290 counties in the estimation panel, industry samples N = 364 → 333 and 361,
  1/HHI = 137.15, markup balance coefficient −3.2485 (SE 1.4133).
- Null-imposed CIs: the tariff interval matches the thesis exactly
  ([−79.65, 85.90] asymptotic, [−79.31, 85.56] null-imposed). For retaliation, the asymptotic
  interval matches ([−27.99, 103.87]) but the null-imposed interval is
  [−27.72, 103.60] versus [−27.59, 103.46] in the thesis. The difference comes from
  the grid; the grid used for the thesis number is not recorded.
- Reading `patent_number` as a string (the original run let pandas infer mixed types)
  was checked to change no county's patent counts.

## Open caveats

1. **First-stage wording.** The text describes an inverse-hyperbolic-sine outcome with share-aggregated county
   controls. The reported λ = −1.007 comes from the log outcome with markups and NBER-CES controls, which is
   what the code estimates.
2. **Political targeting figure.** The figure note says the fit is weighted by county population; the LOWESS
   fit is unweighted.
3. **Exposure shares** use the midpoint of the EFSY lower and upper employment bounds rather than a point
   imputation.
4. **Patent location.** `country`, `state` and `county` in the PatentsView annualized files are the assignee's
   address. In the 2017 file, 99.8% of IBM's rows are in Armonk, NY. Locating patents by inventor needs the
   PatentsView inventor and location tables.
5. **Grant-lag truncation.** The files contain *granted* patents. National counts by application year rise to
   ~169k (2019) and then fall to ~127k (2021), ~82k (2022) and ~35k (2023)
   (`outputs/figures/national_heartbeat.png`). A uniform truncation is absorbed by the constant, but pendency
   varies across technology fields. The 2018–2020 window is much less affected.
6. **Cottonwood County, MN (27033).** Companies based around Saint Paul (3M, Ecolab, Cardiac Pacemakers, St. Jude
   Medical) are geocoded to Windom, MN, which gives a county of 11,557 people about 1,000 patents a year until
   2017. Dropping it changes the sign of the four main estimates; none is significant either way.
7. **Markups** only vary across the three 2-digit manufacturing sectors, so they work as sector effects.
8. **Retaliation on agriculture is not covered.** The 333 industries are all in manufacturing (NAICS 31–33).
