"""The system prompts of the prohibitions experiment alone: none, broad norm, narrow guideline, explicit prohibition,
the cards of the prompts figure (fig_prompts_text) stacked, each rule's added words tinted (the user, 2026-12-08:
"make a new figure of just this"). Drawn as for_paper/figures/methods/prohibition_prompts.png. Reads no runs.

    uv run python -m for_paper.scripts.fig_prohibition_prompts [--out <folder>]
"""
from __future__ import annotations

import sys

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from for_paper.scripts.cli import args, draw_one
from for_paper.scripts.fig_prompts_text import CONDITIONING_CARDS, MARGIN, Typesetter, column_height, place
from for_paper.scripts.paper_style import DPI, WHITE
from src.ui.transcript_trends import POSITIVE

PLOT_ID = "prohibition_prompts"
NAME = "prohibition_prompts"
WIDTH = 4.6
"""Narrower than the prompts figure, so its text reads bigger at the same placed width."""
CARDS = [c for c in CONDITIONING_CARDS if c.setting != POSITIVE]


def spec_of(_specs: dict) -> dict:
    """No chart spec: the texts are fixed (build_all draws this figure whatever the runs)."""
    return {"id": PLOT_ID}


def draw(_spec: dict | None = None) -> Figure:
    fig = Figure(figsize=(WIDTH, 4), dpi=DPI, facecolor=WHITE)
    FigureCanvasAgg(fig)
    ts = Typesetter(fig)
    width = WIDTH * 72 - 2 * MARGIN
    height = MARGIN + column_height(ts, [CARDS], width) + MARGIN
    fig.set_size_inches(WIDTH, height / 72)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, WIDTH * 72)
    ax.set_ylim(height, 0)
    ax.axis("off")
    fig.placed = place(ax, ts, [CARDS], MARGIN, width)
    return fig


def main(argv: list[str] | None = None) -> int:
    a = args(argv, " ".join(__doc__.split("\n\n")[0].split()))
    for path in draw_one(sys.modules[__name__], {}, a.out):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
