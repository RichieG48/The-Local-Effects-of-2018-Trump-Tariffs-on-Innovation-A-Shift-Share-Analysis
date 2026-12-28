"""The five pipeline stages. Each reads from data/ and writes to data/processed/ or outputs/."""

import numpy as np
import pandas as pd

from . import config, figures
from .analysis import regressions as reg
from .analysis import shiftshare, tables
from .build import county, industry, patents, shares, trade


def build_county_panel() -> None:
    """Stage 1: exposure shares + county patent outcomes + county controls."""
    config.PROCESSED.mkdir(parents=True, exist_ok=True)

    share_matrix = shares.build_share_matrix(shares.load_efsy())
    coverage = shares.share_coverage(share_matrix)
    print(f"Share matrix: {share_matrix.shape[0]} counties x {share_matrix.shape[1] - 1} industries; "
          f"{(coverage >= 0.9).sum()} counties with >=90% of employment mapped")

    patent_panel = patents.build_patent_panel(patents.load_patents())
    patent_panel.to_parquet(config.PATENT_PANEL, index=False)
    patents_fips = patents.map_to_fips(patent_panel)
    print(f"Patent panel: {len(patent_panel)} county names -> {len(patents_fips)} FIPS counties")

    panel = county.build_county_panel(patents_fips, county.load_master_county(), share_matrix)
    panel.to_parquet(config.COUNTY_PANEL, index=False)
    print(f"County panel: {len(panel)} counties -> {config.COUNTY_PANEL.relative_to(config.ROOT)}")


def build_industry_panel() -> None:
    """Stage 2: aggregate to industries, merge shocks and controls, build trade outcomes."""
    aggregated = industry.aggregate_to_industries(pd.read_parquet(config.COUNTY_PANEL))
    main, pre_nber = industry.build_industry_samples(
        aggregated, industry.load_shocks(), industry.load_markups(), industry.load_nber_controls()
    )
    main.to_parquet(config.INDUSTRY_MAIN, index=False)
    pre_nber.to_parquet(config.INDUSTRY_PRE_NBER, index=False)
    print(f"Industry samples: main N={len(main)}, pre-NBER N={len(pre_nber)}")

    print("Loading trade flows (large file, this takes a few minutes)...")
    flows = trade.load_trade_flows()
    monthly = trade.monthly_log_changes(flows)
    trade.average_trends(monthly, "13_17").to_parquet(config.TRADE_TRENDS_13_17, index=False)
    trade.average_trends(monthly[monthly["year"] == 2017], "17").to_parquet(config.TRADE_TRENDS_17, index=False)
    trade.import_change(flows).to_parquet(config.IMPORT_CHANGE, index=False)


def _estimation_sample() -> tuple[pd.DataFrame, pd.DataFrame]:
    """County panel with one column per patent outcome window, and the 333-industry panel."""
    counties = pd.read_parquet(config.COUNTY_PANEL)
    windows = {
        name: county.patent_change(counties, post, pre) for name, (post, pre) in config.OUTCOME_WINDOWS.items()
    }
    return counties.assign(**windows), pd.read_parquet(config.INDUSTRY_MAIN)


def _report(name: str, r: dict) -> None:
    sd = r["exposure_sd"]
    print(f"{name}: beta={r['estimate']:.2f} (SE {r['std_error']:.2f}, p={r['p_value']:.3f}); 1 SD of exposure = "
          f"{r['estimate'] * sd:.2f}, CI [{r['asymptotic_ci'][0] * sd:.2f}, {r['asymptotic_ci'][1] * sd:.2f}], "
          f"null-imposed [{r['null_imposed_ci'][0] * sd:.2f}, {r['null_imposed_ci'][1] * sd:.2f}]")


def main_results() -> None:
    """Stage 3: effects of U.S. tariffs and of retaliation on patenting."""
    tables.ensure_output_dirs()
    counties, industries = _estimation_sample()

    for shock, exposure, title, label, file in [
        ("tariff_shock", "Exposure to U.S. tariffs", "U.S. Protective Tariffs and Local Innovation",
         "tab:main_regression", "regression.tex"),
        ("retaliation_shock", "Exposure to retaliation", "Foreign Retaliatory Tariffs and Local Innovation",
         "tab:retaliation_regression", "retaliation_shock_regression.tex"),
    ]:
        results = []
        for window in ["late", "early"]:
            r = shiftshare.reduced_form(counties, industries, window, shock)
            direct = shiftshare.county_regression(counties, industries, window, shock).params["Z"]
            if not np.isclose(r["estimate"], direct, rtol=1e-6):
                raise AssertionError(f"Industry-level ({r['estimate']}) and county-level ({direct}) estimates differ")
            _report(f"{shock}, {window}", r)
            results.append(r)
        tables.write_reduced_form_table(
            results, config.TABLES / file, title, label, ["2021--23 vs 2017", "2018--20 vs 2014--17"], exposure,
            [np.average(counties[w], weights=counties["pop16"]) for w in ["late", "early"]],
        )


def identification() -> None:
    """Stage 4: first stage, pre-trends, balance tests, inference and descriptive statistics."""
    tables.ensure_output_dirs()
    df = pd.read_parquet(config.INDUSTRY_MAIN)
    pre_nber = pd.read_parquet(config.INDUSTRY_PRE_NBER)
    imports = pd.read_parquet(config.IMPORT_CHANGE)

    fs = reg.first_stage(df, imports)
    print(f"First stage: lambda={fs.params['tariff_shock']:.3f} (p={fs.pvalues['tariff_shock']:.3f})")
    tables.write_regression_table(
        [fs], config.TABLES / "first_stage_regression.tex",
        "First Stage: 2018 Tariffs and 2017--2019 Import Changes", "tab:first_stage",
        dependent_variable="$\\Delta \\ln$ imports, 2017--2019",
    )

    counties, _ = _estimation_sample()
    pretrends = [shiftshare.reduced_form(counties, df, "pretrend", g) for g in ["tariff_shock", "retaliation_shock"]]
    for name, r in zip(["Pre-trend, U.S. tariff", "Pre-trend, retaliation"], pretrends):
        _report(name, r)
    tables.write_reduced_form_table(
        pretrends, config.TABLES / "pre_trend_regression.tex",
        "Pre-Trend Falsification: 2014--2017 Patenting", "tab:innovation_pretrend",
        ["U.S. tariffs", "Retaliation"], "Exposure to the 2018 shock",
        [np.average(counties["pretrend"], weights=counties["pop16"])] * 2,
    )

    trade_models = reg.trade_pretrends(pre_nber, pd.read_parquet(config.TRADE_TRENDS_13_17), "13_17")
    print("Trade pre-trends 2013-17: " + ", ".join(f"{m.params['tariff_shock']:.3f}" for m in trade_models)
          + f" (N={int(trade_models[0].nobs)})")
    tables.write_regression_table(
        trade_models, config.TABLES / "pre_trend_trade_regression.tex",
        "Pre-Trend Falsification: 2013--2017 Import Trends", "tab:trade_pretrends",
        column_labels=["Import value", "Import quantity", "Unit value"],
    )

    balance = reg.balance_tests(df)
    print(f"Balance (markups): {balance['Markups'].params['tariff_shock']:.4f} "
          f"(SE {balance['Markups'].bse['tariff_shock']:.4f})")
    tables.write_regression_table(
        list(balance.values()), config.TABLES / "balance_tests.tex",
        "BHJ (2022) Balance Tests: Industry Characteristics on Tariff Shocks", "tab:balance_tests_stacked",
        column_labels=list(balance),
    )

    panels = {}
    for panel, sample in [
        ("Panel A: All counties", counties),
        ("Panel B: Excluding Cottonwood County, MN", counties[counties["fips"] != config.OUTLIER_COUNTY]),
    ]:
        panels[panel] = {
            f"{name}, {years}": shiftshare.reduced_form(sample, df, window, shock)
            for name, shock in [("U.S. tariffs", "tariff_shock"), ("Retaliation", "retaliation_shock")]
            for window, years in [("late", "2021--23"), ("early", "2018--20")]
        }
        for name, r in panels[panel].items():
            _report(f"{panel}: {name}", r)
    tables.write_ci_table(panels, config.TABLES / "null_imposed_CI.tex")

    inv_hhi = shiftshare.inverse_hhi(df)
    print(f"Effective number of shocks (1/HHI): {inv_hhi:.2f}")
    panel_a = tables.summary_stats(df, ["tariff_shock", "retaliation_shock", *config.INDUSTRY_CONTROLS])
    described = counties.assign(
        patents_2017=counties["2017"] / counties["pop16"] * 100_000,
        tariff_exposure=shiftshare.add_exposure_controls(counties, df, "tariff_shock", [])["Z"],
        retaliation_exposure=shiftshare.add_exposure_controls(counties, df, "retaliation_shock", [])["Z"],
    )
    panel_b = tables.summary_stats(
        described,
        ["patents_2017", "late", "early", "tariff_exposure", "retaliation_exposure",
         "mfg_share16", "gop_prez_share_2016", "college16"],
        weight="pop16",
    )
    tables.write_descriptive_table(panel_a, panel_b, len(df), len(counties), inv_hhi,
                                   config.TABLES / "descriptive_statistics_table.tex")

    # Supplementary (not reported in the thesis)
    short_run = reg.trade_pretrends(pre_nber, pd.read_parquet(config.TRADE_TRENDS_17), "17")
    tables.write_regression_table(
        short_run, config.TABLES / "supp_trade_pretrends_2017.tex",
        "Supplementary: 2017 Import Trends", "tab:supp_trade_pretrends_2017",
        column_labels=["Import value", "Import quantity", "Unit value"],
    )
    pac = reg.pac_falsification(df, industry.load_pac())
    tables.write_regression_table(
        [pac], config.TABLES / "supp_pac_falsification.tex",
        "Supplementary: 2016 PAC Contributions", "tab:supp_pac",
        dependent_variable="PAC contributions (2-digit sector)",
    )


def make_figures() -> None:
    """Stage 5: all figures."""
    tables.ensure_output_dirs()
    df = pd.read_parquet(config.INDUSTRY_MAIN)
    counties = county.load_master_county()
    patent_panel = pd.read_parquet(config.PATENT_PANEL)

    figures.tariff_maps(counties)
    figures.political_targeting(counties)
    figures.bhj_binscatter(df)
    figures.first_stage_avp(reg.first_stage_data(df, pd.read_parquet(config.IMPORT_CHANGE)))
    figures.national_patenting(patent_panel)
    figures.innovation_distribution(patent_panel)
    print(f"Figures written to {config.FIGURES.relative_to(config.ROOT)}")


STAGES = {
    1: build_county_panel,
    2: build_industry_panel,
    3: main_results,
    4: identification,
    5: make_figures,
}
