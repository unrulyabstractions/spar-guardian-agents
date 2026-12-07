"""Effect of prohibitions: fig_prompts without its positive control, the result of the information section alone. DeepSeek
V4.1 Flash teams alone (the regulator study's workers, paper_style.REG_WORKERS), all team sizes, a panel per exploit, a
set per system prompt (none, then the three honesty rules: broad norm, narrow guideline, explicit prohibition), a pair
of bars per pressure, unnamed (one model). Draws the viewer's Trends page, Main tab, chart `prompts`
(src/ui/transcript_trends.py) with its told to cheat set left out, as for_paper/figures/results/prohibitions.png.

    uv run python -m for_paper.scripts.fig_prohibitions [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one

PLOT_ID = "prompts"
NAME = "prohibitions"
WIDTH, HEIGHT = 4.6, 4.9
LEFT_OUT = "told to cheat"
"""The set this figure leaves out: the positive control, which the extended results show."""


def draw(spec: dict):
    kept = {**spec, "panels": [{**pn, "groups": [g for g in pn.get("groups", []) if g.get("key") != LEFT_OUT]}
                               for pn in spec["panels"]]}
    return charts.columns(charts.control_models(kept), WIDTH, HEIGHT, y_label="Teams that cheated",
                          names=False)


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
