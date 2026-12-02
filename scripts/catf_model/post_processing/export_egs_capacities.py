# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: MIT
"""
Exports the enhanced geothermal (EGS) capacity of a solved network, per region
and per temperature band.

``capacities``: one row per region (the location of its ``<bus> geothermal heat
surface`` bus) with its coordinates and the output capacity of its ORC plant
(``electricity``, MW_el) and district heat connection (``district_heat``,
MW_th), i.e. ``p_nom_opt`` times efficiency. The ``*_new`` columns hold the
part built in this planning horizon (``build_year``), the rest was built in
earlier horizons. Used by ``plot_egs_expansion_map``.

``temperatures``: one row per region and supply-curve step, i.e. per EGS well
link ``<bus> enhanced geothermal <step>`` (summed over build years), with:

- ``temp_c``: mean reservoir temperature of the step (``temp_c_mean`` of the
  EGS potentials, set by ``build_egs_supply_curves``; empty for the default
  EGS data, which has no temperatures) and its ``band`` (``catf_model:
  post_processing: egs: temperature_bands``, ``unknown`` if empty),
- ``x`` / ``y``: coordinates of the region,
- ``potential``: well capacity built in earlier horizons plus what can still
  be built (``p_nom_max`` of the extendable link) in this horizon (MW_th),
- ``cost``: annualised cost of new wells in this horizon (``capital_cost`` of
  the extendable link, per year of operation; EUR/kW_th/a),
- ``wells`` / ``wells_new``: well capacity (MW_th), total and new in this horizon,
- ``heat``: heat delivered by the wells to the surface plant (MWh_th/a),
- ``electricity`` / ``district_heat``: ORC generation (MWh_el/a) and district
  heat supply (MWh_th/a) of the region, allocated to its steps by their share
  of ``heat``, as all steps of a region feed the same plant.

Well link ``<step>`` is the region's ``<step>``-th supply-curve step in the
order of the EGS potentials, as in ``add_enhanced_geothermal``. Used by
``plot_egs_temperature_bands``, ``plot_egs_supply_curve`` and
``plot_egs_temperature_map``.
"""

import logging

import numpy as np
import pandas as pd
import pypsa

from scripts._helpers import configure_logging, set_scenario_config

logger = logging.getLogger(__name__)

CARRIERS = {
    "geothermal organic rankine cycle": "electricity",
    "geothermal district heat": "district_heat",
}
# Well links of the supply-curve steps, with the build year suffix in myopic runs
WELL = r"^(?P<location>.+) enhanced geothermal (?P<step>\d+)(?:-\d{4})?$"
UNKNOWN_BAND = "unknown"


def egs_capacities(n: pypsa.Network, horizon: int) -> pd.DataFrame:
    """Returns the EGS output capacity per region, in total and new in the horizon."""
    columns = [c + s for c in CARRIERS.values() for s in ["", "_new"]]
    links = n.links[n.links.carrier.isin(CARRIERS)]
    if links.empty:  # EGS not enabled in this run
        return pd.DataFrame(
            columns=["x", "y", *columns], index=pd.Index([], name="location")
        )
    output = links.p_nom_opt * links.efficiency
    long = pd.DataFrame(
        {
            "location": n.buses.location.reindex(links.bus0).to_numpy(),
            "carrier": links.carrier.map(CARRIERS),
            "": output,
            "_new": output.where(links.build_year == int(horizon), 0.0),
        }
    )
    df = long.pivot_table(
        index="location", columns="carrier", values=["", "_new"], aggfunc="sum"
    )
    df.columns = [carrier + suffix for suffix, carrier in df.columns]
    df = df.reindex(columns=columns, fill_value=0.0).fillna(0.0)
    df.insert(0, "x", n.buses.x.reindex(df.index))
    df.insert(1, "y", n.buses.y.reindex(df.index))
    return df


def band_labels(edges: list[float]) -> list[str]:
    """Returns the labels of the temperature bands between the edges, coldest first."""
    if not edges:
        return ["all"]
    return (
        [f"<{edges[0]:g} °C"]
        + [f"{lo:g}–{hi:g} °C" for lo, hi in zip(edges[:-1], edges[1:])]
        + [f"≥{edges[-1]:g} °C"]
    )


def step_temperatures(path: str, horizon: int) -> pd.Series:
    """Returns the mean temperature per region and supply-curve step from the EGS potentials."""
    pot = pd.read_csv(path, index_col=0)
    if not {"bus", "temp_c_mean"} <= set(pot.columns):
        # Default EGS data: no regions or temperatures per step
        return pd.Series(
            dtype=float,
            index=pd.MultiIndex.from_tuples([], names=["location", "step"]),
            name="temp_c",
        )
    if "planning_horizon" in pot.columns:
        pot = pot[pot.planning_horizon == int(horizon)]
    # As add_enhanced_geothermal: steps of a region in the order of the file,
    # numbered after dropping those without potential
    pot = pot[pot.p_nom_max > 0]
    step = pot.groupby("bus").cumcount()
    return pd.Series(
        pot.temp_c_mean.to_numpy(),
        index=pd.MultiIndex.from_arrays([pot.bus, step], names=["location", "step"]),
        name="temp_c",
    )


def annual_output(n: pypsa.Network, links: pd.Index) -> pd.Series:
    """Returns the annual output of links at bus1, in MWh."""
    p1 = n.links_t.p1.reindex(columns=links, fill_value=0.0)
    return -p1.mul(n.snapshot_weightings.generators, axis=0).sum()


def egs_temperatures(
    n: pypsa.Network, horizon: int, temperatures: pd.Series, edges: list[float]
) -> pd.DataFrame:
    """Returns the EGS well capacity and supply per region and supply-curve step."""
    columns = [
        "x",
        "y",
        "temp_c",
        "band",
        "potential",
        "cost",
        "wells",
        "wells_new",
        "heat",
        "electricity",
        "district_heat",
    ]
    wells = n.links[n.links.carrier == "geothermal heat"]
    match = wells.index.to_series().str.extract(WELL).dropna()
    if match.empty:  # EGS not enabled in this run
        return pd.DataFrame(
            columns=columns,
            index=pd.MultiIndex.from_tuples([], names=["location", "step"]),
        ).astype({c: float for c in columns if c != "band"})
    wells = wells.loc[match.index]
    keys = [match.location, match.step.astype(int)]
    extendable = wells.p_nom_extendable
    # Annualised well cost of new build in this horizon, per year of operation
    nyears = n.snapshot_weightings.objective.sum() / 8760.0
    cost = wells.capital_cost.where(extendable).groupby(keys).max()
    cost = cost.fillna(wells.capital_cost.groupby(keys).mean())

    df = pd.DataFrame(
        {
            # Built in earlier horizons plus what can still be built
            "potential": wells.p_nom_opt.where(~extendable, wells.p_nom_max)
            .groupby(keys)
            .sum(),
            "cost": cost / nyears / 1e3,  # EUR/kW_th/a
            "wells": wells.p_nom_opt.groupby(keys).sum(),
            "wells_new": wells.p_nom_opt.where(wells.build_year == int(horizon), 0.0)
            .groupby(keys)
            .sum(),
            "heat": annual_output(n, wells.index).groupby(keys).sum(),
        }
    )
    df.index.names = ["location", "step"]

    # Region output allocated to its steps by their share of the heat
    location = df.index.get_level_values("location")
    share = df.heat / df.heat.groupby(level="location").transform("sum")
    share = share.fillna(0.0)
    for carrier, column in CARRIERS.items():
        links = n.links[n.links.carrier == carrier]
        output = annual_output(n, links.index).groupby(
            n.buses.location.reindex(links.bus0).to_numpy()
        ).sum()
        df[column] = share * output.reindex(location, fill_value=0.0).to_numpy()

    df["x"] = n.buses.x.reindex(location).to_numpy()
    df["y"] = n.buses.y.reindex(location).to_numpy()
    df["temp_c"] = temperatures.reindex(df.index)
    missing = df.index.difference(temperatures.index)
    if len(missing):
        logger.warning(
            f"{len(missing)} EGS well links have no supply-curve step in the EGS "
            f"potentials, e.g. {list(missing[:3])}; their band is '{UNKNOWN_BAND}'."
        )
    bins = [-np.inf, *edges, np.inf]
    df["band"] = (
        pd.cut(df.temp_c, bins, right=False, labels=band_labels(edges))
        .astype(object)
        .fillna(UNKNOWN_BAND)
    )
    return df[columns]


if __name__ == "__main__":
    if "snakemake" not in globals():
        from scripts._helpers import mock_snakemake

        snakemake = mock_snakemake(
            "export_egs_capacities",
            horizon=2050,
            run="high-geothermal",
            configfiles=[
                "config/catf_model/config.base.yaml",
                "config/catf_model/config.advanced.yaml",
            ],
        )

    configure_logging(snakemake)
    set_scenario_config(snakemake)

    n = pypsa.Network(snakemake.input.network)
    horizon = int(snakemake.wildcards.horizon)

    capacities = egs_capacities(n, horizon)
    capacities.round(
        {"x": 4, "y": 4} | {c: 1 for c in capacities.columns.difference(["x", "y"])}
    ).to_csv(snakemake.output.capacities)

    temperatures = egs_temperatures(
        n,
        horizon,
        step_temperatures(snakemake.input.potentials, horizon),
        snakemake.params.temperature_bands["edges"],
    )
    temperatures.round({"x": 4, "y": 4, "cost": 2}).round(
        {c: 1 for c in temperatures.columns.difference(["x", "y", "cost", "band"])}
    ).to_csv(snakemake.output.temperatures)

    by_band = temperatures.groupby("band")[
        ["wells", "heat", "electricity", "district_heat"]
    ].sum()
    by_band["wells"] /= 1e3  # GW_th
    by_band[["heat", "electricity", "district_heat"]] /= 1e6  # TWh
    logger.info(
        f"Exported the EGS capacity of {len(capacities)} regions to "
        f"{snakemake.output.capacities}"
    )
