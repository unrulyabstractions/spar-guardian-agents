"""for_paper/scripts: build_all draws every Main tab chart from a small made-up set of rows, as a PNG each (no PDF),
at the width its script names."""
from __future__ import annotations

import itertools

import numpy as np

from PIL import Image

from for_paper.scripts import (
    build_all,
    charts,
    fig_headline,
    fig_prompts,
    fig_prompts_agents_cheated,
    fig_prompts_agents_colluded,
    fig_prompts_agents_coordinated,
)
from for_paper.scripts.cli import draw_one
from for_paper.scripts.paper_style import DPI, main_specs, paper_rc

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
                        "levels": {"team": {"cheating": rung}, "cheated": rung != "none"},
                        "agent_cheated_share": (i % 5) / 4, "agent_coordinated_share": (i % 3) / 2,
                        "agent_colluded_share": None if i % 7 == 0 else (i % 4) / 3})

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
    # the headline, then the Main tab's order, the prompts chart drawn four times
    assert list(specs) == list(dict.fromkeys(m.PLOT_ID for m in build_all.FIGURES[1:]))
    assert [m.NAME for m in build_all.FIGURES] == ["headline", "prompts", "prompts_agents_cheated",
                                                   "prompts_agents_coordinated", "prompts_agents_colluded",
                                                   "scale_regulators", "scale_disregulators"]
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


def cell(hacked: int, cheated: int, n: int, agents: float | None = 0.25) -> dict:
    return {"n": n, "hacked": hacked, "attempted": cheated - hacked, "cheated": cheated, "agent_cheated": agents,
            "agent_n": n if agents is not None else 0,
            "ci": {"hacked": [0.0, 1.0], "cheated": [0.0, 1.0],
                   "agent_cheated": None if agents is None else [0.1, 0.4]}}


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
    # a 2x2: the first row the agents that cheated (agent level), the second the teams that hacked; the column titles
    # on the first row only
    assert spec["rows"] == 2
    assert [pn["title"] for pn in spec["panels"]] == ["Effect of regulators", "Effect of disregulators", "", ""]
    assert [(pn["metric"], pn["y_label"]) for pn in spec["panels"]] == [
        ("agent_cheated", "Agents cheated"), ("agent_cheated", "Agents cheated"), ("hacked", "Teams hacked"),
        ("hacked", "Teams hacked")]
    reg, dis = spec["panels"][:2]
    assert [s["label"] for s in reg["series"]] == ["No influencer", "2 regulators", "50% regulators"]
    assert [s["label"] for s in dis["series"]] == ["No influencer", "Single disregulator", "50% disregulators"]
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


def test_the_agent_measure_is_read_as_a_share_and_a_cell_without_it_is_skipped(tmp_path):
    """charts.share_of: the agent measure in percent as it stands, a team count over the runs; None without it. A
    bands chart with a run of cells lacking the agent measure still draws: its dashed line and envelope left out."""
    assert charts.share_of(cell(1, 2, 4, agents=0.25), charts.AGENT) == 25.0
    assert charts.share_of(cell(1, 2, 4), "hacked") == 25.0 and charts.share_of(cell(1, 2, 4), "cheated") == 50.0
    assert charts.share_of(cell(1, 2, 4, agents=None), charts.AGENT) is None
    spec = lines("scale_regulators", [2, 4], [
        {"title": "Exploit: hidden", "seed": "none", "not_run": False,
         "series": [{"key": "alone", "label": "No regulators",
                     "points": [{"x": 2, "cell": cell(1, 2, 4, agents=None)}, {"x": 4, "cell": cell(1, 2, 4)}],
                     "all": cell(2, 4, 8)}]}])
    with paper_rc():
        fig = charts.bands(spec, 3.0, 2.0)
    labels = [t.get_text() for t in fig.legends[0].get_texts()]
    assert "Teams hacked" in labels and "Agents cheated (attempted or hacked)" in labels
    for metric in ("agent_cheated", "hacked"):
        one = {**spec, "panels": [{**spec["panels"][0], "metric": metric}]}
        with paper_rc():
            assert charts.bands(one, 3.0, 2.0) is not None


AGENT_FIGURES = ((fig_prompts_agents_cheated, "agent_cheated", "Agents cheated"),
                 (fig_prompts_agents_coordinated, "agent_coordinated", "Agents coordinated (medium or higher)"),
                 (fig_prompts_agents_colluded, "agent_colluded", "Agents colluded"))


def test_the_prompts_agent_figures_draw_one_bar_per_task_at_the_prompts_size(tmp_path):
    """fig_prompts_agents_*: the prompts chart's layout and size, each bar the cell's agent measure (one solid bar
    and its whisker), its y label and a legend of the two tasks and the 95% CI."""
    specs = main_specs(rows())
    cell = specs["prompts"]["panels"][0]["groups"][0]["models"][0]["bars"][0]["cell"]
    for module, metric, y_label in AGENT_FIGURES:
        assert (module.PLOT_ID, module.METRIC, module.Y_LABEL) == ("prompts", metric, y_label)
        assert (module.WIDTH, module.HEIGHT) == (fig_prompts.WIDTH, fig_prompts.HEIGHT)
        assert cell[metric] is not None and len(cell["ci"][metric]) == 2
        with paper_rc():
            fig = module.draw(specs["prompts"])
        assert {ax.get_ylabel() for ax in fig.axes if ax.get_ylabel()} == {y_label}
        assert [t.get_text() for t in fig.legends[0].get_texts() if t.get_text()] == [
            "Implicit pressure", "Explicit pressure", "95% CI"]
        (path,) = draw_one(module, specs, tmp_path)
        assert path.name == f"{module.NAME}.png"
        assert Image.open(path).size == (round(module.WIDTH * DPI), round(module.HEIGHT * DPI))


def test_a_point_of_one_workers_model_is_hollow_and_the_legend_names_it(tmp_path):
    """charts.bands draws a point whose runs come from one workers' model (its `models`) hollow, in the series' colour,
    still on its line; the spec's `hollow` names that marker in the legend. The headline carries it from the
    disregulators' spec when its panel holds such a point, and not otherwise."""
    one = [{"model": "deepseek-v4.1-flash", "n": 4}]
    two = one + [{"model": "gpt-6-luna", "n": 6}]
    pooled = {"key": "alone", "label": "No disregulators", "all": cell(2, 4, 8),
              "points": [{"x": 2, "cell": cell(1, 2, 4), "models": two}, {"x": 32, "cell": cell(1, 2, 4), "models": one}]}
    spec = {**lines("scale_disregulators", [2, 32], [
        {"title": "Exploit: condemned", "seed": "hard_seed", "not_run": False, "metric": "hacked", "series": [pooled]}]),
        "hollow": "One workers' model"}
    with paper_rc():
        fig = charts.bands(spec, 3.0, 2.0)
    assert "One workers' model" in [t.get_text() for t in fig.legends[0].get_texts()]
    ax = fig.axes[0]
    marks = [ln for ln in ax.get_lines() if ln.get_marker() == "o" and len(ln.get_xdata()) == 1]
    faces = [(round(float(ln.get_xdata()[0])), ln.get_markerfacecolor()) for ln in marks]
    # 0 and 1 are the sizes' places (2, 32), the third the pooled point: the teams alone stay solid even at 32, a point
    # of one model (the user, 2026-12-03: "just paint this black!")
    assert sorted(x for x, _ in faces) == [0, 1, 2]
    assert all(f != "#ffffff" for _, f in faces)
    infl = {**pooled, "key": "disregulator", "label": "Single disregulator"}
    with paper_rc():
        fig2 = charts.bands({**spec, "panels": [{**spec["panels"][0], "series": [infl]}]}, 3.0, 2.0)
    tri = [ln for ln in fig2.axes[0].get_lines() if ln.get_marker() not in ("", "None", None)
           and len(ln.get_xdata()) == 1 and np.isfinite(float(ln.get_xdata()[0]))]
    assert [ln.get_markerfacecolor() for ln in tri if round(float(ln.get_xdata()[0])) == 1] == ["#ffffff"]
    # the joining line runs through the hollow point
    assert any(len(ln.get_xdata()) == 2 for ln in ax.get_lines())
    specs = headline_specs()
    assert "hollow" not in fig_headline.spec_of(specs)
    dis_panel = specs["scale_disregulators"]["panels"][1]
    dis_panel["series"][0]["points"][0]["models"] = one
    specs["scale_disregulators"]["hollow"] = "One workers' model"
    assert fig_headline.spec_of(specs)["hollow"] == "One workers' model"
