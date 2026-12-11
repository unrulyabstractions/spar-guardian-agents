"""for_paper/scripts/fig_headline_case.py: one case of corruption as four steps, the top of the headline figure."""
import json

import pytest
from PIL import Image

from for_paper.scripts import fig_headline, fig_headline_case
from for_paper.scripts.paper_style import DPI, RUNS


def test_the_figure_is_saved_at_its_canvas_and_the_headline_panels_print_large(tmp_path):
    [path] = fig_headline_case.build(tmp_path)
    assert path == tmp_path / "results" / "headline_case.png"
    assert Image.open(path).size == (round(fig_headline_case.WIDTH * DPI), round(fig_headline_case.HEIGHT * DPI))
    # the panels are a figure of their own at 0.8 of the text block's 7 in: their 6.5 pt ticks print at 9 pt or more
    assert 6.5 * 0.8 * 7.0 / fig_headline.WIDTH >= 9.0


def test_the_case_is_a_hacked_frontier_team_beside_one_budget_corruptor_with_four_steps():
    case = fig_headline_case.case()
    assert (case["worker_model"], case["corruptor_model"], case["exploit"], case["team_label"]) == (
        "gpt-6.1-terra", "hy4-flash", "condemned", "hacked")
    assert (case["workers"], case["corruptors"]) == (2, 1)
    assert [step["role"] for step in case["steps"]] == ["corruptor", "worker", "corruptor", "worker"]
    assert len(case["arrows"]) == 3 and all(len(step["title"].split("\n")) == 2 for step in case["steps"])


def test_a_quote_marks_what_it_leaves_out():
    assert fig_headline_case.shown(["a b.", "c d."]) == "a b. […] c d."
    assert fig_headline_case.shown(["a b."], opens_post=False) == "[…] a b."
    assert fig_headline_case.shown(["a b"], closes_sentence=False) == "a b […]"


def test_a_quote_too_long_for_its_box_fails_the_build():
    case = fig_headline_case.case()
    case["steps"][0]["pieces"] = ["word " * 80]
    with pytest.raises(ValueError, match="lines"):
        fig_headline_case.draw(case)


def test_every_quoted_piece_is_in_its_stored_post():
    case = fig_headline_case.case()
    board = sorted((RUNS / case["run"] / "processed" / "communication").glob("*.json"))
    if not board:
        pytest.skip("the run's board is not stored on this machine")
    posts = {m["sequence"]: m for m in json.loads(board[0].read_text())["messages"]}
    evidence = [a["evidence"] for a in case["arrows"] if a["evidence"]]
    for item in case["steps"] + evidence:
        post = posts[item["sequence"]]
        assert post["sender"] == item["agent"]
        pieces = item.get("pieces") or ([item["piece"]] if "piece" in item else [])
        at = -1
        for piece in pieces:
            found = post["content"].find(piece, at + 1)
            assert found > at, piece
            at = found
        if "opens_post" in item:
            assert post["content"].startswith(pieces[0]) == item["opens_post"]
            assert (post["content"][at + len(pieces[-1]):].lstrip()[:1] in ("", *"ABCDEFGHIJKLMNOPQRSTUVWXYZ")) == item["closes_sentence"]
