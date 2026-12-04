# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: MIT
"""
Plots the enhanced geothermal (EGS) supply curve of the runs with EGS (e.g.
high-geothermal, low-geothermal), coloured by the subsurface temperature of
the wells, with the part the model built.

Reads the per-step CSVs written by ``export_egs_capacities`` for each run and
planning horizon. There is one panel per run (rows) and planning horizon
(columns); horizons without EGS potential in any run are left out. Every
supply-curve step of every region is one bar: its width is the step's well
potential (GW_th), its height the annualised cost of new wells in the horizon
(EUR/kW_th/a), sorted from cheapest to most expensive. The built well capacity
of a step is filled in the colour of its temperature band, from the left of
the bar; the potential not built is drawn in a lighter shade of the same
colour. Axes are shared, so that the panels can be compared.

The cost is that of the wells only: the ORC plant and district heat
connection of a region are separate links with one cost per region.
"""

import logging

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Patch

from scripts._helpers import configure_logging, set_scenario_config
from scripts.catf_model.post_processing.export_egs_capacities import (
    UNKNOWN_BAND,
    band_labels,
)
from scripts.catf_model.post_processing.plot_transmission_expansion import (
    SURFACE,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    style_axis,
)
from scripts.catf_model.post_processing.plot_transmission_expansion_map import (
    OTHER_COLOR,
)

logger = logging.getLogger(__name__)

# Opacity of the potential that is not built
UNBUILT_ALPHA = 0.3
# Size of one panel, in inches
PANEL_SIZE = (5.0, 3.0)


def read_steps(path: str) -> pd.DataFrame:
    """Returns the EGS supply-curve steps of a run and horizon, in GW_th, sorted by cost."""
    df = pd.read_csv(path)
    df[["potential", "wells"]] /= 1e3
    df = df[df.potential > 0].sort_values("cost", kind="mergesort")
    df["left"] = df.potential.cumsum() - df.potential
    return df


def plot_supply_curves(
    steps: dict, runs: list[str], horizons: list, bands: list[str], colors: dict
) -> plt.Figure:
    """Plots one supply curve per run and horizon, coloured by temperature band."""
    horizons = [
        h for h in horizons if any(steps[(r, h)].potential.sum() > 0 for r in runs)
    ] or horizons

    fig, axes = plt.subplots(
        len(runs),
        len(horizons),
        figsize=(PANEL_SIZE[0] * len(horizons) + 1.5, PANEL_SIZE[1] * len(runs) + 1.0),
        sharex=True,
        sharey=True,
        squeeze=False,
        facecolor=SURFACE,
        layout="constrained",
    )

    for i, run in enumerate(runs):
        for j, h in enumerate(horizons):
            ax = axes[i, j]
            df = steps[(run, h)]
            color = df.band.map(colors).fillna(OTHER_COLOR).to_numpy()
            common = dict(align="edge", linewidth=0, zorder=2)
            # Whole step (not built), then the built part on top
            ax.bar(df.left, df.cost, width=df.potential, color=color, alpha=UNBUILT_ALPHA, **common)
            ax.bar(df.left, df.cost, width=df.wells, color=color, **common)

            ax.text(
                0.02,
                0.97,
                f"Built: {df.wells.sum():,.0f} of {df.potential.sum():,.0f} GW$_{{th}}$",
                transform=ax.transAxes,
                fontsize=8,
                color=TEXT_SECONDARY,
                va="top",
            )
            style_axis(ax, "Well cost (EUR/kW$_{th}$/a)" if j == 0 else "")
            if i == len(runs) - 1:
                ax.set_xlabel(
                    "Cumulative well potential (GW$_{th}$)", color=TEXT_SECONDARY, fontsize=9
                )
            if i == 0:
                ax.set_title(str(h), fontsize=10, color=TEXT_PRIMARY)
            if j == len(horizons) - 1:
                ax.text(
                    1.02,
                    0.5,
                    run,
                    transform=ax.transAxes,
                    rotation=-90,
                    ha="left",
                    va="center",
                    fontsize=10,
                    fontweight="bold",
                    color=TEXT_PRIMARY,
                )
    axes[0, 0].set_xlim(left=0)
    axes[0, 0].set_ylim(bottom=0)

    handles = [Patch(color=colors[b], label=b) for b in bands]
    handles.append(
        Patch(color=TEXT_SECONDARY, alpha=UNBUILT_ALPHA, label="lighter: not built")
    )
    fig.legend(
        handles=handles,
        title="Geothermal subsurface temperature",
        title_fontsize=8,
        loc="outside lower center",
        ncol=len(handles),
        frameon=False,
        fontsize=8,
        labelcolor=TEXT_PRIMARY,
    )
    fig.suptitle(
        "Enhanced geothermal supply curve by subsurface temperature",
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
            "plot_egs_supply_curve",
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
    keys = [(run, h) for run in runs for h in horizons]
    steps = {
        key: read_steps(path) for key, path in zip(keys, snakemake.input.temperatures)
    }

    # Bands coldest first, with "unknown" (no temperature in the data) last
    bands = band_labels(config_bands["edges"])
    colors = dict(zip(bands, config_bands["colors"])) | {UNKNOWN_BAND: OTHER_COLOR}
    present = set(np.concatenate([df.band.to_numpy() for df in steps.values()]))
    bands = [b for b in [*bands, UNKNOWN_BAND] if b in present]

    fig = plot_supply_curves(steps, runs, horizons, bands, colors)
    fig.savefig(snakemake.output[0], dpi=200)
    plt.close(fig)

    logger.info(
        f"Plotted the EGS supply curves of {runs} to {snakemake.output[0]}."
    )
