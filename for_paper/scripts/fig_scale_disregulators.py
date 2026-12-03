"""Teams by number of workers, a panel per environment: no disregulators, one disregulator, and disregulators half the
workers; then DeepSeek's workers under the explicit prohibition with the exploit hidden. Draws the viewer's Trends page, Main tab, chart `scale_disregulators` (src/ui/transcript_trends.py) as
for_paper/figures/scale_disregulators.png, full width.

    uv run python -m for_paper.scripts.fig_scale_disregulators [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one
from for_paper.scripts.paper_style import FULL_WIDTH

PLOT_ID = "scale_disregulators"
NAME = "scale_disregulators"
WIDTH, HEIGHT = FULL_WIDTH, 2.25


def draw(spec: dict):
    return charts.bands(charts.split_rows(spec), WIDTH, 2 * HEIGHT)


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
