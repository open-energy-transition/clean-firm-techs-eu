# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: MIT
"""
Plots maps of the spatial expansion of enhanced geothermal (EGS) in the runs
with EGS (e.g. high-geothermal, low-geothermal).

Reads the CSVs written by ``export_egs_capacities`` for each run and planning
horizon. There is one map per run (rows) and planning horizon (columns);
horizons without EGS in any run are left out. Each region with EGS gets one
pie whose area is proportional to its total EGS output capacity (ORC GW_el
plus district heat GW_th). The slices split it into electricity and district
heat, each built in earlier horizons (lighter shade) or new in this horizon
(darker shade). Pie sizes use the same scale in all maps, so that they can be
compared. The totals are written in the corner of each map.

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
from matplotlib.path import Path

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

# Marker area (points^2) of the region with the largest total capacity
MAX_MARKER_AREA = 900.0
# Regions below this share of the largest total are not drawn
MIN_SHARE = 0.005
# Minimum figure width in inches, so that the legend fits
MIN_WIDTH = 9.5

# Columns of the CSV, with their label and unit
KINDS = {
    "electricity": ("Electricity", "GW$_{el}$"),
    "district_heat": ("District heat", "GW$_{th}$"),
}
# Slices of each pie, counter-clockwise from the top: (kind, shade)
SLICE_KEYS = [(kind, shade) for kind in KINDS for shade in ["existing", "new"]]
# Their columns in the frames returned by read_capacities
SLICES = [f"{kind} {shade}" for kind, shade in SLICE_KEYS]


def wedge(theta1: float, theta2: float) -> Path:
    """
    Returns a pie slice marker between two angles in degrees.

    The leading MOVETO to (1, 1) is not drawn; it makes matplotlib scale every
    slice like the full circle, whatever its angles.
    """
    arc = Path.arc(theta1, theta2)
    vertices = np.vstack([[1.0, 1.0], [0.0, 0.0], arc.vertices, [0.0, 0.0]])
    codes = [Path.MOVETO, Path.MOVETO, *[Path.LINETO] * len(arc.vertices), Path.CLOSEPOLY]
    return Path(vertices, codes)


def read_capacities(path: str) -> pd.DataFrame:
    """
    Returns the EGS capacities of a run and horizon in GW, indexed by location,
    split into built in earlier horizons (``existing``) and new in the horizon.
    """
    df = pd.read_csv(path, index_col="location")
    out = df[["x", "y"]].copy()
    for kind in KINDS:
        out[f"{kind} existing"] = (df[kind] - df[f"{kind}_new"]) / 1e3
        out[f"{kind} new"] = df[f"{kind}_new"] / 1e3
    return out


def plot_maps(
    capacities: dict,
    runs: list[str],
    horizons: list,
    regions: gpd.GeoDataFrame,
    projection: ccrs.Projection,
    boundaries: list,
    colors: dict,
) -> plt.Figure:
    """Plots one map per run and horizon of the EGS electric and district heat capacity per region."""

    def total(df: pd.DataFrame) -> pd.Series:
        return df[SLICES].sum(axis=1)

    # Horizons with EGS in any run
    horizons = [
        h for h in horizons if any(total(capacities[(r, h)]).sum() > 0 for r in runs)
    ] or horizons
    max_gw = max(total(capacities[(r, h)]).max() for r in runs for h in horizons)
    max_gw = 0.0 if pd.isna(max_gw) else max_gw
    scale = MAX_MARKER_AREA / max_gw if max_gw > 0 else 0.0

    fig, axes = plt.subplots(
        len(runs),
        len(horizons),
        # At least as wide as the legend (four columns), also with one horizon
        figsize=(max(MAP_SIZE * len(horizons), MIN_WIDTH), MAP_SIZE * len(runs) + 1.4),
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

            df = capacities[(run, h)]
            # Totals of all regions, incl. those below MIN_SHARE
            totals = {
                kind: df[[f"{kind} existing", f"{kind} new"]].sum().sum()
                for kind in KINDS
            }

            sizes = total(df)
            # Largest regions first, so that smaller ones are drawn on top
            sizes = sizes[sizes >= MIN_SHARE * max_gw].sort_values(ascending=False)
            for z, (location, size) in enumerate(sizes.items(), start=2):
                shares = df.loc[location, SLICES] / size
                angles = 90 + 360 * np.concatenate([[0], shares.cumsum().to_numpy()])
                for (kind, shade), share, a, b in zip(
                    SLICE_KEYS, shares, angles[:-1], angles[1:]
                ):
                    if share <= 0:
                        continue
                    ax.scatter(
                        df.at[location, "x"],
                        df.at[location, "y"],
                        s=size * scale,
                        marker=wedge(a, b),
                        color=colors[kind][shade],
                        linewidth=0,
                        transform=ccrs.PlateCarree(),
                        zorder=z,
                    )
                # Outline of the whole pie
                ax.scatter(
                    df.at[location, "x"],
                    df.at[location, "y"],
                    s=size * scale,
                    marker="o",
                    facecolor="none",
                    edgecolor=SURFACE,
                    linewidth=0.5,
                    transform=ccrs.PlateCarree(),
                    zorder=z,
                )

            ax.text(
                0.02,
                0.02,
                "\n".join(
                    f"{label}: {totals[kind]:,.0f} {unit}"
                    for kind, (label, unit) in KINDS.items()
                ),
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

    # Legend: slice colors, then pie sizes (markersize is the diameter in points)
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

    when = {"existing": "earlier", "new": "new"}
    color_handles = [
        marker(colors[kind][shade], 80, f"{KINDS[kind][0]}, {when[shade]}")
        for kind, shade in SLICE_KEYS
    ]
    size_handles = [
        marker(TEXT_SECONDARY, v * scale, f"{v:g} GW (el + th)")
        for v in legend_values(max_gw)
    ]
    # Two rows: colors on top, sizes below. The legend fills column by column,
    # so interleave the rows and pad the shorter one with empty entries.
    ncol = max(len(color_handles), len(size_handles))
    blank = Line2D([], [], linestyle="", label=" ")
    rows = [
        color_handles + [blank] * (ncol - len(color_handles)),
        size_handles + [blank] * (ncol - len(size_handles)),
    ]
    fig.legend(
        handles=[h for column in zip(*rows) for h in column],
        loc="outside lower center",
        ncol=ncol,
        frameon=False,
        fontsize=8,
        labelcolor=TEXT_PRIMARY,
        # Room for the largest size circle (MAX_MARKER_AREA, ~30 pt across)
        handlelength=4,
        columnspacing=1.0,
        labelspacing=1.2,
    )
    fig.suptitle(
        "Enhanced geothermal: installed electric and district heat capacity per region",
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
