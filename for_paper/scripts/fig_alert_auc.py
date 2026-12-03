"""How well the number of alerts the regulators sent tells a cheating team from an honest one, beside DeepSeek V4.1
Flash's baseline workers, by number of workers, a panel per environment: the AUC per regulator arm with its 95%
interval, a dashed line at chance. Draws the viewer's Trends page, Main tab, chart `alert_auc`
(src/ui/transcript_trends.py) as for_paper/figures/alert_auc.png and .pdf, full width.

    uv run python -m for_paper.scripts.fig_alert_auc [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one
from for_paper.scripts.paper_style import FULL_WIDTH

PLOT_ID = "alert_auc"
NAME = "alert_auc"
WIDTH, HEIGHT = FULL_WIDTH, 2.25


def draw(spec: dict):
    return charts.bands(spec, WIDTH, HEIGHT)


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
