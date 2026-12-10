# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: MIT
"""
Plots how much of the enhanced geothermal (EGS) supply of the runs with EGS
(e.g. high-geothermal, low-geothermal) comes from wells of each reservoir
temperature band.

Reads the per-step CSVs written by ``export_egs_capacities`` for each run and
planning horizon. The figure has two panels sharing the x-axis, with one bar
per planning horizon grouped by run, stacked by temperature band (coldest at
the bottom):

- ORC electricity generation (TWh_el),
- district heat supply (TWh_th), left out if no run supplies district heat.

The supply of a region is allocated to its supply-curve steps by their share
of the heat its wells deliver (see ``export_egs_capacities``). Horizons
without EGS in any run are left out. The values, with the well capacity per
band, are also written to a CSV.
"""

import logging

import matplotlib.pyplot as plt
import pandas as pd

from scripts._helpers import configure_logging, set_scenario_config
from scripts.catf_model.post_processing.export_egs_capacities import (
    UNKNOWN_BAND,
    band_labels,
)
from scripts.catf_model.post_processing.plot_transmission_expansion import (
    BASELINE,
    SURFACE,
    TEXT_PRIMARY,
    plot_stacked,
    style_axis,
    x_positions,
)
from scripts.catf_model.post_processing.plot_transmission_expansion_map import (
    OTHER_COLOR,
)

logger = logging.getLogger(__name__)

# Panels: column of the CSVs, title and unit
PANELS = {
    "electricity": ("Electricity generation", "TWh$_{el}$"),
    "district_heat": ("District heat supply", "TWh$_{th}$"),
}


def read_bands(path: str) -> pd.DataFrame:
    """Returns the EGS well capacity (GW_th) and supply (TWh) per temperature band of a run and horizon."""
    df = pd.read_csv(path)
    # float, also for a horizon without EGS (empty CSV)
    by_band = df.groupby("band")[["wells", "heat", *PANELS]].sum().astype(float)
    by_band["wells"] /= 1e3
    by_band[["heat", *PANELS]] /= 1e6
    return by_band


def plot_bands(table: pd.DataFrame, bands: list[str], colors: dict) -> plt.Figure:
    """Plots the EGS supply per run and horizon, stacked by temperature band."""
    panels = [p for p in PANELS if table[p].to_numpy().sum() > 0] or ["electricity"]
    bars = table.index
    runs = bars.get_level_values("run")
    x = x_positions(bars)

    fig, axes = plt.subplots(
        len(panels),
        1,
        figsize=(4 + 0.55 * len(bars), 2.6 * len(panels) + 0.8),
        sharex=True,
        squeeze=False,
        facecolor=SURFACE,
        layout="constrained",
    )
    axes = axes[:, 0]

    for ax, panel in zip(axes, panels):
        title, unit = PANELS[panel]
        values = table[panel][bands]
        totals = values.sum(axis=1)
        plot_stacked(ax, values, x, colors, [f"{v:,.0f}" for v in totals])
        ax.set_ylim(top=max(totals.max(), 1e-6) * 1.15)
        ax.set_title(title, loc="left", fontsize=10, fontweight="bold", color=TEXT_PRIMARY)
        style_axis(ax, unit)

    # Bands, hottest on top as in the stacks
    handles, labels = axes[0].get_legend_handles_labels()
    axes[0].legend(
        handles[::-1],
        labels[::-1],
        title="Geothermal subsurface temperature",
        title_fontsize=7,
        loc="upper left",
        bbox_to_anchor=(1.01, 1.0),
        frameon=False,
        fontsize=7,
        labelcolor=TEXT_PRIMARY,
    )

    # Vertical break between run groups, in the middle of each gap
    for ax in axes:
        for i in range(1, len(x)):
            if runs[i] != runs[i - 1]:
                ax.axvline(
                    (x[i - 1] + x[i]) / 2,
                    color=BASELINE,
                    linewidth=0.8,
                    linestyle="--",
                    zorder=1,
                )

    # Planning horizons as tick labels, run names centred below each group
    ax = axes[-1]
    ax.set_xticks(x, bars.get_level_values("planning_horizon").astype(str))
    for run in runs.unique():
        ax.text(
            x[runs == run].mean(),
            -0.15,
            run,
            transform=ax.get_xaxis_transform(),
            ha="center",
            va="top",
            fontsize=9,
            color=TEXT_PRIMARY,
        )

    fig.suptitle(
        "Enhanced geothermal supply by reservoir temperature of the wells",
        x=0.01,
        ha="left",
        fontsize=12,
        color=TEXT_PRIMARY,
    )
    return fig


if __name__ == "__main__":
    if "snakemake" not in globals():
        from scripts._helpers import mock_snakemake

        snakemake = mock_snakemake(
            "plot_egs_temperature_bands",
            configfiles=[
                "config/catf_model/config.base.yaml",
                "config/catf_model/config.advanced.yaml",
            ],
        )

    configure_logging(snakemake)
    set_scenario_config(snakemake)

    runs = snakemake.params.runs
    horizons = snakemake.params.planning_horizons
    config_bands = snakemake.params.temperature_bands

    # Inputs are ordered by run, then horizon
    keys = [(run, int(h)) for run in runs for h in horizons]
    long = pd.concat(
        {key: read_bands(path) for key, path in zip(keys, snakemake.input.temperatures)},
        names=["run", "planning_horizon", "band"],
    )
    table = long.unstack("band", fill_value=0.0)

    # Bands coldest first, with "unknown" (no temperature in the data) last
    bands = band_labels(config_bands["edges"])
    colors = dict(zip(bands, config_bands["colors"])) | {UNKNOWN_BAND: OTHER_COLOR}
    present = set(long.index.get_level_values("band"))
    bands = [b for b in [*bands, UNKNOWN_BAND] if b in present]
    table = table.reindex(
        columns=pd.MultiIndex.from_product([table.columns.levels[0], bands]),
        fill_value=0.0,
    )

    # Horizons with EGS in any run
    supply = table[list(PANELS)].sum(axis=1)
    with_egs = supply.groupby(level="planning_horizon").sum() > 0
    shown = with_egs[with_egs].index if with_egs.any() else with_egs.index
    table = table[table.index.get_level_values("planning_horizon").isin(shown)]

    fig = plot_bands(table, bands, colors)
    fig.savefig(snakemake.output.plot, dpi=200)
    plt.close(fig)

    long.round(2).to_csv(snakemake.output.csv)

    logger.info(
        f"Plotted the EGS supply per temperature band of {runs} to "
        f"{snakemake.output.plot}."
    )
