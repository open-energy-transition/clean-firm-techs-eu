# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: MIT
"""
Exports the capacity factors (generator ``p_max_pu``) of selected renewable carriers of a solved network as CSV files.

The carriers are set in ``catf_model.post_processing.capacity_factors.carriers``.
Writes one wide CSV per carrier (e.g. ``solar.csv``, ``offwind-ac.csv``) with
snapshots as rows and nodes (bus ``location``, e.g. ``DE0 0``) as columns, so
all carriers share the node names. The values are the available output per unit of capacity before
curtailment. Generators of the same carrier and node built in different years
share one profile, so each node gets one column. Alongside the capacity
factors, ``carriers.csv`` lists each carrier with its file name, number of
nodes and a note (e.g. that ``solar`` also stands for ``solar rooftop``).
"""

import logging
from pathlib import Path

import pandas as pd
import pypsa

from scripts._helpers import configure_logging, set_scenario_config

logger = logging.getLogger(__name__)

DECIMALS = 4

# Tolerance for profiles of one carrier and node to count as identical
TOLERANCE = 1e-6

# Notes in carriers.csv
NOTES = {
    "solar": "solar rooftop is not exported: it has the same profile as solar",
}


def carrier_to_filename(carrier: str) -> str:
    """Converts a carrier name into a CSV file name without spaces."""
    return f"{carrier.replace(' ', '_')}.csv"


def node_profiles(
    p_max_pu: pd.DataFrame, nodes: pd.Series, build_year: pd.Series, carrier: str
) -> pd.DataFrame:
    """
    Returns one capacity factor profile per node, from the generators of one carrier.

    Generators of the same node (e.g. built in different years) share one
    profile; if they differ (e.g. several resource classes), the profile of the
    latest build year, i.e. of the current horizon, is kept and a warning is
    logged.
    """
    # Latest build year first, so that "first" picks the current horizon
    order = build_year.sort_values(ascending=False, kind="stable").index
    grouped = p_max_pu[order].T.groupby(nodes[order], sort=True)
    spread = (grouped.max() - grouped.min()).max(axis=1)
    differing = spread.index[spread > TOLERANCE]
    if not differing.empty:
        logger.warning(
            f"Carrier '{carrier}': generators of one node have different profiles at "
            f"{list(differing)}; exporting the generator of the latest build year."
        )
    return grouped.first().T


if __name__ == "__main__":
    if "snakemake" not in globals():
        from scripts._helpers import mock_snakemake

        snakemake = mock_snakemake("export_capacity_factors", horizon=2050)

    configure_logging(snakemake)
    set_scenario_config(snakemake)

    n = pypsa.Network(snakemake.input.network)

    output_dir = Path(snakemake.output.directory)
    output_dir.mkdir(parents=True, exist_ok=True)

    generators = n.generators
    locations = n.buses["location"] if "location" in n.buses else pd.Series(dtype=str)
    # Bus location (node), or the bus itself where no location is set
    nodes = generators.bus.map(locations).replace("", pd.NA).fillna(generators.bus)

    summary = []
    for carrier in snakemake.params.carriers:
        index = generators.index[generators.carrier == carrier]
        if index.empty:
            logger.warning(f"Carrier '{carrier}' has no generators, skipping.")
            continue

        p_max_pu = n.get_switchable_as_dense("Generator", "p_max_pu", inds=index)
        profiles = node_profiles(
            p_max_pu, nodes[index], generators.loc[index, "build_year"], carrier
        )

        filename = carrier_to_filename(carrier)
        profiles.round(DECIMALS).rename_axis(columns="node").to_csv(
            output_dir / filename
        )

        summary.append(
            {
                "carrier": carrier,
                "file": filename,
                "nodes": profiles.shape[1],
                "note": NOTES.get(carrier, ""),
            }
        )

    pd.DataFrame(summary, columns=["carrier", "file", "nodes", "note"]).to_csv(
        output_dir / "carriers.csv", index=False
    )

    logger.info(
        f"Exported capacity factors for {len(summary)} carriers to {output_dir}."
    )
