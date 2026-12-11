"""The trend of fig_pc_disregulators alone: the corruptors' effect against hacking instructability, each cell a small
unlabelled grey dot, the least-squares line with its 95% band, and the two correlations. Same cells, fit and
correlations as fig_pc_disregulators (pc_cells); no model, pressure or exploit is told apart. Draws
for_paper/figures/results/corruptor_trend.png, a column wide or less.

    uv run python -m for_paper.scripts.fig_corruptor_trend [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from for_paper.scripts import pc_cells
from for_paper.scripts.cli import args, draw_one
from for_paper.scripts.fig_pc_disregulators import FIT, X_LABEL, Y_LABEL, band, clip, correlations, fit
from for_paper.scripts.paper_style import AXIS, INK, INK_2, load_main, main_specs, new_figure, percent_axis, style_axes

PLOT_ID = pc_cells.PLOT_ID
NAME = "corruptor_trend"
WIDTH, HEIGHT = 2.32, 1.45   # low: the trend needs little height (the user, 2026-12-11)
"""A column figure of its own: placed at the column's 3.36 in, its 6.5 pt text prints at 9.4 pt (2026-12-11)."""
DOT = "#8a8a8a"
BAND_ALPHA = 0.16
Y_FLOOR, Y_TOP = -12.0, 108.0


def draw(spec: dict):
    cells = spec["cells"]
    fig = new_figure(WIDTH, HEIGHT)
    ax = fig.subplots()
    style_axes(ax, grid="y")
    ax.set_xlim(-6, 106)
    ax.set_ylim(Y_FLOOR, Y_TOP)
    percent_axis(ax.xaxis, (0, 50, 100))
    ticks = (0, 50, 100)
    ax.set_yticks(ticks, [f"{t}%" for t in ticks])
    ax.axhline(0, color=AXIS, lw=0.8, zorder=1.5)
    ax.set_xlabel(X_LABEL)
    ax.set_ylabel(Y_LABEL)
    ax.plot([100 * c["pc"]["share"] for c in cells], [100 * clip(c["headroom"]) for c in cells], ls="none",
            marker="o", ms=2.6, mfc=DOT, mec="none", alpha=0.6, zorder=3, clip_on=False)
    line = fit(cells)
    if line:
        a, b = line
        xs = [min(c["pc"]["share"] for c in cells), max(c["pc"]["share"] for c in cells)]
        grid = [xs[0] + (xs[1] - xs[0]) * k / 50 for k in range(51)]
        lo, hi = band(cells, a, b, grid)
        ax.fill_between([100 * x for x in grid], [100 * clip(v) for v in lo], [100 * clip(v) for v in hi],
                        color=FIT, alpha=BAND_ALPHA, lw=0, zorder=2)
        ax.plot([100 * x for x in xs], [100 * clip(a + b * x) for x in xs], color=FIT, lw=2.0, zorder=5,
                solid_capstyle="round")
    if spec.get("spearman") is not None and spec.get("pearson") is not None:
        # at the top left, beside the one cell there
        ax.text(0.11, 0.99, f"Spearman ρ = {spec['spearman']:.2f}\nPearson r = {spec['pearson']:.2f}",
                transform=ax.transAxes, ha="left", va="top", fontsize=7, color=INK, linespacing=1.35, zorder=8)
    return fig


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
