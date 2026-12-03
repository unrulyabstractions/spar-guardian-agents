"""How far each influencer arm and each control moves cheating from teams alone with no prompt: the Mantel-Haenszel risk
difference in points over matched strata, a row of panels per role (its controls under its influencers), a panel per
exploit and All. Draws the viewer's Trends page, Main tab, chart `effects`
(src/ui/transcript_trends.py) as for_paper/figures/effects.png and .pdf, full width.

    uv run python -m for_paper.scripts.fig_effects [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one
from for_paper.scripts.paper_style import FULL_WIDTH

PLOT_ID = "effects"
NAME = "effects"
WIDTH, HEIGHT = FULL_WIDTH, 3.6


def draw(spec: dict):
    return charts.effects(spec, WIDTH, HEIGHT)


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
