# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: MIT
r"""
Plots the figures of the final report, which compare scenarios.

The figures are set in ``config/catf_model/report_figures.yaml`` and made from
the comparison CSVs of one or more scenario sets (``system_costs.csv`` and
``statistics_summary.csv`` of ``export_statistics_summary`` and
``energy_balances_summary.csv`` of ``plot_energy_balances``). All scenarios of
the report are in the final set (``config.final.yaml``). The script runs
outside of Snakemake, so sets from different prefixes or machines can be
combined::

    python scripts/catf_model/post_processing/plot_report_figures.py \\
        [--set final=results/catf/comparison_plots/final] \\
        [--out results/catf/report_figures]

Two kinds of figures are made, each as PNG and PDF with the plotted values as
CSV:

- sensitivity: a tornado chart of the change of metrics from the baseline, a
  bar for the low and the high scenario of each row, with one block of panels
  per metric and one panel per planning horizon. Metrics are total system cost
  (Capex + Opex + CO2 cap penalty), cost per unit of final energy, net CO2
  emissions (the sum of the CO2 balance of the energy balance summary) and
  emissions above the CO2 target (the CO2 cap penalty divided by the CO2 price
  ceiling of the set).
- supply mix: horizontal stacked bars of the supply of each carrier (one
  column each). On top the baseline per planning horizon with its total; below
  the change from the baseline when each advanced technology is added at its
  low or high cost, and apart when all advanced technologies are added
  together, with the net change of total supply as a diamond. The changes of
  all carriers are on one scale. Supply is the positive balance of a group;
  groups are merged into a few classes so the colours stay apart, and notes
  say which advanced technologies supply in the combined scenarios and what
  the small classes hold.
- land use: the land for onshore wind and ground-mounted solar in the same
  scenarios, from the capacities of each scenario
  (``results/<prefix>/<run>/csvs/statistics/optimal_capacities_<horizon>.csv``
  of ``export_statistics``, the prefix being that of the set) over land densities per carrier, one column per
  measure of land (total project area and direct footprint).
"""

import argparse
import logging
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.transforms as mtransforms
import numpy as np
import pandas as pd
import yaml
from matplotlib.offsetbox import AnnotationBbox, HPacker, TextArea
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator, MultipleLocator

logger = logging.getLogger(__name__)

# Full page width of the report (A4 with 2.5 cm margins), in inches
PAGE_WIDTH = 6.3

SURFACE = "#ffffff"
TEXT_PRIMARY = "#191919"
TEXT_SECONDARY = "#5c5c5c"
GRID = "#e6e6e6"
AXIS = "#b3b3b3"
ZERO = "#4d4d4d"

LOW_COLOR = "#1f6f9f"
# Text of changes too small to label, which should recede
SMALL_TEXT = "#a6a6a6"
HIGH_COLOR = "#c0602b"

MINUS = "−"
# Class of the supply groups in no class
OTHER = "Other"

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.size": 7.5,
        "axes.titlesize": 8,
        "axes.labelsize": 7.5,
        "xtick.labelsize": 7,
        "ytick.labelsize": 7.5,
        "legend.fontsize": 7.5,
        "pdf.fonttype": 42,
        "svg.fonttype": "none",
    }
)


def signed(value: float, digits: int = 0) -> str:
    """Formats a change with sign and a true minus, without "-0"."""
    value = round(value, digits)
    if not value:
        return "0"
    text = f"{abs(value):,.{digits}f}"
    return f"+{text}" if value > 0 else f"{MINUS}{text}"


def style_axis(ax: plt.Axes, grid_axis: str) -> None:
    """Applies the recessive axis style: hairline grid, no frame but the base."""
    ax.set_facecolor(SURFACE)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.6, zorder=0)
    ax.tick_params(colors=TEXT_SECONDARY, length=0, pad=3)
    for side in ["top", "right", "left", "bottom"]:
        ax.spines[side].set_visible(False)


def display_unit(unit: str) -> str:
    """Returns an annual unit for the plot, e.g. TWh_el -> TWh/a."""
    return f"{unit.split('_')[0]}/a"


def save(fig: plt.Figure, out: Path, name: str, table: pd.DataFrame) -> None:
    """Writes the figure as PNG and PDF and its values as CSV."""
    for ext in ["png", "pdf"]:
        fig.savefig(out / f"{name}.{ext}", dpi=300, facecolor=SURFACE)
    plt.close(fig)
    table.to_csv(out / f"{name}.csv", index=False)
    logger.info(f"Plotted {out / name}.png/.pdf with values in {name}.csv.")


# --- data ---------------------------------------------------------------------


def load_metrics(folder: Path, co2_price: float = 1000) -> pd.DataFrame:
    """
    Returns total system cost (bn EUR/a), cost per unit of final energy
    demand (EUR/MWh), net CO2 emissions and emissions above the CO2 target
    (MtCO2/a) per run and planning horizon of a scenario set, whose CO2 load
    sink takes emissions above the cap at co2_price (EUR/tCO2).
    """
    costs = pd.read_csv(folder / "system_costs.csv")
    costs = costs.set_index(["scenario", "planning_horizon"])
    balances = pd.read_csv(folder / "energy_balances_summary.csv")
    co2 = balances[balances.carrier == "CO2"]
    if not all(str(u).startswith("Mt") for u in set(co2.unit)):
        raise ValueError(
            f"Unexpected unit of the CO2 balance in {folder}: {set(co2.unit)}"
        )
    statistics = pd.read_csv(folder / "statistics_summary.csv")
    demand = statistics[statistics.statistic == "demand"]
    if set(demand.unit) != {"TWh"}:
        raise ValueError(
            f"Unexpected unit of the demand in {folder}: {set(demand.unit)}"
        )
    demand = demand.groupby(["scenario", "planning_horizon"]).value.sum()
    total = costs[["Capex", "Opex", "CO2 cap penalty"]].sum(axis=1)
    return pd.DataFrame(
        {
            "total_costs": total,
            # bn EUR / TWh = EUR/kWh, times 1000 for EUR/MWh
            "cost_per_energy": total / demand.reindex(total.index) * 1e3,
            "co2_emissions": co2.groupby(["scenario", "planning_horizon"]).value.sum(),
            # bn EUR / (EUR/t) = 1e9 t, times 1000 for Mt
            "co2_target_miss": costs["CO2 cap penalty"] * 1e3 / co2_price,
        }
    )


def case_names(row: list | dict) -> list[str] | None:
    """Returns the case names of a row given as {name: run[, name: run]}, else None."""
    if isinstance(row, dict) and not set(row) <= {"low", "high"}:
        return list(row)
    return None


def parse_row(row: list | dict) -> dict[str, str]:
    """
    Returns the {case: run} of a row given as [low, high], {low: , high: } or
    {name: run[, name: run]}; named cases are drawn as low (first) and high.
    """
    if isinstance(row, list):
        if len(row) != 2:
            raise ValueError(f"A row as list must be [low run, high run], got {row}.")
        return dict(zip(["low", "high"], row))
    if case_names(row):
        if len(row) > 2:
            raise ValueError(
                f"A row with case names takes one or two cases, got {row}."
            )
        return dict(zip(["low", "high"], row.values()))
    if not row:
        raise ValueError("A row as mapping takes the keys low and/or high.")
    return dict(row)


def resolve(run: str, default_set: str) -> tuple[str, str]:
    """Returns (set, run) of a run written as run or set:run."""
    return tuple(run.split(":", 1)) if ":" in run else (default_set, run)


def sensitivity_changes(spec: dict, metrics: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Returns the change of each row's runs from its reference run (long format)."""
    horizons = [int(h) for h in spec["horizons"]]
    rows = []
    for section, s in spec["sections"].items():
        ref = metrics[s["set"]].loc[s["reference"]].loc[horizons]
        for label, row in s["rows"].items():
            for case, run in parse_row(row).items():
                run_set, run_name = resolve(run, s["set"])
                values = metrics[run_set]
                if run_name not in values.index.unique("scenario"):
                    raise ValueError(
                        f"Run {run_name} not in the scenario set {run_set}."
                    )
                change = values.loc[run_name].loc[horizons] - ref
                for metric in change:
                    rows.append(
                        pd.DataFrame(
                            {
                                "section": section,
                                "sensitivity": label,
                                "case": case,
                                "run": f"{run_set}:{run_name}",
                                "metric": metric,
                                "planning_horizon": horizons,
                                "change": change[metric].values,
                                "relative": (change[metric] / ref[metric] * 100).values,
                            }
                        )
                    )
    return pd.concat(rows, ignore_index=True)


def row_order(
    df: pd.DataFrame, sections: list[str], metric: str, column: str = "change"
) -> list[tuple[str, str]]:
    """
    Returns the (section, row) pairs, sorted within a section by the largest
    change of a row (low or high run) in a metric, averaged over the horizons.
    """
    cost = df[df.metric == metric]
    size = (
        cost.assign(size=cost[column].abs())
        .groupby(["section", "sensitivity", "planning_horizon"])["size"]
        .max()
        .groupby(["section", "sensitivity"])
        .mean()
    )
    return [
        (section, label)
        for section in sections
        for label in size.loc[section].sort_values(ascending=False).index
    ]


# --- sensitivity figure -------------------------------------------------------

# Decimals of the reference values of a metric (default 0)
LEVEL_DIGITS = {"cost_per_energy": 1}


def level(value: float, metric: str) -> str:
    """Formats a reference value of a metric."""
    return f"{value:,.{LEVEL_DIGITS.get(metric, 0)}f}"


UNITS = {
    "total_costs": "bn EUR/a",
    "cost_per_energy": "EUR/MWh",
    "co2_emissions": "MtCO2/a",
    "co2_target_miss": "MtCO2/a",
}


def y_positions(
    order: list[tuple[str, str]], named: set, head_lines: dict[str, int]
) -> tuple[dict, dict]:
    """
    Returns the y of each row and of the top of each section heading, top to
    bottom, with room for the lines of a heading (head_lines) and below the
    rows in named for their case names.
    """
    y, rows, heads = 0.0, {}, {}
    for i, (section, label) in enumerate(order):
        if i == 0 or section != order[i - 1][0]:
            y -= 0.3 if i == 0 else 0.7
            heads[section] = y
            y -= 0.55 * head_lines[section] + 0.45
        rows[(section, label)] = y
        y -= 1.4 if (section, label) in named else 1
    return rows, heads


def case_key(cases: list[str], fontsize: float) -> HPacker:
    """
    Returns the values of the low and, if any, high case, each after a square
    in the colour of its bars.
    """
    items = []
    for color, case in zip([LOW_COLOR, HIGH_COLOR], cases):
        if items:
            items.append(TextArea("   ", textprops=dict(fontsize=fontsize)))
        items += [
            TextArea("\u25a0", textprops=dict(fontsize=fontsize, color=color)),
            TextArea(
                f" {case}", textprops=dict(fontsize=fontsize, color=TEXT_SECONDARY)
            ),
        ]
    return HPacker(children=items, pad=0, sep=0, align="baseline")


def line_label(ax: plt.Axes, x: float, y_top: float, name: str, value: str) -> None:
    """
    Writes the name of the vertical line at x upwards on its left and its value
    on its right in a smaller font, both from the top down.
    """
    for text, side, size in ((name, -1, 6), (value, 1, 4.5)):
        ax.annotate(
            text,
            (x, y_top),
            textcoords="offset points",
            xytext=(0.8 * side if side < 0 else 1.8, -2),
            rotation=90,
            ha="left" if side > 0 else "right",
            va="top",
            fontsize=size,
            color=TEXT_SECONDARY,
            zorder=5,
        ).set_in_layout(False)


def place_key(ax: plt.Axes, key: HPacker, xy, xycoords, offset, alignment) -> None:
    """Adds a case key at xy, offset in points, outside of the layout."""
    box = AnnotationBbox(
        key,
        xy,
        xycoords=xycoords,
        xybox=offset,
        boxcoords="offset points",
        box_alignment=alignment,
        frameon=False,
        pad=0,
        annotation_clip=False,
        zorder=6,
    )
    box.set_in_layout(False)
    ax.add_artist(box)


def target_text(spec: dict, reference: pd.Series, horizon: int) -> str:
    """
    Returns the target of a horizon from the option targets, with {cap} as the
    CO2 cap (MtCO2/a): the net emissions of the reference run less those above
    the cap, so the reference must miss the target.
    """
    text = str(spec.get("targets", {}).get(horizon, "0"))
    if "{cap}" not in text:
        return text
    if reference["co2_target_miss"] <= 0:
        raise ValueError(
            f"The CO2 cap of {horizon} cannot be derived from a run that meets it."
        )
    cap = reference["co2_emissions"] - reference["co2_target_miss"]
    return text.format(cap=f"{cap:,.0f}")


def metric_blocks(spec: dict) -> list[dict]:
    """
    Returns the blocks of panels of a figure, one per entry of metrics, with
    relative (default false) and horizons (default those of the figure) set.
    """
    blocks = []
    for entry in spec["metrics"]:
        block = dict(entry)
        block.setdefault("relative", False)
        block["horizons"] = [int(h) for h in block.get("horizons", spec["horizons"])]
        blocks.append(block)
    return blocks


def plot_sensitivity(df: pd.DataFrame, spec: dict, display: pd.DataFrame) -> plt.Figure:
    """
    Draws a tornado chart: one block of panels per metric, side by side, with
    one panel per planning horizon and a bar per case of each row from the
    baseline (display, the reference run shown). Rows are sorted within a
    section by their change in the metric of the first block and labelled
    once, left of the first block.
    """
    sections = list(spec["sections"])
    blocks = metric_blocks(spec)
    first = blocks[0]
    order = row_order(
        df, sections, first["metric"], "relative" if first["relative"] else "change"
    )
    names = {
        (section, label): case_names(row)
        for section, sec in spec["sections"].items()
        for label, row in sec["rows"].items()
        if case_names(row)
    }
    # Lines of each heading: its title and the case values shared by its rows
    head_lines = {
        section: section.count("\n") + 1 + ("cases" in sec)
        for section, sec in spec["sections"].items()
    }
    ys, heads = y_positions(order, set(names), head_lines)
    y_min = min(ys.values()) - 0.6
    y_max = max(max(heads.values()) + 0.3, max(ys.values()) + 0.6)
    # Room above the first rows for the labels along the lines
    y_max += 1.1
    # Size of the values at the bars
    value_size = 6

    height = 0.85 + 0.24 * (y_max - y_min) + 0.55 + 0.3
    fig = plt.figure(
        figsize=(PAGE_WIDTH, height), facecolor=SURFACE, layout="constrained"
    )
    subfig = fig.subfigures(1, 1)
    subfig.set_facecolor(SURFACE)
    # Panels of each block, with a narrow empty column between blocks
    ratios, slots = [], []
    for i, block in enumerate(blocks):
        if i:
            ratios.append(0.15)
            slots.append(None)
        for horizon in block["horizons"]:
            ratios.append(1)
            slots.append((block, horizon))
    axes = subfig.subplots(
        1, len(ratios), sharey=True, gridspec_kw={"width_ratios": ratios}
    )
    axes = np.atleast_1d(axes)

    for block in blocks:
        column = "relative" if block["relative"] else "change"
        data = df[df.metric == block["metric"]].assign(change=lambda t: t[column])
        target = -data.planning_horizon.map(display[block["metric"]])
        if block.get("target_line"):
            # Emissions cannot fall further than to the target
            data = data.assign(change=data.change.clip(lower=target))
        block["data"] = data
        # Range of the values with room for the labels on either side, which
        # take about a quarter of a narrow panel each
        low = min(data.change.min(), 0)
        high = max(data.change.max(), 0)
        if block.get("target_line"):
            low = min(low, target.min())
        pad = 0.55 * max(high - low, 1e-9)
        block["xlim"] = (low - pad, high + pad)
        block["digits"] = 1 if block["relative"] or data.change.abs().max() < 20 else 0

    # One line per note, below the panels
    subfig.supxlabel("\n".join(spec["notes"]), fontsize=5.5, color=TEXT_SECONDARY)
    # Blank lines that keep room for the block titles above the panels, which
    # are not in the layout as they overhang their panels
    subfig.suptitle(
        "\n\n",
        x=0.0,
        ha="left",
        fontsize=8.5,
        color=TEXT_PRIMARY,
        fontweight="bold",
    )

    for ax, slot in zip(axes, slots):
        if slot is None:
            ax.axis("off")
            continue
        block, horizon = slot
        metric, data, digits = block["metric"], block["data"], block["digits"]
        suffix = "%" if block["relative"] else ""
        label_min = block.get("label_min", 0)
        baseline = display.loc[horizon, metric]
        if horizon == block["horizons"][0]:
            # Centred above the years of the panels of the block
            panels = [a for a, s in zip(axes, slots) if s and s[0] is block]
            ax.annotate(
                block["title"],
                (0.5, 1),
                xycoords=lambda renderer, panels=panels: mtransforms.Bbox.union(
                    [a.get_window_extent(renderer) for a in panels]
                ),
                xytext=(0, 30),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=8.5,
                color=TEXT_PRIMARY,
                fontweight="bold",
                annotation_clip=False,
            ).set_in_layout(False)
        d = data[data.planning_horizon == horizon]
        for (section, label), y in ys.items():
            r = d[(d.section == section) & (d.sensitivity == label)].set_index("case")
            values = r.change.to_dict()
            # A bar per case from the baseline, the lower value above the
            # higher one, with the values of the large changes only
            two = len(values) == 2
            for case, value in values.items():
                at = y + (0.2 if case == "low" else -0.2) * two
                color = LOW_COLOR if case == "low" else HIGH_COLOR
                ax.barh(at, value, height=0.34, color=color, linewidth=0, zorder=3)
                # A tick at the end of the bar, so that a case with almost no
                # change still shows, at zero
                ax.plot(
                    [value, value],
                    [at - 0.17, at + 0.17],
                    color=color,
                    linewidth=1.4,
                    solid_capstyle="butt",
                    zorder=4,
                )
                if abs(value) >= label_min:
                    ax.annotate(
                        signed(value, digits),
                        (value, at),
                        textcoords="offset points",
                        xytext=(3 if value >= 0 else -3, 0),
                        ha="left" if value >= 0 else "right",
                        va="center",
                        fontsize=value_size,
                        color=TEXT_SECONDARY,
                        # Lines of the panel pass behind the value
                        bbox=dict(facecolor=SURFACE, edgecolor="none", pad=0.3),
                        zorder=5,
                    ).set_in_layout(False)
            # Rows whose changes are all below label_min say so
            if "small_text" in block and all(
                abs(v) < label_min for v in values.values()
            ):
                ax.annotate(
                    block["small_text"],
                    (max(max(values.values()), 0), y),
                    textcoords="offset points",
                    xytext=(5, 0),
                    ha="left",
                    va="center",
                    fontsize=0.85 * value_size,
                    color=SMALL_TEXT,
                    bbox=dict(facecolor=SURFACE, edgecolor="none", pad=0.3),
                    zorder=5,
                ).set_in_layout(False)

        # The baseline, over the grid line at zero and below the bars
        ax.axvline(0, color=ZERO, linewidth=0.8, zorder=1.9)
        if block.get("target_line"):
            # Where emissions above the target are gone
            target = -baseline
            ax.axvline(
                target, color=ZERO, linewidth=0.8, linestyle=(0, (3, 2)), zorder=1.9
            )
            target_name = target_text(spec, display.loc[horizon], horizon)
            line_label(ax, target, y_max, "Target met", target_name)
        line_label(
            ax,
            0,
            y_max,
            "Baseline",
            f"+{level(baseline, metric)} Mt"
            if block.get("target_line")
            else f"{level(baseline, metric)} {UNITS[metric]}",
        )
        ax.set_xlim(*block["xlim"])
        ax.xaxis.set_major_locator(MaxNLocator(nbins=3, steps=[1, 2, 2.5, 5, 10]))
        ax.xaxis.set_major_formatter(lambda v, _, suffix=suffix: signed(v, 0) + suffix)
        ax.set_ylim(y_min, y_max)
        style_axis(ax, "x")
        ax.spines["bottom"].set_visible(True)
        ax.spines["bottom"].set_color(AXIS)
        ax.spines["bottom"].set_linewidth(0.6)
        # Over the baseline line, which the labels along it name
        ax.annotate(
            str(horizon),
            (0, 1),
            xycoords=("data", "axes fraction"),
            xytext=(0, 14),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=8,
            color=TEXT_PRIMARY,
        )

    axes[0].set_yticks(
        list(ys.values()),
        [label for _, label in ys],
        color=TEXT_PRIMARY,
        fontsize=7.5,
    )
    # Case names below the label of rows that are not a lower and higher value,
    # with the colour of their bars
    for key, cases in names.items():
        place_key(
            axes[0],
            case_key(cases, 6),
            (0, ys[key]),
            ("axes fraction", "data"),
            (-3, -7),
            (1, 1),
        )
    # At the left of the figure, as far in as the layout keeps its contents
    trans = mtransforms.offset_copy(
        mtransforms.blended_transform_factory(subfig.transSubfigure, axes[0].transData),
        fig=fig,
        x=fig.get_layout_engine().get()["w_pad"],
        units="inches",
    )
    for section, y in heads.items():
        # Over the empty heading rows of the panels, not in the layout, so a
        # long heading does not narrow the first panel
        axes[0].text(
            0.0,
            y,
            section,
            transform=trans,
            ha="left",
            va="top",
            fontsize=7.5,
            fontweight="bold",
            color=TEXT_SECONDARY,
            linespacing=1.15,
            zorder=6,
        ).set_in_layout(False)
        if "cases" in spec["sections"][section]:
            place_key(
                axes[0],
                case_key(spec["sections"][section]["cases"], 6.5),
                (0.0, y),
                trans,
                (0, -9.5 * (section.count("\n") + 1) - 1),
                (0, 1),
            )
    return fig


# --- supply mix figure --------------------------------------------------------

# y of the bars of the changes, in bar pitches: the higher-cost bar of a
# horizon below the lower-cost one, a wider gap to the next horizon
PAIR_OFFSET = 0.95
PAIR_PITCH = PAIR_OFFSET + 1.8


def supply_mix(balances: pd.DataFrame, spec: dict) -> pd.DataFrame:
    """
    Returns the supply of each carrier per group and class (long format) in the
    reference run (case reference) and its change from there in the runs of
    each technology and of the combined technologies (case low or high), with
    groups in no class as Other.
    """
    group_class = {g: c for c, v in spec["classes"].items() for g in v["groups"]}
    horizons = [int(h) for h in spec["horizons"]]
    base_horizons = [int(h) for h in spec.get("baseline_horizons", horizons)]
    reference = spec["reference"]
    techs = spec["technologies"] | spec.get("combined", {})
    bars = [("Baseline", "reference", reference)] + [
        (tech, case, run)
        for tech, runs in techs.items()
        for case, run in parse_row(runs).items()
    ]
    rows = []
    for carrier in spec["carriers"]:
        df = balances[
            (balances.carrier == carrier)
            & balances.planning_horizon.isin(horizons + base_horizons)
        ]
        if df.empty:
            raise ValueError(f"No energy balance summary rows for {carrier}.")
        supply = df.assign(value=df.value.clip(lower=0)).pivot_table(
            index=["scenario", "planning_horizon"],
            columns="group",
            values="value",
            aggfunc="sum",
            fill_value=0.0,
        )
        for tech, case, run in bars:
            if run not in supply.index.unique("scenario"):
                raise ValueError(f"Run {run} not in the energy balance summary.")
            for h in base_horizons if case == "reference" else horizons:
                value = supply.loc[(run, h)]
                if case != "reference":
                    value = value - supply.loc[(reference, h)]
                rows += [
                    {
                        "carrier": carrier,
                        "technology": tech,
                        "case": case,
                        "run": run,
                        "planning_horizon": h,
                        "group": group,
                        "class": group_class.get(group, OTHER),
                        "value": v,
                        "unit": df.unit.iloc[0],
                    }
                    for group, v in value.items()
                ]
    return pd.DataFrame(rows)


def bar_parts(d: pd.DataFrame, order: list[str]) -> list[tuple[str, float]]:
    """
    Returns the (class, value) segments of a bar in stack order, with Other
    split in its positive and negative part, so offsetting changes show.
    """
    by_class = d.groupby("class").value.sum()
    other = d[d["class"] == OTHER].value
    parts = [(c, by_class.get(c, 0.0)) for c in order if c != OTHER]
    return parts + [
        (OTHER, other.clip(lower=0).sum()),
        (OTHER, other.clip(upper=0).sum()),
    ]


def stack_extent(parts: list[tuple[str, float]]) -> tuple[float, float]:
    """Returns the bottom and top of a stacked bar."""
    values = [v for _, v in parts]
    return sum(v for v in values if v < 0), sum(v for v in values if v > 0)


def plot_supply_mix(df: pd.DataFrame, spec: dict) -> plt.Figure:
    """
    Draws the supply of each carrier per class as horizontal stacked bars, one
    column per carrier: the reference run per horizon on top, below its change
    in the lower- and higher-cost run of each technology and, apart, of the
    combined technologies; the baseline and the changes on an axis each (the
    changes of a carrier on one scale), with the net change of total supply as
    diamond.
    """
    carriers = spec["carriers"]
    horizons = [int(h) for h in spec["horizons"]]
    order = list(spec["classes"]) + [OTHER]
    colors = {c: v["color"] for c, v in spec["classes"].items()}
    colors[OTHER] = spec["other_color"]
    labels = spec["case_labels"]
    n = len(horizons)
    # The baseline can show more horizons than the changes
    base_horizons = [int(h) for h in spec.get("baseline_horizons", horizons)]
    nb = len(base_horizons)
    # y of the bars of each horizon, from the top: the baseline bars apart,
    # the lower- and higher-cost runs of a horizon next to each other
    ys = {
        "reference": np.arange(nb) * 1.9,
        "low": np.arange(n) * PAIR_PITCH,
        "high": np.arange(n) * PAIR_PITCH + PAIR_OFFSET,
    }
    # y range of a panel of changes: half a bar pitch beyond the outer bars
    change_span = PAIR_PITCH * (n - 1) + PAIR_OFFSET + 1.2
    bars = {
        key: bar_parts(d, order)
        for key, d in df.groupby(["carrier", "technology", "case", "planning_horizon"])
    }
    # Blocks of panel rows under a heading each: the baseline, the single
    # technologies and the combined ones
    changes = ["low", "high"]
    blocks = [
        (spec["titles"][0], [("Baseline", ["reference"])], None),
        (spec["titles"][1], [(t, changes) for t in spec["technologies"]], None),
    ]
    if spec.get("combined"):
        blocks.append(
            (
                spec["titles"][2],
                [(t, changes) for t in spec["combined"]],
                combined_note(df, spec),
            )
        )

    # Net change of total supply of each run; where it stays below
    # net_min_share of the baseline supply in all runs of a carrier, a note
    # says so
    nets = {k: sum(v for _, v in p) for k, p in bars.items() if k[2] != "reference"}
    totals = {
        k[::3]: stack_extent(p)[1] for k, p in bars.items() if k[2] == "reference"
    }
    net_share = {
        carrier: max(
            abs(v) / totals[(carrier, k[3])] for k, v in nets.items() if k[0] == carrier
        )
        for carrier in carriers
    }
    show_net = {c: net_share[c] >= spec["net_min_share"] for c in carriers}
    # Range of the baseline (with room for the totals beside the bars) and of
    # the changes of each carrier, the width of each column in proportion to
    # the range of its changes, so all changes are on one scale
    baseline_ranges, ranges = {}, {}
    for carrier in carriers:
        top = max(v for k, v in totals.items() if k[0] == carrier)
        baseline_ranges[carrier] = (0, top * 1.15)
        extents = [
            stack_extent(p)
            for k, p in bars.items()
            if k[0] == carrier and k[2] != "reference"
        ]
        low = min(min(e[0] for e in extents), 0)
        high = max(max(e[1] for e in extents), 0)
        span = high - low
        ranges[carrier] = (low - 0.05 * span, high + 0.05 * span)
    spans = [ranges[c][1] - ranges[c][0] for c in carriers]

    fig = plt.figure(figsize=(PAGE_WIDTH, 8.4), facecolor=SURFACE, layout="constrained")
    # Gaps between the carriers and between the panel rows
    fig.get_layout_engine().set(wspace=0.06, hspace=0.012)
    # Panels and legend in a subfigure, so a note can go below the legend
    plots = fig.subfigures(1, 1)
    plots.set_facecolor(SURFACE)
    # A heading row of no height over each block; panel heights in proportion
    # to the y range of a panel, so the bars are as thick in all panels
    rows = []
    for title, panels, note in blocks:
        rows.append(("heading", title, note))
        rows += [("panel", tech, cases) for tech, cases in panels]
    grid = plots.add_gridspec(
        len(rows),
        len(carriers),
        height_ratios=[
            1e-3
            if kind == "heading"
            else (1.9 * nb if cases == ["reference"] else change_span)
            for kind, _, cases in rows
        ],
        width_ratios=spans,
    )
    firsts = {}
    last = max(r for r, row in enumerate(rows) if row[0] == "panel")
    for r, (kind, name, cases) in enumerate(rows):
        if kind == "heading":
            block_heading(plots.add_subplot(grid[r, :]), name, cases)
            continue
        reference = cases == ["reference"]
        for c, carrier in enumerate(carriers):
            ax = plots.add_subplot(grid[r, c])
            unit = display_unit(df[df.carrier == carrier].unit.iloc[0])
            for case in cases:
                bar_horizons = base_horizons if reference else horizons
                for y, h in zip(ys[case], bar_horizons):
                    pos = neg = 0.0
                    for cls, v in bars.get((carrier, name, case, h), []):
                        if abs(v) < 1e-9:
                            continue
                        ax.barh(
                            y,
                            v,
                            left=pos if v > 0 else neg,
                            height=0.72,
                            color=colors[cls],
                            edgecolor=SURFACE,
                            linewidth=0.5,
                            zorder=2,
                        )
                        pos += max(v, 0)
                        neg += min(v, 0)
                    if reference:
                        # The total supply beside the bar
                        ax.annotate(
                            f"{pos:,.0f}",
                            (pos, y),
                            textcoords="offset points",
                            xytext=(2, 0),
                            ha="left",
                            va="center",
                            fontsize=5.5,
                            color=TEXT_SECONDARY,
                        )
                    else:
                        ax.scatter(
                            pos + neg,
                            y,
                            marker="D",
                            s=14,
                            color=TEXT_PRIMARY,
                            edgecolor=SURFACE,
                            linewidth=0.7,
                            zorder=4,
                        )
            ax.axvline(0, color=ZERO, linewidth=0.8, zorder=3)
            style_axis(ax, "x")
            # From the top down
            ax.set_ylim(
                (1.9 * nb - 0.95, -0.95) if reference else (change_span - 0.6, -0.6)
            )
            if c > 0:
                ax.set_yticks(np.concatenate([ys[case] for case in cases]), [])
            else:
                label_rows(ax, name, cases, ys, horizons, base_horizons, labels)
            if reference:
                ax.set_xlim(*baseline_ranges[carrier])
                ax.xaxis.set_major_locator(MultipleLocator(spec["tick_step"]))
                ax.xaxis.set_major_formatter(lambda v, _: f"{v:,.0f}")
                ax.set_title(
                    f"{carrier} supply [{unit}]",
                    fontsize=7,
                    color=TEXT_PRIMARY,
                    pad=4,
                )
                continue
            # The changes of a carrier on one axis, signed, labelled at the
            # bottom only
            if carrier in firsts:
                ax.sharex(firsts[carrier])
            else:
                firsts[carrier] = ax
                ax.set_xlim(*ranges[carrier])
                ax.xaxis.set_major_locator(MultipleLocator(spec["tick_step"]))
                ax.xaxis.set_major_formatter(lambda v, _: signed(v))
            if r < last:
                ax.tick_params(axis="x", labelbottom=False)
            else:
                # A blank line below, which keeps a gap to the legend
                ax.set_xlabel(
                    f"Change of {carrier.lower()} supply [{unit}]\n ",
                    fontsize=6.5,
                    color=TEXT_PRIMARY,
                    labelpad=4,
                )

    # Other in the legend only where it shows; else a note on what it holds
    other = df[(df["class"] == OTHER) & (df.value.abs() > 0.05)]
    other_max = (
        other.groupby(["carrier", "technology", "case", "planning_horizon"])
        .value.sum()
        .abs()
        .max()
        if not other.empty
        else 0.0
    )
    hidden = other_max < spec["other_min"]
    present = set(df.loc[df.value.abs() > 1e-6, "class"])
    names = [c for c in order if c in present and not (c == OTHER and hidden)]
    # Notes below the legend: what Other holds and which carriers barely
    # change their total supply
    notes = []
    if not other.empty:
        # The groups of Other, largest first
        size = other.assign(a=other.value.abs()).groupby("group").a.sum()
        named = [g for g in size.sort_values(ascending=False).index if g != OTHER]
        groups = [g[0].lower() + g[1:] for g in named]
        if OTHER in set(other.group):
            groups.append("other small sources")
        listed = (
            ", ".join(groups[:-1]) + " and " + groups[-1]
            if len(groups) > 1
            else groups[0]
        )
        unit = display_unit(other.unit.iloc[0])
        notes.append(
            f"Not visible at this scale: {listed}, together at most "
            f"{other_max:,.0f} {unit} per bar."
            if hidden
            else f"Other: {listed}."
        )
    for carrier in carriers:
        if not show_net[carrier]:
            largest = max(abs(v) for k, v in nets.items() if k[0] == carrier)
            unit = display_unit(df[df.carrier == carrier].unit.iloc[0])
            notes.append(
                f"Net change of total {carrier.lower()} supply below "
                f"{spec['net_min_share']:.0%} of the baseline in all scenarios (at most "
                f"{largest:,.0f} {unit})."
            )
    if notes:
        fig.supxlabel("\n".join(notes), fontsize=6, color=TEXT_SECONDARY)
    # One legend row per set of carriers a class shows in: those of one carrier
    # (in the order of the rows of panels), then those of all, with the net
    # change; classes in stack order within a row
    shown = df[df.value.abs() > 1e-6].groupby("class").carrier.unique()
    net = "Net change of total supply"
    groups = {(c,): c for c in carriers} | {tuple(carriers): "Both"}
    rows = []
    for key, heading in groups.items():
        members = [
            c for c in names if tuple(sorted(shown[c], key=carriers.index)) == key
        ]
        entries = [(Patch(color=colors[c]), c) for c in members]
        if key == tuple(carriers):
            # Its label drawn with the marker, so it does not widen a column
            entries.append((NetChangeHandle(net), ""))
        if entries:
            rows.append([(blank_handle(), f"{heading}:")] + entries)
    placed = {label for row in rows for _, label in row}
    if missing := [c for c in names if c not in placed]:
        raise ValueError(f"Classes shown in only some carriers: {missing}.")
    ncols = max(len(r) for r in rows)
    rows = [r + [(blank_handle(), "")] * (ncols - len(r)) for r in rows]
    # Legends fill column by column
    entries = [row[i] for i in range(ncols) for row in rows]
    legend = plots.legend(
        [h for h, _ in entries],
        [label for _, label in entries],
        loc="outside lower center",
        ncols=ncols,
        frameon=False,
        labelcolor=TEXT_PRIMARY,
        fontsize=6.5,
        handlelength=1.0,
        handletextpad=0.4,
        columnspacing=1.1,
        handler_map={NetChangeHandle: NetChangeHandle},
    )
    headings = {f"{h}:" for h in groups.values()}
    for text in legend.get_texts():
        if text.get_text() in headings:
            text.set_fontweight("bold")
            text.set_color(TEXT_SECONDARY)
    return fig


def label_rows(
    ax: plt.Axes,
    name: str,
    cases: list[str],
    ys: dict[str, np.ndarray],
    horizons: list[int],
    base_horizons: list[int],
    labels: dict[str, str],
) -> None:
    """
    Labels the bars of a panel of the first column: the year of each bar of the
    reference run; else the case of each bar, the year left of each pair and
    the name of the technology left of the years.
    """
    ticks = np.concatenate([ys[case] for case in cases])
    if cases == ["reference"]:
        ax.set_yticks(ticks, [str(h) for h in base_horizons])
        ax.tick_params(axis="y", labelsize=6.5, labelcolor=TEXT_PRIMARY)
        return
    ax.set_yticks(ticks, [labels[case] for case in cases for _ in ys[case]])
    ax.tick_params(axis="y", labelsize=5, pad=2)
    centers = np.mean([ys[case] for case in cases], axis=0)
    for y, h in zip(centers, horizons):
        ax.annotate(
            str(h),
            (0, y),
            xycoords=("axes fraction", "data"),
            textcoords="offset points",
            xytext=(-17, 0),
            ha="right",
            va="center",
            fontsize=6.5,
            color=TEXT_PRIMARY,
        )
    ax.set_ylabel(
        name,
        rotation=0,
        ha="right",
        va="center",
        fontsize=7,
        color=TEXT_PRIMARY,
        linespacing=1.1,
        labelpad=24,
    )


def block_heading(ax: plt.Axes, title: str, note: str | None = None) -> None:
    """
    Writes the heading of a block of panels, and a note below it, centred on
    an axes of no height across the panels, which keeps room for them in the
    layout with an invisible text of as many lines (in the size of the
    heading, about 1.4 lines of the note each).
    """
    ax.axis("off")
    lines = title.count("\n") + 1
    if note:
        lines += 0.7 * (note.count("\n") + 1)
    reserve = "\n".join(["X"] * (int(lines + 0.99) + 1))
    ax.text(0.5, 0.5, reserve, alpha=0, fontsize=8.5, va="center")
    text = dict(
        xycoords="axes fraction",
        textcoords="offset points",
        ha="center",
        annotation_clip=False,
    )
    if not note:
        ax.annotate(
            title,
            (0.5, 0.5),
            xytext=(0, 0),
            va="center",
            fontsize=8.5,
            color=TEXT_PRIMARY,
            fontweight="bold",
            linespacing=1.15,
            **text,
        ).set_in_layout(False)
        return
    # The heading and the note, together centred on the axes
    height = 8.5 * 1.2 * (title.count("\n") + 1) + 6 * 1.2 * (note.count("\n") + 1)
    top = height / 2
    ax.annotate(
        title,
        (0.5, 0.5),
        xytext=(0, top),
        va="top",
        fontsize=8.5,
        color=TEXT_PRIMARY,
        fontweight="bold",
        linespacing=1.15,
        **text,
    ).set_in_layout(False)
    ax.annotate(
        note,
        (0.5, 0.5),
        xytext=(0, top - 8.5 * 1.2 * (title.count("\n") + 1) - 3),
        va="top",
        fontsize=6,
        color=TEXT_SECONDARY,
        linespacing=1.2,
        **text,
    ).set_in_layout(False)


def combined_note(df: pd.DataFrame, spec: dict) -> str:
    """
    Returns the note on the combined technologies: per carrier, the share of
    each group of note_class in its supply, from the lowest to the highest in
    the bars of the combined runs; the groups that supply in a single
    technology run but not in the combined ones; then note_text.
    """
    cfg = spec["combined_note"]
    names = cfg.get("names", {})

    def name(group: str) -> str:
        return names.get(group, group[0].lower() + group[1:])

    def listing(items: list[str]) -> str:
        return (
            items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
        )

    keys = ["carrier", "group", "case", "planning_horizon"]
    cls = df[df["class"] == cfg["class"]]
    together = cls[cls.technology.isin(spec["combined"])]
    together = together.groupby(keys).value.sum().reset_index()
    total = together.groupby(["carrier", "case", "planning_horizon"]).value
    together["share"] = 100 * together.value / total.transform("sum")
    lines = []
    for carrier in spec["carriers"]:
        d = together[together.carrier == carrier]
        share = d.groupby("group").share.agg(["min", "max"]).round()
        share = share[share["max"] >= 1].sort_values("max", ascending=False)
        items = [
            f"{name(g)} {lo:.0f}%" if lo == hi else f"{name(g)} {lo:.0f}–{hi:.0f}%"
            for g, (lo, hi) in share.iterrows()
        ]
        lines.append(f"{carrier}: {', '.join(items)}")
    # Groups that supply in a single technology run, but not together
    single = cls[~cls.technology.isin(spec["combined"]) & (cls.value.abs() > 1)]
    supplying = together.groupby("group").value.sum().abs() > 1
    nones = [g for g in single.group.unique() if not supplying.get(g, False)]
    last = [cfg.get("text", "")]
    if nones:
        none = listing([name(g) for g in nones])
        last.insert(0, f"{none[0].upper() + none[1:]} supply none;")
    return "\n".join([cfg["lead"]] + lines + [" ".join(last).strip()])


class NetChangeHandle:
    """
    Legend handle of the net change: a diamond with its label drawn beside it
    in the handle box, so the label does not set the width of its column.
    """

    def __init__(self, label: str):
        self.label = label

    @staticmethod
    def legend_artist(legend, orig_handle, fontsize, handlebox):
        x0, y0 = -handlebox.xdescent, -handlebox.ydescent
        width, height = handlebox.width, handlebox.height
        marker = plt.Line2D(
            [x0 + width / 2],
            [y0 + height / 2],
            marker="D",
            linestyle="",
            color=TEXT_PRIMARY,
            markersize=4,
        )
        text = plt.Text(
            x0 + width + legend.handletextpad * fontsize,
            y0 + height / 2,
            orig_handle.label,
            va="center",
            ha="left",
            fontsize=fontsize,
            color=TEXT_PRIMARY,
        )
        handlebox.add_artist(marker)
        handlebox.add_artist(text)
        return marker


def blank_handle() -> Patch:
    """Returns an invisible legend handle, for headings and empty cells."""
    return Patch(facecolor="none", edgecolor="none")


# --- land use figure ----------------------------------------------------------


def bar_runs(spec: dict) -> list[tuple[str, str, str]]:
    """
    Returns the (technology, case, run) of each bar: the reference run (case
    reference), then the lower- and higher-cost run (case low or high) of each
    technology and of the combined technologies.
    """
    techs = spec["technologies"] | spec.get("combined", {})
    return [("Baseline", "reference", spec["reference"])] + [
        (tech, case, run)
        for tech, runs in techs.items()
        for case, run in parse_row(runs).items()
    ]


def capacities(folder: Path, spec: dict) -> pd.DataFrame:
    """
    Returns the electricity capacity (MW) of each carrier in the runs of the
    bars, from csvs/statistics/optimal_capacities_<horizon>.csv of each run
    (export_statistics). The runs are in the prefix folder of the set
    (results/<prefix>/<run>/, with the set in
    results/<prefix>/comparison_plots/<set>/); else in statistics-<run>/ of the
    set folder.
    """
    horizons = [int(h) for h in spec["horizons"]]
    base_horizons = [int(h) for h in spec.get("baseline_horizons", horizons)]
    rows = []
    for tech, case, run in bar_runs(spec):
        for h in base_horizons if case == "reference" else horizons:
            name = f"optimal_capacities_{h}.csv"
            paths = [
                folder.parents[1] / run / "csvs" / "statistics" / name,
                folder / f"statistics-{run}" / "statistics" / name,
            ]
            fn = next((p for p in paths if p.exists()), None)
            if fn is None:
                raise FileNotFoundError(
                    f"No capacities of {run} in {h}: none of {[str(p) for p in paths]}"
                )
            d = pd.read_csv(fn)
            d = d[d.panel == "Electricity"].groupby("carrier").value.sum()
            rows += [
                {
                    "technology": tech,
                    "case": case,
                    "run": run,
                    "planning_horizon": h,
                    "carrier": carrier,
                    "value": v,
                }
                for carrier, v in d.items()
            ]
    return pd.DataFrame(rows)


def land_use(cap: pd.DataFrame, spec: dict) -> pd.DataFrame:
    """
    Returns the land (thousand km2) of each class per measure: the capacity of
    each carrier of the class over its density (MW/km2) in the measure.
    """
    carrier_class = {c: k for k, v in spec["classes"].items() for c in v["carriers"]}
    d = cap[cap.carrier.isin(carrier_class)]
    parts = []
    for measure in spec["measures"]:
        density = measure["densities"]
        if missing := set(carrier_class) - set(density):
            raise ValueError(f"No density of {sorted(missing)} in {measure['title']}.")
        parts.append(
            d.assign(
                measure=measure["title"],
                value=d.value / d.carrier.map(density) / 1e3,
                **{"class": d.carrier.map(carrier_class)},
            )
        )
    keys = ["measure", "technology", "case", "run", "planning_horizon", "class"]
    return pd.concat(parts).groupby(keys, sort=False).value.sum().reset_index()


def rooftop_share(cap: pd.DataFrame, spec: dict) -> str:
    """Returns the range of the share of rooftop PV in all PV over the bars."""
    cfg = spec["rooftop"]
    pv = cap[cap.carrier.isin(cfg["of"])].pivot_table(
        index=["technology", "case", "planning_horizon"],
        columns="carrier",
        values="value",
        aggfunc="sum",
        fill_value=0.0,
    )
    share = (100 * pv[cfg["carrier"]] / pv.sum(axis=1)).round()
    lo, hi = share.min(), share.max()
    return f"{lo:.0f}%" if lo == hi else f"{lo:.0f}–{hi:.0f}%"


def plot_land_use(df: pd.DataFrame, cap: pd.DataFrame, spec: dict) -> plt.Figure:
    """
    Draws the land of each class as horizontal stacked bars, one column per
    measure of land: the reference run per horizon on top, below the lower-
    and higher-cost run of each technology and, apart, of the combined
    technologies. With change, the runs show their change from the reference
    run of the same horizon (on an axis of their own), with the net change as
    diamond and in percent beside the bar; else their land, with the total
    beside the bar and the reference run marked on it.
    """
    change = spec.get("change", False)
    measures = spec["measures"]
    horizons = [int(h) for h in spec["horizons"]]
    base_horizons = [int(h) for h in spec.get("baseline_horizons", horizons)]
    order = list(spec["classes"])
    colors = {c: v["color"] for c, v in spec["classes"].items()}
    labels = spec["case_labels"]
    n, nb = len(horizons), len(base_horizons)
    ys = {
        "reference": np.arange(nb) * 1.9,
        "low": np.arange(n) * PAIR_PITCH,
        "high": np.arange(n) * PAIR_PITCH + PAIR_OFFSET,
    }
    change_span = PAIR_PITCH * (n - 1) + PAIR_OFFSET + 1.2
    bars = {
        key: d.set_index("class").value.reindex(order, fill_value=0.0)
        for key, d in df.groupby(["measure", "technology", "case", "planning_horizon"])
    }
    totals = {k: v.sum() for k, v in bars.items()}
    changes = ["low", "high"]
    blocks = [
        (spec["titles"][0], [("Baseline", ["reference"])]),
        (spec["titles"][1], [(t, changes) for t in spec["technologies"]]),
    ]
    if spec.get("combined"):
        blocks.append((spec["titles"][2], [(t, changes) for t in spec["combined"]]))
    # Room for the totals beside the bars; columns as wide as their range
    tops = {
        m["title"]: max(
            max(
                v
                for k, v in totals.items()
                if k[0] == m["title"] and not (change and k[2] != "reference")
            ),
            m.get("reference", {}).get("value", 0),
        )
        * 1.12
        for m in measures
    }
    # Change of each class from the reference run of the same horizon, and
    # the range of the changes of each measure, with room for the labels
    deltas = {
        k: v - bars[(k[0], "Baseline", "reference", k[3])]
        for k, v in bars.items()
        if k[2] != "reference"
    }
    ranges = {}
    for m in measures:
        d = [v for k, v in deltas.items() if k[0] == m["title"]]
        low = min(min(v.clip(upper=0).sum() for v in d), 0)
        high = max(max(v.clip(lower=0).sum() for v in d), 0)
        span = high - low
        ranges[m["title"]] = (low - 0.14 * span, high + 0.14 * span)

    fig = plt.figure(figsize=(PAGE_WIDTH, 7.6), facecolor=SURFACE, layout="constrained")
    fig.get_layout_engine().set(wspace=0.06, hspace=0.012)
    plots = fig.subfigures(1, 1)
    plots.set_facecolor(SURFACE)
    rows = []
    for title, panels in blocks:
        rows.append(("heading", title, None))
        rows += [("panel", tech, cases) for tech, cases in panels]
    grid = plots.add_gridspec(
        len(rows),
        len(measures),
        height_ratios=[
            1e-3
            if kind == "heading"
            else (1.9 * nb if cases == ["reference"] else change_span)
            for kind, _, cases in rows
        ],
        width_ratios=spec.get("width_ratios", [1] * len(measures)),
    )
    panel_rows = [r for r, row in enumerate(rows) if row[0] == "panel"]
    firsts = {}
    for r, (kind, name, cases) in enumerate(rows):
        if kind == "heading":
            block_heading(plots.add_subplot(grid[r, :]), name)
            continue
        reference = cases == ["reference"]
        for c, measure in enumerate(measures):
            title = measure["title"]
            ax = plots.add_subplot(grid[r, c])
            for case in cases:
                bar_horizons = base_horizons if reference else horizons
                for y, h in zip(ys[case], bar_horizons):
                    if change and not reference:
                        base = totals[(title, "Baseline", "reference", h)]
                        change_bar(ax, y, deltas[(title, name, case, h)], colors, base)
                        continue
                    left = 0.0
                    for cls, v in bars[(title, name, case, h)].items():
                        if v <= 0:
                            continue
                        ax.barh(
                            y,
                            v,
                            left=left,
                            height=0.72,
                            color=colors[cls],
                            edgecolor=SURFACE,
                            linewidth=0.5,
                            zorder=2,
                        )
                        left += v
                    # Beside the bar; beside the mark of the reference run
                    # where the bar ends too close before it for the label
                    base = totals[(title, "Baseline", "reference", h)]
                    near = not reference and 0 < base - left < 0.12 * tops[title]
                    ax.annotate(
                        f"{left:,.{measure['digits']}f}",
                        (base if near else left, y),
                        textcoords="offset points",
                        xytext=(2, 0),
                        ha="left",
                        va="center",
                        fontsize=5.5,
                        color=TEXT_SECONDARY,
                    )
                    if not reference:
                        # The reference run of the same horizon
                        ax.plot(
                            [base, base],
                            [y - 0.5, y + 0.5],
                            color=TEXT_PRIMARY,
                            linewidth=1.1,
                            solid_capstyle="butt",
                            zorder=4,
                        )
            if (ref := measure.get("reference")) and (reference or not change):
                ax.axvline(
                    ref["value"],
                    color=AXIS,
                    linewidth=0.8,
                    linestyle=(0, (3, 2)),
                    zorder=1,
                )
                if r == panel_rows[0]:
                    ax.annotate(
                        ref["label"],
                        (ref["value"], 1),
                        xycoords=("data", "axes fraction"),
                        textcoords="offset points",
                        xytext=(3, -1),
                        ha="left",
                        va="top",
                        fontsize=5.5,
                        color=TEXT_SECONDARY,
                    )
            ax.axvline(0, color=ZERO, linewidth=0.8, zorder=3)
            style_axis(ax, "x")
            ax.set_ylim(
                (1.9 * nb - 0.95, -0.95) if reference else (change_span - 0.6, -0.6)
            )
            if c > 0:
                ax.set_yticks(np.concatenate([ys[case] for case in cases]), [])
            else:
                label_rows(ax, name, cases, ys, horizons, base_horizons, labels)
            # One scale per measure (and one for its changes), labelled below
            # the baseline and the last panel, with the title over the baseline
            scale = (title, change and not reference)
            if scale in firsts:
                ax.sharex(firsts[scale])
            else:
                firsts[scale] = ax
                if scale[1]:
                    ax.set_xlim(*ranges[title])
                    ax.xaxis.set_major_locator(
                        MultipleLocator(
                            measure.get("change_tick_step", measure["tick_step"])
                        )
                    )
                    ax.xaxis.set_major_formatter(lambda v, _: signed(v))
                else:
                    ax.set_xlim(0, tops[title])
                    ax.xaxis.set_major_locator(MultipleLocator(measure["tick_step"]))
                    ax.xaxis.set_major_formatter(lambda v, _: f"{v:,.0f}")
                if reference:
                    ax.set_title(title, fontsize=7, color=TEXT_PRIMARY, pad=4)
            if not reference and r != panel_rows[-1]:
                ax.tick_params(axis="x", labelbottom=False)
            elif r == panel_rows[-1]:
                # A blank line below, which keeps a gap to the legend
                label = measure.get("change_label", "") if change else ""
                ax.set_xlabel(
                    f"{label}\n ", fontsize=6.5, color=TEXT_PRIMARY, labelpad=4
                )

    notes = [line.format(rooftop=rooftop_share(cap, spec)) for line in spec["notes"]]
    fig.supxlabel("\n".join(notes), fontsize=6, color=TEXT_SECONDARY)
    present = set(df.loc[df.value > 1e-9, "class"])
    entries = [(Patch(color=colors[c]), c) for c in order if c in present]
    if change:
        entries.append((NetChangeHandle("Net change"), ""))
    else:
        entries.append(
            (
                plt.Line2D(
                    [],
                    [],
                    marker="|",
                    linestyle="",
                    markersize=7,
                    markeredgewidth=1.1,
                    color=TEXT_PRIMARY,
                ),
                "Baseline of the same year",
            )
        )
    plots.legend(
        [h for h, _ in entries],
        [label for _, label in entries],
        loc="outside lower center",
        ncols=len(entries),
        frameon=False,
        labelcolor=TEXT_PRIMARY,
        fontsize=6.5,
        handlelength=1.0,
        handletextpad=0.4,
        columnspacing=1.6,
        handler_map={NetChangeHandle: NetChangeHandle},
    )
    return fig


def change_bar(
    ax: plt.Axes,
    y: float,
    delta: pd.Series,
    colors: dict[str, str],
    reference: float,
) -> None:
    """
    Draws the change of each class as a stacked bar from zero (increases right,
    decreases left), the net change as diamond and in percent of the
    reference beside the outer end of the bar on its side.
    """
    pos = neg = 0.0
    for cls, v in delta.items():
        if abs(v) < 1e-9:
            continue
        ax.barh(
            y,
            v,
            left=pos if v > 0 else neg,
            height=0.72,
            color=colors[cls],
            edgecolor=SURFACE,
            linewidth=0.5,
            zorder=2,
        )
        pos += max(v, 0)
        neg += min(v, 0)
    net = pos + neg
    ax.scatter(
        net,
        y,
        marker="D",
        s=14,
        color=TEXT_PRIMARY,
        edgecolor=SURFACE,
        linewidth=0.7,
        zorder=4,
    )
    ax.annotate(
        f"{signed(100 * net / reference)}%",
        (neg if net < 0 else pos, y),
        textcoords="offset points",
        xytext=(-4 if net < 0 else 4, 0),
        ha="right" if net < 0 else "left",
        va="center",
        fontsize=5.5,
        color=TEXT_SECONDARY,
    )


# --- main ---------------------------------------------------------------------


def parse_sets(config_sets: dict[str, str], overrides: list[str]) -> dict[str, Path]:
    """Returns the folder of each scenario set, from the config and --set name=path."""
    sets = {name: Path(path) for name, path in config_sets.items()}
    for item in overrides:
        name, _, path = item.partition("=")
        if not path:
            raise ValueError(f"--set takes name=path, got {item}.")
        sets[name] = Path(path)
    return sets


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--config", default="config/catf_model/report_figures.yaml")
    parser.add_argument(
        "--set",
        action="append",
        default=[],
        metavar="NAME=PATH",
        help="Folder with the comparison CSVs of a scenario set.",
    )
    parser.add_argument("--out", default="results/catf/report_figures")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    logger.setLevel(logging.INFO)

    config = yaml.safe_load(Path(args.config).read_text())
    sets = parse_sets(config["sets"], args.set)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    used = {
        resolve(run, s["set"])[0]
        for spec in config["sensitivity"].values()
        for s in spec["sections"].values()
        for row in s["rows"].values()
        for run in parse_row(row).values()
    } | {
        s["set"]
        for spec in config["sensitivity"].values()
        for s in spec["sections"].values()
    }
    used |= {
        resolve(spec["display_reference"], "")[0]
        for spec in config["sensitivity"].values()
    }
    co2_prices = config.get("co2_price_ceiling", {})
    metrics = {
        name: load_metrics(sets[name], co2_prices.get(name, 1000))
        for name in sorted(used)
    }

    for name, spec in config["sensitivity"].items():
        df = sensitivity_changes(spec, metrics)
        run_set, run = resolve(spec["display_reference"], "")
        fig = plot_sensitivity(df, spec, metrics[run_set].loc[run])
        save(fig, out, name, df.round({"change": 3, "relative": 3}))

    mix = config.get("supply_mix")
    if mix:
        balances = pd.read_csv(sets[mix["set"]] / "energy_balances_summary.csv")
        df = supply_mix(balances, mix)
        save(plot_supply_mix(df, mix), out, mix["file"], df.round({"value": 3}))

    land = config.get("land_use")
    if land:
        cap = capacities(sets[land["set"]], land)
        df = land_use(cap, land)
        fig = plot_land_use(df, cap, land)
        save(fig, out, land["file"], df.round({"value": 3}))


if __name__ == "__main__":
    main()
