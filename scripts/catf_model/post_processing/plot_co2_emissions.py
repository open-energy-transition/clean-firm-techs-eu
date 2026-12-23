# SPDX-FileCopyrightText: Contributors to clean-firm-techs-eu <https://github.com/oet/clean-firm-techs-eu>
#
# SPDX-License-Identifier: MIT
"""
Plots the net CO2 emissions relative to 1990 across runs and planning horizons.

Reads the ``summary.csv`` written by ``export_co2_emissions`` for each run
(``results/{run}/csvs/co2_emissions/summary.csv``) and plots one line per run
with the planning horizons on the x-axis. The CO2 cap relative to 1990 (from
``co2_budget``) is drawn as a dashed line; it is taken from the first run.
"""

import logging
from itertools import cycle

import matplotlib.pyplot as plt
import pandas as pd

from scripts._helpers import configure_logging, set_scenario_config

logger = logging.getLogger(__name__)

METRIC = "net emissions relative to 1990"
CAP = "cap relative to 1990"

# tab20 without its two reds (red only marks negative aspects); line styles
# change once all colours are used, so every run stays distinct
COLORS = [c for i, c in enumerate(plt.get_cmap("tab20").colors) if i not in (6, 7)]
LINESTYLES = ["-", (0, (4, 1.5)), (0, (1, 1))]
LEGEND_COLUMNS = 4


def read_metric(path: str, metric: str) -> pd.Series:
    """Returns a metric of a CO2 emissions summary per planning horizon."""
    summary = pd.read_csv(path, index_col="metric").drop(columns="unit")
    values = summary.loc[metric].astype(float)
    values.index = values.index.astype(int)
    return values


if __name__ == "__main__":
    if "snakemake" not in globals():
        from scripts._helpers import mock_snakemake

        snakemake = mock_snakemake("plot_co2_emissions")

    configure_logging(snakemake)
    set_scenario_config(snakemake)

    runs = snakemake.params.runs

    # Summaries are ordered by run
    data = pd.DataFrame(
        {
            run: read_metric(path, METRIC)
            for run, path in zip(runs, snakemake.input.summaries)
        }
    ).T
    cap = read_metric(snakemake.input.summaries[0], CAP)

    fig, ax = plt.subplots(figsize=(8, 5))
    styles = ((c, ls) for ls in cycle(LINESTYLES) for c in COLORS)
    for run, (color, linestyle) in zip(data.index, styles):
        ax.plot(
            data.columns,
            data.loc[run],
            color=color,
            linestyle=linestyle,
            marker="o",
            linewidth=2,
            label=run,
        )

    ax.plot(
        cap.index,
        cap.values,
        color="black",
        linestyle="--",
        marker="o",
        linewidth=1.5,
        label="CO2 cap",
    )

    ax.set_title("Net CO2 emissions by scenario")
    ax.set_xlabel("Year")
    ax.set_xticks(data.columns)
    ax.set_ylabel("Net emissions relative to 1990 (%)")
    ax.grid(True, linestyle="--", alpha=0.4)
    # Legend below the axes, in columns, so it never covers the lines
    ax.legend(
        title="Scenario",
        loc="upper center",
        bbox_to_anchor=(0.5, -0.14),
        ncol=min(LEGEND_COLUMNS, len(data) + 1),
        frameon=False,
        fontsize=8,
    )
    fig.tight_layout()

    fig.savefig(snakemake.output.plot, dpi=200, bbox_inches="tight")
    plt.close(fig)
    logger.info(
        f"Plotted net CO2 emissions of {len(runs)} runs to {snakemake.output.plot}."
    )
