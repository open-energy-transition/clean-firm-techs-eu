# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: MIT
"""
Plots where CO2 is captured in the carbon capture runs, compared with a reference run.

Reads the energy balances of the runs and planning horizons
(``csvs/energy_balances/<horizon>.csv`` of ``export_energy_balances``) and, per
panel set in ``catf_model.post_processing.carbon_capture.panels`` (cement and
processes, industrial heat, gas supply, hydrogen), sums the supply (positive
balance) of the carriers of each segment at its bus carriers, e.g. the fuel
delivered for industrial heat by plants with and without carbon capture. The
CO2 captured of a panel is the CO2 its plants send to the ``co2 stored`` bus.

One figure per entry of ``catf_model.post_processing.carbon_capture.figures``
(e.g. the carbon capture runs, all advanced technologies together) and planning
horizon in ``catf_model.post_processing.carbon_capture.horizons``, in the style
of the report figures: a headline title stating the finding (``titles``), per
panel a stacked bar for the reference run (e.g. baseline) and for each run of the
figure's groups (e.g. low and high cost), with the values in the segments and
the CO2 captured of the row in the column on the right, and a caption (the
figure's ``caption`` and the shared ``caption_notes``) with the CO2 captured by
all plants and the CO2 storage limit filled in.

Also writes the plotted values as a long-format CSV with the columns scenario,
planning_horizon, panel, segment, value and unit; the CO2 captured of a panel is
the segment ``CO2 captured`` (Mt CO2), and the CO2 captured by all plants is the
panel ``All plants``.
"""

import logging
import textwrap

import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import pandas as pd

from scripts._helpers import configure_logging, set_scenario_config

logger = logging.getLogger(__name__)

# Full page width of the report (A4 with 2.5 cm margins), in inches
PAGE_WIDTH = 6.3

SURFACE = "#ffffff"
TEXT_PRIMARY = "#191919"
TEXT_SECONDARY = "#5c5c5c"

CAPTURED = "CO2 captured"
ALL_PLANTS = "All plants"
CO2_STORED = "co2 stored"
# Segment of the plants fitted with carbon capture
CAPTURE_SEGMENT = "Fitted with carbon capture"
# Characters per line of the title and of the caption
TITLE_WIDTH = 75
CAPTION_WIDTH = 130
# Most legend entries in one row; more wrap onto two rows
LEGEND_MAX = 5
# Smallest segment, as a share of the largest bar of the panel, labelled inside
LABEL_MIN = 0.07

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.size": 7,
        "legend.fontsize": 7,
        "pdf.fonttype": 42,
    }
)


# --- data ---------------------------------------------------------------------


def supply(
    balance: pd.DataFrame, bus_carriers: list[str], carriers: list[str]
) -> float:
    """Returns the supply (positive balance) of the carriers at the bus carriers, in millions."""
    rows = balance[
        balance.bus_carrier.isin(bus_carriers) & balance.carrier.isin(carriers)
    ]
    return rows.value.clip(lower=0).sum() / 1e6


def panel_values(balance: pd.DataFrame, panels: dict) -> list[dict]:
    """Returns the value of each segment and the CO2 captured of each panel of one run and horizon."""
    rows = []
    for panel, spec in panels.items():
        for segment, seg in spec["segments"].items():
            value = supply(balance, seg["bus_carriers"], seg["carriers"])
            rows.append(
                dict(panel=panel, segment=segment, value=value, unit=spec["unit"])
            )
        captured = supply(balance, [CO2_STORED], spec.get("captured", []))
        rows.append(dict(panel=panel, segment=CAPTURED, value=captured, unit="Mt CO2"))
    # CO2 captured by all plants, also those of no panel (e.g. biomass-to-methanol)
    stored = balance[balance.bus_carrier == CO2_STORED]
    stored = stored[~stored.carrier.isin(["co2 sequestered"])]
    rows.append(
        dict(
            panel=ALL_PLANTS,
            segment=CAPTURED,
            value=stored.value.clip(lower=0).sum() / 1e6,
            unit="Mt CO2",
        )
    )
    return rows


def carbon_capture_table(
    paths: list[str], runs: list[str], horizons: list[int], panels: dict
) -> pd.DataFrame:
    """Returns the values of all runs and horizons, from balances ordered by run, then horizon."""
    keys = [(run, int(h)) for run in runs for h in horizons]
    if len(paths) != len(keys):
        raise ValueError(f"Expected {len(keys)} energy balances, got {len(paths)}.")
    rows = []
    for (run, horizon), path in zip(keys, paths):
        for row in panel_values(pd.read_csv(path), panels):
            rows.append(dict(scenario=run, planning_horizon=horizon, **row))
    return pd.DataFrame(rows)


def run_rows(reference: str, groups: dict) -> list[tuple[str | None, str, str]]:
    """Returns the rows top to bottom as (group, case, run): the reference run, then the runs of each group."""
    rows = [(None, reference.capitalize(), reference)]
    for group, cases in groups.items():
        rows += [(group, case, run) for case, run in cases.items()]
    return rows


def text_color(color: str) -> str:
    """Returns white on dark and black on light segment colors."""
    r, g, b = mcolors.to_rgb(color)
    return "white" if 0.299 * r + 0.587 * g + 0.114 * b < 0.6 else TEXT_PRIMARY


def plot_horizon(
    values: pd.Series,
    horizon: int,
    rows: list[tuple],
    panels: dict,
    colors: dict[str, str],
    title: str,
    caption: str,
) -> plt.Figure:
    """Plots the panels of one planning horizon, top to bottom, with the CO2 captured on the right."""
    title = textwrap.fill(title, TITLE_WIDTH)
    caption = textwrap.fill(caption, CAPTION_WIDTH)
    title_lines = title.count("\n") + 1
    caption_lines = caption.count("\n") + 1

    # Layout in inches: rows of the reference and of each group, a gap between
    row, gap = 0.22, 0.12
    groups = [g for g in dict.fromkeys(g for g, _, _ in rows) if g is not None]
    ys, y = [], 0.0
    for i, (group, _, _) in enumerate(rows):
        if i and group != rows[i - 1][0]:
            y += gap
        ys.append(y + row / 2)
        y += row
    rows_height = y

    # Segments shown (at least 0.5% of the largest bar of their panel), in color order
    shown = set()
    for panel, spec in panels.items():
        data = (
            values.loc[panel].xs(horizon, level="planning_horizon").unstack("segment")
        )
        bars = data.loc[[run for _, _, run in rows], list(spec["segments"])]
        shown |= set(bars.columns[(bars >= 0.005 * bars.sum(axis=1).max()).any()])
    used = [segment for segment in colors if segment in shown]
    legend_cols = len(used) if len(used) <= LEGEND_MAX else -(-len(used) // 2)
    legend_rows = -(-len(used) // legend_cols) if used else 1

    head = 0.2 + 0.2 * title_lines
    heading_h, panel_gap, caption_line = 0.26, 0.14, 0.126
    legend = 0.1 + 0.2 * legend_rows
    height = (
        head
        + len(panels) * (heading_h + rows_height + panel_gap)
        + legend
        + caption_lines * caption_line
        + 0.12
    )
    fig = plt.figure(figsize=(PAGE_WIDTH, height), facecolor=SURFACE)
    left, right = 0.27, 0.86

    fig.text(
        0.5,
        1 - 0.1 / height,
        title,
        ha="center",
        va="top",
        fontsize=9.5,
        fontweight="bold",
        color=TEXT_PRIMARY,
        linespacing=1.3,
    )
    # Over the CO2 captured column, at the header of the first panel
    fig.text(
        0.99,
        1 - (head + heading_h / 2) / height,
        "CO₂ captured\n[Mt]",
        ha="right",
        va="center",
        fontsize=7.5,
        fontweight="bold",
        color=TEXT_PRIMARY,
    )

    top = height - head
    for panel, spec in panels.items():
        segments = list(spec["segments"])
        data = (
            values.loc[panel].xs(horizon, level="planning_horizon").unstack("segment")
        )
        xmax = max(
            data.loc[[run for _, _, run in rows], segments].sum(axis=1).max(), 1e-9
        )
        # Panel header with its unit, centred over the bars
        fig.text(
            (left + right) / 2,
            (top - heading_h / 2) / height,
            f"{panel} [{spec['unit']}]",
            ha="center",
            va="center",
            fontsize=7.5,
            fontweight="bold",
            color=TEXT_PRIMARY,
        )
        bottom = top - heading_h - rows_height
        ax = fig.add_axes([left, bottom / height, right - left, rows_height / height])
        ax.set_xlim(0, xmax * 1.25)
        ax.set_ylim(rows_height, 0)
        ax.axis("off")
        ax.axvline(0, color=TEXT_SECONDARY, linewidth=0.6)

        for y, (group, case, run) in zip(ys, rows):
            r = data.loc[run]
            start = 0.0
            small_capture = 0.0
            for segment in segments:
                value = r[segment]
                if value <= 0:
                    continue
                color = colors[segment]
                ax.barh(
                    y, value, left=start, height=row * 0.78, color=color, linewidth=0
                )
                if value >= LABEL_MIN * xmax:
                    ax.text(
                        start + value / 2,
                        y,
                        f"{value:,.0f}",
                        ha="center",
                        va="center",
                        fontsize=6.5,
                        fontweight="bold" if segment == CAPTURE_SEGMENT else "normal",
                        color=text_color(color),
                    )
                elif segment == CAPTURE_SEGMENT:
                    small_capture = value
                start += value
            if round(small_capture) > 0:
                ax.text(
                    start + 0.01 * xmax,
                    y,
                    f"{small_capture:,.0f} with capture",
                    ha="left",
                    va="center",
                    fontsize=6.5,
                    color=TEXT_PRIMARY,
                )
            # Case label left of the bar, CO2 captured on the right
            fig.text(
                left - 0.01,
                (bottom + rows_height - y) / height,
                case,
                ha="right",
                va="center",
                fontsize=7 if group is None else 6.5,
                color=TEXT_PRIMARY if group is None else TEXT_SECONDARY,
            )
            captured = r[CAPTURED]
            fig.text(
                0.99,
                (bottom + rows_height - y) / height,
                f"{captured:,.0f}" if round(captured) > 0 else "–",
                ha="right",
                va="center",
                fontsize=7,
                fontweight="bold",
                color=TEXT_PRIMARY,
            )
        # Group labels, centred on the rows of their group
        for group in groups:
            gy = [y for y, (g, _, _) in zip(ys, rows) if g == group]
            fig.text(
                0.01,
                (bottom + rows_height - sum(gy) / len(gy)) / height,
                textwrap.fill(group, 15),
                ha="left",
                va="center",
                fontsize=7,
                color=TEXT_PRIMARY,
            )
        top = bottom - panel_gap

    fig.legend(
        [plt.Rectangle((0, 0), 1, 1, color=colors[s], linewidth=0) for s in used],
        used,
        loc="center",
        bbox_to_anchor=(0.5, (top + panel_gap - legend / 2) / height),
        ncol=legend_cols,
        frameon=False,
        handlelength=1.2,
        handleheight=1.2,
        columnspacing=1.4,
    )
    fig.text(
        0.01,
        0.06 / height,
        caption,
        ha="left",
        va="bottom",
        fontsize=6.5,
        color=TEXT_PRIMARY,
        linespacing=1.45,
    )
    return fig


def amounts(series: pd.Series) -> str:
    """Returns one rounded value, or the range of the values if they differ."""
    low, high = round(series.min()), round(series.max())
    return f"{low:,.0f}" if low == high else f"{low:,.0f}–{high:,.0f}"


def caption_text(
    df: pd.DataFrame,
    horizon: int,
    rows: list[tuple],
    potential: dict,
    caption: str,
    notes: str,
) -> str:
    """Returns the caption with the CO2 captured, the storage limit and the CO2 of no panel filled in."""
    captured = df[
        (df.planning_horizon == horizon) & (df.segment == CAPTURED)
    ].pivot_table(index="scenario", columns="panel", values="value")
    runs = [run for group, _, run in rows if group is not None]
    total = captured.loc[runs, ALL_PLANTS]
    other = total - captured.loc[runs].drop(columns=ALL_PLANTS).sum(axis=1)
    limit = {int(y): v for y, v in potential.items()}.get(horizon)
    text = caption.format(
        horizon=horizon,
        captured=amounts(total),
        other=amounts(other),
        limit=f"{limit:,.0f}" if limit is not None else "–",
    )
    return f"{text} {notes}".strip()


if __name__ == "__main__":
    if "snakemake" not in globals():
        from scripts._helpers import mock_snakemake

        snakemake = mock_snakemake(
            "plot_carbon_capture",
            configfiles=[
                "config/catf_model/config.base.yaml",
                "config/catf_model/config.advanced.yaml",
            ],
        )

    configure_logging(snakemake)
    set_scenario_config(snakemake)

    config = snakemake.params.carbon_capture
    runs = list(snakemake.params.runs)
    horizons = [int(h) for h in config["horizons"]]
    panels = config["panels"]

    df = carbon_capture_table(snakemake.input.balances, runs, horizons, panels)
    values = df.set_index(["panel", "scenario", "planning_horizon", "segment"]).value
    outputs = iter(snakemake.output.plots)
    for name, figure in config["figures"].items():
        rows = run_rows(config["reference"], figure["groups"])
        titles = {int(h): t for h, t in figure["titles"].items()}
        for horizon in horizons:
            caption = caption_text(
                df,
                horizon,
                rows,
                snakemake.params.sequestration_potential,
                figure["caption"],
                config.get("caption_notes", ""),
            )
            output = next(outputs)
            fig = plot_horizon(
                values,
                horizon,
                rows,
                panels,
                config["colors"],
                titles[horizon],
                caption,
            )
            fig.savefig(output, dpi=300, facecolor=SURFACE)
            plt.close(fig)
            logger.info(
                f"Plotted the carbon capture of {name} in {horizon} to {output}."
            )

    df.round({"value": 3}).to_csv(snakemake.output.csv, index=False)
