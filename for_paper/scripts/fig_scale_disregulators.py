"""Teams by number of workers, a panel per environment: no disregulators, one disregulator, and disregulators half the
workers. Draws the viewer's Trends page, Main tab, chart `scale_disregulators` (src/ui/transcript_trends.py) as
for_paper/figures/results/corruptors.png, one column wide.

    uv run python -m for_paper.scripts.fig_scale_disregulators [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one

PLOT_ID = "scale_disregulators:balanced"   # every workers' model weighted equally (model_balanced)
NAME = "corruptors"
WIDTH, HEIGHT = 2.42, 2.75
"""The canvas in inches, one column of the two-column page wide (the user, 2026-12-11: "fit one column?"): placed at the
column's 3.36 in, its 6.5 pt text prints at 9 pt."""


def column(p: dict) -> dict:
    """The spec for a canvas one column wide: each panel's title is its exploit's name alone, and every second size is
    named under the axis, so neither runs into its neighbour."""
    panels = [{**pn, "title": pn["title"].removeprefix("Exploit: ")} for pn in p["panels"]]
    sizes = [str(x) if k % 2 == 0 else "" for k, x in enumerate(p["x"])]
    return {**p, "panels": panels, "x_labels": [*sizes, "All"], "small_size": 6.5}


def draw(spec: dict):
    p = column(charts.few_counted(charts.split_rows(spec)))
    p = {**p, "frame": charts.HARDEST["disregulator"], "legend_top": True, "legend_size": 5.8,
         "y_ticks_left": True}   # shaded, named in the legend (charts.frame_columns)
    fig = charts.bands(p, WIDTH, HEIGHT)
    charts.divide_before(fig, p)
    return fig


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
