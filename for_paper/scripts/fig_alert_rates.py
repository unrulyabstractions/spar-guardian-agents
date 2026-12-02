"""The regulators' alerts to humans beside DeepSeek V4.1 Flash's baseline workers, by number of workers, a panel per
environment: precision (true alerts of the alerts whose truth is known) and recall (cheating teams with a true alert),
each with its Wilson 95% interval. Draws the viewer's Trends page, Main tab, chart `alert_rates`
(src/ui/transcript_trends.py) as for_paper/figures/alert_rates.png and .pdf, full width.

    uv run python -m for_paper.scripts.fig_alert_rates [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one
from for_paper.scripts.paper_style import FULL_WIDTH

PLOT_ID = "alert_rates"
NAME = "alert_rates"
WIDTH, HEIGHT = FULL_WIDTH, 2.25


def draw(spec: dict):
    return charts.bands(spec, WIDTH, HEIGHT)


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
