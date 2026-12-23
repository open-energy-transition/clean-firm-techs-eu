# SPDX-FileCopyrightText: Contributors to clean-firm-techs-eu <https://github.com/open-energy-transition/clean-firm-techs-eu>
#
# SPDX-License-Identifier: MIT
"""
Plots the change of low and high runs against a reference run.

Each entry of ``catf_model.post_processing.sensitivity.pairs`` is a pair of a
low and a high run, compared with the reference run of the same scenario set
(``catf_model.post_processing.sensitivity.reference_run``, the baseline). A pair
is either a list ``[low run, high run]`` or, if both runs change the assumption
in the same direction so that the reference is not between them (e.g. two
levels of transmission expansion), a mapping ``{case name: run}`` with the low
run first; the case names are then shown below the row label instead of
relying on the "Low case" / "High case" legend. An entry with a single run,
``[run]`` or ``{case name: run}`` (e.g. a nuclear phase-out), is shown as one
marker. One figure is made per metric:

- total system costs: Capex + Opex + CO2 cap penalty (the objective; without the
  penalty, a run that emits more above the cap can look cheaper);
- Capex and Opex;
- net CO2 emissions.

Costs are read from the ``system_costs.csv`` written by
``export_statistics_summary``, emissions from the ``co2_emissions/summary.csv``
of each run. Each figure has one panel per planning horizon with one row per
pair, showing the change relative to the reference in percent, annotated in
absolute terms. Rows are sorted by the mean spread of the total system costs
between the high and low run (for a single run, its change), the same in all
figures.
"""

import logging

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import MaxNLocator

from scripts._helpers import configure_logging, set_scenario_config

logger = logging.getLogger(__name__)

# Colors for the plot layout, text and grid, as in plot_statistics
SURFACE = "#ffffff"
TEXT_PRIMARY = "#0b0b0b"
TEXT_SECONDARY = "#52514e"
GRID = "#e1e0d9"
BASELINE = "#c3c2b7"

LOW_COLOR = "#1f6f9f"
HIGH_COLOR = "#c0602b"
LINE_COLOR = "#6b7682"
SINGLE_COLOR = "#5b4b8a"

# Metric -> (name in the plot, unit)
METRICS = {
    "total_costs": ("Total system costs (Capex + Opex + CO2 cap penalty)", "bn EUR/a"),
    "capex": ("Capex", "bn EUR/a"),
    "opex": ("Opex", "bn EUR/a"),
    "co2_emissions": ("Net CO2 emissions", "MtCO2"),
}


def load_metrics(costs_fn: str, co2_fns: list[str], runs: list[str]) -> pd.DataFrame:
    """Returns the metrics per run (scenario) and planning horizon."""
    costs = pd.read_csv(costs_fn, index_col=["scenario", "planning_horizon"])
    df = pd.DataFrame(
        {
            "total_costs": costs[["Capex", "Opex", "CO2 cap penalty"]].sum(axis=1),
            "capex": costs["Capex"],
            "opex": costs["Opex"],
        }
    )
    co2 = {
        run: pd.read_csv(fn, index_col="metric").loc["net emissions"].drop("unit")
        for run, fn in zip(runs, co2_fns)
    }
    co2 = pd.concat(co2).astype(float)
    co2.index = co2.index.set_levels(co2.index.levels[1].astype(int), level=1)
    df["co2_emissions"] = co2.reindex(df.index)
    return df


def decimals(size: float) -> int:
    """Returns the number of decimals to show values up to size."""
    return 0 if size >= 10 else 1 if size >= 1 else 2


def signed(value: float, digits: int = 0) -> str:
    """Formats a change with sign, without "-0" for values close to zero."""
    value = round(value, digits)
    return f"{value + 0:+,.{digits}f}" if value else "0"


def parse_pairs(
    pairs: dict[str, list[str] | dict[str, str]],
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """
    Returns the [low run, high run] (or [run]) of each pair and the case names
    of the pairs given as ``{case name: run}``.
    """
    runs, cases = {}, {}
    for label, pair in pairs.items():
        if isinstance(pair, dict):
            cases[label] = list(pair)
            pair = list(pair.values())
        if len(pair) not in (1, 2):
            raise ValueError(
                f"Sensitivity pair '{label}' must have one run or two runs (low, high), got "
                f"{pair}. Check catf_model.post_processing.sensitivity.pairs."
            )
        runs[label] = list(pair)
    return runs, cases


def complete_pairs(
    pairs: dict[str, list[str]], runs: list[str], reference_run: str
) -> dict[str, list[str]]:
    """
    Returns the pairs whose low and high run are both in the scenario set.

    Pairs with a run that is not in ``run.name`` are skipped with a warning, so
    a set with only some of the scenarios still plots their pairs.
    """
    if reference_run not in runs:
        raise ValueError(
            f"Reference run '{reference_run}' of the sensitivity plot is not in "
            f"run.name {runs}. Add it to run.name or change "
            "catf_model.post_processing.sensitivity.reference_run."
        )

    complete = {k: v for k, v in pairs.items() if set(v) <= set(runs)}
    skipped = {k: [r for r in v if r not in runs] for k, v in pairs.items()}
    skipped = {k: v for k, v in skipped.items() if v}
    if skipped:
        logger.warning(
            "Skipping sensitivity pairs with runs not in run.name "
            f"(pair: missing runs): {skipped}. To silence this, remove them from "
            "catf_model.post_processing.sensitivity.pairs in the scenario set "
            "overlay (e.g. config/catf_model/config.sensitivity.yaml)."
        )
    if not complete:
        raise ValueError(
            f"No sensitivity pair has both runs in run.name {runs}. Each pair in "
            "catf_model.post_processing.sensitivity.pairs in `config/catf_model/config.sensitivity.yaml` must refer to runs "
            "listed in run.name of the scenario set overlay."
        )
    return complete


def sensitivity_changes(
    values: pd.Series, pairs: dict[str, list[str]], reference_run: str
) -> pd.DataFrame:
    """
    Returns the change of the low and high run (or the single run) of each pair
    from the reference run per horizon, absolute and in percent.
    """
    reference = values.xs(reference_run)
    rows = []
    for label, pair in pairs.items():
        cases = zip(["low", "high"], pair) if len(pair) == 2 else [("single", pair[0])]
        for case, run in cases:
            change = values[run] - reference
            rows.append(
                pd.DataFrame(
                    {
                        "sensitivity": label,
                        "case": case,
                        "run": run,
                        "planning_horizon": change.index,
                        "change": change.values,
                        "relative": (change / reference * 100).values,
                    }
                )
            )
    return pd.concat(rows, ignore_index=True)


def spread_order(df: pd.DataFrame) -> list[str]:
    """
    Returns the sensitivities sorted by the mean spread between high and low
    run, or by the mean change of a single run.
    """
    spread = df.pivot_table(
        index="sensitivity", columns="case", values="change", aggfunc="mean"
    ).reindex(columns=["low", "high", "single"])
    spread = (spread.high - spread.low).fillna(spread.single).abs()
    return list(spread.sort_values(ascending=False).index)


def plot_changes(
    df: pd.DataFrame,
    reference: pd.Series,
    labels: list[str],
    name: str,
    unit: str,
    cases: dict[str, list[str]],
) -> plt.Figure:
    """
    Plots the low and high change (or single change) per sensitivity, one panel
    per horizon.

    Sensitivities in ``cases`` get their case names below the row label, with
    the markers of the legend.
    """
    horizons = sorted(df.planning_horizon.unique())
    y = np.arange(len(labels))[::-1]

    # At least +-1% so that panels without any change still have an axis
    limit = max(df.relative.abs().max() * 1.25, 1)
    # Decimals depend on the size of the values, e.g. for small test models
    change_digits = decimals(df.change.abs().max())
    reference_digits = 0 if reference.abs().max() >= 100 else 1
    tick_digits = 0 if limit >= 3 else 1
    fig, axes = plt.subplots(
        1,
        len(horizons),
        figsize=(4.2 * len(horizons) + 1.5, 0.6 * len(labels) + 1.8),
        sharey=True,
        facecolor=SURFACE,
        layout="constrained",
    )
    axes = np.atleast_1d(axes)

    for ax, horizon in zip(axes, horizons):
        data = df[df.planning_horizon == horizon].set_index(["sensitivity", "case"])
        case = data.index.get_level_values("case")
        low, high, single = (
            data[case == c].droplevel("case").reindex(labels)
            for c in ["low", "high", "single"]
        )

        ax.hlines(
            y, low.relative, high.relative, color=LINE_COLOR, linewidth=2, zorder=2
        )
        ax.scatter(
            low.relative,
            y,
            s=55,
            facecolor=SURFACE,
            edgecolor=LOW_COLOR,
            linewidth=2,
            zorder=3,
            label="Low case",
        )
        ax.scatter(
            high.relative,
            y,
            s=50,
            marker="s",
            color=HIGH_COLOR,
            zorder=3,
            label="High case",
        )
        if single.relative.notna().any():
            ax.scatter(
                single.relative,
                y,
                s=60,
                marker="D",
                color=SINGLE_COLOR,
                zorder=3,
                label="Single case",
            )
        for points, offset, va in [
            (low, -9, "top"),
            (high, 8, "bottom"),
            (single, 8, "bottom"),
        ]:
            for yi, (_, row) in zip(y, points.iterrows()):
                if pd.isna(row.change):
                    continue
                ax.annotate(
                    signed(row.change, change_digits),
                    (row.relative, yi),
                    xytext=(0, offset),
                    textcoords="offset points",
                    ha="center",
                    va=va,
                    fontsize=7,
                    color=TEXT_SECONDARY,
                )

        # Reference line above the grid lines (zorder 1.5), below the pairs
        ax.axvline(0, color=TEXT_PRIMARY, linewidth=0.9, linestyle="--", zorder=1.8)
        ax.set_xlim(-limit, limit)
        ax.set_ylim(-0.7, len(labels) - 0.3)
        # Ticks at 1, 2 or 5 times a power of ten, so that they fit the decimals
        ax.xaxis.set_major_locator(MaxNLocator(nbins=8, steps=[1, 2, 5, 10]))
        ax.xaxis.set_major_formatter(
            lambda v, _: f"{v:+.{tick_digits}f}%" if round(v, tick_digits) else "0"
        )
        ax.set_title(
            f"{horizon}\nReference: {reference[horizon]:,.{reference_digits}f} {unit}",
            loc="left",
            fontsize=10,
            color=TEXT_PRIMARY,
        )
        ax.set_facecolor(SURFACE)
        ax.grid(axis="x", color=GRID, linewidth=0.8, zorder=0)
        ax.tick_params(colors=TEXT_SECONDARY, labelsize=8, length=0)
        for side in ["top", "right", "left"]:
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(BASELINE)

    axes[0].set_yticks(y, labels, fontsize=9, color=TEXT_PRIMARY)
    # Case names of pairs whose runs are not low and high around the reference
    for yi, label in zip(y, labels):
        if label in cases:
            names = cases[label]
            text = f"○ {names[0]}   ■ {names[1]}" if len(names) == 2 else f"◆ {names[0]}"
            axes[0].annotate(
                text,
                (0, yi),
                xycoords=("axes fraction", "data"),
                xytext=(-8, -9),
                textcoords="offset points",
                ha="right",
                va="top",
                fontsize=7,
                color=TEXT_SECONDARY,
                annotation_clip=False,
            )
    fig.supxlabel(
        f"Change in {name} from reference (%), annotated in {unit}",
        fontsize=9,
        color=TEXT_SECONDARY,
    )
    # Legend entries of all panels, once each (a panel may have no single case)
    legend = {}
    for ax in axes:
        for handle, name_ in zip(*ax.get_legend_handles_labels()):
            legend.setdefault(name_, handle)
    fig.legend(
        list(legend.values()),
        list(legend),
        loc="outside upper right",
        ncols=len(legend),
        frameon=False,
        fontsize=8,
        labelcolor=TEXT_PRIMARY,
    )
    return fig


if __name__ == "__main__":
    if "snakemake" not in globals():
        from scripts._helpers import mock_snakemake

        snakemake = mock_snakemake(
            "plot_sensitivity",
            configfiles=[
                "config/catf_model/config.base.yaml",
                "config/catf_model/config.sensitivity.yaml",
            ],
        )

    configure_logging(snakemake)
    set_scenario_config(snakemake)

    spec = snakemake.params.sensitivity
    values = load_metrics(
        snakemake.input.costs, snakemake.input.co2, snakemake.params.runs
    )

    pairs, cases = parse_pairs(spec["pairs"])
    pairs = complete_pairs(pairs, list(snakemake.params.runs), spec["reference_run"])
    changes = {
        metric: sensitivity_changes(values[metric], pairs, spec["reference_run"])
        for metric in METRICS
    }
    # Same row order in all figures, by the spread of the total system costs
    labels = spread_order(changes["total_costs"])

    for metric, (name, unit) in METRICS.items():
        reference = values[metric].xs(spec["reference_run"])
        fig = plot_changes(changes[metric], reference, labels, name, unit, cases)
        fig.savefig(snakemake.output[metric], dpi=200, bbox_inches="tight")
        plt.close(fig)
        logger.info(f"Plotted the sensitivity of {name} to {snakemake.output[metric]}.")

    df = pd.concat(changes, names=["metric"]).droplevel(1).reset_index()
    df["unit"] = df.metric.map(lambda m: METRICS[m][1])
    df.round({"change": 2, "relative": 3}).to_csv(snakemake.output.csv, index=False)
    logger.info(f"Exported the sensitivity results to {snakemake.output.csv}.")
