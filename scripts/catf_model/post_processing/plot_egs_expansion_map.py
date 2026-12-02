# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: MIT
"""
Plots maps of the spatial expansion of enhanced geothermal (EGS) in the runs
with EGS (e.g. high-geothermal, low-geothermal).

Reads the CSVs written by ``export_egs_capacities`` for each run and planning
horizon. There is one map per run (rows) and planning horizon (columns);
horizons without EGS in any run are left out. Each region with EGS gets a
circle whose area is proportional to its installed ORC capacity (GW_el): the
inner circle is the capacity built in earlier horizons, the outer ring the
capacity new in this horizon. Circle sizes use the same scale in all maps, so
that they can be compared. The total electric and district heat capacity is
written in the corner of each map.

The map projection and boundaries are taken from ``plotting`` (as in
``plot_power_network``), the background from the onshore regions.
"""

import logging

import cartopy.crs as ccrs
import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

from scripts._helpers import configure_logging, set_scenario_config
from scripts.catf_model.post_processing.plot_transmission_expansion_map import (
    BORDER,
    LAND,
    MAP_SIZE,
    SURFACE,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    legend_values,
)

logger = logging.getLogger(__name__)

# Marker area (points^2) of the region with the largest capacity
MAX_MARKER_AREA = 900.0
# Capacities below this share of the largest one are not drawn
MIN_SHARE = 0.005


def read_capacities(path: str) -> pd.DataFrame:
    """Returns the EGS capacities of a run and horizon in GW, indexed by location."""
    df = pd.read_csv(path, index_col="location")
    columns = df.columns.difference(["x", "y"])
    df[columns] = df[columns] / 1e3
    return df


def plot_maps(
    capacities: dict,
    runs: list[str],
    horizons: list,
    regions: gpd.GeoDataFrame,
    projection: ccrs.Projection,
    boundaries: list,
    colors: dict,
) -> plt.Figure:
    """Plots one map per run and horizon of the EGS capacity per region."""
    # Horizons with EGS in any run
    horizons = [
        h for h in horizons if any(capacities[(r, h)].electricity.sum() > 0 for r in runs)
    ] or horizons
    max_gw = max(capacities[(r, h)].electricity.max() for r in runs for h in horizons)
    max_gw = 0.0 if pd.isna(max_gw) else max_gw
    scale = MAX_MARKER_AREA / max_gw if max_gw > 0 else 0.0

    fig, axes = plt.subplots(
        len(runs),
        len(horizons),
        figsize=(MAP_SIZE * len(horizons), MAP_SIZE * len(runs) + 0.8),
        subplot_kw={"projection": projection},
        squeeze=False,
        facecolor=SURFACE,
        layout="constrained",
    )

    for i, run in enumerate(runs):
        for j, h in enumerate(horizons):
            ax = axes[i, j]
            ax.set_extent(boundaries, crs=ccrs.PlateCarree())
            ax.add_geometries(
                regions.geometry,
                crs=ccrs.PlateCarree(),
                facecolor=LAND,
                edgecolor=BORDER,
                linewidth=0.3,
                zorder=0,
            )
            ax.spines["geo"].set_edgecolor(BORDER)

            # Totals of all regions, incl. those with district heat only
            totals = capacities[(run, h)][["electricity", "district_heat"]].sum()
            df = capacities[(run, h)]
            df = df[df.electricity >= MIN_SHARE * max_gw].sort_values(
                "electricity", ascending=False
            )
            existing = df.electricity - df.electricity_new
            # Total (outer ring: new), then existing on top
            for values, color, z in [
                (df.electricity, colors["new"], 2),
                (existing, colors["existing"], 3),
            ]:
                ax.scatter(
                    df.x,
                    df.y,
                    s=values * scale,
                    color=color,
                    edgecolor=SURFACE,
                    linewidth=0.4,
                    transform=ccrs.PlateCarree(),
                    zorder=z,
                )

            ax.text(
                0.02,
                0.02,
                f"{totals.electricity:,.0f} GW$_{{el}}$\n"
                f"{totals.district_heat:,.0f} GW$_{{th}}$ district heat",
                transform=ax.transAxes,
                fontsize=8,
                color=TEXT_SECONDARY,
                va="bottom",
            )
            if i == 0:
                ax.set_title(str(h), fontsize=10, color=TEXT_PRIMARY)
            if j == 0:
                ax.text(
                    -0.04,
                    0.5,
                    run,
                    transform=ax.transAxes,
                    rotation=90,
                    ha="right",
                    va="center",
                    fontsize=10,
                    fontweight="bold",
                    color=TEXT_PRIMARY,
                )

    # Legend: colors and circle sizes (markersize is the diameter in points)
    def marker(color: str, area: float, label: str) -> Line2D:
        return Line2D(
            [],
            [],
            linestyle="",
            marker="o",
            markersize=np.sqrt(area),
            markerfacecolor=color,
            markeredgecolor=SURFACE,
            label=label,
        )

    handles = [
        marker(colors["existing"], 60, "built in earlier horizons"),
        marker(colors["new"], 60, "new in this horizon"),
    ]
    handles += [
        marker(TEXT_SECONDARY, v * scale, f"{v:g} GW$_{{el}}$")
        for v in legend_values(max_gw)
    ]
    fig.legend(
        handles=handles,
        loc="outside lower center",
        ncol=len(handles),
        frameon=False,
        fontsize=8,
        labelcolor=TEXT_PRIMARY,
        # Room for the largest size circle (MAX_MARKER_AREA, ~30 pt across)
        handlelength=4,
        columnspacing=2,
    )
    fig.suptitle(
        "Enhanced geothermal: installed ORC capacity per region",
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
            "plot_egs_expansion_map",
            configfiles=[
                "config/catf_model/config.base.yaml",
                "config/catf_model/config.advanced.yaml",
            ],
        )

    configure_logging(snakemake)
    set_scenario_config(snakemake)

    runs = snakemake.params.runs
    horizons = snakemake.params.planning_horizons

    # Inputs are ordered by run, then horizon
    keys = [(run, h) for run in runs for h in horizons]
    capacities = {
        key: read_capacities(path)
        for key, path in zip(keys, snakemake.input.capacities)
    }

    plotting = snakemake.params.plotting
    projection_kwargs = dict(plotting.get("projection", {"name": "EqualEarth"}))
    projection = getattr(ccrs, projection_kwargs.pop("name"))(**projection_kwargs)
    regions = gpd.read_file(snakemake.input.regions).to_crs(4326)
    boundaries = plotting["map"]["boundaries"]
    if boundaries is None:
        boundaries = list(regions.total_bounds[[0, 2, 1, 3]] + [-1, 1, -1, 1])

    fig = plot_maps(
        capacities,
        runs,
        horizons,
        regions,
        projection,
        boundaries,
        snakemake.params.colors,
    )
    fig.savefig(snakemake.output[0], dpi=200)
    plt.close(fig)

    logger.info(
        f"Plotted maps of the EGS expansion of {runs} to {snakemake.output[0]}."
    )
