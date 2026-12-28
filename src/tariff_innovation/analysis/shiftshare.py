"""Shift-share estimation, diagnostics and inference (Borusyak, Hull and Jaravel, 2022)."""

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from ssaggregate import ssaggregate

from .. import config
from ..build.shares import SHARE_PREFIX
from ..naics import normalize_naics


def inverse_hhi(df: pd.DataFrame, weight: str = config.WEIGHT) -> float:
    """Effective number of shocks: 1 / sum of squared normalised importance weights."""
    shares = df[weight] / df[weight].sum()
    return float(1.0 / (shares**2).sum())


def shock_diagnostics(df: pd.DataFrame, shock: str, weight: str = config.WEIGHT) -> dict:
    """Weighted mean/SD of a shock, the largest weight and the effective number of shocks."""
    w = df[weight]
    mean = np.average(df[shock], weights=w)
    sd = np.sqrt(np.average((df[shock] - mean) ** 2, weights=w))
    return {
        "n_industries": len(df),
        "inverse_hhi": inverse_hhi(df, weight),
        "weighted_mean": mean,
        "weighted_sd": sd,
        "max_weight": float((w / w.sum()).max()),
    }


def add_exposure_controls(
    county: pd.DataFrame, industry: pd.DataFrame, shock: str, industry_controls: list[str]
) -> pd.DataFrame:
    """Add the county-level variables of the shift-share regression.

    * ``Z``: tariff exposure, the share-weighted sum of the industry shocks.
    * ``S``: sum of the exposure shares, needed because the shares do not sum to one.
    * ``Q_<control>``: share-weighted sums of the industry controls. Controlling for q_n in the
      shock-level regression is only equivalent to the county regression if these are in it.
    """
    shares = county[[f"{SHARE_PREFIX}{n}" for n in industry["naics"]]].to_numpy(float)
    exposure = {"Z": shares @ industry[shock].to_numpy(float), "S": shares.sum(axis=1)}
    for control in industry_controls:
        exposure[f"Q_{control}"] = shares @ industry[control].to_numpy(float)
    return county.assign(**exposure)


def _residualise(v: np.ndarray, controls: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """Residual of a weighted regression of ``v`` on ``controls``."""
    root = np.sqrt(weights)
    coef = np.linalg.lstsq(controls * root[:, None], v * root, rcond=None)[0]
    return v - controls @ coef


def reduced_form(
    county: pd.DataFrame,
    industry: pd.DataFrame,
    outcome: str,
    shock: str,
    industry_controls: list[str] | None = None,
) -> dict:
    """County-level reduced form, dY_i = beta * Z_i + controls, with exposure-robust inference.

    Follows Borusyak, Hull and Jaravel (2022). The outcome *and* the exposure Z are residualised on
    the county controls and aggregated to industries. The aggregated outcome is then regressed on the
    aggregated exposure, using the shock g_n as the instrument. This returns exactly the coefficient of
    the population-weighted county regression, with standard errors clustered by NAICS-3 industry.

    Regressing the aggregated outcome directly on g_n, as the submitted dissertation did, gives a
    coefficient with the same numerator but a different denominator: it is not the county-level effect.

    The null-imposed interval keeps every beta_0 that a score test does not reject at 5%, with the
    variance computed from the residuals under beta = beta_0. It is found by solving the quadratic
    inequality (a - b*beta_0)^2 <= crit * V(beta_0), so there is no grid.
    """
    q = config.INDUSTRY_CONTROLS if industry_controls is None else industry_controls
    county = add_exposure_controls(county, industry, shock, q)
    county_controls = [*config.COUNTY_CONTROLS, "S", *[f"Q_{c}" for c in q]]

    shares = [f"{SHARE_PREFIX}{n}" for n in industry["naics"]]
    aggregated = ssaggregate(
        data=county[[outcome, "Z", "pop16", *county_controls, *shares]],
        vars_list=[outcome, "Z"],
        n="naics",
        s=SHARE_PREFIX,
        weights="pop16",
        controls=" + ".join(county_controls),
    )
    aggregated["naics"] = normalize_naics(aggregated["naics"])
    df = aggregated.merge(industry[["naics", shock, config.CLUSTER, *q]], on="naics", validate="1:1")

    w = (df[config.WEIGHT] / df[config.WEIGHT].sum()).to_numpy()
    x = np.column_stack([np.ones(len(df)), df[q].to_numpy(float)])
    g = _residualise(df[shock].to_numpy(float), x, w)
    y = _residualise(df[outcome].to_numpy(float), x, w)
    z = _residualise(df["Z"].to_numpy(float), x, w)

    # Cluster-level scores of y and z against the residualised shock
    scores = pd.DataFrame({"a": w * g * y, "b": w * g * z}).groupby(df[config.CLUSTER].to_numpy()).sum()
    a, b = scores["a"].sum(), scores["b"].sum()
    beta = a / b

    # Same small-sample correction as the statsmodels clustered errors used in the other tables
    n, k, clusters = len(df), x.shape[1] + 1, len(scores)
    correction = clusters / (clusters - 1) * (n - 1) / (n - k)
    crit = stats.norm.ppf(0.975)
    se = np.sqrt(correction * ((scores["a"] - beta * scores["b"]) ** 2).sum()) / abs(b)

    c = crit**2 * correction
    lead = b**2 - c * (scores["b"] ** 2).sum()
    mid = a * b - c * (scores["a"] * scores["b"]).sum()
    const = a**2 - c * (scores["a"] ** 2).sum()
    root = mid**2 - lead * const
    if lead > 0 and root >= 0:
        null_imposed = ((mid - np.sqrt(root)) / lead, (mid + np.sqrt(root)) / lead)
    else:  # the test does not bound beta
        null_imposed = (-np.inf, np.inf)

    pop = county["pop16"] / county["pop16"].sum()
    exposure_sd = float(np.sqrt((pop * (county["Z"] - (pop * county["Z"]).sum()) ** 2).sum()))
    return {
        "estimate": beta,
        "std_error": se,
        "p_value": float(2 * stats.norm.sf(abs(beta / se))),
        "asymptotic_ci": (beta - crit * se, beta + crit * se),
        "null_imposed_ci": null_imposed,
        "exposure_sd": exposure_sd,
        "n_counties": len(county),
        "n_industries": n,
        "n_clusters": clusters,
        "inverse_hhi": inverse_hhi(df),
    }


def county_regression(
    county: pd.DataFrame,
    industry: pd.DataFrame,
    outcome: str,
    shock: str,
    industry_controls: list[str] | None = None,
):
    """The same regression run directly on counties, to check the equivalence.

    Its coefficient equals ``reduced_form``. Its standard errors ignore that counties with similar
    industries have correlated errors, so they should not be used for inference.
    """
    q = config.INDUSTRY_CONTROLS if industry_controls is None else industry_controls
    county = add_exposure_controls(county, industry, shock, q)
    x = county[["Z", *config.COUNTY_CONTROLS, "S", *[f"Q_{c}" for c in q]]]
    return sm.WLS(county[outcome], sm.add_constant(x), weights=county["pop16"]).fit(cov_type="HC1")
