# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: MIT
"""
Plots the electricity and heat capacity mix of a reference run and its change in other runs.

Reads the statistics summary of ``export_statistics_summary``
(``statistics_summary.csv``) and, per panel set in
``catf_model.post_processing.mix_change.carriers`` (e.g. Electricity, Heat;
names of ``catf_model.post_processing.statistics.panels``), keeps the installed
capacity of each technology group in GW. Capacities are measured at the port
connected to the panel's buses, as in ``export_statistics`` (e.g. a CHP with its
electrical capacity in Electricity and its thermal capacity in Heat, heat pumps
with their thermal capacity). Each figure has two panels, as in
``plot_mix_change``:

- the capacity mix of the reference run (e.g. baseline) per planning horizon,
  with the total capacity on top of each bar;
- for each run in ``catf_model.post_processing.mix_change.runs`` and planning
  horizon in ``catf_model.post_processing.mix_change.horizons``, the capacity
  minus that of the reference run in the same horizon, with the high runs
  (``high-*``) in the top row and the low runs (``low-*``) in the bottom row on
  a shared y-axis. Increases are stacked above zero, decreases below, and the
  diamond marks the change of the total capacity.

Also writes the plotted values as a long-format CSV with the columns carrier,
kind (``reference`` or ``change``), scenario, planning_horizon, group, value
and unit.
"""

import logging

import matplotlib.pyplot as plt
import pandas as pd

from scripts._helpers import configure_logging, set_scenario_config
from scripts.catf_model.post_processing.plot_energy_balances import (
    OTHER,
    drop_zero_groups,
)
from scripts.catf_model.post_processing.plot_mix_change import (
    group_supply,
    plot_mix_change,
    supply_change,
    to_long,
)

logger = logging.getLogger(__name__)


if __name__ == "__main__":
    if "snakemake" not in globals():
        from scripts._helpers import mock_snakemake

        snakemake = mock_snakemake(
            "plot_capacity_change",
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
    groups = snakemake.params.statistics["groups"]
    colors = {g: v["color"] for g, v in groups.items()} | snakemake.params.colors
    order = [*groups, OTHER]

    # Capacities per panel, in the layout of the energy balance summary (panel as carrier)
    summary = pd.read_csv(snakemake.input.summary)
    capacities = summary[summary.statistic == "capacities"].rename(
        columns={"panel": "carrier"}
    )

    rows = []
    for carrier, output in zip(mix_change["carriers"], snakemake.output.plots):
        capacity = group_supply(capacities, carrier, [reference, *runs])
        reference_mix = drop_zero_groups(capacity.loc[[reference]])
        change = drop_zero_groups(supply_change(capacity, reference, runs, horizons))

        fig = plot_mix_change(
            reference_mix, change, order, colors, carrier, reference, "capacity"
        )
        fig.savefig(output, dpi=200, bbox_inches="tight")
        plt.close(fig)
        logger.info(
            f"Plotted the {carrier} capacity of {reference} and its change to {output}."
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
    logger.info(f"Exported the capacity mix and its changes to {snakemake.output.csv}.")
