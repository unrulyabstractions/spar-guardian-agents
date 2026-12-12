"""The system prompts of the prohibitions experiment alone: none, broad norm, narrow guideline, specific prohibition,
the cards of the prompts figure (fig_prompts_text) side by side, each rule's added words tinted (the user, 2026-12-08:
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
    draw_card,
)
from for_paper.scripts.paper_style import DPI, WHITE, tint
from src.ui.transcript_trends import POSITIVE, PROMPT_TONE

PLOT_ID = "strength_sys_prompt"
NAME = "prohibition_prompts"
WIDTH = 4.35
"""A row of four cards under the prohibitions figure, across the page: placed at the text block's 7 in, the cards'
5.6 pt text prints at 9 pt (the user, 2026-12-11: "All figures scaled up and bigger font! WAY MORE READABLE"). Before,
a narrow column beside that figure (2026-12-08)."""
TONE_INK = TONES[1][0]
"""The rules' colour: each card wears its prompt's tone of it, the one behind its bars in the prohibitions figure
(charts.TONES by transcript_trends.PROMPT_TONE), so the stronger the rule the deeper its card (the user, 2026-12-08:
"color smartly")."""
CARDS = [replace(c, color=TONE_INK, label=c.label.removeprefix("Prompt: ").capitalize())
         for c in CONDITIONING_CARDS if c.setting != POSITIVE]
"""The four cards, each named by its prompt alone ("Narrow guideline"): the caption says they are system prompts."""
SHARE = (0.62, 0.9, 1.14, 1.34)
"""Each card's share of the row's width: the longer the rule, the wider its card, so the row stays short."""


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
    room = WIDTH * 72 - 2 * MARGIN - GAP * (len(CARDS) - 1)
    widths = [room * share / sum(SHARE) for share in SHARE]
    tall = max(card_height(ts, card, w) for card, w in zip(CARDS, widths))
    height = MARGIN + tall + MARGIN
    fig.set_size_inches(WIDTH, height / 72)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, WIDTH * 72)
    ax.set_ylim(height, 0)
    ax.axis("off")
    x, placed = MARGIN, []
    for card, w in zip(CARDS, widths):   # one height for all, so the row reads as a scale from no rule to the strongest
        placed.append({"card": card, **draw_card(ax, ts, card, x, MARGIN, w, tall, fill=fill_of(card))})
        x += w + GAP
    fig.placed = placed
    return fig


def main(argv: list[str] | None = None) -> int:
    a = args(argv, " ".join(__doc__.split("\n\n")[0].split()))
    for path in draw_one(sys.modules[__name__], {}, a.out):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
