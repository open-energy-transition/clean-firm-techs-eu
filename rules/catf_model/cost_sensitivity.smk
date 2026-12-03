# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: CC0-1.0


def cost_sensitivity_years(w):
    """Cost years used for the planning horizons of a run (see cost_year in rules/common.smk)."""
    cfg = get_config(w)
    return sorted({str(cfg["costs"]["year"] or h) for h in cfg["planning_horizons"]})


def cost_factors_with_sensitivity(w):
    """Base cost factors of a run, with the grid connection factor of each carrier multiplied by the sensitivity factor of its group (used in add_electricity_grid_connection)."""
    cfg = get_config(w)["catf_model"]
    factors = copy.deepcopy(cfg.get("cost_factors") or {})
    grid = factors.setdefault("distribution grid reinforcement", {})
    for group, factor in (cfg.get("cost_sensitivity") or {}).items():
        for carrier in cfg["cost_sensitivity_groups"][group].get("grid_connection", []):
            grid[carrier] = round(grid.get(carrier, 1.0) * factor, 6)
    return factors


rule build_cost_sensitivity:
    """Builds the CATF custom cost file of a run: baseline cost factors (e.g. solar +30%) followed by the per-group factors in catf_model.cost_sensitivity and the absolute values in catf_model.cost_overwrites."""
    input:
        costs=lambda w: [
            rules.retrieve_costs.output["costs"].format(horizon=year)
            for year in cost_sensitivity_years(w)
        ],
        default="data/custom_costs.csv",
    output:
        costs=resources("custom_costs.csv"),
        # Without cost_overwrites, for the planned power plants
        planned=resources("custom_costs_planned.csv"),
    log:
        # Named like the output, so that it is also excluded from shared resources
        logs("custom_costs.log"),
    threads: 1
    resources:
        mem_mb=1000,
    params:
        cost_years=cost_sensitivity_years,
        cost_factors=config_provider("catf_model", "cost_factors", default={}),
        groups=config_provider("catf_model", "cost_sensitivity_groups"),
        cost_sensitivity=config_provider("catf_model", "cost_sensitivity", default={}),
        cost_overwrites=config_provider("catf_model", "cost_overwrites", default={}),
        cost_overwrite_years=config_provider(
            "catf_model", "cost_overwrite_years", default=[]
        ),
    script:
        scripts("catf_model/build_cost_sensitivity.py")


rule process_cost_data_planned:
    """Processes the costs of planned power plants like process_cost_data, but from the custom cost file without catf_model.cost_overwrites, so that they keep the default costs. Only used by runs with cost overwrites."""
    input:
        network=resources("networks/simplified.nc"),
        costs=lambda w: rules.retrieve_costs.output["costs"].format(
            horizon=cost_year(w)
        ),
        custom_costs=[resources("custom_costs_planned.csv")],
    output:
        resources("costs_{horizon}_processed_planned.csv"),
    log:
        logs("build_cost_data_{horizon}_planned.log"),
    threads: 1
    resources:
        mem_mb=4000,
    params:
        costs=config_provider("costs"),
        max_hours=config_provider("electricity", "max_hours"),
        cost_year=cost_year,
        # Solar DC/AC parameters, as in process_cost_data (rules/build_electricity.smk)
        solar_dc_ac_ratio=config_provider(
            "renewable", "solar", "resource", "dc_ac_ratio"
        ),
        solar_ac_cost_share=config_provider("renewable", "solar", "ac_cost_share"),
        solar_hsat_dc_ac_ratio=config_provider(
            "renewable", "solar-hsat", "resource", "dc_ac_ratio"
        ),
        solar_hsat_ac_cost_share=config_provider(
            "renewable", "solar-hsat", "ac_cost_share"
        ),
        solar_rooftop_dc_ac_ratio=config_provider("sector", "solar_rooftop_dc_ac_ratio"),
        solar_rooftop_ac_cost_share=config_provider(
            "sector", "solar_rooftop_ac_cost_share"
        ),
    script:
        scripts("process_cost_data.py")
