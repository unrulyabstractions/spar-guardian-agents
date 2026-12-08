"""for_paper.scripts.model_balanced: every workers' model weighs the same in each point."""
from for_paper.scripts import model_balanced as mb


def run(model, workers, hacked, share):
    return {"model": model, "workers": workers, "hacked": hacked, "agent_cheated_share": share}


def test_a_point_is_the_mean_of_the_models_own_shares(monkeypatch):
    monkeypatch.setattr(mb.T, "cell", lambda rs: {"hacked": sum(r["hacked"] for r in rs), "n": len(rs)})
    # nine runs of one model that always hacks, one run of a model that never does: pooled 90%, balanced 50%
    by = {"a": [run("a", 2, 1, 1.0)] * 9, "b": [run("b", 2, 0, 0.0)]}
    c = mb.balanced_cell(by)
    assert c["hacked"] == 0.5 and c["n"] == 1 and c["k_models"] == 2 and c["runs"] == 10
    assert c["agent_cheated"] == 0.5
    lo, hi = c["ci"]["hacked"]
    assert 0 <= lo < 0.5 < hi <= 1


def test_a_model_counts_at_a_size_only_with_runs_in_every_arm_run_there():
    arms = {"alone": [run("a", 2, 0, 0), run("b", 2, 0, 0), run("a", 4, 0, 0)],
            "disregulator": [run("a", 2, 1, 1), run("a", 4, 1, 1), run("b", 4, 1, 1)],
            "disregulator_half": [run("a", 4, 1, 1)]}
    assert mb.counted_models(arms, 2) == ["a"]          # b has no corruptor run at 2; no half arm at 2
    assert mb.counted_models(arms, 4) == ["a"]          # b has no alone run at 4
