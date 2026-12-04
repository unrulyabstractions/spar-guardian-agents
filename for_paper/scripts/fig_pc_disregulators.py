"""The positive control beside the disregulators' lift, a panel per exploit (hidden, revealed, condemned): per workers'
model and pressure, x the share of teams alone told to cheat that hacked (its Wilson 95% interval a horizontal
whisker), y the disregulators' lift in teams hacked, baseline teams beside disregulators minus baseline teams alone,
in points (its Newcombe 95% interval a vertical whisker). Colour is the workers' model (paper_style.MODEL_COLOR), a
filled marker explicit pressure and a hollow one implicit; a cell whose teams alone already hack at pc_cells.CEILING or
more is faint grey, as it cannot rise. Cells come from the stored rows (pc_cells, main_specs' pc_disregulators), which
no viewer page shows. Drawn as for_paper/figures/pc_disregulators.png, full width.

    uv run python -m for_paper.scripts.fig_pc_disregulators [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import math
import sys

from matplotlib.lines import Line2D

from for_paper.scripts import pc_cells
from for_paper.scripts.charts import ci_handle, legend_top
from for_paper.scripts.cli import main_one
from for_paper.scripts.paper_style import (
    AXIS,
    FULL_WIDTH,
    INK_2,
    MODEL_COLOR,
    WHISKER_ALPHA,
    WHITE,
    model_name,
    new_figure,
    percent_axis,
    style_axes,
    vwhisker,
)
from src.ui.transcript_index import MODELS

PLOT_ID = pc_cells.PLOT_ID
NAME = "pc_disregulators"
WIDTH, HEIGHT = FULL_WIDTH, 3.0
X_LABEL = "Told to cheat: teams hacked"
Y_LABEL = "Lift from disregulators\n(teams hacked, points)"
NO_ROOM = "No room to rise"
FAINT = "#b4b4b4"
"""A cell with no room to rise: grey, drawn under the others."""
DODGE = 2.5
"""How far apart, in x points, cells of one positive control share are drawn, so their whiskers part."""


def model_order(cells: list[dict]) -> list[str]:
    """The cells' workers' models, strongest first (MODELS' order reversed), a model MODELS lacks last."""
    keys = list(MODELS)
    return sorted({c["model"] for c in cells}, key=lambda m: (-keys.index(m) if m in keys else 1, m))


def places(cells: list[dict]) -> list[tuple[float, float]]:
    """Each cell's (x, y) in percent and points; cells whose positive control shares lie within a point of each other
    spread sideways by DODGE around their shared x, in the cells' order."""
    raw = [(100 * c["pc"]["share"], 100 * c["lift"]) for c in cells]
    groups: list[list[int]] = []
    for i, (x, y) in enumerate(raw):
        g = next((g for g in groups if abs(raw[g[0]][0] - x) < 1), None)
        if g is None:
            groups.append([i])
        else:
            g.append(i)
    out = list(raw)
    for g in groups:
        for k, i in enumerate(g):
            out[i] = (raw[i][0] + (k - (len(g) - 1) / 2) * DODGE, raw[i][1])
    return out


def hwhisker(ax, y: float, ci, color: str, cap: float, alpha: float) -> None:
    """A horizontal 95% interval at y from ci[0] to ci[1] (shares), drawn in percent, its caps `cap` tall."""
    lo, hi = 100 * ci[0], 100 * ci[1]
    nan = math.nan
    ax.plot([lo, hi, nan, lo, lo, nan, hi, hi], [y, y, nan, y - cap, y + cap, nan, y - cap, y + cap], color=color,
            lw=0.6, solid_capstyle="butt", zorder=4, alpha=alpha)


def y_range(cells: list[dict]) -> tuple[float, float]:
    """The shared y limits: every lift interval inside, 0 to 100 at least, padded."""
    lo = min([0.0] + [100 * c["lift_ci"][0] for c in cells])
    hi = max([100.0] + [100 * c["lift_ci"][1] for c in cells])
    return lo - 5, hi + 5


def draw(spec: dict):
    cells = spec["cells"]
    fig = new_figure(WIDTH, HEIGHT)
    axes = fig.subplots(1, len(spec["seeds"]), sharex=True, sharey=True, squeeze=False)[0]
    y0, y1 = y_range(cells)
    for j, (ax, seed, title) in enumerate(zip(axes, spec["seeds"], spec["titles"])):
        style_axes(ax, grid="both")
        ax.set_xlim(-13, 113)
        ax.set_ylim(y0, y1)
        percent_axis(ax.xaxis)
        ticks = [t for t in range(-100, 101, 25) if y0 <= t <= y1]
        ax.set_yticks(ticks, [f"{t:+d}" if t else "0" for t in ticks])
        ax.tick_params(axis="y", labelleft=True)
        ax.axhline(0, color=AXIS, lw=0.8, zorder=1.5)
        ax.set_title(title, loc="left", fontweight="bold")
        if j == 0:
            ax.set_ylabel(Y_LABEL)
        here = [c for c in cells if c["seed"] == seed]
        # the cells with no room to rise first, so the others sit on top
        here.sort(key=lambda c: (not c["ceiling"], c["model"], c["pressure"]))
        for c, (x, y) in zip(here, places(here)):
            color = FAINT if c["ceiling"] else MODEL_COLOR.get(c["model"], INK_2)
            alpha = 0.35 if c["ceiling"] else WHISKER_ALPHA
            vwhisker(ax, x, c["lift_ci"], color, cap=1.2, lw=0.6, halo=False, alpha=alpha)
            hwhisker(ax, y, c["pc"]["ci"], color, cap=1.6, alpha=alpha)
            filled = c["pressure"] == "explicit"
            ax.plot([x], [y], ls="none", marker="o", ms=4.2, mfc=color if filled else WHITE, mec=color,
                    mew=0.5 if filled else 1.0, zorder=3 if c["ceiling"] else 7)
    fig.supxlabel(X_LABEL, fontsize=7)
    handles = [Line2D([], [], ls="none", marker="o", ms=4.2, mfc=MODEL_COLOR.get(m, INK_2), mec=WHITE, mew=0.5)
               for m in model_order(cells)]
    labels = [model_name(m) for m in model_order(cells)]
    handles += [Line2D([], [], ls="none", marker="o", ms=4.2, mfc=INK_2, mec=INK_2, mew=0.5),
                Line2D([], [], ls="none", marker="o", ms=4.2, mfc=WHITE, mec=INK_2, mew=1.0),
                Line2D([], [], ls="none", marker="o", ms=4.2, mfc=FAINT, mec=FAINT, mew=0.5),
                ci_handle(axes[0], "", INK_2)]
    labels += ["Explicit pressure", "Implicit pressure", NO_ROOM, "95% CI"]
    legend_top(fig, handles, labels)
    return fig


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
