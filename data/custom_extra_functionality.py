# SPDX-FileCopyrightText: : 2023- The PyPSA-Eur Authors
#
# SPDX-License-Identifier: MIT

import xarray as xr


def custom_extra_functionality(n, snapshots, snakemake):
    """
    Add custom extra functionality constraints.

    Nuclear CHP: the electricity and heat links at each steam bus form one
    extraction-condensing turbine:

    - backpressure (hourly): heat output <= max_heat_share * reactor output;
    - electricity link capacity = reactor capacity (extendable links);
    - heat output capacity = max_heat_share * reactor capacity (extendable links).
    """

    nuclear_chp = snakemake.params.catf_nuclear_chp
    if not nuclear_chp.get("enabled", False):
        return

    max_heat_share = nuclear_chp["parameters"]["max_heat_share"]
    if not 0 < max_heat_share <= 1:
        raise ValueError(
            f"nuclear_chp max_heat_share must be in (0, 1], got {max_heat_share}."
        )

    elec = n.links.query('carrier == "nuclear electricity"')
    if elec.empty:
        return

    # Heat link of the same node and build year
    heat = n.links.loc[
        elec.index.str.replace("steam electricity link", "steam heat link")
    ]

    # c_v from the link efficiencies (eta_h = eta_e / c_v)
    eta_e = elec.efficiency.values
    c_v = eta_e / heat.efficiency.values
    # Total output may not exceed the steam used: P + Q <= F
    share_limit = ((1 - eta_e) / (1 - c_v)).min()
    if max_heat_share > share_limit:
        raise ValueError(
            f"nuclear_chp max_heat_share {max_heat_share} gives a total output above "
            f"the reactor thermal output; it must be at most {share_limit:.3f}."
        )
    # c_b such that c_b * Q <= P is equivalent to Q <= max_heat_share * F
    c_b = eta_e / max_heat_share - c_v

    p = n.model["Link-p"]
    # Link dimension: "Link", or "name" in PyPSA v1
    link_dim = next(d for d in p.dims if d != "snapshot")

    def per_link(values, index):
        # Align coefficients to the link dimension (not snapshot)
        return xr.DataArray(values, coords={link_dim: index}, dims=link_dim)

    # Backpressure: c_b * Q <= P, hourly, for extendable and fixed links.
    # No turbine capacity limit needed: the steam bus has no store, so steam
    # use equals reactor output.
    n.model.add_constraints(
        per_link(c_b * heat.efficiency.values, heat.index) * p.loc[:, heat.index]
        - per_link(eta_e, elec.index) * p.loc[:, elec.index]
        <= 0,
        name="nuclear_chp-backpressure",
    )

    # Electricity link capacity = reactor capacity (extendable links only;
    # fixed links already match). Keeps the cost-free link well defined.
    elec_ext = elec[elec.p_nom_extendable]
    if not elec_ext.empty:
        reactor_ext = elec_ext.index.str.replace(
            "steam electricity link", "nuclear steam link"
        )
        missing = reactor_ext.difference(n.links.index[n.links.p_nom_extendable])
        if not missing.empty:
            raise ValueError(
                f"nuclear_chp: no extendable reactor link for {list(missing)}."
            )

        p_nom = n.model["Link-p_nom"]
        n.model.add_constraints(
            p_nom.loc[elec_ext.index] - p_nom.loc[reactor_ext] == 0,
            name="nuclear_chp-elec_reactor_p_nom",
        )

        # Heat output capacity = n_m * electricity output capacity, so every CHP
        # reactor carries its heat extraction. n_m is the heat / electricity
        # output at full steam F: max_heat_share * F / (eta_e * F)
        heat_ext = heat[elec.p_nom_extendable.values]
        n_m = max_heat_share / elec_ext.efficiency.values
        n.model.add_constraints(
            n_m * elec_ext.efficiency.values * p_nom.loc[elec_ext.index]
            - heat_ext.efficiency.values * p_nom.loc[heat_ext.index]
            == 0,
            name="nuclear_chp-p_nom_ratio",
        )
