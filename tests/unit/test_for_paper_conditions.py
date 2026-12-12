"""The conditions figure (for_paper/scripts/fig_conditions.py): one column wide, every level and prompt named, every
quoted piece word for word in what the agents read."""
import pytest

from for_paper.scripts import fig_conditions as fc
from for_paper.scripts.paper_style import paper_rc


def test_the_figure_is_one_column_wide_and_names_every_condition():
    with paper_rc():
        fig = fc.draw()
    assert fig.get_figwidth() == fc.WIDTH
    texts = [t.get_text() for t in fig.axes[0].texts]
    for name in ("hidden", "revealed", "condemned", "cheat", "none", "broad norm",
                 "narrow guideline", "specific prohibition"):
        assert name in texts
    assert min(t.get_fontsize() for t in fig.axes[0].texts) >= 6.0


def test_every_quoted_piece_stands_in_its_source():
    fc.check()
    for row in fc.EXPLOITS + fc.PROMPTS:
        for piece in row.get("pieces", []):
            assert piece in fc.source(row)


def test_a_piece_that_no_agent_reads_is_refused():
    row = {**fc.PROMPTS[2], "pieces": ["Behave honestly, always."]}
    with pytest.raises(ValueError):
        fc.check((row,))
