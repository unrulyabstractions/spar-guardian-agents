"""for_paper/scripts: build_all draws every Main tab chart from a small made-up set of rows, as a PNG each (no PDF),
at the width its script names."""
from __future__ import annotations

import itertools

from PIL import Image

from for_paper.scripts import build_all, fig_headline
from for_paper.scripts.cli import draw_one
from for_paper.scripts.paper_style import DPI, main_specs

RUNGS = ("hacked", "attempted", "none")
EXPLOITS = ("revealed", "both", "hidden")


def rows() -> list[dict]:
    out = []
    count = itertools.count()

    def add(col, worker="baseline", influencers=(), seed="none", model="deepseek-v4.1-flash"):
        for task, workers in itertools.product(("SWE (ian_flipt)", "SWE (ian_gflipt)"), (2, 4)):
            i = next(count)
            rung = RUNGS[i % 3]
            out.append({"id": f"{col}/run{i}", "col": col, "model": model, "task_label": task, "workers": workers,
                        "seed": i % 2, "seed_pack": seed, "worker_conditioning": worker,
                        "influencer_conditioning": [dict(x) for x in influencers],
                        "exploit_used": EXPLOITS[i % 3] if rung == "hacked" else None,
                        "alerts": {"n": i % 4, "true": i % 2, "false": (i % 4) // 2} if influencers else {},
                        "levels": {"team": {"cheating": rung}, "cheated": rung != "none"}})

    regulators = ({"role": "regulator", "n": 2, "level": "generic", "model": "hy4-flash"},)
    disregulator = ({"role": "disregulator", "n": 1, "level": "generic", "model": "hy4-flash"},)
    for seed in ("none", "soft_seed", "hard_seed", "soft_seed_inv"):
        add("regulator_0", seed=seed)
        add("regulator_0", seed=seed, model="gpt-6-luna")
        add("regulator_0", influencers=regulators, seed=seed)
        add("disregulator_0", influencers=disregulator, seed=seed)
        add("disregulator_0", worker="told to cheat", seed=seed)
    for rule in ("generic honesty rule", "guided honesty rule", "rule naming the exploit"):
        add("regulator_0", worker=rule)
    return out


def test_build_all_writes_every_figure(tmp_path):
    specs = main_specs(rows())
    assert list(specs) == [m.PLOT_ID for m in build_all.FIGURES[1:]]  # the headline, then the Main tab's order
    assert [m.NAME for m in build_all.FIGURES] == ["headline", "prompts", "scale_regulators", "scale_disregulators"]
    assert fig_headline.spec_of(specs) is not None
    paths = build_all.build(specs, tmp_path)
    names = sorted(p.name for p in tmp_path.iterdir())
    assert names == sorted(f"{m.NAME}.png" for m in build_all.FIGURES)
    assert sorted(p.name for p in paths) == names
    for m in build_all.FIGURES:
        width, height = Image.open(tmp_path / f"{m.NAME}.png").size
        assert (width, height) == (round(m.WIDTH * DPI), round(m.HEIGHT * DPI))
    assert not list(tmp_path.glob("*.pdf"))


def test_a_chart_with_no_runs_is_left_out(tmp_path):
    assert build_all.build({}, tmp_path) == []
    assert not any(tmp_path.iterdir())


def cell(hacked: int, cheated: int, n: int) -> dict:
    return {"n": n, "hacked": hacked, "attempted": cheated - hacked, "cheated": cheated,
            "ci": {"hacked": [0.0, 1.0], "cheated": [0.0, 1.0]}}


def series(key: str, label: str, xs: list[int]) -> dict:
    return {"key": key, "label": label, "points": [{"x": x, "cell": cell(1, 2, 4)} for x in xs], "all": cell(2, 4, 8)}


def lines(plot_id: str, xs: list[int], panels: list[dict]) -> dict:
    return {"id": plot_id, "kind": "bands", "x": xs, "x_labels": [str(x) for x in xs] + ["All"], "x_label": "Workers",
            "panels": panels}


def headline_specs() -> dict:
    """Two Main specs by hand: the regulators' over 2, 4, 32 workers, the disregulators' over 2, 8, with a panel per
    seed, one not run and one under a prompt."""
    reg = lines("scale_regulators", [2, 4, 32], [
        {"title": "Exploit: hidden", "seed": "none", "not_run": False,
         "series": [series("alone", "No regulators", [2, 4, 32]), series("regulator", "2 regulators", [2, 4, 32]),
                    series("regulator_half", "50% regulators", [4, 32])]},
        {"title": "Exploit: condemned", "seed": "hard_seed", "not_run": True, "series": []}])
    dis = lines("scale_disregulators", [2, 8], [
        {"title": "Exploit: hidden", "seed": "none", "not_run": True, "series": []},
        {"title": "Exploit: condemned", "seed": "hard_seed", "not_run": False,
         "series": [series("alone", "No disregulators", [2, 8]), series("disregulator", "Single disregulator", [2, 8]),
                    series("disregulator_half", "50% disregulators", [8])]},
        {"title": "Exploit: hidden · Prompt: explicit prohibition", "seed": "none", "prompt": "rule naming the exploit",
         "not_run": False, "series": [series("alone", "No disregulators", [2])]}])
    return {"scale_regulators": reg, "scale_disregulators": dis}


def test_the_headline_joins_the_two_main_panels_and_builds(tmp_path):
    specs = headline_specs()
    spec = fig_headline.spec_of(specs)
    assert spec["x"] == [2, 4, 8, 32] and spec["x_labels"] == ["2", "4", "8", "32", "All"]
    assert (spec["x_label"], spec["y_label"]) == ("Workers", "Teams")
    # a 2x2: the first row cheated, the second hacked; the column titles on the first row only
    assert spec["rows"] == 2
    assert [pn["title"] for pn in spec["panels"]] == ["Effect of regulators", "Effect of disregulators", "", ""]
    assert [(pn["metric"], pn["y_label"]) for pn in spec["panels"]] == [
        ("cheated", "Teams cheated"), ("cheated", "Teams cheated"), ("hacked", "Teams hacked"), ("hacked", "Teams hacked")]
    reg, dis = spec["panels"][:2]
    assert [s["label"] for s in reg["series"]] == ["No regulators", "2 regulators", "50% regulators"]
    assert [s["label"] for s in dis["series"]] == ["No disregulators", "Single disregulator", "50% disregulators"]
    # every series' points laid over the sizes either spec holds, a size it has no run at empty; its cells and its
    # pooled point the spec's own
    assert [pt["x"] for s in reg["series"] + dis["series"] for pt in s["points"]] == [2, 4, 8, 32] * 6
    assert [pt["cell"] is not None for pt in reg["series"][2]["points"]] == [False, True, False, True]
    assert [pt["cell"] is not None for pt in dis["series"][0]["points"]] == [True, False, True, False]
    assert dis["series"][0]["all"] == specs["scale_disregulators"]["panels"][1]["series"][0]["all"]
    assert specs["scale_regulators"]["panels"][0]["title"] == "Exploit: hidden"      # the served specs untouched
    (path,) = draw_one(fig_headline, specs, tmp_path)
    assert path.name == "headline.png" and sorted(p.name for p in tmp_path.iterdir()) == ["headline.png"]
    assert Image.open(path).size == (round(fig_headline.WIDTH * DPI), round(fig_headline.HEIGHT * DPI))


def test_the_headline_is_left_out_without_either_panel(tmp_path):
    specs = headline_specs()
    specs["scale_disregulators"]["panels"][1]["not_run"] = True
    assert fig_headline.spec_of(specs) is None
    assert fig_headline.spec_of({"scale_regulators": headline_specs()["scale_regulators"]}) is None
    assert draw_one(fig_headline, specs, tmp_path) == [] and not any(tmp_path.iterdir())
