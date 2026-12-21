# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: MIT


CATF_RUNS = (
    config["run"]["name"]
    if isinstance(config["run"]["name"], list)
    else [config["run"]["name"]]
)
# One subfolder per scenario set, as sets share a prefix (and runs)
CATF_COMPARISON = (
    "results/"
    + (config["run"]["prefix"] + "/" if config["run"].get("prefix") else "")
    + "comparison_plots/"
    + config["catf_model"]["post_processing"]["comparison"]
    + "/"
)


rule export_marginal_prices:
    """Exports the marginal prices of the configured bus carriers as one CSV per carrier."""
    input:
        network=RESULTS + "networks/solved_{horizon}.nc",
    output:
        directory=directory(RESULTS + "csvs/marginal_prices/{horizon}"),
        snapshot_weightings=RESULTS + "csvs/snapshot_weightings/{horizon}.csv",
    log:
        RESULTS + "logs/export_marginal_prices_{horizon}.log",
    benchmark:
        (RESULTS + "benchmarks/export_marginal_prices_{horizon}")
    threads: 1
    resources:
        mem_mb=4000,
    params:
        carriers=config_provider(
            "catf_model",
            "post_processing",
            "marginal_prices",
            "carriers",
        ),
    script:
        scripts("catf_model/post_processing/export_marginal_prices.py")


rule export_all_marginal_prices:
    """Collects the marginal price CSVs for all runs and planning horizons."""
    input:
        expand(
            [
                RESULTS + "csvs/marginal_prices/{horizon}",
                RESULTS + "csvs/snapshot_weightings/{horizon}.csv",
            ],
            run=config["run"]["name"],
            horizon=(
                config["planning_horizons"][-1]
                if config["foresight"] == "perfect"
                else config["planning_horizons"]
            ),
        ),


rule export_capacity_factors:
    """Exports the capacity factors (p_max_pu) of the configured renewable carriers as one CSV per carrier, by node."""
    input:
        network=RESULTS + "networks/solved_{horizon}.nc",
    output:
        directory=directory(RESULTS + "csvs/capacity_factors/{horizon}"),
    log:
        RESULTS + "logs/export_capacity_factors_{horizon}.log",
    benchmark:
        (RESULTS + "benchmarks/export_capacity_factors_{horizon}")
    threads: 1
    resources:
        mem_mb=4000,
    params:
        carriers=config_provider(
            "catf_model",
            "post_processing",
            "capacity_factors",
            "carriers",
        ),
    script:
        scripts("catf_model/post_processing/export_capacity_factors.py")


rule export_all_capacity_factors:
    """Collects the capacity factor CSVs for all runs and planning horizons."""
    input:
        expand(
            RESULTS + "csvs/capacity_factors/{horizon}",
            run=config["run"]["name"],
            horizon=(
                config["planning_horizons"][-1]
                if config["foresight"] == "perfect"
                else config["planning_horizons"]
            ),
        ),


rule export_co2_emissions:
    """Exports CO2 emissions of all planning horizons, absolute and relative to 1990, and their breakdown by technology."""
    input:
        networks=expand(
            RESULTS + "networks/solved_{horizon}.nc",
            horizon=config["planning_horizons"],
            allow_missing=True,
        ),
        co2_totals=resources("co2_totals.csv"),
    output:
        summary=RESULTS + "csvs/co2_emissions/summary.csv",
        by_technology=RESULTS + "csvs/co2_emissions/by_technology.csv",
    log:
        RESULTS + "logs/export_co2_emissions.log",
    benchmark:
        RESULTS + "benchmarks/export_co2_emissions"
    threads: 1
    resources:
        mem_mb=8000,
    params:
        countries=config_provider("countries"),
        sector=config_provider("sector"),
        co2_budget=config_provider("co2_budget"),
        foresight=config_provider("foresight"),
        planning_horizons=config_provider("planning_horizons"),
        # Biogenic credit settings of the CO2 balance plot
        co2_report=config_provider(
            "catf_model",
            "post_processing",
            "energy_balances",
            "report",
            "carriers",
            "CO2",
            default={},
        ),
    script:
        scripts("catf_model/post_processing/export_co2_emissions.py")


rule export_all_co2_emissions:
    """Collects the CO2 emission CSVs for all runs."""
    input:
        expand(
            RESULTS + "csvs/co2_emissions/summary.csv",
            run=config["run"]["name"],
        ),


rule plot_co2_emissions:
    """Plots the net CO2 emissions relative to 1990 of all runs against the CO2 cap."""
    input:
        # Ordered by run, as the script expects
        summaries=expand(
            RESULTS + "csvs/co2_emissions/summary.csv",
            run=CATF_RUNS,
        ),
    output:
        plot=CATF_COMPARISON + "plots/co2_emissions_comparison.png",
    log:
        CATF_COMPARISON + "logs/plot_co2_emissions.log",
    threads: 1
    resources:
        mem_mb=2000,
    params:
        runs=CATF_RUNS,
    script:
        scripts("catf_model/post_processing/plot_co2_emissions.py")


rule export_statistics:
    """Exports the costs, capacities, generation and demand of a solved network for a given planning horizon."""
    input:
        network=RESULTS + "networks/solved_{horizon}.nc",
    output:
        costs=RESULTS + "csvs/statistics/summary_costs_{horizon}.csv",
        capacities=RESULTS + "csvs/statistics/optimal_capacities_{horizon}.csv",
        generation=RESULTS + "csvs/statistics/generation_{horizon}.csv",
        demand=RESULTS + "csvs/statistics/demand_{horizon}.csv",
    log:
        RESULTS + "logs/export_statistics_{horizon}.log",
    benchmark:
        RESULTS + "benchmarks/export_statistics_{horizon}"
    threads: 1
    resources:
        mem_mb=4000,
    params:
        statistics=config_provider("catf_model", "post_processing", "statistics"),
        advanced_carriers=config_provider(
            "catf_model", "post_processing", "advanced_carriers", default=[]
        ),
        horizons=config_provider("planning_horizons"),
    script:
        scripts("catf_model/post_processing/export_statistics.py")


rule export_all_statistics:
    """Collects the statistics CSVs for all runs and planning horizons."""
    input:
        expand(
            RESULTS + "csvs/statistics/summary_costs_{horizon}.csv",
            run=CATF_RUNS,
            horizon=config["planning_horizons"],
        ),


rule export_statistics_summary:
    """Summarises the installed capacity, generation, demand and system costs across all runs from the per-run statistics CSVs."""
    input:
        # Ordered by run, then horizon, as the script expects
        capacities=expand(
            RESULTS + "csvs/statistics/optimal_capacities_{horizon}.csv",
            run=CATF_RUNS,
            horizon=config["planning_horizons"],
        ),
        generation=expand(
            RESULTS + "csvs/statistics/generation_{horizon}.csv",
            run=CATF_RUNS,
            horizon=config["planning_horizons"],
        ),
        demand=expand(
            RESULTS + "csvs/statistics/demand_{horizon}.csv",
            run=CATF_RUNS,
            horizon=config["planning_horizons"],
        ),
        costs=expand(
            RESULTS + "csvs/statistics/summary_costs_{horizon}.csv",
            run=CATF_RUNS,
            horizon=config["planning_horizons"],
        ),
    output:
        csv=CATF_COMPARISON + "statistics_summary.csv",
        system_costs=CATF_COMPARISON + "system_costs.csv",
    log:
        CATF_COMPARISON + "logs/export_statistics_summary.log",
    benchmark:
        CATF_COMPARISON + "benchmarks/export_statistics_summary"
    threads: 1
    resources:
        mem_mb=8000,
    params:
        runs=CATF_RUNS,
        planning_horizons=config["planning_horizons"],
        statistics=config_provider("catf_model", "post_processing", "statistics"),
        sectors=config_provider("catf_model", "post_processing", "sectors"),
    script:
        scripts("catf_model/post_processing/export_statistics_summary.py")


rule plot_statistics:
    """Plots the installed capacity and generation per carrier, the demand by sector, the capex and opex per cost category and the system costs across all runs and planning horizons."""
    input:
        statistics_summary=rules.export_statistics_summary.output.csv,
    output:
        capacities=CATF_COMPARISON + "plots/capacities_by_carrier.png",
        generation=CATF_COMPARISON + "plots/generation_by_carrier.png",
        demand=CATF_COMPARISON + "plots/demand_by_sector.png",
        capex=CATF_COMPARISON + "plots/capex_by_category.png",
        opex=CATF_COMPARISON + "plots/opex_by_category.png",
        costs=CATF_COMPARISON + "plots/system_costs.png",
    log:
        CATF_COMPARISON + "logs/plot_statistics.log",
    threads: 1
    resources:
        mem_mb=8000,
    params:
        statistics=config_provider("catf_model", "post_processing", "statistics"),
        sectors=config_provider("catf_model", "post_processing", "sectors"),
        colors=config_provider("catf_model", "post_processing", "colors"),
    script:
        scripts("catf_model/post_processing/plot_statistics.py")


rule export_energy_balances:
    """Exports the annual energy balance per technology and bus carrier as a long-format CSV."""
    input:
        network=RESULTS + "networks/solved_{horizon}.nc",
    output:
        RESULTS + "csvs/energy_balances/{horizon}.csv",
    log:
        RESULTS + "logs/export_energy_balances_{horizon}.log",
    benchmark:
        (RESULTS + "benchmarks/export_energy_balances_{horizon}")
    threads: 1
    resources:
        mem_mb=4000,
    params:
        advanced_carriers=config_provider(
            "catf_model", "post_processing", "advanced_carriers", default=[]
        ),
        horizons=config_provider("planning_horizons"),
    script:
        scripts("catf_model/post_processing/export_energy_balances.py")


rule export_all_energy_balances:
    """Collects the energy balance CSVs for all runs and planning horizons."""
    input:
        expand(
            RESULTS + "csvs/energy_balances/{horizon}.csv",
            run=CATF_RUNS,
            horizon=(
                config["planning_horizons"][-1]
                if config["foresight"] == "perfect"
                else config["planning_horizons"]
            ),
        ),


rule plot_energy_balances_developer:
    """Plots the annual energy balance per bus carrier and technology for developers."""
    input:
        balance=RESULTS + "csvs/energy_balances/{horizon}.csv",
    output:
        RESULTS + "plots/energy_balances/developer_{horizon}.png",
    log:
        RESULTS + "logs/plot_energy_balances_developer_{horizon}.log",
    benchmark:
        (RESULTS + "benchmarks/plot_energy_balances_developer_{horizon}")
    threads: 1
    resources:
        mem_mb=2000,
    params:
        carriers=config_provider(
            "catf_model",
            "post_processing",
            "energy_balances",
            "developer",
            "carriers",
        ),
    script:
        scripts("catf_model/post_processing/plot_energy_balances_developer.py")


rule plot_all_energy_balances_developer:
    """Collects the developer energy balance plots for all runs and planning horizons."""
    input:
        expand(
            RESULTS + "plots/energy_balances/developer_{horizon}.png",
            run=CATF_RUNS,
            horizon=(
                config["planning_horizons"][-1]
                if config["foresight"] == "perfect"
                else config["planning_horizons"]
            ),
        ),


rule plot_energy_balances:
    """Plots the energy balances of all runs and planning horizons per reporting carrier."""
    input:
        # Ordered by run, then horizon, as the script expects
        balances=expand(
            RESULTS + "csvs/energy_balances/{horizon}.csv",
            run=CATF_RUNS,
            horizon=config["planning_horizons"],
        ),
    output:
        plots=expand(
            CATF_COMPARISON + "plots/energy_balance_{carrier}.png",
            carrier=[
                c.lower().replace(" ", "_")
                for c in config["catf_model"]["post_processing"]["energy_balances"][
                    "report"
                ]["carriers"]
            ],
        ),
        csv=CATF_COMPARISON + "energy_balances_summary.csv",
    log:
        CATF_COMPARISON + "logs/plot_energy_balances.log",
    benchmark:
        CATF_COMPARISON + "benchmarks/plot_energy_balances"
    threads: 1
    resources:
        mem_mb=2000,
    params:
        runs=CATF_RUNS,
        planning_horizons=config["planning_horizons"],
        report=config_provider(
            "catf_model",
            "post_processing",
            "energy_balances",
            "report",
        ),
    script:
        scripts("catf_model/post_processing/plot_energy_balances.py")


rule export_dispatch:
    """Exports the electricity balance per carrier and snapshot."""
    input:
        network=RESULTS + "networks/solved_{horizon}.nc",
    output:
        dispatch=RESULTS + "csvs/dispatch/{horizon}.csv",
    log:
        RESULTS + "logs/export_dispatch_{horizon}.log",
    benchmark:
        (RESULTS + "benchmarks/export_dispatch_{horizon}")
    threads: 1
    resources:
        mem_mb=4000,
    params:
        advanced_carriers=config_provider(
            "catf_model", "post_processing", "advanced_carriers", default=[]
        ),
        horizons=config_provider("planning_horizons"),
    script:
        scripts("catf_model/post_processing/export_dispatch.py")


rule plot_dispatch:
    """Plots the electricity dispatch per technology group in representative weeks."""
    input:
        dispatch=RESULTS + "csvs/dispatch/{horizon}.csv",
        snapshot_weightings=RESULTS + "csvs/snapshot_weightings/{horizon}.csv",
    output:
        RESULTS + "plots/dispatch/{horizon}.png",
    log:
        RESULTS + "logs/plot_dispatch_{horizon}.log",
    benchmark:
        (RESULTS + "benchmarks/plot_dispatch_{horizon}")
    threads: 1
    resources:
        mem_mb=2000,
    params:
        dispatch=config_provider("catf_model", "post_processing", "dispatch"),
        groups=config_provider(
            "catf_model", "post_processing", "energy_balances", "report", "groups"
        ),
    script:
        scripts("catf_model/post_processing/plot_dispatch.py")


rule plot_all_dispatch:
    """Collects the dispatch plots for all runs and planning horizons."""
    input:
        expand(
            RESULTS + "plots/dispatch/{horizon}.png",
            run=CATF_RUNS,
            horizon=config["planning_horizons"],
        ),


def _nuclear_chp_enabled(overrides):
    return overrides.get("catf_model", {}).get("nuclear_chp", {}).get("enabled")


# Runs with nuclear CHP (catf_model.nuclear_chp.enabled in the config or scenario)
CATF_NUCLEAR_CHP_RUNS = [
    r
    for r in CATF_RUNS
    if _nuclear_chp_enabled(scenarios.get(r, {}))
    or (
        _nuclear_chp_enabled(scenarios.get(r, {})) is None
        and _nuclear_chp_enabled(config)
    )
]


rule export_nuclear_chp:
    """Exports the nuclear CHP steam, electricity and heat output and capacities per node."""
    input:
        network=RESULTS + "networks/solved_{horizon}.nc",
    output:
        RESULTS + "csvs/nuclear_chp/{horizon}.csv",
    log:
        RESULTS + "logs/export_nuclear_chp_{horizon}.log",
    benchmark:
        (RESULTS + "benchmarks/export_nuclear_chp_{horizon}")
    threads: 1
    resources:
        mem_mb=4000,
    script:
        scripts("catf_model/post_processing/export_nuclear_chp.py")


rule plot_nuclear_chp:
    """Plots the nuclear CHP electricity and heat output per node of one run, one panel per planning horizon."""
    input:
        # Ordered by horizon, as the script expects
        expand(
            RESULTS + "csvs/nuclear_chp/{horizon}.csv",
            horizon=config["planning_horizons"],
            allow_missing=True,
        ),
    output:
        RESULTS + "plots/nuclear_chp_per_node.png",
    log:
        RESULTS + "logs/plot_nuclear_chp.log",
    threads: 1
    resources:
        mem_mb=2000,
    params:
        planning_horizons=config["planning_horizons"],
    script:
        scripts("catf_model/post_processing/plot_nuclear_chp.py")


rule plot_all_nuclear_chp:
    """Collects the nuclear CHP plots of all runs with nuclear CHP."""
    input:
        expand(RESULTS + "plots/nuclear_chp_per_node.png", run=CATF_NUCLEAR_CHP_RUNS),


rule export_transmission:
    """Exports the existing and optimal capacity of each AC line and DC link of a solved network."""
    input:
        network=RESULTS + "networks/solved_{horizon}.nc",
    output:
        RESULTS + "csvs/transmission/{horizon}.csv",
    log:
        RESULTS + "logs/export_transmission_{horizon}.log",
    benchmark:
        (RESULTS + "benchmarks/export_transmission_{horizon}")
    threads: 1
    resources:
        mem_mb=4000,
    script:
        scripts("catf_model/post_processing/export_transmission.py")


CATF_TRANSMISSION = config["catf_model"]["post_processing"]["transmission"]
# Reference run first, as the script expects
CATF_TRANSMISSION_RUNS = [CATF_TRANSMISSION["reference"], *CATF_TRANSMISSION["runs"]]


rule plot_transmission_expansion:
    """Plots the transmission volume of the runs (e.g. transmission-optimal-expansion, transmission-volume-1.25) and its change compared to the reference run (e.g. baseline)."""
    input:
        # Ordered by run, then horizon, as the script expects
        capacities=expand(
            RESULTS + "csvs/transmission/{horizon}.csv",
            run=CATF_TRANSMISSION_RUNS,
            horizon=config["planning_horizons"],
        ),
    output:
        plot=CATF_COMPARISON + "plots/transmission_expansion.png",
        csv=CATF_COMPARISON + "transmission_expansion.csv",
    log:
        CATF_COMPARISON + "logs/plot_transmission_expansion.log",
    threads: 1
    resources:
        mem_mb=2000,
    params:
        runs=CATF_TRANSMISSION_RUNS,
        planning_horizons=config["planning_horizons"],
        colors=CATF_TRANSMISSION["colors"],
    script:
        scripts("catf_model/post_processing/plot_transmission_expansion.py")


rule plot_transmission_expansion_map:
    """Plots maps of the transmission capacity of the runs (e.g. transmission-optimal-expansion, transmission-volume-1.25) compared to the reference run (e.g. baseline), per planning horizon."""
    input:
        # Ordered by run, then horizon, as the script expects
        capacities=rules.plot_transmission_expansion.input.capacities,
        regions=resources("onshore_regions.geojson"),
    output:
        CATF_COMPARISON + "plots/transmission_expansion_map.png",
    log:
        CATF_COMPARISON + "logs/plot_transmission_expansion_map.log",
    threads: 1
    resources:
        mem_mb=4000,
    params:
        runs=CATF_TRANSMISSION_RUNS,
        planning_horizons=config["planning_horizons"],
        colors=CATF_TRANSMISSION["colors"],
        plotting=config_provider("plotting"),
    script:
        scripts("catf_model/post_processing/plot_transmission_expansion_map.py")


CATF_EGS = config["catf_model"]["post_processing"]["egs"]


rule export_egs_capacities:
    """Exports the enhanced geothermal (EGS) electric and district heat capacity per region, and the well capacity and supply per region and temperature band, of a solved network (runs with EGS only)."""
    input:
        network=RESULTS + "networks/solved_{horizon}.nc",
        # Mean temperature per supply-curve step
        potentials=resources("egs_potentials.csv"),
    output:
        capacities=RESULTS + "csvs/egs_capacities/{horizon}.csv",
        temperatures=RESULTS + "csvs/egs_capacities/temperatures_{horizon}.csv",
    log:
        RESULTS + "logs/export_egs_capacities_{horizon}.log",
    benchmark:
        (RESULTS + "benchmarks/export_egs_capacities_{horizon}")
    threads: 1
    resources:
        mem_mb=4000,
    params:
        temperature_bands=CATF_EGS["temperature_bands"],
    script:
        scripts("catf_model/post_processing/export_egs_capacities.py")


rule plot_egs_expansion_map:
    """Plots maps of the EGS capacity per region of the runs with EGS (e.g. high-geothermal, low-geothermal), per planning horizon."""
    input:
        # Ordered by run, then horizon, as the script expects
        capacities=expand(
            RESULTS + "csvs/egs_capacities/{horizon}.csv",
            run=CATF_EGS["runs"],
            horizon=config["planning_horizons"],
        ),
        regions=resources("onshore_regions.geojson"),
    output:
        CATF_COMPARISON + "plots/egs_expansion_map.png",
    log:
        CATF_COMPARISON + "logs/plot_egs_expansion_map.log",
    threads: 1
    resources:
        mem_mb=4000,
    params:
        runs=CATF_EGS["runs"],
        planning_horizons=config["planning_horizons"],
        colors=CATF_EGS["colors"],
        plotting=config_provider("plotting"),
    script:
        scripts("catf_model/post_processing/plot_egs_expansion_map.py")


rule plot_egs_temperature_bands:
    """Plots the EGS electricity and district heat supply of the runs with EGS per reservoir temperature band, per planning horizon."""
    input:
        # Ordered by run, then horizon, as the script expects
        temperatures=expand(
            RESULTS + "csvs/egs_capacities/temperatures_{horizon}.csv",
            run=CATF_EGS["runs"],
            horizon=config["planning_horizons"],
        ),
    output:
        plot=CATF_COMPARISON + "plots/egs_temperature_bands.png",
        csv=CATF_COMPARISON + "egs_temperature_bands.csv",
    log:
        CATF_COMPARISON + "logs/plot_egs_temperature_bands.log",
    threads: 1
    resources:
        mem_mb=2000,
    params:
        runs=CATF_EGS["runs"],
        planning_horizons=config["planning_horizons"],
        temperature_bands=CATF_EGS["temperature_bands"],
    script:
        scripts("catf_model/post_processing/plot_egs_temperature_bands.py")


rule plot_egs_supply_curve:
    """Plots the EGS supply curve of the runs with EGS, coloured by subsurface temperature, with the part built, per planning horizon."""
    input:
        temperatures=rules.plot_egs_temperature_bands.input.temperatures,
    output:
        CATF_COMPARISON + "plots/egs_supply_curve.png",
    log:
        CATF_COMPARISON + "logs/plot_egs_supply_curve.log",
    threads: 1
    resources:
        mem_mb=2000,
    params:
        runs=CATF_EGS["runs"],
        planning_horizons=config["planning_horizons"],
        temperature_bands=CATF_EGS["temperature_bands"],
    script:
        scripts("catf_model/post_processing/plot_egs_supply_curve.py")


rule plot_egs_temperature_map:
    """Plots maps of the built EGS well capacity per region of the runs with EGS, split by subsurface temperature band, per planning horizon."""
    input:
        temperatures=rules.plot_egs_temperature_bands.input.temperatures,
        regions=resources("onshore_regions.geojson"),
    output:
        CATF_COMPARISON + "plots/egs_temperature_map.png",
    log:
        CATF_COMPARISON + "logs/plot_egs_temperature_map.log",
    threads: 1
    resources:
        mem_mb=4000,
    params:
        runs=CATF_EGS["runs"],
        planning_horizons=config["planning_horizons"],
        temperature_bands=CATF_EGS["temperature_bands"],
        plotting=config_provider("plotting"),
    script:
        scripts("catf_model/post_processing/plot_egs_temperature_map.py")


rule plot_sensitivity:
    """Plots the change in system costs, Capex, Opex and CO2 emissions of the low and high runs against a reference run per planning horizon."""
    input:
        costs=rules.export_statistics_summary.output.system_costs,
        # Ordered by run, as the script expects
        co2=expand(RESULTS + "csvs/co2_emissions/summary.csv", run=CATF_RUNS),
    output:
        total_costs=CATF_COMPARISON + "plots/sensitivity_total_costs.png",
        capex=CATF_COMPARISON + "plots/sensitivity_capex.png",
        opex=CATF_COMPARISON + "plots/sensitivity_opex.png",
        co2_emissions=CATF_COMPARISON + "plots/sensitivity_co2_emissions.png",
        csv=CATF_COMPARISON + "sensitivity.csv",
    log:
        CATF_COMPARISON + "logs/plot_sensitivity.log",
    threads: 1
    resources:
        mem_mb=2000,
    params:
        runs=CATF_RUNS,
        sensitivity=config_provider("catf_model", "post_processing", "sensitivity"),
    script:
        scripts("catf_model/post_processing/plot_sensitivity.py")


CATF_MIX_CHANGE = config["catf_model"]["post_processing"]["mix_change"]


rule plot_mix_change:
    """Plots the electricity and heat supply mix of the reference run (e.g. baseline) and its change in the runs (e.g. the advanced-technology runs)."""
    input:
        summary=rules.plot_energy_balances.output.csv,
    output:
        plots=expand(
            CATF_COMPARISON + "plots/mix_change_{carrier}.png",
            carrier=[c.lower().replace(" ", "_") for c in CATF_MIX_CHANGE["carriers"]],
        ),
        csv=CATF_COMPARISON + "mix_change.csv",
    log:
        CATF_COMPARISON + "logs/plot_mix_change.log",
    threads: 1
    resources:
        mem_mb=2000,
    params:
        mix_change=CATF_MIX_CHANGE,
        groups=config_provider(
            "catf_model", "post_processing", "energy_balances", "report", "groups"
        ),
    script:
        scripts("catf_model/post_processing/plot_mix_change.py")


rule plot_capacity_change:
    """Plots the electricity and heat capacity mix of the reference run (e.g. baseline) and its change in the runs (e.g. the advanced-technology runs)."""
    input:
        summary=rules.export_statistics_summary.output.csv,
    output:
        plots=expand(
            CATF_COMPARISON + "plots/capacity_change_{carrier}.png",
            carrier=[c.lower().replace(" ", "_") for c in CATF_MIX_CHANGE["carriers"]],
        ),
        csv=CATF_COMPARISON + "capacity_change.csv",
    log:
        CATF_COMPARISON + "logs/plot_capacity_change.log",
    threads: 1
    resources:
        mem_mb=2000,
    params:
        mix_change=CATF_MIX_CHANGE,
        statistics=config_provider("catf_model", "post_processing", "statistics"),
        colors=config_provider("catf_model", "post_processing", "colors"),
    script:
        scripts("catf_model/post_processing/plot_capacity_change.py")


CATF_CARBON_CAPTURE = config["catf_model"]["post_processing"]["carbon_capture"]
CATF_CARBON_CAPTURE_RUNS = [
    CATF_CARBON_CAPTURE["reference"],
    *[
        run
        for figure in CATF_CARBON_CAPTURE["figures"].values()
        for group in figure["groups"].values()
        for run in group.values()
    ],
]


rule plot_carbon_capture:
    """Plots where CO2 is captured (cement and processes, industrial heat, gas supply, hydrogen) in the runs with carbon capture compared with the reference run, per figure and planning horizon."""
    input:
        # Ordered by run, then horizon, as the script expects
        balances=expand(
            RESULTS + "csvs/energy_balances/{horizon}.csv",
            run=CATF_CARBON_CAPTURE_RUNS,
            horizon=CATF_CARBON_CAPTURE["horizons"],
        ),
    output:
        # Ordered by figure, then horizon, as the script expects
        plots=expand(
            CATF_COMPARISON + "plots/carbon_capture_{figure}_{horizon}.png",
            figure=list(CATF_CARBON_CAPTURE["figures"]),
            horizon=CATF_CARBON_CAPTURE["horizons"],
        ),
        csv=CATF_COMPARISON + "carbon_capture.csv",
    log:
        CATF_COMPARISON + "logs/plot_carbon_capture.log",
    threads: 1
    resources:
        mem_mb=2000,
    params:
        runs=CATF_CARBON_CAPTURE_RUNS,
        carbon_capture=CATF_CARBON_CAPTURE,
        sequestration_potential=config_provider("sector", "co2_sequestration_potential"),
    script:
        scripts("catf_model/post_processing/plot_carbon_capture.py")


rule catf_post_processing:
    """Collects all CATF post-processing outputs."""
    input:
        # Only for scenario sets with the carbon capture runs (e.g. advanced)
        (
            rules.plot_carbon_capture.output
            if set(CATF_CARBON_CAPTURE_RUNS) <= set(CATF_RUNS)
            else []
        ),
        # Only for scenario sets with the runs to compare (e.g. advanced)
        (
            [rules.plot_mix_change.output, rules.plot_capacity_change.output]
            if {CATF_MIX_CHANGE["reference"], *CATF_MIX_CHANGE["runs"]}
            <= set(CATF_RUNS)
            else []
        ),
        # Only for scenario sets with the runs to compare (e.g. sensitivity)
        (
            [
                rules.plot_transmission_expansion.output,
                rules.plot_transmission_expansion_map.output,
            ]
            if set(CATF_TRANSMISSION_RUNS) <= set(CATF_RUNS)
            else []
        ),
        # Only for scenario sets with the EGS runs (e.g. advanced)
        (
            [
                rules.plot_egs_expansion_map.output,
                rules.plot_egs_temperature_bands.output,
                rules.plot_egs_supply_curve.output,
                rules.plot_egs_temperature_map.output,
            ]
            if set(CATF_EGS["runs"]) <= set(CATF_RUNS)
            else []
        ),
        rules.plot_energy_balances.output,
        # Only for scenario sets with a low and high pair whose runs are both in run.name
        (
            rules.plot_sensitivity.output
            if any(
                set(pair) <= set(CATF_RUNS)
                for pair in config["catf_model"]["post_processing"]["sensitivity"][
                    "pairs"
                ].values()
            )
            else []
        ),
        rules.export_all_marginal_prices.input,
        rules.export_all_capacity_factors.input,
        rules.export_all_co2_emissions.input,
        rules.export_all_energy_balances.input,
        rules.plot_all_energy_balances_developer.input,
        rules.plot_all_dispatch.input,
        rules.plot_all_nuclear_chp.input,
        rules.plot_co2_emissions.output,
        rules.plot_statistics.output,
        rules.export_all_statistics.input,
