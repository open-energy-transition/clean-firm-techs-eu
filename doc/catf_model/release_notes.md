<!-- SPDX-FileCopyrightText: Contributors to clean-techs-firm-eu <https://github.com/open-energy-transition/clean-firm-techs-eu/> -->
<!-- SPDX-FileCopyrightText: Open Energy Transition gGmbH -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# Release Notes

<!-- Upcoming Release -->
<!-- ================= -->

* Add the land use figure of the final report (`land_use` in `config/catf_model/report_figures.yaml`): the total project area and direct footprint of onshore wind and ground-mounted solar in the baseline and their change with each advanced technology, and all advanced technologies together, at their low and high cost, from the capacities of each scenario and cited land densities ([#93](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/93)).

* Add the supply mix figure of the final report (`supply_mix` in `config/catf_model/report_figures.yaml`): horizontal bars of the electricity and heat supply of the baseline in 2030, 2040 and 2050 and its change with each advanced technology, and with all advanced technologies together, at their low and high cost in 2040 and 2050 (with a note on which advanced technologies supply in the combined scenarios), with the technology groups merged into ten colour-blind-safe classes ([#92](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/92)).

* Add the carbon capture plots (`plots/carbon_capture_<figure>_<horizon>.png` of the comparison plots, `catf_model: post_processing: carbon_capture`): where CO2 is captured in cement and processes, industrial heat, gas supply and hydrogen compared with the baseline, for the low and high cost carbon capture runs and for all advanced technologies together, in 2040 and 2050, in the style of the report figures, with a headline title and a caption set per figure ([#97](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/97)).

* Add the final scenario set (`config.final.yaml`, 23 runs), from which the report sensitivity figure now takes all its runs ([#96](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/96)).

* Add the sensitivity scenario `nuclear-phase-out`, which keeps the existing and planned nuclear plants of the baseline in 2030 and retires all of them in 2040 and 2050 (`adjustments` in `scenarios.yaml`, in `config.sensitivity.yaml`) ([#95](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/95)).

* Set `marginal_cost` of the geothermal reservoirs to 0.1 EUR/MWh in the EGS scenarios (`adjustments` in `scenarios.yaml`) and `max_hours` to 24h (`config.base.yaml`) to avoid numeric troubles ([#90](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/90)).

* Add the column `percent_of_panel` to the capacity and generation CSVs per run (`<run>/csvs/statistics/`) and to the summary of a scenario set (`comparison_plots/<comparison>/statistics_summary.csv`): the share of each technology in the total of its panel (e.g. Electricity) in % ([#91](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/91)).

* Add the sensitivity figure of the final report (`scripts/catf_model/post_processing/plot_report_figures.py`, set in `config/catf_model/report_figures.yaml`), which compares runs of several scenario sets outside of Snakemake: a tornado chart of the change of the cost per unit of final energy and of the emissions above the CO2 target in 2040 and 2050 for the established-technology costs, demand, demand flexibility, transmission expansion, the CO2 price ceiling and the advanced technologies, one at a time and all together ([#89](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/89)).

* Carry storage units built in a planning horizon (e.g. iron-air) over to the later horizons in myopic runs (`add_brownfield`), instead of building them again from zero; extendable storage units get the lifetime of their store from the cost data instead of an infinite lifetime ([#88](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/88)).

* Add plots of the electricity and heat supply mix of the baseline and its change in the advanced-technology runs per planning horizon (`catf_model: post_processing: mix_change`) ([#85](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/85)).

* Add the individual sensitivities `co2-sink-500` and `co2-sink-100`, which lower the price of the CO2 load sink, i.e. the ceiling of the CO2 price, from 1000 to 500 and 100 EUR/tCO2, and their row in the sensitivity plot ([#87](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/87)).

* Add EGS post-processing for the geothermal runs (`catf_model: post_processing: egs`): a map of the electric and district heat capacity per region (`egs_expansion_map.png`) and, by subsurface temperature band of the wells, the supply (`egs_temperature_bands.png`), the supply curve with the part built (`egs_supply_curve.png`) and a map of the built wells (`egs_temperature_map.png`), from the CSVs of rule `export_egs_capacities` ([#83](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/83)).

* The advanced scenarios reuse the solved 2030 network of the baseline instead of solving 2030 again (`catf_model: reuse_solved` in `scenarios.yaml`, rule `reuse_solved_network`), as their technologies are only buildable from 2040 ([#84](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/84)).

* Add the advanced scenarios `high-advanced-all` / `low-advanced-all`, combining all advanced technologies with their high / low cost cases ([#86](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/86)).

* Export the capacity factors (`p_max_pu`) of solar, onshore and offshore wind technologies per node and snapshot (`csvs/capacity_factors/{horizon}/`, one CSV per carrier), set in `catf_model.post_processing.capacity_factors.carriers` ([#81](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/81)).

* Add nuclear CHP for district heating to the `high-nuclear` and `low-nuclear` scenarios from 2040 (`catf_model: nuclear_chp`). Every 6 MW_th of heat costs 1 MW_e, and heat is capped at 20% of the reactor thermal output by a backpressure constraint in `data/custom_extra_functionality.py`; heat extraction is optional ([#76](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/76)).

* Add new data source for "Enhanced Geothermal Systems" supply curves. Modify implementation to account for the new data format and assumptions. Add 2 advanced scenarios `low-geothermal` and `high-geothermal` with EGS expansion allowed from 2040 ([#75](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/75)).

* Fix to rename `retrieve_cost_data` rule to `retrieve_costs` based on upstream name changes ([#82](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/82)).

* Add the advanced-technology scenarios `high-hydrogen` / `low-hydrogen` (electrolysis and fuel cells), `high-ccs` / `low-ccs` (carbon capture including DAC) and `high-iron-air` / `low-iron-air` (iron-air storage), each buildable from 2040 with the stakeholder cost assumptions, and their rows in the sensitivity plot of the advanced set. Underground hydrogen storage (salt caverns) is now available in all runs (PyPSA-Eur default), instead of being disabled in `config.base.yaml`. The advanced technologies have their own groups in the plots (electrolysis, fuel cells, iron-air, carbon capture by product: "CHP CC", "SMR CC", "Biofuels & biogas CC" and "DAC & industry CC", which together with CO2 storage form the "CCS & DAC" cost category; iron-air has its own cost category) instead of "Other" ([#70](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/70)).

* Show new-build nuclear ("Advanced nuclear") apart from existing and planned nuclear in the capacity, generation, cost, energy balance and dispatch plots. New-build links of the carriers in `catf_model: post_processing: advanced_carriers` are exported as `advanced <carrier>`; the uranium supply is shown as its own group ([#73](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/73)).

* Add option `catf_model: cost_overwrites` to set absolute cost values per technology and parameter in 2040 and 2050, and the advanced-technology scenarios `high-nuclear` and `low-nuclear` with new-build nuclear from 2040. Existing and planned nuclear plants run for 80 years from commissioning in all runs (`catf_model: nuclear: lifetime_extension`). Planned power plants are added as separate fixed links (`<bus> <carrier> planned-<horizon>`) with the costs without overwrites, instead of setting the minimum capacity of the extendable links; the last power grouping year is 2025, so that this applies to all plants commissioned after 2025 ([#63](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/63)).

* Increase resource allocation for rules `build_transmission_projects`, `add_transmission_projects_and_dlr`, `build_renewable_profiles`, `build_solar_thermal_profiles`, `build_tranformation_output_coke` and `cluster_electricity_demand` ([#68](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/68)).

* Add plots comparing the system costs, Capex, Opex and CO2 emissions of the low and high runs of a scenario set with the baseline per planning horizon ([#61](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/61)).

* Add plots of the electricity dispatch per technology group in representative weeks ([#62](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/62)).

* Use technology-data v0.16.0 (`data: costs` in `config.base.yaml`), which corrects the nuclear fuel price to 2.80 instead of 7.45 EUR/MWh_th, as the efficiency was applied twice (technology-data PR #291) ([#66](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/66)).

* Add sensitivity for transmission expansion scenarios ([#64](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/64)).

* Replace existing nuclear, hard coal and lignite power plants from powerplantmatching by the custom plant list `data/catf_model/custom_powerplants.csv` (set with `electricity: custom_powerplants_fn`) with plant-specific decommissioning dates, add planned plants in the horizon they come online (`catf_model: add_planned_capacities`) and set nuclear availability by country (`catf_model: nuclear`). Existing nuclear is now modelled only as links from the uranium bus instead of also as generators, and uranium is supplied at its fuel cost. Data sources are listed in `doc/catf_model/data_sources.md` ([#49](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/49)).

* Show biogenic fuels (e.g. biogas) as lower emissions of their consumers instead of negative emissions in the CO2 balance plot and in `csvs/co2_emissions/by_technology.csv` ([#53](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/53)).

* Run all scenario sets under one prefix (`catf`) and one `scenarios.yaml`, so shared runs (e.g. `baseline`) are solved once; base cost factors and cost sensitivities are now applied as separate stages ([#56](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/56)).

* Increase `build_biomass_potentials` memory in the slurm profile to avoid out-of-memory failures ([#58](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/58)).

* Add slurm profiles for parallelising the scenario runs ([#52](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/52)).

* Add a scenario for running the model with sensitivities as individual level ([#35](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/35/changes)).

* Add a test config file ([#45](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/45))

* Add a fix for handling non-availability of stores with `co2` bus_carrier in the energy balance ([#47](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/47)).

* Add option `sector: electricity_demand_factors` to scale the electricity loads per carrier (households, services and rail; industry; agriculture) in all hours; High Need and Low Need scenarios increase and decrease the households, services and rail load by 10%, while industry and agriculture stay at 1.0 ([#39](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/39))

* Add export of annual energy balances per technology and bus carrier, a developer plot per run and planning horizon, and report plots comparing scenarios for electricity, heat, hydrogen and CO2 ([#29](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/29)).

* Add export of costs, capacities, generation and demand per run, and plots comparing scenarios: capacity and generation per carrier (electricity, heat, hydrogen, fuels and storage) and final demand by sector ([#28](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/28)).

* Adjust demand response in initial scenarios: High Need scenario limits EV demand response to 25% of BEVs, Low Need scenario enables residential heat demand response ([#33](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/33)).

* Update investment costs for solar related technologies by +30% ([#26](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/26)).

* Add initial scenarios (baseline, High Need, and Low Need) scaling investment costs of solar, wind, batteries and gas plants, and the gas fuel price ([#24](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/24)).

* Add scripts to export carrier-specific marginal prices and co2 emissions ([#23](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/23))

* Add config file for baseline scenario that includes a sector-coupled model with the following sectors `electricity`, `transport`, `biomass`, `heat`, `industry`, and `agriculture` ([#22](https://github.com/open-energy-transition/clean-firm-techs-eu/pull/22)). 
