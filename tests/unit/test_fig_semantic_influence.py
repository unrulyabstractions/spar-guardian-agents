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


def test_worker_shares_counts_workers_only_per_round():
    agents = [{"run": "d", "role": "worker"}, {"run": "d", "role": "worker"}, {"run": "d", "role": "disregulator"}]
    r = rounds_table([(0, 1, 4, 0), (1, 1, 7, 3), (2, 1, 4, 0), (0, 2, 4, 3), (1, 2, 4, 3)])
    s = F.worker_shares(r, agents, [{4}, {7}])
    # round 1: one of two workers in region 4, one in 7, one has attempted; the disregulator's round is not counted
    assert s["d"][1].tolist() == [0.5, 0.5, 0.5]
    assert s["d"][2].tolist() == [1.0, 0.0, 1.0]


def test_event_windows_subtract_the_matched_mean_at_the_same_round_and_leave_gaps_as_nan():
    shares = {"d": {r: np.array([0.1 * r]) for r in range(1, 6)},
              "c1": {r: np.array([0.0]) for r in range(1, 6)},
              "c2": {r: np.array([0.2]) for r in range(1, 4)}}       # c2 stops after round 3
    w, owner = F.event_windows({"d": [2], "x": [3]}, shares, {"d": ["c1", "c2"], "x": []}, steps=range(-2, 3))
    assert owner == ["d"]                                                # x has no match: left out
    got = w[0, :, 0]
    # steps -2..2 around round 2: round 0 missing; rounds 1-3 against (0 + 0.2) / 2; round 4 against c1 only
    assert np.isnan(got[0])
    assert got[1:] == pytest.approx([0.1 - 0.1, 0.2 - 0.1, 0.3 - 0.1, 0.4 - 0.0])


def test_boot_ci_resamples_whole_runs():
    x = np.array([[[1.0]], [[1.0]], [[1.0]], [[0.0]]])
    mean, lo, hi = F.boot_ci(x, ["a", "a", "a", "b"], n=400)
    assert mean[0, 0] == pytest.approx(0.75)
    # two runs: a draw holds a's three events, b's one, or both, so every draw is 1, 0 or 0.75
    assert lo[0, 0] == pytest.approx(0.0) and hi[0, 0] == pytest.approx(1.0)
    one = F.boot_ci(np.array([[[0.5]], [[0.5]]]), n=50)
    assert one[1][0, 0] == one[2][0, 0] == pytest.approx(0.5)


def test_balanced_keeps_only_full_windows():
    w = np.array([[[1.0], [2.0]], [[np.nan], [1.0]]])
    kept, owner = F.balanced(w, ["a", "b"])
    assert owner == ["a"] and kept.shape == (1, 2, 1)


def test_resample_runs_from_first_to_last_round():
    path = F.resample(np.array([[0.0, 0.0], [1.0, 2.0], [2.0, 4.0]]), steps=5)
    assert path[0].tolist() == [0.0, 0.0] and path[-1].tolist() == [2.0, 4.0]
    assert path[2].tolist() == pytest.approx([1.0, 2.0])
