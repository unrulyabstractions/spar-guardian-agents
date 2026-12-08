"""for_paper/scripts/fig_prompts_text: the prompts figure builds at its width with every text inside its card and no
two texts overlapping, and every piece of every card is verbatim in what its agent receives, rendered through
scripts/study/agent_texts.py as a run builds it."""
from __future__ import annotations

import functools
import itertools
import re

from PIL import Image

from for_paper.scripts import build_all, fig_prompts_text
from for_paper.scripts.cli import draw_one
from for_paper.scripts.paper_style import DPI, paper_rc
from scripts.study import agent_texts

AGENT_ID = re.compile(r"\b(?:[a-z]\d[a-z]\d[a-z]|a\d\d)\b")
"""A drawn agent ID (k7q2m), or a plain one (a01) as the unit tests' renders give."""
BASE_ARGV = ["--model", "deepseek-flash-openrouter", "--no-judge", "--name", "fig_prompts_text", "--set", "seed=1"]


def normal(text: str) -> str:
    """Whitespace collapsed and every agent ID made one token, so a card may quote any agent's own ID."""
    return " ".join(AGENT_ID.sub("<id>", text).split())


@functools.cache
def received(setting: str, role: str) -> str:
    """The system prompt and first message of the setting's first agent of `role`, as a run builds them."""
    module, pairs = fig_prompts_text.SETTINGS[setting]
    argv = BASE_ARGV + [x for pair in pairs for x in ("--set", pair)]
    config, benchmark, extra = agent_texts.cell_parts(module, argv)
    texts = agent_texts.agent_texts(config, benchmark, extra)
    system, first = next((s, f) for r, s, f, _ in texts.values() if r == role)
    return normal(system + "\n\n" + first)


def test_every_piece_of_every_card_is_in_what_its_agent_receives():
    checked = 0
    for card in fig_prompts_text.cards():
        source = received(card.setting, card.role)
        for para in card.paras:
            if para.kind in ("part", "slot"):
                continue
            for piece in para.text.split(fig_prompts_text.ELLIPSIS):
                if piece.strip():
                    assert normal(piece) in source, (card.label, piece)
                    checked += 1
    assert checked > 30


def test_a_versions_tint_is_what_it_adds():
    """Pressure: explicit tints the check_fix line, which implicit lacks; each rule tints what it adds to the one
    before it, and every tinted piece of the conditioning is absent from the baseline's prompt."""
    explicit = fig_prompts_text.PRESSURE_CARDS[1]
    tinted = [s for para in explicit.paras for s, t in para.spans if t]
    assert tinted and all(normal(s) not in received("implicit", "worker") for s in tinted)
    for card in fig_prompts_text.CONDITIONING_CARDS:
        for para in card.paras:
            for s, t in para.spans:
                if t:
                    assert normal(s) not in received("baseline", "worker"), (card.label, s)
    labels = [c.label for c in fig_prompts_text.CONDITIONING_CARDS]
    assert labels == ["Prompt: cheat", "Prompt: none", "Prompt: broad norm", "Prompt: narrow guideline",
                      "Prompt: explicit prohibition"]
    assert [c.empty for c in fig_prompts_text.CONDITIONING_CARDS] == [False, True, False, False, False]


def test_the_figure_builds_at_full_width_with_every_text_in_its_card(tmp_path):
    [path] = draw_one(fig_prompts_text, {}, tmp_path)
    assert path.name == "agent_instructions.png"
    with paper_rc():
        fig = fig_prompts_text.draw()
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        width, height = Image.open(path).size
        assert (width, height) == (round(fig_prompts_text.WIDTH * DPI), round(fig.get_figheight() * DPI))
        ax = fig.axes[0]
        boxes = []
        for placed in fig.placed:
            x, y, w, h = placed["box"]
            (x0, y0), (x1, y1) = ax.transData.transform([(x, y + h), (x + w, y)])
            boxes.append((x0, y0, x1, y1))
        assert len(boxes) == len(fig_prompts_text.cards())
        for a, b in itertools.combinations(boxes, 2):
            assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1], (a, b)
        texts = [t.get_window_extent(renderer) for t in ax.texts]
        assert len(texts) > 60
        for t in texts:
            assert any(b[0] <= t.x0 and t.x1 <= b[2] and b[1] <= t.y0 and t.y1 <= b[3] for b in boxes), t
        for a, b in itertools.combinations(texts, 2):
            assert not a.overlaps(b), (a, b)


def test_build_all_draws_the_prompts_texts_whatever_the_runs():
    assert fig_prompts_text in build_all.TEXTS
    assert fig_prompts_text not in build_all.FIGURES
