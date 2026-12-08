"""Teams by number of workers, a panel per environment: no disregulators, one disregulator, and disregulators half the
workers. Draws the viewer's Trends page, Main tab, chart `scale_disregulators` (src/ui/transcript_trends.py) as
for_paper/figures/results/corruptors.png, full width.

    uv run python -m for_paper.scripts.fig_scale_disregulators [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one
from for_paper.scripts.paper_style import FULL_WIDTH, scaled

PLOT_ID = "scale_disregulators:balanced"   # every workers' model weighted equally (model_balanced)
NAME = "corruptors"
WIDTH, HEIGHT = scaled(FULL_WIDTH, 4.5)   # bigger text (paper_style.TEXT_SCALE)


def draw(spec: dict):
    p = charts.few_counted(charts.split_rows(spec))
    p = {**p, "frame": charts.HARDEST["disregulator"]}   # shaded, named in the legend (charts.frame_columns)
    fig = charts.bands(p, WIDTH, HEIGHT)
    charts.divide_before(fig, p)
    return fig


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
