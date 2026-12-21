<!-- SPDX-FileCopyrightText: Contributors to clean-techs-firm-eu <https://github.com/open-energy-transition/clean-firm-techs-eu/> -->
<!-- SPDX-FileCopyrightText: Open Energy Transition gGmbH -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

The clean-firm-tech-eu repository is a reproducible modelling study that assesses the value of advanced clean firm technologies in Europe considering a decarbonisation pathway. It has been developed on top of the PyPSA-Eur workflow. 

# Instructions to run the model

## Configuration files

The CATF model is built from stacked config files in `config/catf_model/`. Files listed later override earlier ones.

| File | Purpose |
|---|---|
| `config.base.yaml` | Base CATF assumptions (clustering, costs, solver settings, cost sensitivity groups) and the shared run settings (`run.prefix: catf`, scenario file). Always first. |
| `scenarios.yaml` | All scenarios: the initial scenarios (`baseline`, `high-need`, `low-need`) and the individual sensitivities. |
| `config.initial.yaml` | Initial scenario set: picks `baseline`, `high-need` and `low-need` with `run.name`. |
| `config.sensitivity.yaml` | Sensitivity scenario set: picks `baseline` and the individual sensitivities with `run.name`. |
| `config.advanced.yaml` | Advanced-technology scenario set: picks `baseline` and the advanced-technology scenarios with `run.name`. |
| `config.final.yaml` | Scenario set of the final report (23 runs): `baseline`, the advanced-technology scenarios, the high and low battery, wind, solar and demand sensitivities, `transmission-optimal-expansion` and `nuclear-phase-out`. |
| `config.test.yaml` | Optional overlay for quick tests: one week of snapshots, 28 time segments, `run.prefix: test`. |

All scenario sets share one prefix (`catf`) and one scenario file. A run that is in several sets, such as `baseline`, is solved only once and reused. The set overlays only choose the runs (`run.name`) and the folder of the comparison plots (`catf_model.post_processing.comparison`). Settings that change a run belong in `scenarios.yaml`, not in an overlay; otherwise the run would be rebuilt.

### Initial scenarios

- **baseline**: default PyPSA-Eur demand response; baseline costs.
- **high-need**: investment costs of established technologies (solar, wind, batteries, gas plants) and the gas price +33%; household, services and rail electricity load +10%; EV demand response reduced to 25% of BEVs.
- **low-need**: costs and gas price -25%; electricity load -10%; residential heat demand response on.

Biomass plants keep baseline costs in the initial scenarios.

### Sensitivity scenarios

Each scenario changes one assumption and keeps everything else at the baseline. Cost sensitivities are +33% (`high-*`) or -25% (`low-*`).

| Scenarios | What changes |
|---|---|
| `high-solar` / `low-solar` | Solar PV investment costs (utility, tracking, rooftop) and solar's share of the grid connection cost |
| `high-wind` / `low-wind` | Onshore and offshore wind (turbines, substations, grid connections) |
| `high-battery` / `low-battery` | Li-ion battery storage and inverters |
| `high-gas` / `low-gas` | Gas plant investment costs (OCGT, CCGT, central gas CHP) |
| `high-gas-fuel` / `low-gas-fuel` | Gas fuel price |
| `high-biomass` / `low-biomass` | Solid biomass CHP investment costs |
| `high-need-dsm` / `low-need-dsm` | EV demand response at 25% of BEVs / residential heat demand response on |
| `high-demand` / `low-demand` | Household, services and rail electricity load +10% / -10% |
| `transmission-optimal-expansion` | Cost-optimal transmission expansion (`transmission_limit: copt`) instead of today's grid volume (`v1.0`) |
| `transmission-volume-1.25` | Transmission volume up to 25% above the previous planning horizon's grid (transmission_limit: v1.25), i.e. at most 1.25× / 1.56× / 1.95× today's grid in 2030 / 2040 / 2050 |
| `co2-sink-500` / `co2-sink-100` | Price of the CO2 load sink (`solving: options: load_sinks: carriers: co2`) 500 / 100 instead of 1000 EUR/tCO2 |
| `nuclear-phase-out` | Existing and planned nuclear plants as in the baseline in 2030, all retired in 2040 and 2050 (`adjustments`: `p_nom` of the `nuclear` links times 0); 2030 reuses the baseline's solved network |

The CO2 load sink absorbs emissions above the CO2 cap at its price, so this price is the ceiling of the CO2 price. In the baseline, the ceiling binds in 2040 and 2050 (CO2 price 1000 EUR/tCO2), mostly because of process emissions that cannot be captured without the advanced CCS technologies. `co2-sink-500` and `co2-sink-100` (about today's EU ETS price) lower the ceiling, so the 2040 and 2050 caps are exceeded further and system costs fall partly because less is abated; 2030 is not affected. The penalty paid for the sink is shown apart from Capex and Opex in the cost plots.

The sensitivity set also plots the transmission expansion of these two runs compared to `baseline`, as bars and as maps (`transmission_expansion.png`, `transmission_expansion_map.png` in the comparison plots folder). The compared runs are set in `catf_model.post_processing.transmission` (`config.catf.default.yaml`).

The technologies in each cost group are listed under `catf_model.cost_sensitivity_groups` in `config.base.yaml`. Each scenario, including High Need and Low Need, sets its factors per group in `catf_model.cost_sensitivity`; groups not set keep factor 1.0. Rule `build_cost_sensitivity` (`rules/catf_model/cost_sensitivity.smk`) then builds a cost file for every run at `resources/catf/<scenario>/custom_costs.csv`, on top of the baseline cost factors (`catf_model.cost_factors`, e.g. solar +30%).

### Advanced-technology scenarios

Each scenario makes one advanced technology buildable from 2040 and sets its high or low cost case, following the stakeholder cost assumptions. The technology is enabled in the scenario (e.g. `sector: conventional_generation` for nuclear), and its potential is set to zero in 2030 with `adjustments` per planning horizon. Costs are given as absolute values per technology and parameter in `catf_model.cost_overwrites`, in the units of the technology-data cost files, and apply in the cost years of `catf_model.cost_overwrite_years` (2040 and 2050, with equal costs). How a value is derived (e.g. `1.25x PyPSA 2040`) is noted in a comment next to it.

| Scenario | What changes (from 2040) |
|---|---|
| `high-nuclear` | New-build nuclear and nuclear CHP: investment 8880 EUR/kW, financial lifetime 40 years |
| `low-nuclear` | New-build nuclear and nuclear CHP: investment 6490 EUR/kW, financial lifetime 60 years |
| `high-geothermal` | Enhanced geothermal (EGS): GEOELEC supply-curve costs, financial lifetime 30 years |
| `low-geothermal` | Enhanced geothermal (EGS): as `high-geothermal`, with wells at -50% and surface plant (ORC) at -15% of high-geothermal scenario costs|
| `high-hydrogen` | Electrolysis and fuel cells: PyPSA 2040 investment and electrolysis efficiency |
| `low-hydrogen` | Electrolysis and fuel cells: PyPSA 2040 investment -40%, PyPSA 2040 electrolysis efficiency |
| `high-ccs` | Carbon capture (DAC, SMR, gas and biomass CHPs, biogas, biomass-to-liquid, biomass-to-methanol, industry): DAC at PyPSA 2025 investment, other capture PyPSA 2040 investment +25% |
| `low-ccs` | Carbon capture: DAC at PyPSA 2040 investment, other capture PyPSA 2040 investment -20% |
| `high-iron-air` | Iron-air storage (100 hours): PyPSA 2025 investment (~3160 EUR/kW) |
| `low-iron-air` | Iron-air storage (100 hours): PyPSA 2040 investment (~1400 EUR/kW) |
| `high-advanced-all` / `low-advanced-all` | All advanced technologies above together, each with its high / low cost case |

New-build nuclear is not available in the baseline; the PyPSA default cost is 10806 EUR/kW with a 40-year lifetime. Planned plants (e.g. Hinkley Point C) are not new build: in all runs they are added as separate fixed links (`<bus> <carrier> planned-<horizon>`) with the default costs and their own decommissioning date. In all runs, existing and planned nuclear plants run for 80 years from commissioning (`catf_model: nuclear: lifetime_extension`), even where their decommissioning date is earlier; plants already closed before 2024 stay closed. In all runs, existing and new-build nuclear are links from the uranium bus, which is supplied at the uranium fuel cost.

EGS is not available in the baseline. In the geothermal scenarios, its potentials and costs come from the site-level GEOELEC supply curves (`data/catf_model/EU_EGS_SupplyCurves_GEOELEC.csv`, `sector: enhanced_geothermal: supply_curve`) instead of the PyPSA-Eur default data, with separate costs for the wells and the ORC surface plant. `scripts/catf_model/build_egs_supply_curves.py` caps the potential per country (`max_potential_gw`), clusters each region's sites into supply-curve steps (`n_clusters`) and sets one ORC cost per region. Capacity factors are derated by `capacity_factor_scale` for availability. EGS potentials are built per scenario, not shared.

Electrolysis, fuel cells, carbon capture (including DAC) and iron-air storage are not available in the baseline either; each pair of runs enables only its own technologies. The Allam cycle is not included. For SMR CC and biogas CC the whole plant is scaled, as technology-data has no separate capture cost for them; the other CCS routes scale the capture cost (`biomass CHP capture`, `cement capture`). 

#### Nuclear CHP

In the nuclear scenarios (`catf_model: nuclear_chp: enabled: true`), new-build nuclear can also be built as a combined heat and power plant that supplies district heating. It is added in the cost years (`catf_model.cost_overwrite_years`, 2040 and 2050) at every node with district heating (`urban central heat`), besides the electricity-only new-build nuclear. It is modelled as an extraction-condensing turbine behind a reactor, with three links at a steam bus per node:

| Link (carrier) | From → to | Costs |
|---|---|---|
| Reactor (`nuclear steam`) | uranium → steam | Nuclear investment, FOM, VOM and lifetime, including the scenario's `cost_overwrites`, converted from per MW_e to per MW_th with the nuclear efficiency |
| Turbine power (`nuclear electricity`) | steam → electricity | None (included in the reactor), efficiency η_e of nuclear |
| Heat extraction (`nuclear heat`) | steam → district heat | `heat_link_capital_cost` (750 EUR/kW_th of heat output), annualised with the nuclear lifetime and discount rate, no FOM |

Two assumptions set the trade-off between electricity and heat (`catf_model: nuclear_chp: parameters` in `config.base.yaml`):

* **Power loss per unit of heat** (`c_v: 0.167`): every 6 MW_th of heat costs 1 MW_e of electricity, so P = η_e · F − Q / 6 for a thermal output F and heat output Q. This sets the heat link efficiency to η_e / c_v.
* **Maximum heat share** (`max_heat_share: 0.2`): at most 20% of the reactor thermal output can go to heat in every hour, Q ≤ 0.2 · F.

The constraints are added in `data/custom_extra_functionality.py`:

* *Backpressure* (every hour, all plants): heat output ≤ `max_heat_share` · steam used. The steam used is limited by the reactor capacity, as the steam bus has no storage.
* *Electricity capacity = reactor capacity* (new plants): the turbine power link has no costs of its own, so its capacity is tied to the reactor.

Heat extraction is optional: the model sizes the heat link only as large as the heat is worth, and pays its investment only for that capacity. At the 20% cap, heat is about 41% of the plant output (0.2 F of heat against 0.29 F of electricity), and electricity output is about 10% below an electricity-only plant.

All three links have the nuclear lifetime and retire together. In later horizons, a heat link is kept or removed together with its turbine power link (`add_brownfield.py`), so that the constraints always find the pair. The plots show the three carriers, together with electricity-only new-build nuclear, as one group, "Advanced nuclear CHP". Per run, `plots/nuclear_chp_per_node.png` shows the electricity and heat output of nuclear CHP per node and planning horizon, with the heat share of the output (data in `csvs/nuclear_chp/<horizon>.csv`, rule `plot_all_nuclear_chp`).

## Running with pixi tasks

The tasks are defined in `pixi.toml` under `[feature.catf-model.tasks]` and run in the `catf-model` environment. Each one takes an optional scenario set, `initial` (default) or `sensitivity`. This picks `config/catf_model/config.<set>.yaml`.

| Task | What it does |
|---|---|
| `catf-solve [set]` | Solves all scenarios of the set (`solve_networks`). |
| `catf-postprocess [set]` | Runs CATF post-processing (`catf_post_processing`) on the solved scenarios. |
| `catf-test [set]` | Solves and post-processes the set with the `config.test.yaml` overlay (one week, 28 segments; outputs under `results/test/`). |

Run the test version first to check the workflow end to end:

```bash
pixi run -e catf-model catf-test
```

```bash
pixi run -e catf-model catf-test sensitivity
```

Initial scenarios, then post-processing:

```bash
pixi run -e catf-model catf-solve
```

```bash
pixi run -e catf-model catf-postprocess
```

Sensitivity scenarios, then post-processing:

```bash
pixi run -e catf-model catf-solve sensitivity
```

```bash
pixi run -e catf-model catf-postprocess sensitivity
```

Extra Snakemake flags go after `--`. Without it, pixi stops with "received more arguments than expected". For example, a dry run that lists the jobs without running them:

```bash
pixi run -e catf-model catf-solve sensitivity -- -n
```

Outputs are written under `resources/<prefix>/` and `results/<prefix>/`, with `<prefix>` being `catf` or `test`. Each scenario gets its own subfolder. The plots comparing the runs of a set are written to `results/<prefix>/comparison_plots/<set>/`, e.g. `results/catf/comparison_plots/initial/`.

Run the sets one after the other, not at the same time: both include `baseline`, and two Snakemake processes must not build the same files. A set started after another reuses the runs that are already solved.

### Comparing other runs

To compare another selection of runs, add an overlay like `config.initial.yaml` with its own `run.name` and `catf_model.post_processing.comparison`. Runs already solved under the prefix are reused.

## Running on a SLURM cluster

Locally, the pixi tasks run every job on the current machine (`-call` uses all cores). On a SLURM cluster, the `profiles/catf_slurm` profile submits each Snakemake job as its own `sbatch` job instead. The solves for each scenario and planning horizon do not depend on each other, so they run in parallel. With 16 sensitivity scenarios this makes the biggest difference. Scenario-independent steps (clustering, renewable availability, etc.) are shared between scenarios and run only once (`run.shared_resources.policy: base`).

### Starting a run

Run Snakemake from a login node inside `tmux` or `screen`. It has to stay alive for the whole run to submit and track jobs.

```bash
tmux new -s catf
```

Add `--profile profiles/catf_slurm` after `--` to any pixi task:

```bash
pixi run -e catf-model catf-test -- --profile profiles/catf_slurm
```

```bash
pixi run -e catf-model catf-solve -- --profile profiles/catf_slurm
```

```bash
pixi run -e catf-model catf-solve sensitivity -- --profile profiles/catf_slurm
```
