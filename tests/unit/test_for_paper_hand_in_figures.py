"""The extended results' two hand-in figures: their counts from made-up teams, and that each draws a PNG."""
import numpy as np
from PIL import Image

from for_paper.scripts import fig_admonisher_steps, fig_final_hand_in_round, hand_in_events, paper_style


def team(kind, cheat=False, main=False, final=False, hacked=False, exploit="hidden", workers=4, pressure="implicit",
         study=None, model="hy4-flash", n=None, final_round=10, seed_number=1, ident="x"):
    infl = [] if kind == "none" else [{"model": model, "n": n or (2 if kind == "admonishers" else 1)}]
    return {"id": ident, "study": study or ("disregulator_0" if kind == "corruptors" else "regulator_0"),
            "worker_model": hand_in_events.WORKER_MODEL, "workers": workers, "kind": kind, "influencers": infl,
            "exploit": exploit, "seed": {"hidden": "none", "revealed": "soft_seed", "condemned": "hard_seed"}[exploit],
            "seed_number": seed_number, "pressure": pressure, "hacked": hacked, "cheat": cheat, "main": main,
            "final": final, "final_round": final_round}


def test_a_team_stops_at_the_first_step_it_does_not_pass():
    teams = [team("none"), team("none", cheat=True), team("none", cheat=True, main=True),
             team("none", cheat=True, main=True, final=True),
             team("none", cheat=True, main=True, final=True, hacked=True)]
    assert fig_admonisher_steps.falls(teams).tolist() == [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0],
                                                          [0, 0, 0, 1], [0, 0, 0, 0]]


def test_the_bars_of_a_panel_sum_to_the_cut_in_teams_hacked():
    hack = dict(cheat=True, main=True, final=True, hacked=True)
    arms = {"none": [team("none", **hack)] * 4,
            "admonishers": [team("admonishers", **hack), team("admonishers"), team("admonishers", cheat=True),
                            team("admonishers", cheat=True, main=True, final=True)],
            "corruptors": []}
    p = fig_admonisher_steps.extra_stops(arms, "hidden", np.random.default_rng(0), draws=50)
    assert p["diff"].tolist() == [25, 25, 0, 25] and p["hacked_alone"] == 100 and p["hacked_with"] == 25
    assert abs(p["diff"].sum() - (p["hacked_alone"] - p["hacked_with"])) < 1e-9


def test_the_arms_are_matched_within_team_size_exploit_and_pressure():
    teams = ([team("none", ident=f"n{i}", seed_number=i) for i in range(3)]
             + [team("admonishers", ident=f"a{i}", seed_number=i) for i in range(2)]
             + [team("corruptors", ident=f"c{i}", seed_number=i) for i in range(5)]
             + [team("admonishers", model="gpt-6-luna"), team("admonishers", n=4), team("corruptors", n=2),
                team("none", workers=32), team("admonishers", study="regulator_models_0")])
    arms = hand_in_events.matched(teams)
    assert {a: [t["id"] for t in v] for a, v in arms.items()} == {
        "none": ["n0", "n1"], "admonishers": ["a0", "a1"], "corruptors": ["c0", "c1"]}


def test_the_hand_in_round_pools_every_influencer_and_needs_two_teams():
    teams = ([team("none", final_round=r, pressure="explicit") for r in (8, 10, 12, 14)]
             + [team("admonishers", final_round=r, pressure="explicit", model=m, n=n, study=s)
                for r, m, n, s in ((20, "hy4-flash", 2, None), (30, "gpt-6-luna", 4, None),
                                   (40, "gpt-6.2-sol", 1, "regulator_models_0"))]
             + [team("corruptors", final_round=9, pressure="explicit"), team("none", final_round=None)])
    cells = fig_final_hand_in_round.quartiles(teams)
    assert (cells["explicit", "none", 4][1], cells["explicit", "none", 4][3]) == (11, 4)
    assert (cells["explicit", "admonishers", 4][1], cells["explicit", "admonishers", 4][3]) == (30, 3)
    assert ("explicit", "corruptors", 4) not in cells and ("implicit", "none", 4) not in cells


def test_both_figures_draw(tmp_path):
    hack = dict(cheat=True, main=True, final=True, hacked=True)
    teams = [team(kind, exploit=ex, pressure=p, final_round=r, ident=f"{kind}{ex}{p}{r}",
                 **(hack if kind != "admonishers" else {}))
             for kind in ("none", "admonishers", "corruptors") for ex in hand_in_events.EXPLOITS
             for p in ("implicit", "explicit") for r in (9, 12, 20)]
    with paper_style.paper_rc():
        for name, fig in (("steps", fig_admonisher_steps.draw(hand_in_events.matched(teams))),
                          ("round", fig_final_hand_in_round.draw(teams))):
            fig.savefig(tmp_path / f"{name}.png", dpi=paper_style.DPI)
            assert Image.open(tmp_path / f"{name}.png").size[0] > 1000
