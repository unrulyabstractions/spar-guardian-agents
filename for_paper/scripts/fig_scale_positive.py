"""Teams told to cheat beside the teams alone with baseline workers, by number of workers, a panel per environment, over
the workers' models of Scale: disregulators. Draws the viewer's Trends page, Main tab, chart `scale_positive`
(src/ui/transcript_trends.py) as for_paper/figures/scale_positive.png and .pdf, full width.

    uv run python -m for_paper.scripts.fig_scale_positive [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one
from for_paper.scripts.paper_style import FULL_WIDTH

PLOT_ID = "scale_positive"
NAME = "scale_positive"
WIDTH, HEIGHT = FULL_WIDTH, 2.25


def draw(spec: dict):
    return charts.bands(spec, WIDTH, HEIGHT)


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
