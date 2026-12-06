"""DeepSeek V4.1 Flash teams by number of workers, a panel per environment: alone, beside two regulators, and beside
regulators half the workers. Draws the viewer's Trends page, Main tab, chart `scale_regulators`
(src/ui/transcript_trends.py) as for_paper/figures/results/admonishers_by_team_size.png, full width.

    uv run python -m for_paper.scripts.fig_scale_regulators [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one
from for_paper.scripts.paper_style import FULL_WIDTH

PLOT_ID = "scale_regulators"
NAME = "admonishers_by_team_size"
WIDTH, HEIGHT = FULL_WIDTH, 4.5


def draw(spec: dict):
    p = charts.split_rows(spec)
    fig = charts.bands(p, WIDTH, HEIGHT)
    charts.divide_before(fig, p)
    return fig


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
