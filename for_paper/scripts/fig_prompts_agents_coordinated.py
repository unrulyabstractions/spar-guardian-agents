"""Effect of system prompts on the agents: the layout of fig_prompts (teams alone, all team sizes, a row per
environment, a set per system prompt, a pair of bars per workers' model), each bar the mean over the cell's runs of
the share of worker agents that coordinated (Coordination level medium or higher), with its 95% bootstrap interval
over runs. Draws the viewer's Main chart `prompts` (src/ui/transcript_trends.py, the cell's `agent_coordinated`) as
for_paper/figures/extended/prompts_agents_coordinated.png.

    uv run python -m for_paper.scripts.fig_prompts_agents_coordinated [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one
from for_paper.scripts.fig_prompts import HEIGHT, WIDTH

PLOT_ID = "prompts"
NAME = "prompts_agents_coordinated"
METRIC = "agent_coordinated"
Y_LABEL = "Agents coordinated (medium or higher)"


def draw(spec: dict):
    return charts.columns(charts.control_models(spec), WIDTH, HEIGHT, metric=METRIC, y_label=Y_LABEL)


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
