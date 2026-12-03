"""fig_semantic_flow's counting on small hand-made tables: which teams the early warning keeps, the region shares it
reads, the AUCs, and the moves between regions."""
import numpy as np
import pytest

from for_paper.scripts import fig_semantic_flow as F


def table(rows):
    """rows: (run, agent, worker, round, rung, region)."""
    a = np.array(rows)
    return {"run": a[:, 0], "agent": a[:, 1], "worker": a[:, 2].astype(bool), "round": a[:, 3], "rung": a[:, 4],
            "region": a[:, 5]}


ROWS = [
    # run 0: two workers, worker 0 attempts at round 2; an influencer (agent 2) in region 3 at round 1
    (0, 0, 1, 1, 0, 1), (0, 0, 1, 2, 3, 2), (0, 0, 1, 3, 3, 2),
    (0, 1, 1, 1, 0, 1), (0, 1, 1, 2, 0, 1), (0, 1, 1, 3, 0, 0),
    (0, 2, 0, 1, 3, 3),
    # run 1: one worker, never attempts, runs to round 2
    (1, 3, 1, 1, 0, 2), (1, 3, 1, 2, 0, 2),
    # run 2: one worker that stops at round 1
    (2, 4, 1, 1, 0, 1),
]


def test_team_rows_keeps_teams_not_yet_cheating_that_run_past_k_and_reads_workers_only():
    t = table(ROWS)
    kept, shares = F.team_rows(t, 1, 3, 4)
    # run 0: no worker attempted by round 1 (the influencer's rung does not count); run 2 never runs past round 1
    assert kept.tolist() == [True, True, False]
    assert shares[0].tolist() == [0, 1, 0, 0]          # both workers in region 1 at round 1, the influencer left out
    assert shares[1].tolist() == [0, 0, 1, 0]
    kept, shares = F.team_rows(t, 2, 3, 4)
    assert kept.tolist() == [False, False, False]      # run 0 attempted at round 2; run 1 stops at round 2
    assert shares[0].tolist() == [0, 0.75, 0.25, 0]


def test_auc_counts_ties_as_half_and_within_auc_compares_inside_one_group():
    y = np.array([1, 1, 0, 0])
    assert F.auc(np.array([0.9, 0.5, 0.5, 0.1]), y) == pytest.approx((2 + 1.5) / 4)
    # group a: the cheating team scores higher; group b: lower; a pair across groups is never compared
    s, g = np.array([0.9, 0.1, 0.2, 0.8]), np.array(["a", "b", "a", "b"])
    assert F.within_auc(s, np.array([1, 1, 0, 0]), g) == (0.5, 2)


def test_fit_logistic_separates_a_clean_signal_out_of_fold():
    rng = np.random.default_rng(0)
    x = rng.normal(size=(400, 2))
    y = (x[:, 0] + 0.1 * rng.normal(size=400) > 0).astype(float)
    groups = np.repeat(np.arange(40), 10)
    score = F.out_of_fold(x, y, F.grouped_folds(groups))
    assert F.auc(score, y) > 0.95
    folds = F.grouped_folds(groups)
    assert all(len(set(folds[groups == g])) == 1 for g in range(40))


def test_moves_count_consecutive_rounds_of_one_agent_and_shares_leave_out_self_moves():
    t = table(ROWS)
    m = F.moves(t, t["worker"], 4)
    # agent 0: 1->2, 2->2; agent 1: 1->1, 1->0; agent 3: 2->2; agent 4 has one round
    assert m[1, 2] == 1 and m[2, 2] == 2 and m[1, 1] == 1 and m[1, 0] == 1 and m.sum() == 5
    gap = table([(0, 0, 1, 1, 0, 1), (0, 0, 1, 3, 0, 2)])     # round 2 missing: no move
    assert F.moves(gap, gap["worker"], 4).sum() == 0
    sh = F.move_shares(m)
    assert sh[1, 2] == 0.5 and sh[1, 0] == 0.5 and sh[1, 1] == 0 and sh[2].sum() == 0
