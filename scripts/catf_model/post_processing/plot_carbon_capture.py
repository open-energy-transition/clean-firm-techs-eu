# SPDX-FileCopyrightText: clean-firm-techs-eu authors
#
# SPDX-License-Identifier: MIT
"""
Plots where CO2 is captured in all runs and planning horizons of a scenario set.

Reads the energy balances of every run and planning horizon
(``csvs/energy_balances/<horizon>.csv`` of ``export_energy_balances``) and, per
panel set in ``catf_model.post_processing.carbon_capture.panels`` (e.g. cement
and processes, industrial heat, gas supply, hydrogen), sums the supply (positive
balance) of the carriers of each segment at its bus carriers, e.g. the fuel
delivered for industrial heat by plants with and without carbon capture. The
CO2 captured of a panel is the CO2 its plants send to the ``co2 stored`` bus.

The figure has one block of panels per panel set, top to bottom, and one column
per planning horizon. Each block has a stacked bar per run, grouped in the
sections and with the labels of ``catf_model.post_processing.run_labels``, with
the CO2 captured (Mt) at the end of the bar. Runs of the set that are not in a section
are added at the end under their own name.

Also writes the plotted values as a long-format CSV with the columns scenario,
planning_horizon, panel, segment, value and unit; the CO2 captured of a panel is
the segment ``CO2 captured`` (Mt CO2), and the CO2 captured by all plants, also
those of no panel, is the panel ``All plants``.
"""

import logging
import textwrap

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from scripts._helpers import configure_logging, set_scenario_config

logger = logging.getLogger(__name__)

# Full page width of the report (A4 with 2.5 cm margins), in inches
PAGE_WIDTH = 6.3
# Height of a row of bars and of a section heading, in inches
ROW_HEIGHT = 0.1

SURFACE = "#ffffff"
TEXT_PRIMARY = "#191919"
TEXT_SECONDARY = "#5c5c5c"
GRID = "#e6e6e6"

CAPTURED = "CO2 captured"
ALL_PLANTS = "All plants"
CO2_STORED = "co2 stored"
OTHER_SECTION = "Other runs"
# Segment whose color the CO2 captured numbers take
CAPTURE_SEGMENT = "Fitted with carbon capture"
# Characters per line of the notes
NOTE_WIDTH = 165

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.size": 6,
        "axes.titlesize": 6.5,
        "xtick.labelsize": 5.5,
        "ytick.labelsize": 6,
        "legend.fontsize": 6,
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


def row_layout(sections: dict, runs: list[str]) -> list[tuple[str, str | None, str]]:
    """
    Returns the rows top to bottom as (kind, run, label): a section heading
    ("head") before the runs ("run") of each section that has runs in the set.
    Runs of the set in no section come last, under their own name.
    """
    listed = {run for section in sections.values() for run in section}
    sections = dict(sections)
    other = [run for run in runs if run not in listed]
    if other:
        sections[OTHER_SECTION] = {run: run for run in other}
    rows = []
    for section, members in sections.items():
        present = [(run, label) for run, label in members.items() if run in runs]
        if not present:
            continue
        rows.append(("head", None, section))
        rows += [("run", run, label) for run, label in present]
    return rows


# --- figure -------------------------------------------------------------------


def y_positions(rows: list[tuple]) -> np.ndarray:
    """Returns the y of each row, top to bottom, with a gap before each section heading."""
    y, out = 0.0, []
    for i, (kind, _, _) in enumerate(rows):
        if kind == "head" and i:
            y -= 0.6
        out.append(y)
        y -= 1
    return np.array(out)


def plot_carbon_capture(
    df: pd.DataFrame,
    rows: list[tuple],
    horizons: list[int],
    panels: dict,
    colors: dict[str, str],
    notes: list[str],
) -> plt.Figure:
    """Plots one block of stacked bars per panel and one column per horizon, each horizon on its own scale."""
    ys = y_positions(rows)
    run_rows = [(y, run) for y, (kind, run, _) in zip(ys, rows) if kind == "run"]
    ylim = (ys[-1] - 0.6, ys[0] + 0.6)
    rows_height = (ylim[1] - ylim[0]) * ROW_HEIGHT
    notes = [textwrap.fill(note, NOTE_WIDTH) for note in notes]
    note_lines = sum(note.count("\n") + 1 for note in notes)

    # Layout in inches, top to bottom
    head, title, ticks, gap = 0.3, 0.2, 0.16, 0.14
    legend, note_line = 0.32, 0.095
    height = (
        head
        + len(panels) * (title + rows_height + ticks + gap)
        + legend
        + note_lines * note_line
        + 0.1
    )
    fig = plt.figure(figsize=(PAGE_WIDTH, height), facecolor=SURFACE)
    left, right, wspace = 0.3, 0.98, 0.025
    width = (right - left - wspace * (len(horizons) - 1)) / len(horizons)

    values = df.set_index(["panel", "scenario", "planning_horizon", "segment"]).value
    used = []
    top = height - head
    for p, (panel, spec) in enumerate(panels.items()):
        segments = list(spec["segments"])
        data = values.loc[panel].unstack("segment")
        totals = data[segments].sum(axis=1)
        bottom = top - title - rows_height
        fig.text(
            0.01,
            (top - title / 2) / height,
            panel,
            ha="left",
            va="center",
            fontsize=7,
            fontweight="bold",
            color=TEXT_PRIMARY,
        )
        fig.text(
            left - 0.01,
            (top - title / 2) / height,
            spec["unit"],
            ha="right",
            va="center",
            fontsize=5.5,
            color=TEXT_SECONDARY,
        )
        for h, horizon in enumerate(horizons):
            # Scale of each horizon, as the supply differs much between horizons
            xmax = totals.xs(horizon, level="planning_horizon").max() or 1
            ax = fig.add_axes(
                [
                    left + h * (width + wspace),
                    bottom / height,
                    width,
                    rows_height / height,
                ]
            )
            ax.set_facecolor(SURFACE)
            ax.grid(axis="x", color=GRID, linewidth=0.5, zorder=0)
            ax.tick_params(colors=TEXT_SECONDARY, length=0, pad=1.5)
            for side in ["top", "right", "left", "bottom"]:
                ax.spines[side].set_visible(False)

            for y, run in run_rows:
                row = data.loc[(run, horizon)]
                start = 0.0
                for segment in segments:
                    value = row[segment]
                    if value <= 0:
                        continue
                    ax.barh(
                        y,
                        value,
                        left=start,
                        height=0.72,
                        color=colors[segment],
                        linewidth=0,
                        zorder=3,
                    )
                    start += value
                    # Only segments large enough to see are in the legend
                    if value >= 0.005 * xmax and segment not in used:
                        used.append(segment)
                captured = row[CAPTURED]
                if round(captured) > 0:
                    ax.text(
                        start + 0.015 * xmax,
                        y,
                        f"{captured:,.0f}",
                        va="center",
                        ha="left",
                        fontsize=5.5,
                        fontweight="bold",
                        color=colors[CAPTURE_SEGMENT],
                        zorder=4,
                    )

            ax.set_xlim(0, xmax * 1.2)
            ax.set_ylim(*ylim)
            ax.xaxis.set_major_locator(plt.MaxNLocator(3))
            ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:,.0f}"))
            ax.set_yticks(ys)
            if h == 0:
                labels = ax.set_yticklabels([label for _, _, label in rows])
                for label, (kind, _, _) in zip(labels, rows):
                    if kind == "head":
                        label.set_fontweight("bold")
                        label.set_color(TEXT_SECONDARY)
                    else:
                        label.set_color(TEXT_PRIMARY)
            else:
                ax.set_yticklabels([])
            if p == 0:
                fig.text(
                    left + h * (width + wspace) + width / 2,
                    (height - head / 2) / height,
                    str(horizon),
                    ha="center",
                    va="center",
                    fontsize=7,
                    fontweight="bold",
                    color=TEXT_PRIMARY,
                )
        top = bottom - ticks - gap

    # Legend of the segments shown, in the order of the colors, and of the CO2
    # captured at the bar ends
    used = [segment for segment in colors if segment in used]
    handles = [
        plt.Rectangle((0, 0), 1, 1, color=colors[segment], linewidth=0)
        for segment in used
    ]
    handles.append(plt.Line2D([], [], linestyle="none"))
    fig.legend(
        handles,
        used + [f"Numbers in bold: {CAPTURED} [Mt]"],
        loc="center",
        bbox_to_anchor=(0.5, (top + gap - legend / 2) / height),
        ncol=4,
        frameon=False,
        handlelength=1,
        handleheight=1,
        columnspacing=1.2,
    )
    fig.text(
        0.5,
        0.05 / height,
        "\n".join(notes),
        ha="center",
        va="bottom",
        fontsize=5.5,
        color=TEXT_SECONDARY,
        linespacing=1.35,
    )
    return fig


def sequestration_note(potential: dict, horizons: list[int]) -> str:
    """Returns the note on the limit of the CO2 stored per horizon, from the sector config."""
    limits = {int(y): v for y, v in potential.items()}
    shown = [h for h in horizons if h in limits]
    if not shown:
        return ""
    values = " / ".join(f"{limits[h]:,.0f}" for h in shown)
    years = " / ".join(str(h) for h in shown)
    return (
        f"CO2 stored from all plants, including those not shown, is limited to "
        f"{values} Mt in {years}."
    )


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
    horizons = [int(h) for h in snakemake.params.planning_horizons]
    panels = config["panels"]

    df = carbon_capture_table(snakemake.input.balances, runs, horizons, panels)
    rows = row_layout(snakemake.params.run_labels, runs)
    notes = list(config.get("notes", []))
    note = sequestration_note(snakemake.params.sequestration_potential, horizons)
    if note:
        notes.append(note)

    fig = plot_carbon_capture(df, rows, horizons, panels, config["colors"], notes)
    fig.savefig(snakemake.output.plot, dpi=300, facecolor=SURFACE)
    plt.close(fig)
    logger.info(
        f"Plotted the carbon capture of {len(runs)} runs to {snakemake.output.plot}."
    )

    df.round({"value": 3}).to_csv(snakemake.output.csv, index=False)
