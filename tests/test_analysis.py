import numpy as np
import pandas as pd
import pytest

from tariff_innovation import config
from tariff_innovation.analysis.regressions import wls
from tariff_innovation.analysis.shiftshare import (
    add_exposure_controls,
    county_regression,
    inverse_hhi,
    reduced_form,
)
from tariff_innovation.analysis.tables import summary_stats


@pytest.fixture
def industries():
    rng = np.random.default_rng(0)
    n = 200
    df = pd.DataFrame(
        {
            "tariff_shock": rng.uniform(0, 0.25, n),
            "markups": rng.normal(1.5, 0.2, n),
            "s_n": rng.uniform(0.5, 1.5, n),
            "naics_3digit": rng.choice([f"3{i:02d}" for i in range(20)], n),
        }
    )
    df["y"] = 10 * df["tariff_shock"] + 2 * df["markups"] + rng.normal(0, 1, n)
    return df


def test_inverse_hhi_equal_weights():
    assert inverse_hhi(pd.DataFrame({"s_n": [1.0] * 50})) == pytest.approx(50)


def test_wls_recovers_coefficient(industries):
    fit = wls(industries, "y", ["tariff_shock", "markups"])
    assert fit.params["tariff_shock"] == pytest.approx(10, abs=2)
    assert fit.cov_type == "cluster"
    assert wls(industries, "y", ["tariff_shock"], se="HC1").cov_type == "HC1"


@pytest.fixture
def shift_share():
    """Counties whose outcome responds to their tariff exposure with a coefficient of 50."""
    rng = np.random.default_rng(1)
    n_counties, n_industries = 400, 60
    codes = [f"3{i // 4:02d}{i % 4}11" for i in range(n_industries)]
    industries = pd.DataFrame({"naics": codes, "tariff_shock": rng.uniform(0, 0.25, n_industries)})
    for control in config.INDUSTRY_CONTROLS:
        industries[control] = rng.normal(1, 0.2, n_industries)
    industries[config.CLUSTER] = industries["naics"].str[:3]

    # Shares sum to less than one, as with a non-tradable sector left out
    shares = rng.dirichlet(np.full(n_industries, 0.2), n_counties) * rng.uniform(0.05, 0.5, (n_counties, 1))
    counties = pd.DataFrame(shares, columns=[f"share_naics_{c}" for c in codes])
    counties["pop16"] = rng.integers(5_000, 500_000, n_counties)
    for control in config.COUNTY_CONTROLS:
        counties[control] = rng.uniform(0, 1, n_counties)
    exposure = shares @ industries["tariff_shock"].to_numpy()
    counties["y"] = 50 * exposure + 2 * counties["college16"] + rng.normal(0, 0.1, n_counties)
    return counties, industries


def test_reduced_form_equals_county_regression(shift_share):
    counties, industries = shift_share
    r = reduced_form(counties, industries, "y", "tariff_shock")
    direct = county_regression(counties, industries, "y", "tariff_shock")
    assert r["estimate"] == pytest.approx(direct.params["Z"], rel=1e-6)
    assert r["estimate"] == pytest.approx(50, abs=5)
    assert (r["n_counties"], r["n_industries"], r["n_clusters"]) == (400, 60, 15)


def test_null_imposed_interval_inverts_the_score_test(shift_share):
    counties, industries = shift_share
    r = reduced_form(counties, industries, "y", "tariff_shock")
    lo, hi = r["null_imposed_ci"]
    assert lo < r["estimate"] < hi

    # Moving the outcome by beta_0 * Z moves the whole interval by beta_0
    z = add_exposure_controls(counties, industries, "tariff_shock", [])["Z"]
    shifted = reduced_form(counties.assign(y=counties["y"] - lo * z), industries, "y", "tariff_shock")
    assert shifted["null_imposed_ci"][0] == pytest.approx(0, abs=1e-6 * (hi - lo))
    assert shifted["null_imposed_ci"][1] == pytest.approx(hi - lo, rel=1e-6)


def test_summary_stats_rejects_unknown_weight(industries):
    with pytest.raises(KeyError):
        summary_stats(industries, ["y"], weight="pop_2016")
