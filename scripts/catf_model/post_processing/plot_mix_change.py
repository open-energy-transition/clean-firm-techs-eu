# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: MIT
"""
Plots the electricity and heat supply mix of a reference run and its change in other runs.

Reads the energy balance summary of ``plot_energy_balances``
(``energy_balances_summary.csv``) and, per reporting carrier set in
``catf_model.post_processing.mix_change.carriers`` (e.g. Electricity, Heat),
keeps the supply of each technology group (its positive balance; consumption,
storage and grid losses are left out). Each figure has two panels:

- the supply mix of the reference run (e.g. baseline) per planning horizon,
  with the total supply on top of each bar;
- for each run in ``catf_model.post_processing.mix_change.runs`` (e.g. the
  advanced-technology runs) and planning horizon in
  ``catf_model.post_processing.mix_change.horizons`` (e.g. 2040 and 2050, when
  the advanced technologies can be built), the supply minus that of the
  reference run in the same horizon, with the high runs (``high-*``) in the top
  row and the low runs (``low-*``) in the bottom row on a shared y-axis.
  Increases are stacked above zero, decreases below, and the diamond marks the
  change of the total supply.

Also writes the plotted values as a long-format CSV with the columns carrier,
scenario, planning_horizon, group, value and unit, and the column ``kind``
(``reference`` for the reference mix, ``change`` for the changes).
"""

import logging

import matplotlib.pyplot as plt
import pandas as pd

from scripts._helpers import configure_logging, set_scenario_config
from scripts.catf_model.post_processing.plot_energy_balances import (
    LOSSES,
    OTHER,
    SURFACE,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    drop_zero_groups,
    plot_carrier,
)

logger = logging.getLogger(__name__)


def group_supply(summary: pd.DataFrame, carrier: str, runs: list[str]) -> pd.DataFrame:
    """Returns the supply per run, planning horizon and group, with a ``unit`` column."""
    df = summary[summary.carrier == carrier]
    if df.empty:
        raise ValueError(f"No summary rows for {carrier}.")
    missing = set(runs) - set(df.scenario)
    if missing:
        raise ValueError(f"Runs not in the summary of {carrier}: {sorted(missing)}")

    # Supply only: a group's positive balance
    supply = (
        df.assign(value=df.value.clip(lower=0))
        .pivot_table(
            index=["scenario", "planning_horizon"],
            columns="group",
            values="value",
            aggfunc="sum",
            fill_value=0.0,
        )
        .rename_axis(columns=None)
    )
    return supply.assign(unit=df.unit.iloc[0])


def supply_change(
    supply: pd.DataFrame, reference: str, runs: list[str], horizons: list[int]
) -> pd.DataFrame:
    """Returns the supply of each run minus that of the reference run, per horizon and group."""
    unit = supply.unit.iloc[0]
    values = supply.drop(columns="unit")
    values = values[values.index.get_level_values("planning_horizon").isin(horizons)]
    change = pd.concat(
        {run: values.loc[run] - values.loc[reference] for run in runs},
        names=["scenario", "planning_horizon"],
    ).fillna(0.0)
    return change.assign(unit=unit)


def plot_mix_change(
    reference_mix: pd.DataFrame,
    change: pd.DataFrame,
    order: list[str],
    colors: dict[str, str],
    carrier: str,
    reference: str,
    quantity: str = "supply",
) -> plt.Figure:
    """
    Draws the reference mix next to the changes of the runs.

    The changes are split in two rows with a shared y-axis: the high runs
    (``high-*``) on top and the low runs (``low-*``) below. ``quantity``
    (e.g. supply, capacity) names the plotted values in titles and axis labels.
    """
    unit = reference_mix.unit.iloc[0]
    scenarios = change.index.get_level_values("scenario")
    rows = {
        "high": change[scenarios.str.startswith("high-")],
        "low": change[scenarios.str.startswith("low-")],
    }
    other = sorted(
        set(scenarios)
        - set(rows["high"].index.unique("scenario"))
        - set(rows["low"].index.unique("scenario"))
    )
    if other:
        raise ValueError(f"Runs neither high-* nor low-*: {other}")

    n_change = max(len(r) for r in rows.values())
    fig, axes = plt.subplot_mosaic(
        [["ref", "high"], ["ref", "low"]],
        figsize=(3.5 + 0.55 * (len(reference_mix) + n_change), 8),
        width_ratios=[len(reference_mix) + 1, n_change + 1],
        facecolor=SURFACE,
        layout="constrained",
    )
    ax_ref = axes["ref"]
    axes["low"].sharey(axes["high"])

    plot_carrier(
        reference_mix,
        order,
        colors,
        f"{carrier} {quantity}, {reference}",
        ax=ax_ref,
        legend=False,
    )
    ax_ref.set_ylabel(
        f"{carrier} {quantity} [{unit}]", color=TEXT_SECONDARY, fontsize=9
    )

    for row, table in rows.items():
        ax = axes[row]
        if table.empty:
            ax.set_visible(False)
            continue
        plot_carrier(
            table,
            order,
            colors,
            f"Change vs {reference}, {row} runs",
            net_marker=True,
            label_at_net=True,
            ax=ax,
            legend=False,
        )
        ax.set_ylabel(
            f"{carrier} {quantity} change [{unit}]", color=TEXT_SECONDARY, fontsize=9
        )

    # One legend for all panels, then the net marker
    handles = {}
    for ax in axes.values():
        for handle, label in zip(*ax.get_legend_handles_labels()):
            handles.setdefault(label, handle)
    # Groups in reverse configured order, so the legend follows the stack top-down
    labels = [g for g in order[::-1] if g in handles] + [
        label for label in handles if label not in order
    ]
    fig.legend(
        [handles[label] for label in labels],
        labels,
        loc="outside right center",
        frameon=False,
        fontsize=8,
        labelcolor=TEXT_PRIMARY,
    )
    return fig


def to_long(table: pd.DataFrame, carrier: str, kind: str) -> pd.DataFrame:
    """Returns a group table as long-format rows."""
    return (
        table.drop(columns="unit")
        .stack()
        .rename("value")
        .reset_index()
        .rename(columns={"level_2": "group"})
        .assign(carrier=carrier, unit=table.unit.iloc[0], kind=kind)
    )


if __name__ == "__main__":
    if "snakemake" not in globals():
        from scripts._helpers import mock_snakemake

        snakemake = mock_snakemake(
            "plot_mix_change",
            configfiles=[
                "config/catf_model/config.base.yaml",
                "config/catf_model/config.advanced.yaml",
            ],
        )

    configure_logging(snakemake)
    set_scenario_config(snakemake)

    mix_change = snakemake.params.mix_change
    reference = mix_change["reference"]
    runs = mix_change["runs"]
    horizons = [int(h) for h in mix_change["horizons"]]
    groups = snakemake.params.groups
    colors = {g: v["color"] for g, v in groups.items()}
    order = [g for g in groups if g != LOSSES] + [LOSSES, OTHER]

    summary = pd.read_csv(snakemake.input.summary)

    rows = []
    for carrier, output in zip(mix_change["carriers"], snakemake.output.plots):
        supply = group_supply(summary, carrier, [reference, *runs])
        reference_mix = drop_zero_groups(supply.loc[[reference]])
        change = drop_zero_groups(supply_change(supply, reference, runs, horizons))

        fig = plot_mix_change(reference_mix, change, order, colors, carrier, reference)
        fig.savefig(output, dpi=200, bbox_inches="tight")
        plt.close(fig)
        logger.info(
            f"Plotted the {carrier} supply of {reference} and its change to {output}."
        )

        rows += [
            to_long(reference_mix, carrier, "reference"),
            to_long(change, carrier, "change"),
        ]

    columns = [
        "carrier",
        "kind",
        "scenario",
        "planning_horizon",
        "group",
        "value",
        "unit",
    ]
    rows = pd.concat(rows, ignore_index=True)[columns]
    rows.round({"value": 3}).to_csv(snakemake.output.csv, index=False)
    logger.info(f"Exported the supply mix and its changes to {snakemake.output.csv}.")
