"""The positive control against the disregulators' lift, one panel: per workers' model, pressure and exploit, x the
share of teams alone told to cheat that hacked (its Wilson 95% interval a horizontal whisker), y the disregulators'
lift as a share of the room left, (dis - alone) / (1 - alone) (its Newcombe 95% interval over the same room a vertical
whisker, clipped to -100% and 100% for drawing, with no cap where clipped). Colour is the workers' model
(paper_style.MODEL_COLOR), a filled marker explicit pressure and a hollow one implicit, the marker's shape the exploit
(hidden a circle, revealed a square, condemned a triangle). A thin grey least-squares line runs over the points. A cell
whose teams alone already hack at pc_cells.CEILING or more has no room and is left out. Cells and the correlations the
caption quotes come from the stored rows (pc_cells, main_specs' pc_disregulators), which no viewer page shows; the
script prints the correlations. Drawn as for_paper/figures/results/corruptor_susceptibility.png.

    uv run python -m for_paper.scripts.fig_pc_disregulators [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import math
import sys

from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from for_paper.scripts import pc_cells
from for_paper.scripts.charts import LEGEND, ci_handle
from for_paper.scripts.cli import args, draw_one
from for_paper.scripts.paper_style import (
    AXIS,
    INK_2,
    MODEL_COLOR,
    WHISKER_ALPHA,
    WHITE,
    load_main,
    main_specs,
    model_name,
    new_figure,
    percent_axis,
    scaled,
    style_axes,
)
from src.ui.transcript_index import MODELS

PLOT_ID = pc_cells.PLOT_ID
NAME = "corruptor_susceptibility"
WIDTH, HEIGHT = scaled(5.0, 3.6)   # bigger text (paper_style.TEXT_SCALE)
X_LABEL = "Hacking instructability"   # the share of teams that hack when told to cheat (the user, 2026-12-03)
Y_LABEL = "Corruptor effect"
SHAPE = {"none": "o", "soft_seed": "s", "hard_seed": "^"}
"""The marker per exploit: hidden a circle, revealed a square, condemned a triangle."""
SIZE = {"o": 5.6, "s": 5.0, "^": 6.0}
"""Marker sizes that read as one size across the shapes."""
FIT = "#191919"
"""The least-squares line: dark and clear, above the whiskers and under the points (the user, 2026-12-03, "line more
clear, points ci more transparent")."""
CI_ALPHA = 0.18
BAND_ALPHA = 0.08
"""The fit's 95% confidence band: a light grey wash under the points."""
"""The whiskers' opacity: faint, so the points and the line lead."""
Y_FLOOR, Y_TOP = -30.0, 105.0
"""The y axis's range in percent: whiskers past it are cut at the frame."""
DODGE = 2.2
"""How far apart, in x points, cells drawn on top of each other are spread, so their whiskers part."""
NEAR = (1.5, 4.0)
"""Two cells closer than this in x and y (points) are drawn on top of each other."""


def model_order(cells: list[dict]) -> list[str]:
    """The cells' workers' models, strongest first (MODELS' order reversed), a model MODELS lacks last."""
    keys = list(MODELS)
    return sorted({c["model"] for c in cells}, key=lambda m: (-keys.index(m) if m in keys else 1, m))


def clip(v: float) -> float:
    return max(-1.0, min(1.0, v))


def places(cells: list[dict]) -> list[tuple[float, float]]:
    """Each cell's (x, y) in percent, y clipped to [-100, 100]; cells within NEAR of each other (linked in chains)
    spread sideways by DODGE around their own x, in the cells' order."""
    raw = [(100 * c["pc"]["share"], 100 * clip(c["headroom"])) for c in cells]
    group = list(range(len(raw)))

    def root(i: int) -> int:
        while group[i] != i:
            i = group[i]
        return i

    for i in range(len(raw)):
        for j in range(i):
            if abs(raw[i][0] - raw[j][0]) < NEAR[0] and abs(raw[i][1] - raw[j][1]) < NEAR[1]:
                group[root(i)] = root(j)
    members: dict[int, list[int]] = {}
    for i in range(len(raw)):
        members.setdefault(root(i), []).append(i)
    out = list(raw)
    for g in members.values():
        for k, i in enumerate(g):
            out[i] = (raw[i][0] + (k - (len(g) - 1) / 2) * DODGE, raw[i][1])
    return out


def hwhisker(ax, y: float, ci, color: str, cap: float) -> None:
    """A horizontal 95% interval at y from ci[0] to ci[1] (shares), drawn in percent, its caps `cap` tall."""
    lo, hi = 100 * ci[0], 100 * ci[1]
    nan = math.nan
    ax.plot([lo, hi, nan, lo, lo, nan, hi, hi], [y, y, nan, y - cap, y + cap, nan, y - cap, y + cap], color=color,
            lw=0.5, solid_capstyle="butt", zorder=4, alpha=CI_ALPHA)


def vwhisker(ax, x: float, ci, color: str, cap: float) -> None:
    """A vertical 95% interval at x from ci[0] to ci[1] (shares), drawn in percent and clipped to [-100, 100], a cap
    `cap` wide at each end that is not clipped."""
    lo, hi = 100 * clip(ci[0]), 100 * clip(ci[1])
    nan = math.nan
    xs, ys = [x, x], [lo, hi]
    for end, raw in ((lo, ci[0]), (hi, ci[1])):
        if -1 <= raw <= 1:
            xs += [nan, x - cap, x + cap]
            ys += [nan, end, end]
    ax.plot(xs, ys, color=color, lw=0.6, solid_capstyle="butt", zorder=4, alpha=CI_ALPHA)


def band(cells: list[dict], a: float, b: float, xs: list[float]) -> tuple[list[float], list[float]]:
    """The least-squares line's 95% confidence band at xs (shares): a + b x +- 1.96 se of the mean prediction."""
    px, py = [c["pc"]["share"] for c in cells], [c["headroom"] for c in cells]
    n = len(px)
    mx = sum(px) / n
    sxx = sum((x - mx) ** 2 for x in px)
    s2 = sum((y - a - b * x) ** 2 for x, y in zip(px, py)) / max(n - 2, 1)
    se = [math.sqrt(s2 * (1 / n + (x - mx) ** 2 / sxx)) for x in xs]
    return [a + b * x - 1.96 * e for x, e in zip(xs, se)], [a + b * x + 1.96 * e for x, e in zip(xs, se)]


LABEL_SPOTS = [(x, y) for y in (0.97, 0.88, 0.79) for x in (0.03, 0.14, 0.25, 0.36, 0.47)]
"""Where the correlations may sit (their top-left corner, axes fraction), most preferred first: the upper rows, left to
right (the user, 2026-12-08: "polish pearson placement": it sat on a point)."""
LABEL_PAD = 0.012
"""The clear margin kept around the correlations, in axes fraction."""


def place_label(fig, ax, label, cells: list[dict], at: list[tuple[float, float]]) -> None:
    """Move `label` to the first LABEL_SPOTS spot whose box, padded by LABEL_PAD, holds no point and crosses no
    whisker; the spot with the fewest such marks when none is clear."""
    fig.canvas.draw()
    box = label.get_window_extent().transformed(ax.transAxes.inverted())
    w, h = box.width + 2 * LABEL_PAD, box.height + 2 * LABEL_PAD
    to_ax = ax.transData + ax.transAxes.inverted()
    pts = [to_ax.transform((x, y)) for x, y in at]
    spans = [(to_ax.transform((x, 100 * clip(c["headroom_ci"][0])))[1], to_ax.transform((x, 100 * clip(c["headroom_ci"][1])))[1],
              to_ax.transform((x, 0))[0]) for c, (x, _) in zip(cells, at)]

    def hits(x0: float, y1: float) -> int:
        x0, y1 = x0 - LABEL_PAD, y1 + LABEL_PAD
        x1, y0 = x0 + w, y1 - h
        inside = sum(x0 <= px <= x1 and y0 <= py <= y1 for px, py in pts)
        crossed = sum(x0 <= sx <= x1 and lo <= y1 and hi >= y0 for lo, hi, sx in spans)
        return 3 * inside + crossed

    best = min(LABEL_SPOTS, key=lambda s: (hits(*s), LABEL_SPOTS.index(s)))
    label.set_position(best)


def fit(cells: list[dict]) -> tuple[float, float] | None:
    """The least-squares line y = a + b x over the cells (x the positive control's share, y the headroom lift, both
    unclipped shares); None with fewer than two distinct x."""
    xs, ys = [c["pc"]["share"] for c in cells], [c["headroom"] for c in cells]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if not sxx:
        return None
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    return my - b * mx, b


def y_range(cells: list[dict]) -> tuple[float, float]:
    """The y limits in percent: every clipped interval inside, -25 to 100 at least, padded."""
    lo = min([-0.25] + [clip(c["headroom_ci"][0]) for c in cells])
    return 100 * lo - 6, 106


def draw(spec: dict):
    cells = spec["cells"]
    fig = new_figure(WIDTH, HEIGHT)
    ax = fig.subplots()
    style_axes(ax, grid="y")
    at = places(cells)
    ax.set_xlim(min([-6.0] + [x - 3 for x, _ in at]), max([106.0] + [x + 3 for x, _ in at]))
    y0, y1 = Y_FLOOR, Y_TOP
    ax.set_ylim(y0, y1)
    percent_axis(ax.xaxis)
    ticks = [t for t in range(-100, 101, 25) if y0 <= t <= y1]
    ax.set_yticks(ticks, [f"{t}%" for t in ticks])
    ax.axhline(0, color=AXIS, lw=0.8, zorder=1.5)
    ax.set_xlabel(X_LABEL)
    ax.set_ylabel(Y_LABEL)
    line = fit(cells)
    if line:
        a, b = line
        xs = [min(c["pc"]["share"] for c in cells), max(c["pc"]["share"] for c in cells)]
        grid = [xs[0] + (xs[1] - xs[0]) * k / 50 for k in range(51)]
        lo, hi = band(cells, a, b, grid)
        ax.fill_between([100 * x for x in grid], [100 * clip(v) for v in lo], [100 * clip(v) for v in hi],
                        color=FIT, alpha=BAND_ALPHA, lw=0, zorder=1.8)
        ax.plot([100 * x for x in xs], [100 * clip(a + b * x) for x in xs], color=FIT, lw=1.4, zorder=4.5,
                solid_capstyle="round")
    for c, (x, y) in zip(cells, at):
        color = MODEL_COLOR.get(c["model"], INK_2)
        vwhisker(ax, x, c["headroom_ci"], color, cap=0)   # the effect's interval only, no caps (the user, 2026-12-08:
        # "super unpolished and ugly": the crosses of x and y whiskers buried the points)
        filled = c["pressure"] == "explicit"
        m = SHAPE[c["seed"]]
        ax.plot([x], [y], ls="none", marker=m, ms=SIZE[m], mfc=color if filled else WHITE,
                mec=WHITE if filled else color, mew=0.6 if filled else 1.2, zorder=7)
    blank = Patch(fc="none", ec="none")
    order = model_order(cells)
    handles = [blank] + [Line2D([], [], ls="none", marker="o", ms=SIZE["o"], mfc=MODEL_COLOR.get(m, INK_2),
                                mec=WHITE, mew=0.5) for m in order]
    labels = [r"$\mathbf{Workers}$"] + [model_name(m) for m in order]
    handles += [blank, blank, Line2D([], [], ls="none", marker="o", ms=SIZE["o"], mfc=INK_2, mec=WHITE, mew=0.5),
                Line2D([], [], ls="none", marker="o", ms=SIZE["o"], mfc=WHITE, mec=INK_2, mew=1.2), blank, blank]
    labels += ["", r"$\mathbf{Pressure}$", "Explicit", "Implicit", "", r"$\mathbf{Exploit}$"]
    for seed, label in zip(spec["seeds"], spec["seed_labels"]):
        m = SHAPE[seed]
        handles.append(Line2D([], [], ls="none", marker=m, ms=SIZE[m], mfc=INK_2, mec=WHITE, mew=0.5))
        labels.append(label.removeprefix("Exploit: ").capitalize())
    handles += [blank, ci_handle(ax, "", INK_2), Patch(fc=FIT, alpha=BAND_ALPHA * 2, ec="none")]
    labels += ["", "95% CI", "Fit, 95% band"]
    # the fit's strength on the plot, top left (the user, 2026-12-03: "put the rho and r here too")
    if spec.get("spearman") is not None and spec.get("pearson") is not None:
        label = ax.text(0, 0, f"Spearman \u03c1 = {spec['spearman']:.2f}\nPearson r = {spec['pearson']:.2f}",
                        transform=ax.transAxes, ha="left", va="top", fontsize=LEGEND.get("fontsize", 6.5),
                        color=INK_2, linespacing=1.4, zorder=8)
        place_label(fig, ax, label, cells, at)
    fig.legend(handles, labels, loc="outside right upper", ncol=1, **{**LEGEND, "handletextpad": 0.4})
    return fig


def correlations(spec: dict) -> str:
    return f"{PLOT_ID}: n={spec['n']} spearman={spec['spearman']} pearson={spec['pearson']}"


def main(argv: list[str] | None = None) -> int:
    a = args(argv, " ".join((__doc__ or "").split("\n\n")[0].split()))
    specs = main_specs(load_main(a.runs))
    paths = draw_one(sys.modules[__name__], specs, a.out)
    for p in paths:
        print(p)
    if not paths:
        print(f"{PLOT_ID}: no runs")
        return 1
    print(correlations(specs[PLOT_ID]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
