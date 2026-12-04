# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: MIT

# Runs that take the solved networks of some horizons from another run instead
# of solving them again (scenarios.yaml: catf_model: reuse_solved), e.g. the
# advanced scenarios, whose 2030 is the same as the baseline's. Later horizons
# then start from the copied network, as from their own.
import re

CATF_REUSE = {
    name: overrides["catf_model"]["reuse_solved"]
    for name, overrides in scenarios.items()
    if ((overrides or {}).get("catf_model") or {}).get("reuse_solved")
}

for _name, _reuse in CATF_REUSE.items():
    if _reuse["run"] not in scenarios:
        raise ValueError(
            f"Run {_name} reuses the solved networks of {_reuse['run']}, which "
            "is not a scenario in scenarios.yaml."
        )
    if _reuse["run"] in CATF_REUSE:
        raise ValueError(
            f"Run {_name} reuses the solved networks of {_reuse['run']}, which "
            "reuses those of another run itself. Point it to that run instead."
        )
# The wildcard constraints cannot tie horizons to runs, so all runs must reuse
# the same horizons
_horizons = {tuple(sorted(r["horizons"])) for r in CATF_REUSE.values()}
if len(_horizons) > 1:
    raise ValueError(
        "All runs with catf_model.reuse_solved must reuse the same horizons, got "
        f"{sorted(_horizons)}."
    )

if CATF_REUSE:

    def reused_network(w):
        source = CATF_REUSE[w.run]["run"]
        return RESULTS.replace("{run}", source) + f"networks/solved_{w.horizon}.nc"

    rule reuse_solved_network:
        """Takes the solved network of a horizon from another run (catf_model.reuse_solved), instead of solve_network."""
        input:
            reused_network,
        output:
            RESULTS + "networks/solved_{horizon}.nc",
        wildcard_constraints:
            run="|".join(re.escape(r) for r in CATF_REUSE),
            horizon="|".join(str(h) for h in next(iter(_horizons))),
        localrule: True
        run:
            # Copy, not hard link: Snakemake updates the mtime of outputs after a
            # job, which through a hard link would also change the source run's
            # file and make everything downstream of it rerun
            copyfile(input[0], output[0])

    ruleorder: reuse_solved_network > solve_network
