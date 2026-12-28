# The Direct Effect of the 2018 Trade War on Local Innovation

**A Reduced-Form Shift-Share Approach.** MSc Economics dissertation, London School of
Economics (2026). Supervisor: Xavier Jaravel.

📄 [Read the dissertation (PDF)](paper/Thesis.pdf)

> **Revised version, December 2026.** This version corrects the main estimates and several descriptions of
> the data in the dissertation submitted in May 2026. The conclusion is the same. The revision note at the
> start of the PDF lists the corrections. The submitted version is at commit `55fd57d`.

## Summary

Did the 2018 U.S. tariffs, and the retaliation they triggered, change how much U.S.
regions innovate? This project regresses county-level changes in patenting (patents of
companies based in the county, per 100,000 residents) on exposure to the 2018 statutory tariff shocks of
[Fajgelbaum et al. (2020)](https://doi.org/10.1093/qje/qjz036), using the shock-level
shift-share framework of [Borusyak, Hull and Jaravel (2022)](https://doi.org/10.1093/restud/rdab030):

- **Exposure shares:** 2016 county × NAICS-6 employment from County Business Patterns,
  with suppressed cells imputed by Eckert et al. (2020).
- **Shocks:** U.S. protective tariffs (`T0`) and foreign retaliatory tariffs (`R0`) for
  333 tradable NAICS-6 industries.
- **Outcomes:** two windows, 2021–2023 vs 2017 and 2018–2020 vs 2014–2017. The second is much less
  affected by applications that had not been granted when the data was extracted.
- **Inference:** the industry-level equivalent of the county regression. The outcome and the exposure are
  aggregated with `ssaggregate`, and the exposure is instrumented by the tariff shock. Standard errors are
  clustered by NAICS-3 industry, with null-imposed confidence intervals.

### Headline results

Effect of one standard deviation of county exposure on annual patents per 100,000 residents (2017 average: 54):

| | Estimate | Std. error | Null-imposed 95% CI |
|---|---:|---:|---:|
| U.S. tariffs, 2021–2023 | 0.44 | 3.71 | [−10.44, 19.31] |
| U.S. tariffs, 2018–2020 | 0.69 | 0.90 | [−2.05, 5.06] |
| Foreign retaliation, 2021–2023 | 0.16 | 2.33 | [−16.94, 9.26] |
| Foreign retaliation, 2018–2020 | 0.50 | 0.71 | [−1.69, 7.17] |

2,290 counties, 333 industries, 21 NAICS-3 clusters. All regressions include county and industry controls.

Neither shock has a statistically detectable short-run effect on local patenting. This is a failure to
detect an effect, not evidence of no effect. U.S. tariffs do not predict 2014–2017 patenting or 2013–2017
import trends. Retaliation is weakly correlated with slower patenting before 2018 (p = 0.07). The signs of
the estimates change when one county with mislocated patents is dropped, but none becomes significant.

## Replicating the results

Requires Python 3.11 and ~8 GB of RAM. The static map export needs Chrome or Chromium,
which kaleido uses.

```bash
git clone https://github.com/RichieG48/The-Local-Effects-of-2018-Trump-Tariffs-on-Innovation-A-Shift-Share-Analysis.git
cd The-Local-Effects-of-2018-Trump-Tariffs-on-Innovation-A-Shift-Share-Analysis
python -m venv .venv && source .venv/bin/activate
make install          # pinned dependencies + this package

make data             # download public inputs; see data/README.md for the manual ones
make all              # raw data -> outputs/tables/*.tex and outputs/figures/*
make test             # quick unit tests (no data needed)
make paper            # compile paper/Thesis.pdf (needs a LaTeX distribution)
```

`make all` runs `run_all.py`, which executes five stages. Use `python run_all.py --from 3`
to re-run only the analysis once the processed data exists.

| Stage | Script | Output |
|---|---|---|
| 1 | `scripts/01_build_county_panel.py` | `data/processed/county_panel.parquet`: shares, patent outcomes, county controls |
| 2 | `scripts/02_build_industry_panel.py` | `data/processed/industry_*.parquet`: `ssaggregate` output, shocks, industry controls, trade outcomes |
| 3 | `scripts/03_main_results.py` | main and retaliation regressions |
| 4 | `scripts/04_identification.py` | first stage, pre-trends, balance tests, confidence intervals, descriptive statistics |
| 5 | `scripts/05_figures.py` | maps and figures |

Stages 1–2 take roughly 10 minutes, most of it reading the 2 GB trade-flow file. The
analysis stages take seconds.

For a guided tour of the method and results, open
[`notebooks/walkthrough.ipynb`](notebooks/walkthrough.ipynb).

## Where each result comes from

| Thesis | Output | Code |
|---|---|---|
| Descriptive statistics, 1/HHI | `outputs/tables/descriptive_statistics_table.tex` | `pipeline.identification` |
| Tariff exposure maps | `outputs/figures/map_protective.pdf`, `map_retaliatory.pdf` | `figures.tariff_maps` |
| Political targeting | `outputs/figures/political_targeting.pdf` | `figures.political_targeting` |
| First stage | `outputs/tables/first_stage_regression.tex` | `regressions.first_stage` |
| Main result | `outputs/tables/regression.tex` | `shiftshare.reduced_form` |
| Retaliation | `outputs/tables/retaliation_shock_regression.tex` | `shiftshare.reduced_form` |
| Patenting pre-trend | `outputs/tables/pre_trend_regression.tex` | `shiftshare.reduced_form` |
| Trade pre-trends | `outputs/tables/pre_trend_trade_regression.tex` | `regressions.trade_pretrends` |
| Balance tests | `outputs/tables/balance_tests.tex` | `regressions.balance_tests` |
| Null-imposed CIs | `outputs/tables/null_imposed_CI.tex` | `shiftshare.reduced_form` |

Tables prefixed `supp_` and the binscatter, first-stage added-variable plot and
patenting charts are supplementary; they are not in the thesis.
[`docs/replication_notes.md`](docs/replication_notes.md) documents the exact
specifications, the checks against the thesis numbers and known caveats.

## Known issues

Documented in [`docs/replication_notes.md`](docs/replication_notes.md#open-caveats):

- **Patents are located at the assignee's address**, not where the inventors live, so large companies'
  patents are counted at their headquarters.
- **Grant-lag truncation** still affects the 2021–2023 window.
- **Cottonwood County, MN** is credited with about 1,000 patents a year that belong to companies around
  Saint Paul.
- Smaller mismatches between the text and the code: first-stage wording, unweighted LOWESS fit.
- The exact sources of `markups.dta` and `contributions.dta` still need to be confirmed (see [`data/README.md`](data/README.md)).

## Repository layout

```
├── paper/                  dissertation PDF and LaTeX source
├── data/                   README with sources; raw/ and processed/ are not tracked
├── src/tariff_innovation/
│   ├── config.py           paths, years, control lists
│   ├── build/              shares, patents, county panel, industry panel, trade
│   ├── analysis/           regressions, shift-share inference, LaTeX tables
│   ├── figures.py
│   └── pipeline.py         the five stages
├── scripts/                one entry point per stage (+ data download)
├── run_all.py              runs the whole pipeline
├── notebooks/              walkthrough notebook
├── outputs/                tables (.tex) and figures, as reported in the thesis
├── tests/                  unit tests on synthetic data
└── docs/                   replication notes
```

## Citation

See [`CITATION.cff`](CITATION.cff). Code is released under the [MIT licence](LICENSE).
The data belong to their original providers (see [`data/README.md`](data/README.md)).
