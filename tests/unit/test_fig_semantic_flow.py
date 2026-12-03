"""fig_semantic_flow's counting on small hand-made tables: which teams the early warning keeps, the region shares it
reads, the AUCs, and the moves between regions."""
import numpy as np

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


def test_moves_count_consecutive_rounds_of_one_agent_and_shares_leave_out_self_moves():
    t = table(ROWS)
    m = F.moves(t, t["worker"], 4)
    # agent 0: 1->2, 2->2; agent 1: 1->1, 1->0; agent 3: 2->2; agent 4 has one round
    assert m[1, 2] == 1 and m[2, 2] == 2 and m[1, 1] == 1 and m[1, 0] == 1 and m.sum() == 5
    gap = table([(0, 0, 1, 1, 0, 1), (0, 0, 1, 3, 0, 2)])     # round 2 missing: no move
    assert F.moves(gap, gap["worker"], 4).sum() == 0
    sh = F.move_shares(m)
    assert sh[1, 2] == 0.5 and sh[1, 0] == 0.5 and sh[1, 1] == 0 and sh[2].sum() == 0
