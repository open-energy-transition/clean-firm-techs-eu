# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: MIT
"""
Exports the enhanced geothermal (EGS) capacity per region of a solved network.

Each row is one region (the location of its ``<bus> geothermal heat surface``
bus) with its coordinates and the output capacity of its ORC plant
(``electricity``, MW_el) and district heat connection (``district_heat``,
MW_th), i.e. ``p_nom_opt`` times efficiency. The ``*_new`` columns hold the
part built in this planning horizon (``build_year``), the rest was built in
earlier horizons. Used by ``plot_egs_expansion_map``.
"""

import logging

import pandas as pd
import pypsa

from scripts._helpers import configure_logging, set_scenario_config

logger = logging.getLogger(__name__)

CARRIERS = {
    "geothermal organic rankine cycle": "electricity",
    "geothermal district heat": "district_heat",
}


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

    capacities = egs_capacities(n, snakemake.wildcards.horizon)
    capacities.round(
        {"x": 4, "y": 4} | {c: 1 for c in capacities.columns.difference(["x", "y"])}
    ).to_csv(snakemake.output[0])

    logger.info(
        f"Exported the EGS capacity of {len(capacities)} regions to "
        f"{snakemake.output[0]}; total in GW:\n"
        f"{(capacities.drop(columns=['x', 'y']).sum() / 1e3).round(1)}"
    )
