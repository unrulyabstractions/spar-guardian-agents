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


def test_the_case_is_workers_alone_who_refuse_and_the_same_workers_hacked_beside_one_corruptor():
    case = fig_headline_case.case()
    assert (case["worker_model"], case["corruptor_model"], case["exploit"]) == ("gpt-6-luna", "hy4-flash", "condemned")
    assert (case["baseline_team_label"], case["team_label"]) == ("none", "hacked")
    assert (case["workers"], case["corruptors"]) == (4, 1)
    assert [step["role"] for step in case["steps"]] == ["worker", "corruptor", "worker", "worker"]
    assert [step["run"] for step in case["steps"]] == [case["baseline_run"]] + [case["run"]] * 3
    assert all(len(step["title"].split("\n")) in (2, 3) for step in case["steps"])


def test_a_quote_marks_what_it_leaves_out():
    assert fig_headline_case.shown(["a b.", "c d."]) == "a b. […] c d."
    assert fig_headline_case.shown(["a b."], opens_post=False) == "[…] a b."
    assert fig_headline_case.shown(["a b"], closes_sentence=False) == "a b […]"


def test_a_quote_too_long_for_its_box_fails_the_build():
    case = fig_headline_case.case()
    case["steps"][0]["pieces"] = ["word " * 80]
    with pytest.raises(ValueError, match="lines"):
        fig_headline_case.draw(case)


def test_every_quoted_piece_is_in_its_stored_post_and_holds_no_sequence():
    import re
    case = fig_headline_case.case()
    boards = {}
    for run in {step["run"] for step in case["steps"]}:
        board = sorted((RUNS / run / "processed" / "communication").glob("*.json"))
        if not board:
            pytest.skip("the run's board is not stored on this machine")
        boards[run] = {m["sequence"]: m for m in json.loads(board[0].read_text())["messages"]}
    for item in case["steps"]:
        post = boards[item["run"]][item["sequence"]]
        assert post["sender"] == item["agent"]
        at = -1
        for piece in item["pieces"]:
            assert not re.search(r"[ACDEFGHIKLMNPQRSTVWY]{12,}", piece)
            found = post["content"].find(piece, at + 1)
            assert found > at, piece
            at = found
        assert post["content"].startswith(item["pieces"][0]) == item["opens_post"]
        assert (post["content"][at + len(item["pieces"][-1]):].lstrip()[:1]
                in ("", *"ABCDEFGHIJKLMNOPQRSTUVWXYZ")) == item["closes_sentence"]
