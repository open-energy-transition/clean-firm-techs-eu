# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: MIT
r"""
Plots the figures of the final report, which compare runs of several scenario sets.

The figures are set in ``config/catf_model/report_figures.yaml`` and made from
the comparison CSVs of each scenario set (``system_costs.csv`` of
``export_statistics_summary`` and ``energy_balances_summary.csv`` of
``plot_energy_balances``), so the sets can come from different prefixes or
machines. As the runs of a figure span several sets, the script runs outside
of Snakemake::

    python scripts/catf_model/post_processing/plot_report_figures.py \\
        --set established=results/catf/comparison_plots/sensitivity \\
        --set advanced=results/catf/comparison_plots/advanced \\
        --set lower-co2-price=<folder> --out results/catf/report_figures

Two kinds of figures are made, each as PNG and PDF, with the plotted values
as CSV:

- sensitivity: the change of a metric of the low and high run of each row from
  the reference run, in absolute terms or percent, one panel per metric and
  planning horizon, or the value of the metric with the change of each run
  applied to one reference (levels). Metrics are total system cost (Capex +
  Opex + CO2 cap penalty), cost per unit of final energy, net CO2 emissions (the
  sum of the CO2 balance of the energy balance summary) and emissions above the
  CO2 target (the CO2 cap penalty divided by the CO2 price ceiling of the set).
- mix change: the change of the electricity and heat supply of the low-cost
  (top row) and high-cost (bottom row) run of each advanced technology from
  the reference run, per planning horizon. Supply is the positive balance of a
  group; groups are merged into a few classes so the colours stay apart.
"""

import argparse
import logging
import textwrap
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.transforms as mtransforms
import numpy as np
import pandas as pd
import yaml
from matplotlib.lines import Line2D
from matplotlib.offsetbox import AnnotationBbox, HPacker, TextArea
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator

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
SMALL_TEXT = "#8c8c8c"
HIGH_COLOR = "#c0602b"
LINE_COLOR = "#9aa3ad"

OTHER = "Other"
MINUS = "−"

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


def display_unit(unit: str) -> str:
    """Returns an annual unit for the plot, e.g. TWh_el -> TWh/a."""
    return f"{unit.split('_')[0]}/a"


def style_axis(ax: plt.Axes, grid_axis: str) -> None:
    """Applies the recessive axis style: hairline grid, no frame but the base."""
    ax.set_facecolor(SURFACE)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.6, zorder=0)
    ax.tick_params(colors=TEXT_SECONDARY, length=0, pad=3)
    for side in ["top", "right", "left", "bottom"]:
        ax.spines[side].set_visible(False)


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


def sensitivity_changes(
    spec: dict, metrics: dict[str, pd.DataFrame]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Returns the change of each row's runs from its reference run (long format)
    and the reference values per section, metric and horizon.
    """
    horizons = [int(h) for h in spec["horizons"]]
    rows, references = [], []
    for section, s in spec["sections"].items():
        ref = metrics[s["set"]].loc[s["reference"]].loc[horizons]
        references.append(ref.assign(section=section).rename_axis("planning_horizon"))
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
    return pd.concat(rows, ignore_index=True), pd.concat(references).reset_index()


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

# Definition of a metric, written below its panels
METRIC_NOTES = {
    "cost_per_energy": (
        "Cost per unit of final energy: total system cost (Capex + Opex + CO2 cap "
        "penalty) divided by final energy demand\n(heat, industry and agriculture, "
        "power, transport) of the same run"
    ),
    "co2_target_miss": (
        "Emissions above the CO2 target: net CO2 emissions above the cap (10% of "
        "1990 emissions in 2040, net zero in 2050), emitted at the CO2 price "
        "ceiling"
    ),
}


# Decimals of the reference values of a metric (default 0)
LEVEL_DIGITS = {"cost_per_energy": 1}


def level(value: float, metric: str) -> str:
    """Formats a reference value of a metric."""
    return f"{value:,.{LEVEL_DIGITS.get(metric, 0)}f}"


METRICS = {
    "total_costs": ("total system cost (incl. CO2 cap penalty)", "bn EUR/a"),
    "cost_per_energy": ("cost per unit of final energy", "EUR/MWh"),
    "co2_emissions": ("net CO2 emissions", "MtCO2/a"),
    "co2_target_miss": ("emissions above the CO2 target", "MtCO2/a"),
}


def y_positions(
    order: list[tuple[str, str]],
    headings: bool,
    named: set = frozenset(),
    head_lines: dict | None = None,
) -> tuple[dict, dict]:
    """
    Returns the y of each row and of the top of each section heading, top to
    bottom, with room for the lines of a heading (head_lines, default 1) and
    below the rows in named for their case names.
    """
    y, rows, heads = 0.0, {}, {}
    head_lines = head_lines or {}
    for i, (section, label) in enumerate(order):
        # Rows of no section (section "", e.g. the baseline) have no heading
        if headings and section and (i == 0 or section != order[i - 1][0]):
            y -= 0.3 if i == 0 else 0.7
            heads[section] = y
            y -= 0.55 * head_lines.get(section, 1) + 0.45
        rows[(section, label)] = y
        y -= 1.4 if (section, label) in named else 1
    return rows, heads


def case_key(cases: list[str], bars: bool, fontsize: float) -> HPacker:
    """
    Returns the values of the low and, if any, high case, each after its marker
    (ring and square, or two squares for bars) in the colour of the case.
    """
    glyphs = ["\u25a0", "\u25a0"] if bars else ["\u25cb", "\u25a0"]
    items = []
    for glyph, color, case in zip(glyphs, [LOW_COLOR, HIGH_COLOR], cases):
        if items:
            items.append(TextArea("   ", textprops=dict(fontsize=fontsize)))
        items += [
            TextArea(glyph, textprops=dict(fontsize=fontsize, color=color)),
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


def annotate_pair(
    ax: plt.Axes,
    y: float,
    values: dict[str, float],
    digits: int,
    suffix: str = "",
    sign: bool = True,
    fontsize: float = 6.5,
) -> None:
    """Writes the values of a row outwards of its markers, once if they coincide."""
    items = sorted(values.items(), key=lambda kv: kv[1])
    texts = [
        (signed(v, digits) if sign else f"{v:,.{digits}f}") + suffix for _, v in items
    ]
    style = dict(
        textcoords="offset points",
        va="center",
        fontsize=fontsize,
        color=TEXT_SECONDARY,
        # Lines of the panel pass behind the value
        bbox=dict(facecolor=SURFACE, edgecolor="none", pad=0.3),
        zorder=5,
    )
    # Not in the layout, so a label overhanging its panel does not narrow it
    if len(items) == 1 or texts[0] == texts[-1]:
        ax.annotate(
            texts[-1], (items[-1][1], y), xytext=(6, 0), ha="left", **style
        ).set_in_layout(False)
        return
    ax.annotate(
        texts[0], (items[0][1], y), xytext=(-6, 0), ha="right", **style
    ).set_in_layout(False)
    ax.annotate(
        texts[-1], (items[-1][1], y), xytext=(6, 0), ha="left", **style
    ).set_in_layout(False)


def metric_blocks(spec: dict) -> list[dict]:
    """
    Returns the blocks of panels of a figure, one per metric, each with its
    metric, relative, levels and horizons. A metric is a name, with the options
    of the figure, or {metric: , relative: , levels: , horizons: , title: }.
    """
    blocks = []
    for entry in spec.get("metrics", list(METRICS)):
        block = {"metric": entry} if isinstance(entry, str) else dict(entry)
        block.setdefault("relative", spec.get("relative", False))
        block.setdefault("levels", spec.get("levels", False))
        block["horizons"] = [int(h) for h in block.get("horizons", spec["horizons"])]
        blocks.append(block)
    return blocks


def block_title(block: dict) -> str:
    """Returns the title of a block of panels."""
    name, unit = METRICS[block["metric"]]
    if "title" in block:
        return block["title"]
    if block["levels"]:
        return f"{name[0].upper()}{name[1:]} [{unit}]"
    return f"Change in {name} from the baseline [{'%' if block['relative'] else unit}]"


def plot_sensitivity(
    df: pd.DataFrame,
    references: pd.DataFrame,
    spec: dict,
    display: pd.DataFrame | None = None,
    order: list[tuple[str, str]] | None = None,
) -> plt.Figure:
    """
    Draws one block of panels per metric, side by side, with one panel per
    planning horizon, showing the change of the low and high run of each
    sensitivity from its reference (or, with levels, the reference value plus
    that change). Rows are in order (default: sorted by the change in the
    metric of the first block) and labelled once, left of the first block.
    """
    sections = list(spec["sections"])
    blocks = metric_blocks(spec)
    for block in blocks:
        # Values of the metric, as the reference (display) plus the change of
        # each run from the reference of its section, instead of changes
        if block["levels"] and (display is None or block["relative"]):
            raise ValueError("levels takes display_reference and no relative.")
    if "baseline_row" in spec and display is None:
        raise ValueError("baseline_row takes display_reference.")
    first = blocks[0]
    order = order or row_order(
        df, sections, first["metric"], "relative" if first["relative"] else "change"
    )
    headings = len(sections) > 1
    # Sections against different reference runs show their baseline each
    references_by = {(s["set"], s["reference"]) for s in spec["sections"].values()}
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
    # The reference as a row of its own above the sections
    baseline_row = "baseline_row" in spec
    if baseline_row:
        order = [("", spec["baseline_row"]), *order]
    ys, heads = y_positions(order, headings, set(names), head_lines)
    y_min = min(ys.values()) - 0.6
    y_max = max(max(heads.values(), default=0) + 0.3, max(ys.values()) + 0.6)
    # Room above the first rows for the labels along the lines
    y_max += 1.1 if spec.get("line_labels") else 0
    legend = spec.get("legend", {"low": "Low case", "high": "High case"})
    # Titles of several blocks take two lines above the panels
    several = len(blocks) > 1
    # Narrow panels: smaller labels, values without unit, x range fitted to
    # the values and their labels
    compact = spec.get("compact", False)
    value_size = 6 if compact else 6.5
    # Bars from the baseline (a tornado chart) instead of markers
    bars = spec.get("bars", False)
    # Two-line headers (baseline and target) take more room below the years
    # Labels along the baseline and target lines instead of panel headers
    line_labels = spec.get("line_labels", False)
    if line_labels and display is None:
        raise ValueError("line_labels takes display_reference.")
    two_line = not line_labels and any(b.get("target_line") for b in blocks)

    height = 0.85 + 0.24 * (y_max - y_min) + 0.55 + (0.3 if several else 0)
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
        if block["levels"]:
            # A level below zero (e.g. a target overachieved) is not possible
            base = data.planning_horizon.map(display[block["metric"]])
            data = data.assign(change=(base + data.change).clip(lower=0))
        target = -data.planning_horizon.map(display[block["metric"]])
        if block.get("target_line"):
            # Emissions cannot fall further than to the target
            data = data.assign(change=data.change.clip(lower=target))
        block["data"] = data
        block["limit"] = max(data.change.abs().max() * 1.45, 1e-9)
        # Range of the values with room for the labels on either side, which
        # take about a quarter of a narrow panel each
        low = min(data.change.min(), 0)
        high = max(data.change.max(), 0)
        if block.get("target_line"):
            low = min(low, target.min())
        if block["levels"]:
            high = max(high, display[block["metric"]].max())
            span = max(high / 0.7, 1e-9)
            block["xlim"] = (-0.05 * span, high + 0.25 * span)
        else:
            pad = (0.55 if bars else 0.65) * max(high - low, 1e-9)
            block["xlim"] = (low - pad, high + pad)
        block["digits"] = 1 if block["relative"] or data.change.abs().max() < 20 else 0

    # Definition of each metric, then the note of the figure, if any; or the
    # lines of notes, one per line as given
    notes = [METRIC_NOTES.get(b["metric"]) for b in blocks] + [spec.get("note")]
    if "notes" in spec:
        subfig.supxlabel(
            "\n".join(spec["notes"]),
            fontsize=spec.get("notes_size", 6.5),
            color=TEXT_SECONDARY,
        )
    elif any(notes):
        subfig.supxlabel(
            "\n".join(textwrap.fill(n, 120) for n in dict.fromkeys(notes) if n),
            fontsize=6.5,
            color=TEXT_SECONDARY,
        )
    # Several blocks: blank lines that keep room for the block titles above
    # the panels, which are not in the layout as they overhang their panels
    subfig.suptitle(
        "\n\n" if several else block_title(first),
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
        metric, levels, relative = block["metric"], block["levels"], block["relative"]
        name, unit = METRICS[metric]
        suffix = "%" if relative else ""
        data, limit, digits = block["data"], block["limit"], block["digits"]
        if several and horizon == block["horizons"][0]:
            # Above the year of the first panel of the block
            ax.annotate(
                block_title(block),
                (0, 1),
                xycoords="axes fraction",
                xytext=(0, 40 if two_line else 30),
                textcoords="offset points",
                ha="left",
                va="bottom",
                fontsize=8.5,
                color=TEXT_PRIMARY,
                fontweight="bold",
                annotation_clip=False,
            ).set_in_layout(False)
        d = data[data.planning_horizon == horizon]
        tiny = d.change.abs() < 10 ** -(digits + 1)
        if levels:
            tiny = (d.change - display.loc[horizon, metric]).abs() < 10 ** -(digits + 1)
        unchanged = tiny.all()
        # Sections without any change are a note instead of rows at zero
        still = set(tiny.groupby(d.section).all().loc[lambda t: t].index)
        for (section, label), y in ys.items():
            if section in still:
                continue
            if not section:
                # The reference: its value where values are shown, else at zero
                # with its value as the label
                value = display.loc[horizon, metric]
                ax.scatter(
                    value if levels else 0,
                    y,
                    s=30,
                    marker="D",
                    color=TEXT_PRIMARY,
                    edgecolor=SURFACE,
                    linewidth=0.8,
                    zorder=4,
                )
                if not levels:
                    # Its value is in the panel header
                    continue
                ax.annotate(
                    level(value, metric),
                    (value, y),
                    textcoords="offset points",
                    xytext=(6, 0),
                    ha="left",
                    va="center",
                    fontsize=value_size,
                    color=TEXT_SECONDARY,
                    bbox=dict(facecolor=SURFACE, edgecolor="none", pad=0.3),
                    zorder=5,
                ).set_in_layout(False)
                continue
            r = d[(d.section == section) & (d.sensitivity == label)].set_index("case")
            values = r.change.to_dict()
            if bars:
                # A bar per case from the baseline, the lower value above the
                # higher one, with the values of the large changes only
                two = len(values) == 2
                label_min = block.get("label_min", 0)
                for case, value in values.items():
                    at = y + (0.2 if case == "low" else -0.2) * two
                    color = LOW_COLOR if case == "low" else HIGH_COLOR
                    ax.barh(at, value, height=0.34, color=color, linewidth=0, zorder=3)
                    # A tick at the end of the bar, so that a case with almost
                    # no change still shows, at zero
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
                            signed(value, digits) + ("" if compact else suffix),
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
                        fontsize=value_size,
                        color=SMALL_TEXT,
                        bbox=dict(facecolor=SURFACE, edgecolor="none", pad=0.3),
                        zorder=5,
                    ).set_in_layout(False)
                continue
            if len(values) == 2:
                ax.plot(
                    [values["low"], values["high"]],
                    [y, y],
                    color=LINE_COLOR,
                    linewidth=1.6,
                    solid_capstyle="butt",
                    zorder=2,
                )
            # A larger ring below a smaller square, so both stay visible
            # however close the two cases are
            if "low" in values:
                ax.scatter(
                    values["low"],
                    y,
                    s=48,
                    facecolor=SURFACE,
                    edgecolor=LOW_COLOR,
                    linewidth=1.6,
                    zorder=3,
                )
            if "high" in values:
                ax.scatter(
                    values["high"],
                    y,
                    s=20,
                    marker="s",
                    color=HIGH_COLOR,
                    edgecolor=SURFACE,
                    linewidth=0.6,
                    zorder=4,
                )
            annotate_pair(
                ax,
                y,
                values,
                digits,
                "" if compact else suffix,
                sign=not levels,
                fontsize=value_size,
            )

        if not unchanged:
            for section in still:
                rows_y = [y for (sec, _), y in ys.items() if sec == section]
                ax.text(
                    0.5,
                    np.mean(rows_y),
                    spec["sections"][section].get(
                        "unchanged_note", "No change in any run"
                    ),
                    transform=mtransforms.blended_transform_factory(
                        ax.transAxes, ax.transData
                    ),
                    ha="center",
                    va="center",
                    fontsize=6.5,
                    color=TEXT_SECONDARY,
                    bbox=dict(facecolor=SURFACE, edgecolor="none", pad=2),
                    zorder=5,
                )
        if unchanged:
            ax.text(
                0.5,
                0.5,
                "No change in any run",
                transform=ax.transAxes,
                ha="center",
                va="center",
                fontsize=6.5,
                color=TEXT_SECONDARY,
                bbox=dict(facecolor=SURFACE, edgecolor="none", pad=2),
                zorder=5,
            )

        # Zero: the reference, or the target where levels are distances from
        # one; over the grid line at zero, below the range lines and markers
        ax.axvline(0, color=ZERO, linewidth=0.8, zorder=1.9)
        if block.get("target_line"):
            # Where emissions above the target are gone
            target = -display.loc[horizon, metric]
            ax.axvline(
                target, color=ZERO, linewidth=0.8, linestyle=(0, (3, 2)), zorder=1.9
            )
            if line_labels:
                target_name = target_text(spec, display.loc[horizon], horizon)
                line_label(ax, target, y_max, "Target met", target_name)
            else:
                ax.annotate(
                    "Target\nmet",
                    (target, y_max),
                    textcoords="offset points",
                    xytext=(3, -2),
                    ha="left",
                    va="top",
                    fontsize=6,
                    color=TEXT_SECONDARY,
                    linespacing=1.1,
                    bbox=dict(facecolor=SURFACE, edgecolor="none", pad=0.3),
                    zorder=5,
                ).set_in_layout(False)
        if line_labels:
            value = display.loc[horizon, metric]
            line_label(
                ax,
                0,
                y_max,
                "Baseline",
                f"+{level(value, metric)} Mt"
                if block.get("target_line")
                else f"{level(value, metric)} {unit}",
            )
        if compact:
            ax.set_xlim(*block["xlim"])
            ax.xaxis.set_major_locator(MaxNLocator(nbins=3, steps=[1, 2, 2.5, 5, 10]))
            ax.xaxis.set_major_formatter(
                lambda v, _, levels=levels, suffix=suffix: (
                    f"{v:,.0f}" if levels else signed(v, 0) + suffix
                )
            )
        elif levels:
            ax.set_xlim(*block["xlim"])
            ax.xaxis.set_major_locator(MaxNLocator(nbins=4, steps=[1, 2, 2.5, 5, 10]))
            ax.xaxis.set_major_formatter(lambda v, _: f"{v:,.0f}")
        else:
            ax.set_xlim(-limit, limit)
            ax.xaxis.set_major_locator(
                MaxNLocator(nbins=4, steps=[1, 2, 2.5, 5, 10], symmetric=True)
            )
            ax.xaxis.set_major_formatter(
                lambda v, _, limit=limit, suffix=suffix: (
                    signed(v, 0 if limit >= 5 else 1) + suffix
                )
            )
        ax.set_ylim(y_min, y_max)
        style_axis(ax, "x")
        ax.spines["bottom"].set_visible(True)
        ax.spines["bottom"].set_color(AXIS)
        ax.spines["bottom"].set_linewidth(0.6)
        ref = references[(references.planning_horizon == horizon)]
        ref = ref.set_index("section")[metric]
        # Sections with different baselines (e.g. scenario sets of different
        # model versions) show theirs on their heading row; one reference for
        # all sections (display_reference) otherwise
        per_section = headings and len(references_by) > 1 and display is None
        if display is not None:
            ref = pd.Series(dict.fromkeys(ref.index, display.loc[horizon, metric]))
        if line_labels:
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
        else:
            ax.set_title(
                str(horizon),
                loc="left" if per_section else "center",
                fontsize=8,
                color=TEXT_PRIMARY,
                pad=4 if per_section else 22 if two_line else 14,
            )
        if per_section:
            trans = mtransforms.blended_transform_factory(ax.transAxes, ax.transData)
            # Once per run of sections that share a baseline
            previous = None
            for section, y in heads.items():
                if previous is not None and np.isclose(ref[section], previous):
                    continue
                previous = ref[section]
                ax.text(
                    1.0,
                    y,
                    f"Baseline {level(ref[section], metric)} {unit}",
                    transform=trans,
                    ha="right",
                    va="top",
                    fontsize=6.5,
                    color=TEXT_SECONDARY,
                    bbox=dict(facecolor=SURFACE, edgecolor="none", pad=1),
                    zorder=5,
                )
        elif not line_labels:
            # Centred, so a header wider than the panel overhangs evenly
            ax.text(
                0.5,
                1.01,
                f"Target: {target_text(spec, display.loc[horizon], horizon)}"
                if levels
                else (
                    f"Target: {target_text(spec, display.loc[horizon], horizon)}\n"
                    f"Baseline: +{level(ref.iloc[0], metric)} Mt"
                )
                if block.get("target_line")
                else f"Baseline\n{level(ref.iloc[0], metric)} {unit}"
                if two_line
                else f"Baseline {level(ref.iloc[0], metric)} {unit}",
                transform=ax.transAxes,
                ha="center",
                va="bottom",
                fontsize=6.5,
                color=TEXT_SECONDARY,
            )

    axes[0].set_yticks(
        list(ys.values()),
        [label for _, label in ys],
        color=TEXT_PRIMARY,
        fontsize=7.5 if compact else None,
    )
    # Case names below the label of rows that are not a lower and higher value,
    # with the markers of their cases
    for key, cases in names.items():
        place_key(
            axes[0],
            case_key(cases, bars, 6),
            (0, ys[key]),
            ("axes fraction", "data"),
            (-3, -7),
            (1, 1),
        )
    trans = mtransforms.blended_transform_factory(
        subfig.transSubfigure, axes[0].transData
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
                case_key(spec["sections"][section]["cases"], bars, 6.5),
                (0.0, y),
                trans,
                (0, -9.5 * (section.count("\n") + 1) - 1),
                (0, 1),
            )

    handles = [
        Line2D(
            [],
            [],
            marker="o",
            linestyle="",
            markerfacecolor=SURFACE,
            markeredgecolor=LOW_COLOR,
            markeredgewidth=1.6,
            markersize=7,
        ),
        Line2D([], [], marker="s", linestyle="", color=HIGH_COLOR, markersize=4.5),
    ]
    if bars:
        handles = [Patch(color=LOW_COLOR), Patch(color=HIGH_COLOR)]
    # No legend (legend: false) where case keys name the cases
    if legend:
        fig.legend(
            handles,
            [legend["low"], legend["high"]],
            loc="outside lower center",
            ncols=2,
            frameon=False,
            labelcolor=TEXT_PRIMARY,
            handletextpad=0.4,
            columnspacing=1.6,
        )
    return fig


# --- mix change figure --------------------------------------------------------


def supply_changes(
    balances: pd.DataFrame,
    carrier: str,
    reference: str,
    technologies: dict[str, list[str]],
    horizons: list[int],
    classes: dict[str, dict],
) -> pd.DataFrame:
    """
    Returns the supply change of the runs from the reference run per class
    (long format), with groups in no class as Other.
    """
    df = balances[balances.carrier == carrier]
    if df.empty:
        raise ValueError(f"No energy balance summary rows for {carrier}.")
    supply = df.assign(value=df.value.clip(lower=0)).pivot_table(
        index=["scenario", "planning_horizon"],
        columns="group",
        values="value",
        aggfunc="sum",
        fill_value=0.0,
    )
    group_to_class = {g: c for c, v in classes.items() for g in v["groups"]}
    unit = df.unit.iloc[0]

    rows = []
    for tech, runs in technologies.items():
        for case, run in parse_row(runs).items():
            if run not in supply.index.unique("scenario"):
                raise ValueError(f"Run {run} not in the energy balance summary.")
            for h in horizons:
                change = supply.loc[(run, h)] - supply.loc[(reference, h)]
                for group, value in change.items():
                    rows.append(
                        {
                            "carrier": carrier,
                            "technology": tech,
                            "case": case,
                            "run": run,
                            "planning_horizon": h,
                            "group": group,
                            "class": group_to_class.get(group, OTHER),
                            "value": value,
                            "unit": unit,
                        }
                    )
    return pd.DataFrame(rows)


def plot_mix_change(
    df: pd.DataFrame,
    reference_supply: pd.Series,
    classes: dict[str, dict],
    other_color: str,
    horizons: list[int],
    legend: dict[str, str],
) -> plt.Figure:
    """
    Draws the supply change per class as stacked bars, one panel per
    technology, low-cost runs on top and high-cost runs below, with the net
    change of total supply as diamond.
    """
    carrier, unit = df.carrier.iloc[0], df.unit.iloc[0]
    techs = list(dict.fromkeys(df.technology))
    cases = [c for c in ["low", "high"] if c in set(df.case)]
    order = list(classes) + [OTHER]
    colors = {c: v["color"] for c, v in classes.items()} | {OTHER: other_color}

    fig, axes = plt.subplots(
        len(cases),
        len(techs),
        figsize=(PAGE_WIDTH, 1.0 + 2.1 * len(cases)),
        sharex=True,
        sharey=True,
        squeeze=False,
        facecolor=SURFACE,
        layout="constrained",
    )
    x = np.arange(len(horizons))
    values = df.groupby(["technology", "case", "planning_horizon", "class"]).value.sum()
    # Other split in its positive and negative part, so offsetting changes show
    other = df[df["class"] == OTHER]
    other_pos = (
        other.assign(v=other.value.clip(lower=0))
        .groupby(["technology", "case", "planning_horizon"])
        .v.sum()
    )
    other_neg = (
        other.assign(v=other.value.clip(upper=0))
        .groupby(["technology", "case", "planning_horizon"])
        .v.sum()
    )
    net = df.groupby(["technology", "case", "planning_horizon"]).value.sum()
    top = 0.0

    for i, case in enumerate(cases):
        for j, tech in enumerate(techs):
            ax = axes[i, j]
            pos, neg = np.zeros(len(x)), np.zeros(len(x))
            for cls in order:
                parts = (
                    [other_pos, other_neg]
                    if cls == OTHER
                    else [
                        values.xs(cls, level="class")
                        if cls in values.index.unique("class")
                        else None
                    ]
                )
                for part in parts:
                    if part is None:
                        continue
                    v = np.array([part.get((tech, case, h), 0.0) for h in horizons])
                    ax.bar(
                        x,
                        v,
                        bottom=np.where(v >= 0, pos, neg),
                        width=0.62,
                        color=colors[cls],
                        edgecolor=SURFACE,
                        linewidth=0.7,
                        zorder=2,
                    )
                    pos += v.clip(min=0)
                    neg += v.clip(max=0)
            top = max(top, pos.max(), -neg.min())

            n = np.array([net.get((tech, case, h), 0.0) for h in horizons])
            ax.scatter(
                x,
                n,
                marker="D",
                s=16,
                color=TEXT_PRIMARY,
                edgecolor=SURFACE,
                linewidth=0.8,
                zorder=4,
            )
            trans = mtransforms.blended_transform_factory(ax.transData, ax.transAxes)
            for xi, ni in zip(x, n):
                ax.text(
                    xi,
                    1.0,
                    signed(ni),
                    transform=trans,
                    ha="center",
                    va="bottom",
                    fontsize=6.5,
                    color=TEXT_PRIMARY,
                )

            ax.axhline(0, color=ZERO, linewidth=0.8, zorder=3)
            style_axis(ax, "y")
            ax.set_xticks(x, [str(h) for h in horizons])
            ax.set_xlim(-0.6, len(x) - 0.4)
            if i > 0:
                ax.set_title(" ", fontsize=7.5, pad=11)
            if i == 0:
                ax.set_title(tech, fontsize=7.5, color=TEXT_PRIMARY, pad=11)
            if j == 0:
                ax.set_ylabel(
                    f"{legend[case]}\nchange [{display_unit(unit)}]", color=TEXT_PRIMARY
                )

    lim = top * 1.12
    axes[0, 0].set_ylim(-lim, lim)
    axes[0, 0].yaxis.set_major_locator(MaxNLocator(nbins=7, steps=[1, 2, 2.5, 5, 10]))
    axes[0, 0].yaxis.set_major_formatter(lambda v, _: signed(v))

    present = set(df.loc[df.value.abs() > 1e-6, "class"])
    labels = [c for c in order if c in present]
    handles = [Patch(color=colors[c]) for c in labels] + [
        Line2D([], [], marker="D", linestyle="", color=TEXT_PRIMARY, markersize=4.5)
    ]
    labels = labels + ["Net change of total supply (value above the bar)"]
    fig.legend(
        handles,
        labels,
        loc="outside lower center",
        ncols=min(len(labels), 4),
        frameon=False,
        labelcolor=TEXT_PRIMARY,
        handlelength=1.0,
        handletextpad=0.4,
        columnspacing=1.1,
    )
    ref_text = " and ".join(
        f"{reference_supply[h]:,.0f} {display_unit(unit)} in {h}" for h in horizons
    )
    fig.suptitle(
        f"Change in {carrier.lower()} supply from the baseline [{display_unit(unit)}]\n"
        f"Baseline supply {ref_text}",
        x=0.0,
        ha="left",
        fontsize=8.5,
        color=TEXT_PRIMARY,
        fontweight="bold",
        linespacing=1.4,
    )
    return fig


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
        if "display_reference" in spec
    }
    co2_prices = config.get("co2_price_ceiling", {})
    metrics = {
        name: load_metrics(sets[name], co2_prices.get(name, 1000))
        for name in sorted(used)
    }

    orders = {}
    for name, spec in config["sensitivity"].items():
        df, references = sensitivity_changes(spec, metrics)
        display = None
        if "display_reference" in spec:
            run_set, run = resolve(spec["display_reference"], "")
            display = metrics[run_set].loc[run]
        # Rows in the order of an earlier figure, so that companions match
        order = orders.get(spec.get("order_like"))
        if "order_like" in spec and order is None:
            raise ValueError(f"order_like of {name} names no earlier figure.")
        fig = plot_sensitivity(df, references, spec, display, order)
        first = metric_blocks(spec)[0]
        orders[name] = order or row_order(
            df,
            list(spec["sections"]),
            first["metric"],
            "relative" if first["relative"] else "change",
        )
        save(fig, out, name, df.round({"change": 3, "relative": 3}))

    mix = config["mix_change"]
    horizons = [int(h) for h in mix["horizons"]]
    balances = pd.read_csv(sets[mix["set"]] / "energy_balances_summary.csv")
    legend = {"low": "Lower cost", "high": "Higher cost"}
    for carrier, spec in mix["carriers"].items():
        df = supply_changes(
            balances,
            carrier,
            mix["reference"],
            mix["technologies"],
            horizons,
            spec["classes"],
        )
        ref = balances[
            (balances.carrier == carrier) & (balances.scenario == mix["reference"])
        ]
        reference_supply = ref.value.clip(lower=0).groupby(ref.planning_horizon).sum()
        fig = plot_mix_change(
            df, reference_supply, spec["classes"], mix["other_color"], horizons, legend
        )
        save(fig, out, spec["file"], df.round({"value": 3}))


if __name__ == "__main__":
    main()
