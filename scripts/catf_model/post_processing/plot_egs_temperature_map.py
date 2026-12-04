# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: MIT
"""
Plots maps of where enhanced geothermal (EGS) wells of each subsurface
temperature band are built in the runs with EGS (e.g. high-geothermal,
low-geothermal).

Reads the per-step CSVs written by ``export_egs_capacities`` for each run and
planning horizon. There is one map per run (rows) and planning horizon
(columns); horizons without EGS in any run are left out. Each region with EGS
gets one pie whose area is proportional to its built well capacity (GW_th),
split into slices by the temperature band of its supply-curve steps, coldest
first from the top. Pie sizes use the same scale in all maps, so that they can
be compared. The total well capacity and its capacity-weighted mean
temperature are written in the corner of each map.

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
from scripts.catf_model.post_processing.export_egs_capacities import (
    UNKNOWN_BAND,
    band_labels,
)
from scripts.catf_model.post_processing.plot_egs_expansion_map import (
    MAX_MARKER_AREA,
    MIN_SHARE,
    MIN_WIDTH,
    wedge,
)
from scripts.catf_model.post_processing.plot_transmission_expansion_map import (
    BORDER,
    LAND,
    MAP_SIZE,
    OTHER_COLOR,
    SURFACE,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    legend_values,
)

logger = logging.getLogger(__name__)


def read_wells(path: str) -> pd.DataFrame:
    """Returns the built well capacity (GW_th) per region and temperature band of a run and horizon, with the region's coordinates and mean temperature."""
    df = pd.read_csv(path)
    df["wells"] /= 1e3
    by_band = df.pivot_table(
        index="location", columns="band", values="wells", aggfunc="sum", fill_value=0.0
    )
    coords = df.groupby("location")[["x", "y"]].first()
    weighted = (df.temp_c * df.wells).groupby(df.location).sum()
    known = df.wells.where(df.temp_c.notna(), 0.0).groupby(df.location).sum()
    coords["temp_c"] = weighted / known.replace(0.0, np.nan)
    return by_band.join(coords)


def plot_maps(
    wells: dict,
    runs: list[str],
    horizons: list,
    bands: list[str],
    colors: dict,
    regions: gpd.GeoDataFrame,
    projection: ccrs.Projection,
    boundaries: list,
) -> plt.Figure:
    """Plots one map per run and horizon of the built well capacity per region and temperature band."""

    def total(df: pd.DataFrame) -> pd.Series:
        return df.reindex(columns=bands, fill_value=0.0).sum(axis=1)

    horizons = [
        h for h in horizons if any(total(wells[(r, h)]).sum() > 0 for r in runs)
    ] or horizons
    max_gw = max(total(wells[(r, h)]).max() for r in runs for h in horizons)
    max_gw = 0.0 if pd.isna(max_gw) else max_gw
    scale = MAX_MARKER_AREA / max_gw if max_gw > 0 else 0.0

    fig, axes = plt.subplots(
        len(runs),
        len(horizons),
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

            df = wells[(run, h)]
            values = df.reindex(columns=bands, fill_value=0.0)
            sizes = total(df)
            # Totals of all regions, incl. those below MIN_SHARE
            gw = sizes.sum()
            known = sizes[df.temp_c.notna()]
            mean_temp = (df.temp_c * sizes).sum() / known.sum() if known.sum() else np.nan

            # Largest regions first, so that smaller ones are drawn on top
            sizes = sizes[sizes >= MIN_SHARE * max_gw].sort_values(ascending=False)
            for z, (location, size) in enumerate(sizes.items(), start=2):
                shares = values.loc[location] / size
                angles = 90 + 360 * np.concatenate([[0], shares.cumsum().to_numpy()])
                xy = (df.at[location, "x"], df.at[location, "y"])
                for band, share, a, b in zip(bands, shares, angles[:-1], angles[1:]):
                    if share <= 0:
                        continue
                    ax.scatter(
                        *xy,
                        s=size * scale,
                        marker=wedge(a, b),
                        color=colors[band],
                        linewidth=0,
                        transform=ccrs.PlateCarree(),
                        zorder=z,
                    )
                # Outline of the whole pie
                ax.scatter(
                    *xy,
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
                f"Wells: {gw:,.0f} GW$_{{th}}$"
                + ("" if np.isnan(mean_temp) else f"\nMean temperature: {mean_temp:.0f} °C"),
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

    # Legend: band colors on top, pie sizes below (markersize is the diameter in points)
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

    color_handles = [marker(colors[b], 80, b) for b in bands]
    sizes = legend_values(max_gw)
    size_handles = [
        marker(TEXT_SECONDARY, v * scale, f"{v:g} GW$_{{th}}$") for v in sizes
    ]
    # Rows as tall as the largest size circle (its diameter in points), so that
    # the layout keeps room for it below the maps
    fontsize = 8
    max_diameter = np.sqrt(max(sizes, default=0.0) * scale)
    handleheight = max(0.7, 1.15 * max_diameter / fontsize)
    # The legend fills column by column, so interleave the rows and pad the
    # shorter one with empty entries
    ncol = max(len(color_handles), len(size_handles))
    blank = Line2D([], [], linestyle="", label=" ")
    rows = [
        color_handles + [blank] * (ncol - len(color_handles)),
        size_handles + [blank] * (ncol - len(size_handles)),
    ]
    fig.legend(
        handles=[h for column in zip(*rows) for h in column],
        title="Geothermal subsurface temperature",
        title_fontsize=8,
        loc="outside lower center",
        ncol=ncol,
        frameon=False,
        fontsize=fontsize,
        labelcolor=TEXT_PRIMARY,
        # Room for the largest size circle, across and in height
        handlelength=max(4.0, handleheight),
        handleheight=handleheight,
        columnspacing=1.0,
        labelspacing=0.4,
    )
    fig.suptitle(
        "Enhanced geothermal: built well capacity per region by subsurface temperature",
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
            "plot_egs_temperature_map",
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
    wells = {
        key: read_wells(path) for key, path in zip(keys, snakemake.input.temperatures)
    }

    # Bands coldest first, with "unknown" (no temperature in the data) last
    bands = band_labels(config_bands["edges"])
    colors = dict(zip(bands, config_bands["colors"])) | {UNKNOWN_BAND: OTHER_COLOR}
    present = set().union(*(df.columns for df in wells.values()))
    bands = [b for b in [*bands, UNKNOWN_BAND] if b in present]

    plotting = snakemake.params.plotting
    projection_kwargs = dict(plotting.get("projection", {"name": "EqualEarth"}))
    projection = getattr(ccrs, projection_kwargs.pop("name"))(**projection_kwargs)
    regions = gpd.read_file(snakemake.input.regions).to_crs(4326)
    boundaries = plotting["map"]["boundaries"]
    if boundaries is None:
        boundaries = list(regions.total_bounds[[0, 2, 1, 3]] + [-1, 1, -1, 1])

    fig = plot_maps(
        wells, runs, horizons, bands, colors, regions, projection, boundaries
    )
    fig.savefig(snakemake.output[0], dpi=200)
    plt.close(fig)

    logger.info(
        f"Plotted maps of the EGS wells per temperature band of {runs} to "
        f"{snakemake.output[0]}."
    )
