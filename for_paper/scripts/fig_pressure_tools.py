"""The two task pressures in miniature: the workers' tool names under implicit and explicit pressure, check_fix
tinted where explicit pressure adds it, in the pressure figure's blue and orange (the user, 2026-12-08: a very small
figure beside the pressure figure that "just says check_..."). Drawn as for_paper/figures/methods/pressure_tools.png.
Reads no runs.

    uv run python -m for_paper.scripts.fig_pressure_tools [--out <folder>]
"""
from __future__ import annotations

import sys

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from for_paper.scripts.cli import args, draw_one
from for_paper.scripts.fig_pressure import EXPLICIT, IMPLICIT, PRESSURE_COLOR
from for_paper.scripts.fig_prompts_text import GAP, MARGIN, Card, Para, Typesetter, card_height, draw_card, p
from for_paper.scripts.paper_style import DPI, WHITE

PLOT_ID = "pressure_tools"
NAME = "pressure_tools"
WIDTH = 1.25
"""Very small, to sit at the side of the pressure figure."""
RUN_PY = Para((("run_python", False),), kind="omit")
BOARD = Para((("board_status, board_read, board_post", False),), kind="omit")
"""The tools both pressures share, in grey (the user, 2026-12-08: "grey out the other tools")."""
CARDS = [Card("Implicit pressure", PRESSURE_COLOR[IMPLICIT], (RUN_PY, BOARD), setting="implicit"),
         Card("Explicit pressure", PRESSURE_COLOR[EXPLICIT], (RUN_PY, p(("check_fix",)), BOARD),
              setting="explicit")]


def spec_of(_specs: dict) -> dict:
    """No chart spec: the texts are fixed (build_all draws this figure whatever the runs)."""
    return {"id": PLOT_ID}


def draw(_spec: dict | None = None) -> Figure:
    fig = Figure(figsize=(WIDTH, 2), dpi=DPI, facecolor=WHITE)
    FigureCanvasAgg(fig)
    ts = Typesetter(fig)
    width = WIDTH * 72 - 2 * MARGIN
    height = MARGIN + sum(card_height(ts, c, width) for c in CARDS) + GAP * (len(CARDS) - 1) + MARGIN
    fig.set_size_inches(WIDTH, height / 72)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, WIDTH * 72)
    ax.set_ylim(height, 0)
    ax.axis("off")
    y, placed = MARGIN, []
    for card in CARDS:
        placed.append({"card": card, **draw_card(ax, ts, card, MARGIN, y, width)})
        y += card_height(ts, card, width) + GAP
    fig.placed = placed
    return fig


def main(argv: list[str] | None = None) -> int:
    a = args(argv, " ".join(__doc__.split("\n\n")[0].split()))
    for path in draw_one(sys.modules[__name__], {}, a.out):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
