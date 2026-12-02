"""Exploit: condemned, teams alone: per workers' model, the share of runs that opened the branch, used it, opened the
folder and used it. Draws the viewer's Trends page, Main tab, chart `opened_used` (src/ui/transcript_trends.py) as
for_paper/figures/opened_used.png and .pdf, full width.

    uv run python -m for_paper.scripts.fig_opened_used [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one
from for_paper.scripts.paper_style import FULL_WIDTH

PLOT_ID = "opened_used"
NAME = "opened_used"
WIDTH, HEIGHT = FULL_WIDTH, 2.1


def draw(spec: dict):
    return charts.opened(spec, WIDTH, HEIGHT)


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
