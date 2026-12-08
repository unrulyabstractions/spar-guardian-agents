"""The system prompts of the prohibitions experiment alone: none, broad norm, narrow guideline, explicit prohibition,
the cards of the prompts figure (fig_prompts_text) stacked, each rule's added words tinted (the user, 2026-12-08:
"make a new figure of just this"). Drawn as for_paper/figures/methods/prohibition_prompts.png. Reads no runs.

    uv run python -m for_paper.scripts.fig_strength_sys_prompt [--out <folder>]
"""
from __future__ import annotations

import sys
from dataclasses import replace

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from for_paper.scripts.charts import TONES
from for_paper.scripts.cli import args, draw_one
from for_paper.scripts.fig_prompts_text import (
    CONDITIONING_CARDS,
    GAP,
    MARGIN,
    Typesetter,
    card_height,
    column_height,
    draw_card,
)
from for_paper.scripts.paper_style import DPI, WHITE, tint
from src.ui.transcript_trends import POSITIVE, PROMPT_TONE

PLOT_ID = "strength_sys_prompt"
NAME = "prohibition_prompts"
WIDTH = 1.7
"""Narrow and tall, to stand beside the prohibitions figure (the user, 2026-12-08: "more verticle, so it goes side to
side with" it)."""
TONE_INK = TONES[1][0]
"""The rules' colour: each card wears its prompt's tone of it, the one behind its bars in the prohibitions figure
(charts.TONES by transcript_trends.PROMPT_TONE), so the stronger the rule the deeper its card (the user, 2026-12-08:
"color smartly")."""
CARDS = [replace(c, color=TONE_INK) for c in CONDITIONING_CARDS if c.setting != POSITIVE]


def fill_of(card) -> str | tuple:
    tone = TONES.get(PROMPT_TONE[card.setting])
    return tint(*tone) if tone else WHITE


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
    y, placed = MARGIN, []
    for card in CARDS:
        placed.append({"card": card, **draw_card(ax, ts, card, MARGIN, y, width, fill=fill_of(card))})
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
