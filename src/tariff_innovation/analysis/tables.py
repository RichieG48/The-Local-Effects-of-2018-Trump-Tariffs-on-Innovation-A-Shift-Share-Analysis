"""LaTeX table export."""

from pathlib import Path

import numpy as np
import pandas as pd
from stargazer.stargazer import Stargazer

from .. import config

COVARIATE_LABELS = {
    "const": "Constant",
    "tariff_shock": "U.S. Tariff Shock ($T_0$)",
    "retaliation_shock": "Retaliation Shock ($R_0$)",
    "markups": "Markups",
    "prode_share": "Production Worker Share",
    "cap_vadd_ratio": "Capital / Value Added",
    "log_real_wage": "Log Real Wage",
    "equip_share": "Equipment Share",
}


def write_regression_table(
    models: list,
    path: Path,
    title: str,
    label: str,
    column_labels: list[str] | None = None,
    dependent_variable: str | None = None,
) -> None:
    """Render statsmodels results to a LaTeX table with Stargazer."""
    table = Stargazer(models)
    table.title(title)
    table.table_label = label
    table.rename_covariates(COVARIATE_LABELS)
    if column_labels:
        table.custom_columns(column_labels, [1] * len(column_labels))
        table.show_model_numbers(False)
    if dependent_variable:
        table.dependent_variable_name(dependent_variable)
    if len(models) > 3:
        table.show_degrees_of_freedom(False)
    latex = table.render_latex()
    if len(models) > 2:  # too wide for the page otherwise
        latex = latex.replace(r"\begin{tabular}", "\\resizebox{\\textwidth}{!}{%\n\\begin{tabular}")
        latex = latex.replace(r"\end{tabular}", r"\end{tabular}}")
    Path(path).write_text(latex)


def summary_stats(df: pd.DataFrame, columns: list[str], weight: str | None = None) -> pd.DataFrame:
    """Mean, SD, min and max of each column (weighted mean/SD if ``weight`` is given)."""
    if weight is not None and weight not in df.columns:
        raise KeyError(f"Weight column {weight!r} not found")
    rows = []
    for col in columns:
        data = df[col].dropna()
        if weight is not None:
            w = df.loc[data.index, weight]
            mean = np.average(data, weights=w)
            sd = np.sqrt(np.average((data - mean) ** 2, weights=w))
        else:
            mean, sd = data.mean(), data.std()
        rows.append({"Variable": col, "Mean": mean, "Std. Dev.": sd, "Min": data.min(), "Max": data.max()})
    return pd.DataFrame(rows)


VARIABLE_LABELS = {
    **{k: v for k, v in COVARIATE_LABELS.items() if k != "const"},
    "mfg_share16": "Manufacturing Share (2016)",
    "gop_prez_share_2016": "GOP Vote Share (2016)",
    "college16": "College Share (2016, \\%)",
    "patents_2017": "Patents per 100k (2017)",
    "late": "$\\Delta$ Patents per 100k, 2021--23 vs 2017",
    "early": "$\\Delta$ Patents per 100k, 2018--20 vs 2014--17",
    "tariff_exposure": "Exposure to U.S. Tariffs ($Z_i$)",
    "retaliation_exposure": "Exposure to Retaliation ($Z_i$)",
}


def _stats_rows(stats: pd.DataFrame) -> str:
    lines = []
    for _, r in stats.iterrows():
        name = VARIABLE_LABELS.get(r["Variable"], r["Variable"])
        digits = 2 if max(abs(r["Min"]), abs(r["Max"])) >= 10 else 4
        cells = [f"{r[c]:.{digits}f}" for c in ["Mean", "Std. Dev.", "Min", "Max"]]
        lines.append(f"{name} & " + " & ".join(cells) + " \\\\")
    return "\n".join(lines)


def write_descriptive_table(
    industry: pd.DataFrame,
    county: pd.DataFrame,
    n_industries: int,
    n_counties: int,
    inv_hhi: float,
    path: Path,
) -> None:
    """Panel A: industry-level shocks and controls. Panel B: county-level characteristics."""
    body = rf"""\begin{{table}}[!htbp] \centering
  \caption{{Descriptive Statistics}}
  \label{{tab:descriptive_stats}}
\begin{{tabular}}{{lcccc}}
\hline \hline
 & Mean & Std. Dev. & Min & Max \\
\hline
\multicolumn{{5}}{{l}}{{\textit{{Panel A: Industry level (N = {n_industries}, effective N = 1/HHI = {inv_hhi:.2f})}}}} \\
{_stats_rows(industry)}
\hline
\multicolumn{{5}}{{l}}{{\textit{{Panel B: County level (N = {n_counties:,}), weighted by 2016 population}}}} \\
{_stats_rows(county)}
\hline \hline
\end{{tabular}}
\end{{table}}
"""
    Path(path).write_text(body)


def _stars(p: float) -> str:
    return "$^{***}$" if p < 0.01 else "$^{**}$" if p < 0.05 else "$^{*}$" if p < 0.1 else ""


def write_reduced_form_table(
    results: list[dict], path: Path, title: str, label: str, column_labels: list[str], exposure_label: str,
    outcome_means: list[float],
) -> None:
    """One column per result of ``shiftshare.reduced_form``."""

    def row(name, cells):
        return f"{name} & " + " & ".join(cells) + r" \\"

    n = len(results)
    lines = [
        row(f"{exposure_label} ($\\beta$)", [f"{r['estimate']:.2f}{_stars(r['p_value'])}" for r in results]),
        row("", [f"({r['std_error']:.2f})" for r in results]),
        row("Effect of 1 SD of exposure", [f"{r['estimate'] * r['exposure_sd']:.2f}" for r in results]),
        row("", [f"({r['std_error'] * r['exposure_sd']:.2f})" for r in results]),
        r"\hline",
        row("Mean of dependent variable", [f"{m:.2f}" for m in outcome_means]),
        row("SD of exposure", [f"{r['exposure_sd']:.5f}" for r in results]),
        row("County controls", ["Yes"] * n),
        row("Industry controls", ["Yes"] * n),
        row("Counties", [f"{r['n_counties']:,}" for r in results]),
        row("Industries", [f"{r['n_industries']}" for r in results]),
        row("NAICS-3 clusters", [f"{r['n_clusters']}" for r in results]),
    ]
    header = " & ".join(["", *column_labels]) + r" \\"
    numbers = " & ".join(["", *[f"({k + 1})" for k in range(n)]]) + r" \\"
    body = "\n".join(lines)
    Path(path).write_text(rf"""\begin{{table}}[!htbp] \centering
  \caption{{{title}}}
  \label{{{label}}}
\begin{{tabular}}{{l{'c' * n}}}
\hline \hline
{header}
{numbers}
\hline
{body}
\hline \hline
\end{{tabular}}

\vspace{{0.2cm}}
\begin{{minipage}}{{0.95\textwidth}}
\footnotesize \textit{{Notes:}} Dependent variable: change in annual patents per 100,000 residents. Standard errors in parentheses, clustered by 3-digit NAICS industry, from the equivalent industry-level regression of Borusyak, Hull and Jaravel (2022). Counties are weighted by 2016 population. $^{{*}}$p$<$0.1; $^{{**}}$p$<$0.05; $^{{***}}$p$<$0.01.
\end{{minipage}}
\end{{table}}
""")


def write_ci_table(panels: dict[str, dict[str, dict]], path: Path) -> None:
    """Effect of one SD of exposure with asymptotic and null-imposed 95% intervals, by panel."""

    def interval(ci, sd):
        return f"[{ci[0] * sd:.2f}, {ci[1] * sd:.2f}]"

    lines = []
    for panel, results in panels.items():
        lines += [r"\hline", rf"\multicolumn{{5}}{{l}}{{\textit{{{panel}}}}} \\"]
        for name, r in results.items():
            sd = r["exposure_sd"]
            lines.append(
                f"{name} & {r['estimate'] * sd:.2f} & ({r['std_error'] * sd:.2f}) & "
                f"{interval(r['asymptotic_ci'], sd)} & {interval(r['null_imposed_ci'], sd)} \\\\"
            )
    body = "\n".join(lines)
    Path(path).write_text(rf"""\begin{{table}}[!htbp] \centering
  \caption{{Asymptotic and Null-Imposed Confidence Intervals}}
  \label{{tab:robust_cis}}
\small
\begin{{tabular}}{{lcccc}}
\hline \hline
 & 1 SD effect & Std. Error & Asymptotic 95\% CI & Null-imposed 95\% CI \\
{body}
\hline \hline
\end{{tabular}}

\vspace{{0.2cm}}
\begin{{minipage}}{{0.95\textwidth}}
\footnotesize \textit{{Notes:}} Effect of one standard deviation of county exposure on annual patents per 100,000 residents. All regressions include the county and industry controls. Both intervals use scores clustered by 3-digit NAICS industry (21 clusters).
\end{{minipage}}
\end{{table}}
""")


def ensure_output_dirs() -> None:
    config.TABLES.mkdir(parents=True, exist_ok=True)
    config.FIGURES.mkdir(parents=True, exist_ok=True)
