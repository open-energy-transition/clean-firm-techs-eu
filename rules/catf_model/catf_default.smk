# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: MIT

# Config and scenario files may use {prefix} in costs.custom_cost_fn (e.g.
# resources/{prefix}/{run}/custom_costs.csv), so that they work with any
# run.prefix, e.g. config/catf_model/config.test.yaml.
_prefix = run.get("prefix", "")
for _overrides in [config, *scenarios.values()]:
    _fn = _overrides.get("costs", {}).get("custom_cost_fn")
    if _fn:
        _overrides["costs"]["custom_cost_fn"] = _fn.replace(
            "{prefix}/", f"{_prefix}/" if _prefix else ""
        )


include: "cost_sensitivity.smk"
include: "nuclear.smk"
include: "reuse_solved.smk"
include: "post_processing.smk"
