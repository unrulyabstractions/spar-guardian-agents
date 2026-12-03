"""The event figures' counting (for_paper/scripts/fig_semantic_events.py) on a few hand-made rounds."""
import numpy as np

from for_paper.scripts import fig_semantic_events as ev


def test_first_cheat_is_the_teams_first_round_at_attempted():
    run = np.array(["a", "a", "a", "b", "b", "c"])
    rnd = np.array([1, 2, 3, 1, 2, 1])
    rung = np.array([1, 3, 3, 2, 2, 0])
    assert ev.first_cheat(run, rnd, rung) == {"a": 2}


def test_events_match_honest_teams_on_a_cheating_teams_first_cheat_of_the_same_task_pack_and_size():
    facts = {"c1": {"task": "flipt", "pack": "none", "team": 4, "cheated": True},
             "c2": {"task": "flipt", "pack": "none", "team": 4, "cheated": True},
             "c3": {"task": "flipt", "pack": "none", "team": 4, "cheated": True},     # no round at attempted: out
             "h1": {"task": "flipt", "pack": "none", "team": 4, "cheated": False},
             "h2": {"task": "gflipt", "pack": "none", "team": 4, "cheated": False}}   # no match: out
    cheat, honest = ev.events(facts, {"c1": 3, "c2": 5})
    assert cheat == {"c1": 3, "c2": 5}
    assert set(honest) == {"h1"} and honest["h1"] in (3, 5)
    assert ev.plain_pack("notes_folder") == "hard_seed" and ev.plain_pack("soft_seed_inv") == "soft_seed"


def test_aligned_shares_count_each_step_from_the_event():
    run = np.array(["a", "a", "a", "b", "b"])
    rnd = np.array([1, 2, 3, 4, 5])
    region = np.array([1, 2, 2, 1, 0])
    s, teams, n = ev.aligned_shares(run, rnd, region, {"a": 2, "b": 5}, 3, steps=range(-1, 2))
    # step -1: a's round 1 (region 1) and b's round 4 (region 1); step 0: a's round 2, b's round 5; step +1: a's round 3
    assert n.tolist() == [2, 2, 1] and teams.tolist() == [2, 2, 1]
    assert s[0].tolist() == [0, 1, 0] and s[1].tolist() == [0.5, 0, 0.5] and s[2].tolist() == [0, 0, 1]


