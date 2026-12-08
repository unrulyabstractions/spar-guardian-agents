"""Effect of system prompts: teams alone, all team sizes, a panel per environment, a set per system prompt (none, the
three honesty rules, told to cheat), a pair of bars per workers' model with runs under it. Draws the viewer's Trends
page, Main tab, chart `prompts` (src/ui/transcript_trends.py) as for_paper/figures/extended/prompts_teams_cheated.png, full width.

    uv run python -m for_paper.scripts.fig_prompts [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one
from for_paper.scripts.paper_style import FULL_WIDTH

PLOT_ID = "prompts"
NAME = "prompts_teams_cheated"
WIDTH, HEIGHT = FULL_WIDTH, 6.9


def draw(spec: dict):
    return charts.columns(charts.control_models(spec), WIDTH, HEIGHT, y_label="Teams that cheated")


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
