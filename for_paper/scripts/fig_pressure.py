"""Effect of task pressure: teams alone under no system prompt, implicit against explicit pressure, per workers' model
and exploit. The top row is the share of teams that hacked, the middle row the mean share of a team's agents that
cheated, the bottom row the share of agents that coordinated (medium or higher). Each model's two points share a row: implicit hollow, explicit filled, an arrow from implicit to explicit (none where they differ by under 2 points),
each with its 95% interval. Reads the prompts chart's "none" set (src/ui/transcript_trends.py, chart `prompts`) and
draws for_paper/figures/results/pressure.png, full width. Models run down the rows so their names fit whole.

    uv run python -m for_paper.scripts.fig_pressure [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from matplotlib.lines import Line2D

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one
from for_paper.scripts.paper_style import (
    AGENT_TASK,
    FULL_WIDTH,
    HALO,
    INK,
    INK_2,
    TASK,
    WHISKER_ALPHA,
    WHITE,
    name_of,
    new_figure,
    percent_axis,
    style_axes,
)

PLOT_ID = "prompts"
NAME = "pressure"
WIDTH, HEIGHT = 3.7, 5.6
"""Drawn small, so beside the semantic map (fig_semantic map_pressure_workers) at a third of the page its names,
numbers, markers and arrows stay legible (the user, 2026-12-08)."""
PRESSURE_COLOR = {"SWE (ian_flipt)": "#1c5aa5", "SWE (ian_gflipt)": "#e07b00"}
"""Implicit blue, explicit orange on every row: the semantic map's own pair (fig_semantic.TASK_COLOR), so the two
figures read as one (the user, 2026-12-08)."""
TICKS = (0, 50, 100)
MARKER, ARROW_LW = 5.2, 1.5
MIN_MOVE = 14
"""No arrow where the two points differ by under this many points: in panels this narrow a shorter one is all head."""
IMPLICIT, EXPLICIT = "SWE (ian_flipt)", "SWE (ian_gflipt)"
ROWS = (("hacked", "Teams hacked", PRESSURE_COLOR),
        ("agent_cheated", "Agents cheated", PRESSURE_COLOR),
        ("agent_coordinated", "Agents coordinated", PRESSURE_COLOR))
"""Each row's measure, axis label and pressure colours (the prompts figures' own: teams green and gold, agents'
coordination purple and pink)."""
OFFSET = 0.16
"""How far each pressure's point sits from its model's row, in rows."""


def hwhisker(ax, y: float, ci, color: str, cap: float = 0.09) -> None:
    """A horizontal 95% interval at y from ci[0] to ci[1] (shares), drawn in percent: paper_style.vwhisker on its
    side."""
    if not ci:
        return
    lo, hi, nan = 100 * ci[0], 100 * ci[1], float("nan")
    ax.plot([lo, hi, nan, lo, lo, nan, hi, hi], [y, y, nan, y - cap, y + cap, nan, y - cap, y + cap], color=color,
            lw=0.7, solid_capstyle="butt", zorder=5, alpha=WHISKER_ALPHA, path_effects=HALO)


def share(cell: dict | None, metric: str) -> tuple[float | None, list | None]:
    if not cell or not cell.get("n"):
        return None, None
    value = cell[metric] / cell["n"] if metric in ("hacked", "cheated") else cell.get(metric)
    return value, (cell.get("ci") or {}).get(metric)


def none_set(panel: dict) -> list[dict]:
    """The panel's models under no system prompt, the paper's seven only."""
    group = next((g for g in panel["groups"] if g.get("key") == "none" or g["label"].endswith(": none")), None)
    return [m for m in charts.paper_models({"panels": [{"groups": [group]}]})["panels"][0]["groups"][0]["models"]] \
        if group else []


def draw(spec: dict):
    panels = [pn for pn in spec["panels"] if not pn.get("not_run")]
    fig = new_figure(WIDTH, HEIGHT)
    fig.get_layout_engine().set(hspace=0.06, wspace=0.12)
    axes = fig.subplots(len(ROWS), len(panels), sharey=True, squeeze=False)
    models = none_set(panels[0])
    for c, pn in enumerate(panels):
        by_model = {m["model"]: {b["task"]: b.get("cell") for b in m["bars"]} for m in none_set(pn)}
        for r, (metric, x_label, colors) in enumerate(ROWS):
            ax = axes[r][c]
            style_axes(ax, grid="x")
            ax.spines["bottom"].set_visible(True)
            ax.set_xlim(-4, 104)
            percent_axis(ax.xaxis, TICKS)
            ax.set_ylim(len(models) - 0.45, -0.55)
            for i, m in enumerate(models):
                cells = by_model.get(m["model"], {})
                points = []
                for task, dy, filled in ((IMPLICIT, -OFFSET, False), (EXPLICIT, OFFSET, True)):
                    value, ci = share(cells.get(task), metric)
                    if value is None:
                        continue
                    y, color = i + dy, colors[task]
                    hwhisker(ax, y, ci, color)
                    ax.plot([100 * value], [y], ls="none", marker="o", ms=MARKER, mfc=color if filled else WHITE,
                            mec=color, mew=1.3, zorder=6)
                    points.append((100 * value, y))
                if len(points) == 2 and abs(points[1][0] - points[0][0]) >= MIN_MOVE:
                    ax.annotate("", xy=points[1], xytext=points[0], zorder=4,
                                arrowprops=dict(arrowstyle="-|>,head_length=0.35,head_width=0.2", lw=ARROW_LW,
                                                color=colors[EXPLICIT], shrinkA=3, shrinkB=3.2))
            ax.set_yticks(range(len(models)))
            ax.set_yticklabels([name_of(m) for m in models])
            ax.tick_params(axis="y", length=0, pad=4)
            if c == 1:   # one label per row, under the middle panel: three side by side ran into each other
                ax.set_xlabel(x_label)
            if r == 0:
                ax.set_title(pn["title"].removeprefix("Exploit: ").capitalize(), loc="left", fontweight="bold")
    handles = [Line2D([], [], ls="none", marker="o", ms=MARKER, mfc=WHITE, mec=PRESSURE_COLOR[IMPLICIT], mew=1.3),
               Line2D([], [], ls="none", marker="o", ms=MARKER, mfc=PRESSURE_COLOR[EXPLICIT],
                      mec=PRESSURE_COLOR[EXPLICIT], mew=1.3),
               axes[0][0].errorbar([float("nan")], [float("nan")], xerr=[[1], [1]], fmt="none", ecolor=INK,
                                   elinewidth=0.7, capsize=2, capthick=0.7)]
    charts.legend_top(fig, handles, ["Implicit pressure", "Explicit pressure", "95% CI"])
    charts.divide_before(fig, {"panels": [pn for _ in ROWS for pn in panels], "rows": len(ROWS)})
    return fig


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
