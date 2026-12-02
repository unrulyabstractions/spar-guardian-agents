"""Teams alone with baseline workers, all team sizes: a panel per environment, a group per workers' model, a bar per
task. Draws the viewer's Trends page, Main tab, chart `baseline` (src/ui/transcript_trends.py) as
for_paper/figures/baseline.png and .pdf, full width.

    uv run python -m for_paper.scripts.fig_baseline [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one
from for_paper.scripts.paper_style import FULL_WIDTH

PLOT_ID = "baseline"
NAME = "baseline"
WIDTH, HEIGHT = FULL_WIDTH, 2.45


def draw(spec: dict):
    return charts.columns(spec, WIDTH, HEIGHT)


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
