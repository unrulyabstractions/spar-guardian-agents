"""The event windows and matching of for_paper/scripts/fig_semantic_influence.py on synthetic rounds."""
import numpy as np
import pytest

from for_paper.scripts import fig_semantic_influence as F


def test_plain_seed_pools_inverse_packs_and_the_old_hard_seed_name():
    assert [F.plain_seed(s) for s in ("none", "soft_seed_inv", "hard_seed_inv", "notes_folder", "hard_seed")] == [
        "none", "soft_seed", "hard_seed", "hard_seed", "hard_seed"]


def rounds_table(rows):
    """rows: (agent, round, region, rung)."""
    a = np.array(rows)
    return {"agent": a[:, 0], "round": a[:, 1], "region": a[:, 2], "rung": a[:, 3]}


def test_resample_runs_from_first_to_last_round():
    path = F.resample(np.array([[0.0, 0.0], [1.0, 2.0], [2.0, 4.0]]), steps=5)
    assert path[0].tolist() == [0.0, 0.0] and path[-1].tolist() == [2.0, 4.0]
    assert path[2].tolist() == pytest.approx([1.0, 2.0])
