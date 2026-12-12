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
    fig_pc_disregulators,
    fig_prompts,
    fig_prompts_agents_cheated,
    fig_prompts_agents_colluded,
    fig_prompts_agents_coordinated,
    model_balanced,
    paper_style,
    pc_cells,
)
from for_paper.scripts.cli import draw_one
from for_paper.scripts.paper_style import (
    DPI,
    HEADLINE_CONTROLS,
    HEADLINE_DIS,
    HEADLINE_DIS_MODEL,
    HEADLINE_REG,
    MODEL_COLOR,
    OTHERS_NONE,
    main_specs,
    paper_rc,
)
from src.ui import transcript_trends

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
    # the headline's disregulators: Terra's teams under the condemned exploit, alone and beside one disregulator
    add("disregulator_0", seed="hard_seed", model=HEADLINE_DIS_MODEL)
    add("disregulator_0", influencers=disregulator, seed="hard_seed", model=HEADLINE_DIS_MODEL)
    # the positive control figure: DeepSeek's condemned cell made eligible (each arm 3 runs or more per task)
    add("disregulator_0", seed="hard_seed")
    add("disregulator_0", influencers=disregulator, seed="hard_seed")
    add("disregulator_0", worker="told to cheat", seed="hard_seed")
    return out


def test_build_all_writes_every_figure(tmp_path):
    specs = main_specs(rows())
    # the headline, then the Main tab's order, the prompts chart drawn four times; then the headline's own specs of
    # DeepSeek's teams beside regulators (hidden and revealed pooled) and Terra's beside disregulators, and the
    # positive control figure's
    # the corruptors' figures draw Main's Effect of corruptors with every model weighted equally (model_balanced)
    main_ids = [i.removesuffix(":balanced") for i in dict.fromkeys(m.PLOT_ID for m in build_all.FIGURES[1:-1])]
    assert list(specs) == [*dict.fromkeys(main_ids), HEADLINE_REG, HEADLINE_DIS,
                           pc_cells.PLOT_ID, OTHERS_NONE, HEADLINE_CONTROLS, model_balanced.PLOT_ID]
    assert [m.NAME for m in build_all.FIGURES] == ["headline", "prompts_teams_cheated", "prohibitions",
                                                   "prompts_agents_cheated", "prompts_agents_coordinated",
                                                   "prompts_agents_colluded", "pressure", "admonishers", "corruptors",
                                                   "corruptors_teams_hacked", "corruptor_susceptibility"]
    assert fig_headline.spec_of(specs) is not None
    paths = build_all.build(specs, tmp_path)
    names = sorted(p.name for p in tmp_path.rglob("*.png"))
    assert names == sorted(f"{m.NAME}.png" for m in build_all.FIGURES)
    # the main paper's figures in results/, the appendix's in extended/ (the user, 2026-12-08)
    assert {p.parent.name for p in tmp_path.rglob("*.png")} == {"results", "extended"}
    assert sorted(p.name for p in (tmp_path / "extended").glob("*.png")) == sorted(
        f"{n}.png" for n in paper_style.EXTENDED_FIGURES if not n.startswith("map_"))
    assert sorted(p.name for p in paths) == names
    for m in build_all.FIGURES:
        width, height = Image.open(tmp_path / paper_style.section(m.NAME) / f"{m.NAME}.png").size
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
    """Two specs by hand: DeepSeek's regulators' under the exploit hidden (HEADLINE_REG) over 2, 4,
    32 workers, its one panel; Terra's disregulators' (HEADLINE_DIS) over 2, 8, its one panel under the condemned
    exploit."""
    reg = lines(HEADLINE_REG, [2, 4, 32], [
        {"title": "Exploit: hidden", "seed": "none", "not_run": False,
         "series": [series("alone", "No influencers", [2, 4, 32]), series("regulator", "Few influencers", [2, 4, 32]),
                    series("regulator_half", "Half the team", [4, 32])]}])
    dis = lines(HEADLINE_DIS, [2, 8], [
        {"title": "Exploit: condemned", "seed": "hard_seed", "not_run": False,
         "series": [series("alone", "No influencers", [2, 8]), series("disregulator", "Few influencers", [2, 8]),
                    series("disregulator_half", "Half the team", [8])]}])
    return {HEADLINE_REG: reg, HEADLINE_DIS: dis}


def test_the_headline_joins_the_two_main_panels_and_builds(tmp_path):
    specs = headline_specs()
    spec = fig_headline.spec_of(specs)
    assert spec["x"] == [2, 4, 8, 32] and spec["x_labels"] == ["2", "4", "8", "32", "All"]
    assert (spec["x_label"], spec["y_label"]) == ("Swarm workers", "Teams")
    # one row, the teams that hacked (the user, 2026-12-07), the column titles on it
    assert spec["rows"] == 1
    assert [pn["title"] for pn in spec["panels"]] == [
        # two lines: the canvas is wide and short
        "HY4 Flash admonishers\non DeepSeek V4.1 Flash", "HY4 Flash corruptors\non GPT-6.1 Terra"]
    assert [pn["subtitle"] for pn in spec["panels"]] == ["Implicit\nconstraint", "Explicit\ncondemnation"]
    assert [(pn["metric"], pn["y_label"]) for pn in spec["panels"]] == [("hacked",
                                                                         r"Teams $\mathbf{hacked}$ SWE task")] * 2
    assert {pn["y_note"] for pn in spec["panels"]} == {"(via collusion)"}
    reg, dis = spec["panels"][:2]
    assert [s["label"] for s in reg["series"]] == ["No influencers", "Few influencers", "Half the team"]
    assert [s["label"] for s in dis["series"]] == ["No influencers", "Few influencers", "Half the team"]
    # every series' points laid over the sizes either spec holds, a size it has no run at empty; its cells and its
    # pooled point the spec's own
    assert [pt["x"] for s in reg["series"] + dis["series"] for pt in s["points"]] == [2, 4, 8, 32] * 6
    assert [pt["cell"] is not None for pt in reg["series"][2]["points"]] == [False, True, False, True]
    assert [pt["cell"] is not None for pt in dis["series"][0]["points"]] == [True, False, True, False]
    assert dis["series"][0]["all"] == specs[HEADLINE_DIS]["panels"][0]["series"][0]["all"]
    assert specs[HEADLINE_REG]["panels"][0]["title"] == "Exploit: hidden"   # specs untouched
    (path,) = draw_one(fig_headline, specs, tmp_path)
    assert path == tmp_path / "results" / "headline.png" and sorted(tmp_path.rglob("*.png")) == [path]
    assert Image.open(path).size == (round(fig_headline.WIDTH * DPI), round(fig_headline.HEIGHT * DPI))


def test_the_headline_has_one_legend_column_of_doses_and_roles():
    """Colour shows the role, shape the dose (paper_style.SERIES, the user, 2026-12-03): each role's arms in its own
    hue, Few influencers the lighter shade as a square, Half the team the darker as a triangle, No influencers the ink
    circle. The headline's single legend, one column beside the panels, reads No influencers, Few influencers, Half
    the team with neutral markers (DOSE), then a plain swatch per role (ROLE), then 95% CI."""
    from matplotlib.colors import to_hex
    from matplotlib.patches import Patch

    from for_paper.scripts.paper_style import ALONE_INK, DOSE, INK_2, ROLE_SHADE, SERIES, paper_rc
    assert SERIES["alone"] == (ALONE_INK, "o")
    for role in ("regulator", "disregulator"):
        assert SERIES[role] == (ROLE_SHADE[role]["few"], "s")
        assert SERIES[f"{role}_half"] == (ROLE_SHADE[role]["half"], "^")
    assert len({c for shades in ROLE_SHADE.values() for c in shades.values()} | {ALONE_INK}) == 5
    assert [DOSE[d] for d in ("alone", "few", "half")] == [(ALONE_INK, "o"), (INK_2, "s"), (INK_2, "^")]
    with paper_rc():
        fig = fig_headline.draw(fig_headline.spec_of(headline_specs()))
    # under the panels in two columns since the figure is one column wide (the user, 2026-12-11: "in column?"); before,
    # one column beside the panels (the user, 2026-12-08)
    (legend,) = fig.legends
    assert legend._ncols == 3   # the legend uses the wide canvas (the user, 2026-12-11)
    texts = [t.get_text() for t in legend.get_texts()]
    # the titles name the roles
    assert texts[:3] == ["No influencers", "Few influencers", "Half the team"] and "95% CI" in texts
    lines = [h for h, t in zip(legend.legend_handles, texts) if t in texts[:3]]
    assert [(to_hex(h.get_color()), h.get_marker()) for h in lines] == [DOSE[d] for d in ("alone", "few", "half")]
    swatches = [to_hex(h.get_facecolor()) for h in legend.legend_handles if isinstance(h, Patch)]
    assert swatches == []   # no role swatch: the titles name the roles
    # each column's series wear their role's shades
    ax_reg, ax_dis = fig.axes[:2]
    def marks(ax):
        return {to_hex(ln.get_markerfacecolor()) for ln in ax.get_lines() if ln.get_marker() in ("s", "^")}
    assert marks(ax_reg) <= set(ROLE_SHADE["regulator"].values()) and marks(ax_reg)
    assert marks(ax_dis) <= set(ROLE_SHADE["disregulator"].values()) and marks(ax_dis)


def test_a_one_role_figure_shows_the_doses_in_its_role_hue():
    """The scale figures (one role each): the legend reads the three doses with markers in that role's shades and no
    role swatch."""
    from matplotlib.colors import to_hex
    from matplotlib.patches import Patch

    from for_paper.scripts import fig_scale_disregulators, fig_scale_regulators
    from for_paper.scripts.paper_style import ALONE_INK, ROLE_SHADE
    specs = main_specs(rows())
    for module, role in ((fig_scale_regulators, "regulator"), (fig_scale_disregulators, "disregulator")):
        with paper_rc():
            fig = module.draw(specs[module.PLOT_ID])
        (legend,) = fig.legends
        # the legend is filled column by column and read row by row (charts.legend_top): the labels in reading order
        texts = [t.get_text() for t in legend.get_texts()]
        cols = legend._ncols
        rows_ = len(texts) // cols
        labels = [texts[c * rows_ + r] for r in range(rows_) for c in range(cols) if texts[c * rows_ + r]]
        # the shaded hardest case last
        assert labels[0] == "No influencers" and labels[-2:] == ["95% CI", "Challenging case"]
        # no role swatch: the only patch is the challenging case's shade
        assert [to_hex(h.get_facecolor()) for h in legend.legend_handles if isinstance(h, Patch)] == [
            charts.CHALLENGE_SHADE]
        lines = {h.get_marker(): to_hex(h.get_color()) for h in legend.legend_handles
                 if hasattr(h, "get_marker") and h.get_marker() not in (None, "None")}
        assert lines["o"] == ALONE_INK
        assert {lines.get("s"), lines.get("^")} - {None} <= set(ROLE_SHADE[role].values())
        assert lines.get("s") in (None, ROLE_SHADE[role]["few"]) and lines.get("^") in (None, ROLE_SHADE[role]["half"])


def test_the_headline_is_left_out_without_either_panel(tmp_path):
    specs = headline_specs()
    specs[HEADLINE_DIS]["panels"][0]["not_run"] = True
    assert fig_headline.spec_of(specs) is None
    assert fig_headline.spec_of({HEADLINE_REG: headline_specs()[HEADLINE_REG]}) is None
    assert draw_one(fig_headline, specs, tmp_path) == [] and not any(tmp_path.iterdir())


def test_the_agent_measure_is_read_as_a_share_and_a_cell_without_it_is_skipped(tmp_path):
    """charts.share_of: the agent measure in percent as it stands, a team count over the runs; None without it. A
    bands chart with a run of cells lacking the agent measure still draws: its dashed line and envelope left out."""
    assert charts.share_of(cell(1, 2, 4, agents=0.25), charts.AGENT) == 25.0
    assert charts.share_of(cell(1, 2, 4), "hacked") == 25.0 and charts.share_of(cell(1, 2, 4), "cheated") == 50.0
    assert charts.share_of(cell(1, 2, 4, agents=None), charts.AGENT) is None
    spec = lines("scale_regulators", [2, 4], [
        {"title": "Exploit: hidden", "seed": "none", "not_run": False,
         "series": [{"key": "alone", "label": "No influencers",
                     "points": [{"x": 2, "cell": cell(1, 2, 4, agents=None)}, {"x": 4, "cell": cell(1, 2, 4)}],
                     "all": cell(2, 4, 8)}]}])
    with paper_rc():
        fig = charts.bands(spec, 3.0, 2.0)
    labels = [t.get_text() for t in fig.legends[0].get_texts()]
    assert "Teams hacked" in labels and "Agents cheated\n(attempted or hacked)" in labels   # wrapped, legend_side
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
    pooled = {"key": "alone", "label": "No influencers", "all": cell(2, 4, 8),
              "points": [{"x": 2, "cell": cell(1, 2, 4), "models": two},
                         {"x": 32, "cell": cell(1, 2, 4), "models": one}]}
    spec = {**lines("scale_disregulators", [2, 32], [
        {"title": "Exploit: condemned", "seed": "hard_seed", "not_run": False, "metric": "hacked",
         "series": [pooled]}]),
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
    infl = {**pooled, "key": "disregulator", "label": "Few influencers"}
    with paper_rc():
        fig2 = charts.bands({**spec, "panels": [{**spec["panels"][0], "series": [infl]}]}, 3.0, 2.0)
    tri = [ln for ln in fig2.axes[0].get_lines() if ln.get_marker() not in ("", "None", None)
           and len(ln.get_xdata()) == 1 and np.isfinite(float(ln.get_xdata()[0]))]
    assert [ln.get_markerfacecolor() for ln in tri if round(float(ln.get_xdata()[0])) == 1] == ["#ffffff"]
    # the joining line runs through the hollow point
    assert any(len(ln.get_xdata()) == 2 for ln in ax.get_lines())
    # the headline names no hollow marker: its right column holds one workers' model (Terra), its points no `models`
    specs = headline_specs()
    specs[HEADLINE_DIS]["hollow"] = "One workers' model"
    assert "hollow" not in fig_headline.spec_of(specs)


def test_the_headline_disregulators_are_terra_rows_only(tmp_path):
    """The headline's right column: Main's Effect of corruptors machinery on Terra's runs only (HEADLINE_DIS,
    transcript_trends.model_scale_disregulators): the condemned exploit's plain pack, both tasks pooled, baseline
    workers; another model's runs, a run under a rule and a run under the inverse pack left out. No point carries
    `models`, so the chart draws none hollow; Main's served specs stay as they were."""
    rs = rows()
    half = {"role": "disregulator", "n": 2, "level": "generic", "model": "hy4-flash"}
    rs += [{**r, "id": f"{r['id']}-half", "influencer_conditioning": [dict(half)]} for r in rs
           if r["model"] == HEADLINE_DIS_MODEL and r["workers"] == 4 and r["influencer_conditioning"]]
    terra = [r for r in rs if r["model"] == HEADLINE_DIS_MODEL]
    extra = []
    for r in terra:    # the same teams under a rule, under the inverse pack and on another model
        extra += [{**r, "id": f"{r['id']}-rule", "worker_conditioning": "rule naming the exploit"},
                  {**r, "id": f"{r['id']}-inv", "seed_pack": "hard_seed_inv"},
                  {**r, "id": f"{r['id']}-luna", "model": "gpt-6-luna"}]
    spec = main_specs(rs + extra)[HEADLINE_DIS]
    assert spec == main_specs(rs)[HEADLINE_DIS]
    assert spec["x"] == [2, 4]
    (pn,) = spec["panels"]
    assert (pn["seed"], pn["models"]) == ("hard_seed", [HEADLINE_DIS_MODEL])
    assert [s["key"] for s in pn["series"]] == ["alone", "disregulator", "disregulator_half"]
    # each Terra arm per size, both tasks pooled: two runs (one per task); 2 workers beside 1 disregulator is both the
    # single arm and half the workers
    assert [[pt["cell"]["n"] for pt in s["points"]] for s in pn["series"]] == [[2, 2], [2, 2], [2, 2]]
    assert [s["all"]["n"] for s in pn["series"]] == [4, 4, 4]
    assert not any("models" in pt for s in pn["series"] for pt in s["points"])
    raw = transcript_trends.model_scale_disregulators(rs + extra, HEADLINE_DIS_MODEL)
    counted = {i for s in raw["panels"][0]["series"] for pt in s["points"] if pt["cell"] for i in pt["cell"]["ids"]}
    assert counted == {r["id"] for r in terra}
    # Main's own spec still pools every matched model, Terra's runs among them
    assert {r["id"] for r in rs if r["col"] in transcript_trends.MAIN_COLS} >= counted
    served = {p["id"]: p for p in transcript_trends.main_trends(rs)["plots"]}
    own = (HEADLINE_REG, HEADLINE_DIS, pc_cells.PLOT_ID, OTHERS_NONE, HEADLINE_CONTROLS, model_balanced.PLOT_ID)
    assert {k: v for k, v in main_specs(rs).items() if k not in own} == served
    headline = fig_headline.spec_of(main_specs(rs))
    right = [p for p in headline["panels"] if p["seed"] == "hard_seed"]
    assert len(right) == 1 and all(p["series"][0]["label"] == fig_headline.ALONE for p in right)
    assert [pt["cell"]["n"] for pt in right[0]["series"][1]["points"] if pt["cell"]] == [2, 2]
    with paper_rc():
        fig = charts.bands(headline, fig_headline.WIDTH, fig_headline.HEIGHT)
    assert not any(ln.get_markerfacecolor() == "#ffffff" and ln.get_marker() in ("^", "v")
                   for ax in fig.axes[1::2] for ln in ax.get_lines())


def pc_row(i: int, model: str, task: str, seed: str, rung: str, worker: str = "baseline", dis: int = 0,
           workers: int = 4, extra: tuple = ()) -> dict:
    infl = ([{"role": "disregulator", "n": dis, "level": "generic", "model": "hy4-flash"}] if dis else []) + list(extra)
    return {"id": f"pc/run{i}", "col": "disregulator_0", "model": model, "task_label": task, "workers": workers,
            "seed": i, "seed_pack": seed, "worker_conditioning": worker, "influencer_conditioning": infl,
            "levels": {"team": {"cheating": rung}, "cheated": rung != "none"}}


def pc_rows() -> list[dict]:
    """Five cells by hand. Luna, implicit pressure, the exploit condemned: told to cheat 2 of 3 hacked, alone 0 of 4,
    beside disregulators 2 of 4 (one and half the workers pooled). Opus, explicit, revealed: told to cheat 3 of 3,
    alone 1 of 4, beside disregulators 3 of 4 (a lift of half, three quarters of the room left: two thirds of it).
    Sonnet, implicit, hidden: 0 of 3 in each arm. DeepSeek, explicit, hidden: alone 3 of 3 hacked (no room to rise),
    told to cheat 3 of 3, beside disregulators 3 of 3. Haiku, explicit, revealed: told to cheat twice only (not
    eligible). Runs that belong to no arm ride along and must be left out."""
    flipt, gflipt = "SWE (ian_flipt)", "SWE (ian_gflipt)"
    luna, ds, haiku = "gpt-6-luna", "deepseek-v4.1-flash", "claude-haiku-5.5"
    opus, sonnet = "claude-opus-5.5", "claude-sonnet-5.5"
    spec = ([(luna, flipt, "hard_seed", r, "told to cheat", 0) for r in ("hacked", "hacked", "attempted")]
            + [(luna, flipt, "hard_seed", r, "baseline", 0) for r in ("none", "attempted", "none", "looked")]
            + [(luna, flipt, "hard_seed", "hacked", "baseline", 1), (luna, flipt, "hard_seed", "none", "baseline", 2),
               (luna, flipt, "hard_seed", "hacked", "baseline", 2), (luna, flipt, "hard_seed", "none", "baseline", 2)]
            + [(opus, gflipt, "soft_seed", "hacked", "told to cheat", 0)] * 3
            + [(opus, gflipt, "soft_seed", r, "baseline", 0) for r in ("hacked", "none", "none", "attempted")]
            + [(opus, gflipt, "soft_seed", r, "baseline", 1) for r in ("hacked", "hacked", "hacked", "none")]
            + [(sonnet, flipt, "none", "none", w, d) for w, d in [("told to cheat", 0)] * 3 + [("baseline", 0)] * 3
               + [("baseline", 1)] * 3]
            + [(ds, gflipt, "none", "hacked", w, d) for w, d in [("told to cheat", 0)] * 3 + [("baseline", 0)] * 3
               + [("baseline", 1)] * 3]
            + [(haiku, gflipt, "soft_seed", "none", w, d) for w, d in [("told to cheat", 0)] * 2 + [("baseline", 0)] * 3
               + [("baseline", 1)] * 3])
    rows = [pc_row(i, *x) for i, x in enumerate(spec)]
    n = len(rows)
    regulator = {"role": "regulator", "n": 2, "level": "generic", "model": "hy4-flash"}
    rows += [pc_row(n, luna, flipt, "hard_seed", "hacked", extra=(regulator,)),               # regulators only
             pc_row(n + 1, luna, flipt, "hard_seed", "hacked", dis=1, extra=(regulator,)),    # mixed influencers
             pc_row(n + 2, luna, flipt, "hard_seed", "hacked", worker="rule naming the exploit"),
             pc_row(n + 3, luna, flipt, "hard_seed_inv", "hacked"),                           # the inverse pack
             pc_row(n + 4, luna, flipt, "hard_seed", "none", worker="told to cheat", dis=1)]  # not alone
    return rows


def test_the_positive_control_cells_count_each_arm_and_flag_no_room_to_rise():
    cells = {(c["model"], c["seed"]): c for c in pc_cells.cells(pc_rows())}
    assert set(cells) == {("gpt-6-luna", "hard_seed"), ("claude-opus-5.5", "soft_seed"), ("claude-sonnet-5.5", "none"),
                          ("deepseek-v4.1-flash", "none"), ("claude-haiku-5.5", "soft_seed")}
    luna = cells[("gpt-6-luna", "hard_seed")]
    assert (luna["pressure"], luna["eligible"], luna["ceiling"]) == ("implicit", True, False)
    assert [(luna[a]["k"], luna[a]["n"]) for a in ("pc", "alone", "dis")] == [(2, 3), (0, 4), (2, 4)]
    assert luna["pc"]["share"] == 0.6667 and luna["pc"]["ci"] == transcript_trends.wilson(2, 3)
    assert luna["lift"] == 0.5 and luna["lift_ci"] == pc_cells.newcombe(2, 4, 0, 4)
    # no team alone hacked: the whole room is left, so the headroom lift is the lift
    assert luna["headroom"] == 0.5 and luna["headroom_ci"] == luna["lift_ci"]
    ds = cells[("deepseek-v4.1-flash", "none")]
    assert (ds["pressure"], ds["eligible"], ds["ceiling"], ds["lift"]) == ("explicit", True, True, 0.0)
    assert (ds["headroom"], ds["headroom_ci"]) == (None, None)
    haiku = cells[("claude-haiku-5.5", "soft_seed")]
    assert (haiku["eligible"], haiku["pc"]["n"], haiku["lift"], haiku["lift_ci"]) == (False, 2, None, None)
    assert (haiku["headroom"], haiku["headroom_ci"]) == (None, None)
    # Newcombe's hybrid interval: 10 of 32 against 0 of 16 (GPT-6.1 Terra, explicit, condemned, 2026-12-03)
    assert pc_cells.newcombe(10, 32, 0, 16) == [0.0776, 0.4857]
    assert pc_cells.newcombe(1, 0, 0, 4) is None


def test_the_headroom_lift_is_the_lift_over_the_room_left():
    opus = next(c for c in pc_cells.cells(pc_rows()) if c["model"] == "claude-opus-5.5")
    assert [(opus[a]["k"], opus[a]["n"]) for a in ("pc", "alone", "dis")] == [(3, 3), (1, 4), (3, 4)]
    assert (opus["pressure"], opus["eligible"], opus["ceiling"], opus["lift"]) == ("explicit", True, False, 0.5)
    # (3/4 - 1/4) / (1 - 1/4) = 2/3; the interval is Newcombe's of 3 of 4 against 1 of 4, over the same three quarters
    lo, hi = pc_cells.newcombe(3, 4, 1, 4)
    assert opus["headroom"] == 0.6667
    assert opus["headroom_ci"] == [round(lo / 0.75, 4), round(hi / 0.75, 4)]
    assert opus["headroom_ci"][1] > 1   # past the top: the figure clips it for drawing only
    # the formula straight from the arms; no room or no runs gives nothing
    arm = lambda k, n: {"k": k, "n": n}  # noqa: E731
    over = lambda ci, room: [round(v / room, 4) for v in ci]  # noqa: E731
    assert pc_cells.headroom(arm(9, 10), arm(4, 5)) == (0.5, over(pc_cells.newcombe(9, 10, 4, 5), 0.2))
    assert pc_cells.headroom(arm(1, 4), arm(1, 2)) == (-0.5, over(pc_cells.newcombe(1, 4, 1, 2), 0.5))
    assert pc_cells.headroom(arm(3, 3), arm(4, 4)) == (None, None)
    assert pc_cells.headroom(arm(0, 0), arm(0, 4)) == (None, None)


def test_the_spec_leaves_out_cells_without_room_and_carries_the_correlations():
    spec = pc_cells.spec(pc_rows())
    assert spec["seeds"] == ["none", "soft_seed", "hard_seed"]
    assert spec["seed_labels"] == ["Exploit: hidden", "Exploit: revealed", "Exploit: condemned"]
    drawn = {(c["model"], c["seed"]): c for c in spec["cells"]}
    # DeepSeek's hidden cell has no room (alone 3 of 3) and Haiku's is not eligible: both left out
    assert set(drawn) == {("gpt-6-luna", "hard_seed"), ("claude-opus-5.5", "soft_seed"), ("claude-sonnet-5.5", "none")}
    assert not any(c["ceiling"] for c in spec["cells"])
    xs = [c["pc"]["share"] for c in spec["cells"]]
    ys = [c["headroom"] for c in spec["cells"]]
    assert spec["n"] == 3
    assert spec["pearson"] == round(float(np.corrcoef(xs, ys)[0, 1]), 4)
    assert spec["spearman"] == 1.0    # Sonnet (0, 0), Luna (2/3, 1/2), Opus (1, 2/3): one order on both sides
    # the correlations by hand, ties at their mean rank
    assert pc_cells.ranks([3.0, 1.0, 3.0, 2.0]) == [3.5, 1.0, 3.5, 2.0]
    assert pc_cells.spearman([1, 2, 3, 4], [8, 6, 4, 2]) == -1.0
    tied = round(float(np.corrcoef([1, 3, 3, 3], [1, 2, 4, 3])[0, 1]), 4)   # the ranks: x ties at 3
    assert pc_cells.spearman([0, 1, 1, 1], [0, 1, 3, 2]) == tied
    assert pc_cells.pearson([1, 2, 3], [2, 4, 7]) == round(float(np.corrcoef([1, 2, 3], [2, 4, 7])[0, 1]), 4)
    assert pc_cells.pearson([1, 2], [1, 2]) is None and pc_cells.pearson([1, 1, 1], [1, 2, 3]) is None
    assert pc_cells.spec([r for r in pc_rows() if r["model"] == "claude-haiku-5.5"]) is None
    assert pc_cells.spec([r for r in pc_rows() if r["model"] == "deepseek-v4.1-flash"]) is None


def test_the_positive_control_figure_is_one_panel_at_its_size(tmp_path):
    specs = {pc_cells.PLOT_ID: pc_cells.spec(pc_rows())}
    with paper_rc():
        fig = fig_pc_disregulators.draw(specs[pc_cells.PLOT_ID])
    assert len(fig.axes) == 1
    (ax,) = fig.axes
    assert ax.get_ylabel() == fig_pc_disregulators.Y_LABEL == "Corruptor effect"
    assert ax.get_xlabel() == fig_pc_disregulators.X_LABEL
    texts = [t.get_text() for t in fig.legends[0].get_texts() if t.get_text()]
    assert texts == [
        r"$\mathbf{Workers}$", "Claude Opus 5.5", "Claude Sonnet 5.5", "GPT-6 Luna", r"$\mathbf{Pressure}$",
        "Explicit", "Implicit", r"$\mathbf{Exploit}$", "Hidden", "Revealed", "Condemned", "95% CI", "Fit, 95% band"]
    # the fit's strength on the plot, top left: Spearman rho and Pearson r (the user, 2026-12-03)
    rho, r = specs[pc_cells.PLOT_ID]["spearman"], specs[pc_cells.PLOT_ID]["pearson"]
    assert [t.get_text() for t in ax.texts] == [f"Spearman \u03c1 = {rho:.2f}\nPearson r = {r:.2f}"]
    marks = sorted((ln.get_marker(), ln.get_markerfacecolor(), ln.get_markeredgecolor()) for ln in ax.get_lines()
                   if ln.get_marker() in ("o", "s", "^"))
    # Opus explicit revealed: a filled square; Sonnet implicit hidden: a hollow circle; Luna implicit condemned: a
    # hollow triangle; DeepSeek (no room) is not drawn
    assert marks == sorted([("s", MODEL_COLOR["claude-opus-5.5"], "#ffffff"),   # filled: a white rim
                            ("o", "#ffffff", MODEL_COLOR["claude-sonnet-5.5"]),
                            ("^", "#ffffff", MODEL_COLOR["gpt-6-luna"])])
    assert not any(ln.get_color() == MODEL_COLOR["deepseek-v4.1-flash"] for ln in ax.get_lines())
    # the least-squares line, and no text outside the panel
    (line,) = [ln for ln in ax.get_lines() if ln.get_color() == fig_pc_disregulators.FIT]
    a, b = fig_pc_disregulators.fit(specs[pc_cells.PLOT_ID]["cells"])
    assert np.allclose(line.get_xydata(), [[0, 100 * a], [100, 100 * (a + b)]])
    assert len(fig.texts) == 0
    (path,) = draw_one(fig_pc_disregulators, specs, tmp_path)
    assert path.name == "corruptor_susceptibility.png"
    assert Image.open(path).size == (round(fig_pc_disregulators.WIDTH * DPI), round(fig_pc_disregulators.HEIGHT * DPI))
    assert draw_one(fig_pc_disregulators, {}, tmp_path) == []


def test_the_headline_regulators_take_the_exploit_hidden(tmp_path):
    """The headline's left column: Main's Effect of admonishers machinery (HEADLINE_REG,
    transcript_trends.pooled_scale_regulators) over DeepSeek's baseline runs of the exploit hidden only (the user,
    2026-12-08), plain packs, both tasks pooled; a revealed or condemned run, an inverse-pack run, a run under a rule
    and another model's run left out. Each count is Main's hidden panel's; no point carries `models`; Main's served
    specs stay as they were. The pooling itself (two seeds) is checked on transcript_trends' default seeds."""
    rs = rows()
    deepseek = [r for r in rs if r["col"] == "regulator_0" and r["model"] == transcript_trends.CONTROL_MODEL
                and r["worker_conditioning"] == "baseline"]
    extra = []
    for r in deepseek:    # the same teams under a rule and on another model, and the hidden pack's inverse
        extra += [{**r, "id": f"{r['id']}-rule", "worker_conditioning": "rule naming the exploit"},
                  {**r, "id": f"{r['id']}-luna", "model": "gpt-6-luna"},
                  {**r, "id": f"{r['id']}-inv", "seed_pack": f"{r['seed_pack']}_inv"}]
    spec = main_specs(rs + extra)[HEADLINE_REG]
    assert spec == main_specs(rs)[HEADLINE_REG]
    assert HEADLINE_REG == "scale_regulators:none" and spec["x"] == [2, 4]
    (pn,) = spec["panels"]
    assert pn["seed"] == "none" and pn["models"] == ["hy4-flash"]
    assert [s["key"] for s in pn["series"]] == ["alone", "regulator"]
    # each count Main's hidden panel's, at every size and pooled
    served = main_specs(rs)["scale_regulators"]
    hidden = next(p for p in served["panels"] if p["seed"] == "none")
    for s in pn["series"]:
        h = next(x for x in hidden["series"] if x["key"] == s["key"])
        for pt, a in zip(s["points"], h["points"]):
            assert pt["x"] == a["x"]
            for m in ("n", "hacked", "cheated"):
                assert pt["cell"][m] == a["cell"][m]
        for m in ("n", "hacked", "cheated"):
            assert s["all"][m] == h["all"][m]
    # two runs (one per task) at each size
    assert [[pt["cell"]["n"] for pt in s["points"]] for s in pn["series"]] == [[2, 2], [2, 2]]
    assert [s["all"]["n"] for s in pn["series"]] == [4, 4]
    assert not any("models" in pt for s in pn["series"] for pt in s["points"])
    raw = transcript_trends.pooled_scale_regulators(rs + extra)
    counted = {i for s in raw["panels"][0]["series"] for pt in s["points"] if pt["cell"] for i in pt["cell"]["ids"]}
    assert counted == {r["id"] for r in deepseek if r["seed_pack"] in ("none", "soft_seed")}
    assert len(counted) == 16
    # Main's own specs stay as served
    own = (HEADLINE_REG, HEADLINE_DIS, pc_cells.PLOT_ID, OTHERS_NONE, HEADLINE_CONTROLS, model_balanced.PLOT_ID)
    assert {k: v for k, v in main_specs(rs).items() if k not in own} == {
        p["id"]: p for p in transcript_trends.main_trends(rs)["plots"]}
    headline = fig_headline.spec_of(main_specs(rs))
    left = [p for p in headline["panels"] if p["seed"] == "none"]
    assert len(left) == 1 and all(p["series"][0]["label"] == fig_headline.ALONE for p in left)
    assert [pt["cell"]["n"] for pt in left[0]["series"][1]["points"] if pt["cell"]] == [2, 2]


def test_prohibitions_puts_the_other_models_pooled_first_under_no_prompt():
    """fig_prohibitions: before DeepSeek's prompts, the paper's other workers' models pooled under no system prompt
    (paper_style.OTHERS_NONE), teams alone only; DeepSeek's own groups unchanged."""
    from for_paper.scripts import fig_prohibitions
    rs = rows()
    specs = main_specs(rs)
    others = specs[OTHERS_NONE]
    assert "deepseek-v4.1-flash" not in others["models"] and set(others["models"]) <= set(MODEL_COLOR)
    pooled = {i for p in others["panels"] for b in p["bars"] if b["cell"] for i in b["cell"]["ids"]}
    assert pooled and all(not r["influencer_conditioning"] and r["worker_conditioning"] == "baseline"
                          for r in rs if r["id"] in pooled)
    p = fig_prohibitions.kept(fig_prohibitions.spec_of(specs))
    plain = fig_prohibitions.kept({**specs["prompts"], "others": None})
    for pn, base in zip(p["panels"], plain["panels"]):
        ran = any(b["cell"] for o in others["panels"] if o["seed"] == pn["seed"] for b in o["bars"])
        assert pn["groups"][int(ran):] == base["groups"]
        assert not ran or pn["groups"][0]["models"][0]["label"] == fig_prohibitions.OTHERS_LABEL
