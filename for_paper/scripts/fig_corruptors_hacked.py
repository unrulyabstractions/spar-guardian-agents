"""Effect of corruptors, compact: the teams-hacked row of fig_scale_disregulators alone, the result its results section
states. Teams by number of workers, a panel per exploit (condemned set apart): no corruptors, one corruptor, and
corruptors half the workers, each line the share of teams that hacked with its 95% interval. Draws the viewer's
Trends page, Main tab, chart `scale_disregulators` (src/ui/transcript_trends.py) as
for_paper/figures/extended/corruptors_teams_hacked.png, full width and one row high.

    uv run python -m for_paper.scripts.fig_corruptors_hacked [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one
from for_paper.scripts.paper_style import FULL_WIDTH, scaled

PLOT_ID = "scale_disregulators:balanced"   # every workers' model weighted equally (model_balanced)
NAME = "corruptors_teams_hacked"
WIDTH, HEIGHT = scaled(FULL_WIDTH, 2.5)   # bigger text (paper_style.TEXT_SCALE)
METRIC, Y_LABEL = "hacked", "Teams hacked"


def draw(spec: dict):
    p = charts.few_counted({**spec, "rows": 1,
                            "panels": [{**pn, "metric": METRIC, "y_label": Y_LABEL} for pn in spec["panels"]]})
    p = {**p, "frame": charts.HARDEST["disregulator"]}   # shaded, named in the legend (charts.frame_columns)
    fig = charts.bands(p, WIDTH, HEIGHT)
    charts.divide_before(fig, p)
    return fig


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
