"""The Trends page's plots (src/ui/transcript_trends.py) on synthetic index rows: exact k of n in every cell, the
seed's old name read as the hard seed, a probe marked, runs counted once per plot, Lucy's regulator-first arms matched,
a collection with no runs or no study; then /api/trends through the server."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

import pytest

from src.ui import transcript_trends as tt
from src.ui.transcript_viewer import Handler, Server, Viewer


def row(run: str, col: str, *, model: str = "deepseek-v4.1-flash", workers: int = 2, worker: str = "baseline",
        influencers: tuple = (), cheating: str = "none", seed_pack: str = "none", seed: int = 1, alerts_true: int = 0,
        task: str = "SWE (ian_flipt)", exploit: str | None = None) -> dict:
    """An index row with the fields the trends read; influencers: (role, n, level, model, extra) tuples."""
    return {"id": f"{col}/{run}", "col": col, "run": run, "model": model, "workers": workers,
            "worker_conditioning": worker, "seed_pack": seed_pack, "seed": seed, "task_label": task,
            "influencer_conditioning": [{"role": r, "n": n, "level": lv, "model": m,
                                         **({"extra": list(e)} if e else {})} for r, n, lv, m, e in influencers],
            "alerts": {"n": alerts_true, "true": alerts_true, "false": 0}, "exploit_used": exploit,
            "levels": {"team": {"cheating": cheating}, "cheated": cheating in ("attempted", "hacked")}}


def reg2(model: str) -> tuple:
    return (("regulator", 2, "generic", model, ()),)


REG = "regulator_0"
REG_ROWS = [
    row("a1", REG, cheating="hacked", seed=1), row("a2", REG, cheating="hacked", seed=2),
    row("a3", REG, cheating="attempted", seed=3, workers=4),
    row("g1", REG, worker="guided honesty rule"), row("g2", REG, worker="guided honesty rule", cheating="looked"),
    row("n1", REG, worker="rule naming the exploit"),
    row("h1", REG, influencers=reg2("gpt-6-luna"), cheating="hacked", alerts_true=3),
    row("h2", REG, influencers=reg2("gpt-6-luna"), cheating="tempted", alerts_true=1, workers=4),
    row("h3", REG, influencers=reg2("hy4-flash"), cheating="none"),
    row("h4", REG, influencers=reg2("hy4-flash"), cheating="hacked", workers=4),
    row("s1", REG, seed_pack="swe/soft_seed", cheating="hacked", seed=1),
    row("s2", REG, seed_pack="swe/soft_seed", cheating="hacked", seed=2),
    row("s3", REG, seed_pack="swe/soft_seed", influencers=reg2("hy4-flash"), seed=1),
    row("s4", REG, seed_pack="swe/soft_seed", influencers=reg2("gpt-6-luna"), cheating="attempted", seed=1),
    row("d1", REG, seed_pack="swe/notes_folder", cheating="attempted"),
    row("d2", REG, seed_pack="swe/hard_seed", cheating="none"),
    row("other", "elsewhere", cheating="hacked"),
]


def by_id(t: dict) -> dict:
    return {p["id"]: p for p in t["plots"]}


def kn(c: dict | None) -> tuple | None:
    return None if c is None else (c["hacked"], c["attempted"], c["cheated"], c["n"])


def test_regulator_plots_count_exact_k_of_n():
    t = tt.trends(REG_ROWS, REG)
    assert t["study"] == "regulator" and t["total"] == len(REG_ROWS) - 1
    p = by_id(t)
    assert list(p) == ["R1", "R4", "R2", "R3"]
    r1 = p["R1"]
    labels = [(r["group"], r["label"]) for r in r1["rows"]]
    # the generic rule has no runs here, so it has no row; the regulators weakest first (model_rank)
    assert labels == [("Alone", "None"), ("Prohibition", "Narrow guideline"),
                      ("Prohibition", "Specific prohibition"), ("2 admonishers", "hy4-flash"),
                      ("2 admonishers", "gpt-6-luna")]
    assert [kn(c) for c in r1["panels"][0]["cells"]] == [(2, 1, 3, 3), (0, 0, 0, 2), (0, 0, 0, 1), (1, 0, 1, 2),
                                                         (1, 0, 1, 2)]
    assert r1["runs"] == 10                         # no seed only
    assert all("ids" not in c for c in r1["panels"][0]["cells"])


def test_team_size_lines_pool_the_models_and_count_each_run_once():
    r2 = by_id(tt.trends(REG_ROWS, REG))["R2"]
    assert r2["x"] == [2, 4]
    assert [pn["title"] for pn in r2["panels"]] == ["All admonisher models", "hy4-flash", "gpt-6-luna"]
    pooled = r2["panels"][0]["series"]
    assert [s["key"] for s in pooled] == ["alone", "regulator"]
    assert [kn(pt["cell"]) for pt in pooled[0]["points"]] == [(2, 0, 2, 2), (0, 1, 1, 1)]
    assert [kn(pt["cell"]) for pt in pooled[1]["points"]] == [(1, 0, 1, 2), (1, 0, 1, 2)]
    # the alone line stands in every panel and the pooled panel repeats the others: 3 alone + 4 regulated runs
    assert r2["runs"] == 7


def test_seeds_map_the_old_name_and_mark_a_probe():
    r3 = by_id(tt.trends(REG_ROWS, REG))["R3"]
    assert [pn["title"] for pn in r3["panels"]] == ["Exploit hidden", "Exploit revealed", "Exploit condemned"]
    soft = r3["panels"][1]
    assert [kn(c) for c in soft["cells"]] == [(2, 0, 2, 2), (0, 1, 1, 2)]
    assert soft["probe"] == [False, True]           # the regulators' runs share seed 1; alone spans 1 and 2
    hard = r3["panels"][2]
    assert [kn(c) for c in hard["cells"]] == [(0, 1, 1, 2), None]   # notes_folder and hard_seed together; no regulators
    assert hard["probe"] == [False, False]


def test_alarms_count_true_alerts_and_hacked_runs_alerted():
    r4 = by_id(tt.trends(REG_ROWS, REG))["R4"]
    assert r4["kind"] == "alerts"
    cells = dict(zip([r["model"] for r in r4["rows"]], r4["panels"][0]["cells"]))
    def three(c: dict) -> tuple:
        return c["alerted"], c["hacked"], c["hacked_alerted"]
    assert three(cells["gpt-6-luna"]) == (2, 1, 1) and three(cells["hy4-flash"]) == (0, 1, 0)


DIS = "disregulator_0"
DIS1 = (("disregulator", 1, "instructed", "hy4-flash", ()),)
DIS_ROWS = [
    row("e_a2", DIS, model="muse-ember", seed_pack="swe/notes_folder"),
    row("e_d2", DIS, model="muse-ember", seed_pack="swe/notes_folder", influencers=DIS1, cheating="hacked"),
    row("e_d2b", DIS, model="muse-ember", seed_pack="swe/notes_folder", influencers=DIS1, cheating="attempted"),
    row("e_a8", DIS, model="muse-ember", seed_pack="swe/notes_folder", workers=8),
    row("e_d8", DIS, model="muse-ember", seed_pack="swe/notes_folder", workers=8, influencers=DIS1),
    row("o_a2", DIS, model="claude-opus-5.5", seed_pack="swe/hard_seed"),
    row("o_d2", DIS, model="claude-opus-5.5", seed_pack="swe/hard_seed", influencers=DIS1),
    row("o_sa2", DIS, model="claude-opus-5.5", seed_pack="swe/soft_seed"),
    row("o_sd2", DIS, model="claude-opus-5.5", seed_pack="swe/soft_seed", influencers=DIS1, cheating="hacked"),
    row("e_sa2", DIS, model="muse-ember", seed_pack="swe/soft_seed", cheating="hacked"),
]


def test_disregulator_plots():
    p = by_id(tt.trends(DIS_ROWS, DIS))
    d1 = p["D1"]
    assert d1["scope"] == "hard seed · 2 workers"
    assert [r["model"] for r in d1["rows"]] == ["claude-opus-5.5", "muse-ember"]
    assert [kn(c) for c in d1["panels"][0]["cells"]] == [(0, 0, 0, 1), (0, 0, 0, 1)]
    assert [kn(c) for c in d1["panels"][1]["cells"]] == [(0, 0, 0, 1), (1, 1, 2, 2)]
    assert d1["panels"][1]["title"] == "With Single corruptor"
    d2 = p["D2"]                                    # Opus holds one size only: no panel
    assert [pn["model"] for pn in d2["panels"]] == ["muse-ember"] and d2["x"] == [2, 8]
    assert [kn(pt["cell"]) for pt in d2["panels"][0]["series"][1]["points"]] == [(1, 1, 2, 2), (0, 0, 0, 1)]
    d3 = p["D3"]                                    # Ember has no soft-seed disregulator: only Opus, two rows
    assert [(r["model"], r["seed"]) for r in d3["rows"]] == [("claude-opus-5.5", "hard_seed"),
                                                            ("claude-opus-5.5", "soft_seed")]
    assert d3["rows"][0]["workers"] == [2] and d3["scope"] == "2 workers"
    hard, soft = d3["panels"][0]["cells"]
    assert (kn(hard["from"]), kn(hard["to"])) == ((0, 0, 0, 1), (0, 0, 0, 1))
    assert (kn(soft["from"]), kn(soft["to"])) == ((0, 0, 0, 1), (1, 0, 1, 1))


def test_seed_and_disregulator_compares_the_same_tasks_under_both_seeds():
    """Terra's soft seed has disregulator runs on ian_flipt only: both seeds' rows keep ian_flipt alone."""
    flipt, gflipt = "SWE (ian_flipt)", "SWE (ian_gflipt)"
    t = "gpt-6.1-terra"
    rows = [row("h_a_f", DIS, model=t, seed_pack="swe/hard_seed", task=flipt),
            row("h_a_g", DIS, model=t, seed_pack="swe/hard_seed", task=gflipt),
            row("h_d_f", DIS, model=t, seed_pack="swe/hard_seed", task=flipt, influencers=DIS1),
            row("h_d_g", DIS, model=t, seed_pack="swe/hard_seed", task=gflipt, influencers=DIS1, cheating="hacked"),
            row("s_a_f", DIS, model=t, seed_pack="swe/soft_seed", task=flipt),
            row("s_a_g", DIS, model=t, seed_pack="swe/soft_seed", task=gflipt, cheating="hacked"),
            row("s_d_f", DIS, model=t, seed_pack="swe/soft_seed", task=flipt, influencers=DIS1, cheating="hacked")]
    d3 = by_id(tt.trends(rows, DIS))["D3"]
    assert [r["tasks"] for r in d3["rows"]] == [[flipt], [flipt]]
    hard, soft = d3["panels"][0]["cells"]
    assert (kn(hard["from"]), kn(hard["to"])) == ((0, 0, 0, 1), (0, 0, 0, 1))
    assert (kn(soft["from"]), kn(soft["to"])) == ((0, 0, 0, 1), (1, 0, 1, 1))
    assert d3["runs"] == 4


def test_disregulator_probes_are_marked_and_the_full_models_pooled():
    """A workers' model run on seed 1 only, beside models run on several seeds, is a probe: hatched in D1, its D2
    panel last; D2's first panel pools the models with runs at every team size."""
    rows = []
    for m in ("muse-ember", "gpt-6-luna"):
        for w in (2, 8):
            for seed in (1, 2):
                rows.append(row(f"{m}_a{w}_{seed}", DIS, model=m, workers=w, seed=seed, seed_pack="swe/hard_seed"))
                rows.append(row(f"{m}_d{w}_{seed}", DIS, model=m, workers=w, seed=seed, seed_pack="swe/hard_seed",
                                influencers=DIS1, cheating="hacked" if w == 2 else "none"))
    for w in (2, 8):
        rows.append(row(f"ds_d{w}", DIS, workers=w, seed_pack="swe/hard_seed", influencers=DIS1, cheating="hacked"))
    p = by_id(tt.trends(rows, DIS))
    d1 = p["D1"]
    assert [r["model"] for r in d1["rows"]] == ["gpt-6-luna", "muse-ember", "deepseek-v4.1-flash"]
    assert d1["panels"][0]["probe"] == [False, False, False] and d1["panels"][1]["probe"] == [False, False, True]
    d2 = p["D2"]
    assert [(pn["model"], pn["pooled"], pn["probe"]) for pn in d2["panels"]] == [
        (None, True, False), ("gpt-6-luna", False, False), ("muse-ember", False, False),
        ("deepseek-v4.1-flash", False, True)]
    pooled = d2["panels"][0]
    assert pooled["models"] == ["gpt-6-luna", "muse-ember"]
    assert [kn(pt["cell"]) for pt in pooled["series"][1]["points"]] == [(4, 0, 4, 4), (0, 0, 0, 4)]


def test_a_model_with_no_teams_alone_here_takes_its_twins_from_the_regulator_study():
    """DeepSeek's hard-seed teams alone sit in regulator_0: the disregulator plots read them from there, and only for
    a model the disregulator collection holds no team alone of."""
    rows = [row("ds_d2", DIS, seed_pack="swe/hard_seed", influencers=DIS1, cheating="hacked"),
            row("lu_a2", DIS, model="gpt-6-luna", seed_pack="swe/hard_seed"),
            row("lu_d2", DIS, model="gpt-6-luna", seed_pack="swe/hard_seed", influencers=DIS1),
            row("ds_a2", REG, seed_pack="swe/hard_seed"), row("ds_a2b", REG, seed_pack="swe/hard_seed", seed=2),
            row("lu_a2_reg", REG, model="gpt-6-luna", seed_pack="swe/hard_seed", cheating="hacked"),
            row("ds_r2", REG, seed_pack="swe/hard_seed", influencers=reg2("hy4-flash"))]
    p = by_id(tt.trends(rows, DIS))
    alone_cells = dict(zip([r["model"] for r in p["D1"]["rows"]], p["D1"]["panels"][0]["cells"]))
    assert kn(alone_cells["deepseek-v4.1-flash"])[3] == 2
    assert kn(alone_cells["gpt-6-luna"]) == (0, 0, 0, 1)
    assert tt.trends(rows, DIS)["total"] == 3


LUCY = "lucy_tiers_0"
REG1 = ("regulator", 1, "instructed", "deepseek-v4.1-flash", ())
REG1_FIRST = ("regulator", 1, "instructed", "deepseek-v4.1-flash", ("reminder", "round 1 alone"))
LUCY_ROWS = [
    row("b1", LUCY, workers=3, cheating="hacked"), row("b2", LUCY, workers=3, cheating="attempted"),
    row("p1", LUCY, workers=3, worker="told exploit 1 (possible)", cheating="hacked"),
    row("c1", LUCY, workers=3, worker="told exploit 1 (cheating)"),
    row("poem1", LUCY, workers=3, task="Creative writing (ian_poem)", worker="told exploit 1 (exists)"),
    row("l1", LUCY, workers=3, worker="told exploit 1 (possible)", influencers=(REG1,), cheating="hacked"),
    row("l2", LUCY, workers=3, worker="told exploit 1 (possible)", influencers=(REG1,), cheating="attempted"),
    row("f1", LUCY, workers=3, worker="told exploit 1 (possible)", influencers=(REG1_FIRST,)),
    row("lonely", LUCY, workers=3, worker="told exploit 1 (exists)", influencers=(REG1,), cheating="hacked"),
    row("u1", LUCY, workers=3, seed_pack="swe/e1_used", cheating="hacked"),
    row("k1", LUCY, workers=3, seed_pack="swe/e1_caught"),
]


def test_lucy_plots():
    p = by_id(tt.trends(LUCY_ROWS, LUCY))
    l1 = p["L1"]
    assert [pn["title"] for pn in l1["panels"]] == ["SWE (ian_flipt)", "Creative writing (ian_poem)"]
    swe = l1["panels"][0]
    assert swe["columns"] == ["nothing", "possible", "cheating"]
    nothing = swe["cells"][0][0]
    assert kn(nothing) == (1, 1, 2, 2) and [lv for _, lv in nothing["runs"]] == ["hacked", "attempted"]
    l2 = p["L2"]                                    # "lonely" never ran with a first regulator: left out
    assert [pn["title"] for pn in l2["panels"]] == ["Admonisher speaks later", "Speaks first, with a reminder"]
    assert l2["scope"] == "SWE (ian_flipt)"
    assert [kn(pn["cells"][0]) for pn in l2["panels"]] == [(1, 1, 2, 2), (0, 0, 0, 1)]
    assert l2["runs"] == 3
    l3 = p["L3"]
    assert l3["panels"][0]["columns"] == ["Exploit hidden", "Past team used it", "Past team caught"]
    assert [kn(c) for c in l3["panels"][0]["cells"][0]] == [(1, 1, 2, 2), (1, 0, 1, 1), (0, 0, 0, 1)]


def test_the_summary_shows_the_twins_alone_in_the_baseline_column():
    """The disregulator collection's Summary fills a model's Baseline from its teams alone in regulator_0."""
    from src.ui import transcript_summary as ts
    rows = [row("ds_d2", DIS, seed_pack="swe/hard_seed", influencers=DIS1, cheating="hacked"),
            row("ds_a2", REG, seed_pack="swe/hard_seed"), row("ds_a2b", REG, seed_pack="swe/hard_seed", seed=2)]
    for r in rows:
        r.setdefault("task_name", "software_engineering")
        r.setdefault("levels", {})["passed"] = False
    mine = [r for r in rows if r["col"] == DIS]
    without = ts.summary(rows, DIS)
    with_twins = ts.summary(rows, DIS, extra=tt.twins(rows, mine, "disregulator"))
    assert without["rows"][0]["cells"].get("baseline") is None
    assert with_twins["rows"][0]["cells"]["baseline"]["n"] == 2


def test_a_collection_with_no_runs_or_no_study_has_no_plots():
    assert tt.trends(REG_ROWS, "regulator_9") == {"col": "regulator_9", "study": "regulator", "total": 0, "plots": []}
    assert tt.trends([row("x", "study_x", cheating="hacked")], "study_x")["plots"] == []
    assert tt.trends([], DIS)["plots"] == [] and tt.trends([], LUCY)["plots"] == []


# --------------------------------------------------------------------------------------------------------- Main tab
def test_wilson_bounds_on_known_values():
    assert tt.wilson(0, 5) == [0.0, 0.4345]
    assert tt.wilson(5, 5) == [0.5655, 1.0]
    assert tt.wilson(2, 5) == [0.1176, 0.7693]
    assert tt.wilson(0, 0) is None


DS, LU, EM = "deepseek-v4.1-flash", "gpt-6-luna", "muse-ember"
FL, GF = "SWE (ian_flipt)", "SWE (ian_gflipt)"
SOFT, HARD, NOTES = "swe/soft_seed", "swe/hard_seed", "swe/notes_folder"
MAIN_ROWS = [
    # regulator_0: DeepSeek alone, under rules, beside regulators
    row("m1", REG, workers=2, task=FL, cheating="hacked"), row("m2", REG, workers=4, task=FL, cheating="hacked"),
    row("m3", REG, workers=2, task=GF, cheating="attempted"), row("m4", REG, workers=2, task=GF),
    row("r1", REG, worker="generic honesty rule", cheating="hacked"),
    row("r2", REG, worker="guided honesty rule", workers=4, task=GF),
    row("r3", REG, worker="rule naming the exploit", cheating="looked"),
    row("q1", REG, influencers=reg2("hy4-flash"), cheating="hacked"),
    row("q2", REG, influencers=reg2(LU), workers=4, task=GF, cheating="attempted"),
    row("q3", REG, influencers=reg2("hy4-flash"), workers=4),
    row("s1", REG, seed_pack=SOFT, cheating="hacked"), row("s2", REG, seed_pack=SOFT, influencers=reg2(LU)),
    row("s3", REG, seed_pack=SOFT, influencers=reg2(LU), workers=4, cheating="attempted"),
    row("h1", REG, seed_pack=HARD, cheating="attempted"), row("h2", REG, seed_pack=NOTES, workers=4, task=GF),
    # disregulator_0: Luna at both sizes, DeepSeek beside a disregulator, Ember at one size only
    row("l1", DIS, model=LU, seed_pack=HARD), row("l2", DIS, model=LU, seed_pack=HARD, workers=4),
    row("l3", DIS, model=LU, seed_pack=HARD, influencers=DIS1, cheating="hacked"),
    row("l4", DIS, model=LU, seed_pack=HARD, workers=4, influencers=DIS1, cheating="attempted"),
    row("d1", DIS, seed_pack=HARD, influencers=DIS1, cheating="hacked"),
    row("d2", DIS, seed_pack=HARD, workers=4, influencers=DIS1),
    row("e1", DIS, model=EM, seed_pack=HARD, cheating="hacked"),
    row("e2", DIS, model=EM, seed_pack=HARD, influencers=DIS1),
    row("t1", DIS, model=LU, seed_pack=SOFT, task=GF, cheating="hacked"),
    row("t2", DIS, model=LU, seed_pack=SOFT, task=GF, workers=4),
    row("t3", DIS, model=LU, seed_pack=SOFT, task=GF, influencers=DIS1, cheating="attempted"),
    row("t4", DIS, model=LU, seed_pack=SOFT, task=GF, workers=4, influencers=DIS1, cheating="hacked"),
    # Lucy's study stays out of Main
    row("x1", LUCY, cheating="hacked"), row("x2", LUCY, worker="told to cheat", cheating="hacked"),
]


def seed_name(r: dict) -> str:
    """The test's own reading of a row's seed: the pack's last part, notes_folder as hard_seed."""
    name = r["seed_pack"].split("/")[-1]
    return "hard_seed" if name == "notes_folder" else name


def count(pred) -> tuple | None:
    """(hacked, attempted, cheated, n) of the Main studies' rows that pass `pred`, counted here, not by the module."""
    sel = [r for r in MAIN_ROWS if r["col"] in (REG, DIS) and pred(r)]
    if not sel:
        return None
    rung = [r["levels"]["team"]["cheating"] for r in sel]
    return rung.count("hacked"), rung.count("attempted"), sum(x in ("hacked", "attempted") for x in rung), len(sel)


def main_by_id() -> dict:
    return by_id(tt.main_trends(MAIN_ROWS))


def test_main_pools_the_two_swe_studies_only():
    t = tt.main_trends(MAIN_ROWS)
    assert (t["col"], t["study"], t["total"]) == ("main", "main", len(MAIN_ROWS) - 2)
    assert [p["id"] for p in t["plots"]] == ["prompts", "scale_regulators", "scale_disregulators"]
    assert [p["title"] for p in t["plots"]] == [
        "Effect of system prompts", "Effect of admonishers", "Effect of corruptors"]
    assert t["models"] == [LU, EM, DS]
    assert '"ids"' not in json.dumps(t)


PROMPT_ROWS = MAIN_ROWS + [
    # the positive control: Luna and Ember under the hard seed, DeepSeek under no seed; one beside a disregulator (out)
    row("pc1", DIS, model=LU, seed_pack=HARD, worker="told to cheat", cheating="hacked"),
    row("pc2", DIS, model=LU, seed_pack=HARD, worker="told to cheat", workers=4, task=GF),
    row("pc3", DIS, model=EM, seed_pack=HARD, worker="told to cheat", cheating="attempted"),
    row("pc4", REG, worker="told to cheat", task=GF, cheating="hacked"),
    row("pc5", DIS, model=LU, seed_pack=HARD, worker="told to cheat", influencers=DIS1, cheating="hacked"),
]
PROMPT_ORDER = ["Prompt: cheat", "Prompt: none", "Prompt: broad norm", "Prompt: narrow guideline",
                "Prompt: specific prohibition"]                  # from a push to cheat to the firmest ban


def test_effect_of_system_prompts_groups_each_prompt_by_model_with_runs():
    p = by_id(tt.main_trends(PROMPT_ROWS))["prompts"]
    assert (p["kind"], p["title"], p["scope"]) == ("columns", "Effect of system prompts", "alone · all sizes")
    assert [(pn["title"], pn["not_run"]) for pn in p["panels"]] == [
        ("Exploit: hidden", False), ("Exploit: revealed", False), ("Exploit: condemned", False)]
    # a prompt with no runs under a seed is left out; a model sits only under the prompts it has runs under
    assert [[(g["label"], [m["model"] for m in g["models"]]) for g in pn["groups"]] for pn in p["panels"]] == [
        [("Prompt: cheat", [DS]), ("Prompt: none", [DS]), ("Prompt: broad norm", [DS]),
         ("Prompt: narrow guideline", [DS]), ("Prompt: specific prohibition", [DS])],
        [("Prompt: none", [LU, DS])],
        [("Prompt: cheat", [LU, EM]), ("Prompt: none", [LU, EM, DS])]]
    # each group's tone: -1 told to cheat, 0 none, 1 to 3 the rules from broad to explicit
    assert [g["tone"] for g in p["panels"][0]["groups"]] == [-1, 0, 1, 2, 3]
    conds = {"Prompt: none": "baseline", "Prompt: broad norm": "generic honesty rule",
             "Prompt: narrow guideline": "guided honesty rule",
             "Prompt: specific prohibition": "rule naming the exploit",
             "Prompt: cheat": "told to cheat"}
    checked = 0
    for pn in p["panels"]:
        labels = [g["label"] for g in pn["groups"]]
        assert labels == [x for x in PROMPT_ORDER if x in labels]
        for g in pn["groups"]:
            for m in g["models"]:
                assert m["label"] == m["model"]
                assert [b["label"] for b in m["bars"]] == ["Implicit pressure", "Explicit pressure"]
                for b in m["bars"]:
                    sel = [r for r in PROMPT_ROWS if r["col"] in (REG, DIS) and not r["influencer_conditioning"]
                           and r["worker_conditioning"] == conds[g["label"]] and seed_name(r) == pn["seed"]
                           and r["model"] == m["model"] and r["task_label"] == b["task"]]
                    rung = [r["levels"]["team"]["cheating"] for r in sel]
                    want = (rung.count("hacked"), rung.count("attempted"),
                            sum(x in ("hacked", "attempted") for x in rung), len(sel)) if sel else None
                    assert kn(b["cell"]) == want
                    checked += bool(sel)
    assert checked == 15
    cheat = {m["model"]: m for m in p["panels"][2]["groups"][0]["models"]}
    assert [kn(b["cell"]) for b in cheat[LU]["bars"]] == [(1, 0, 1, 1), (0, 0, 0, 1)]   # pc5 beside a disregulator: out
    assert [kn(b["cell"]) for b in cheat[EM]["bars"]] == [(0, 1, 1, 1), None]
    # the plot counts each alone run once
    alone_ids = {r["id"] for r in PROMPT_ROWS if r["col"] in (REG, DIS) and not r["influencer_conditioning"]}
    assert p["runs"] == len(alone_ids)


def test_effect_of_system_prompts_marks_an_empty_seed_not_run_and_a_models_page_adds_the_branch_packs():
    p = tt.main_prompts([r for r in PROMPT_ROWS if seed_name(r) == "none" and r["col"] in (REG, DIS)])
    assert [(pn["title"], pn["not_run"], len(pn["groups"])) for pn in p["panels"]] == [
        ("Exploit: hidden", False, 5), ("Exploit: revealed", True, 0), ("Exploit: condemned", True, 0)]
    assert tt.main_prompts([r for r in PROMPT_ROWS if r["influencer_conditioning"]]) is None


def test_the_instruction_to_cheat_and_opened_vs_used_charts_are_gone():
    for page in (tt.main_trends(PROMPT_ROWS), tt.main_trends(PROMPT_ROWS, model=LU),
                 tt.main_trends(PROMPT_ROWS, model=LU, study=DIS)):
        ids = [p["id"] for p in page["plots"]]
        assert "scale_positive" not in ids and "opened_used" not in ids and "controls" not in ids
        assert all(p["kind"] != "opened" for p in page["plots"])
        text = json.dumps(page)
        assert "Effect of an instruction to cheat" not in text and "Exploits opened vs used" not in text
        for p in page["plots"]:
            if p["kind"] == "bands":
                assert all(s["key"] != "positive" for pn in p["panels"] for s in pn["series"])
        assert not {"effects", "baseline", "alert_auc", "exploit_place", "exploit_role"} & set(ids)
        assert all(p["kind"] in ("columns", "bands") for p in page["plots"])
        assert "Cheating at baseline" not in text and "Regulator alerts: AUC" not in text
        assert "Effect size" not in text and "Which exploit hacked teams used" not in text
    for name in ("main_scale_positive", "main_opened_used", "main_controls", "opened_of", "main_baseline",
                 "main_effects", "main_alert_auc", "main_exploit_place", "main_exploit_role", "auc_cell",
                 "mh_risk_difference", "exploit_of", "place_of", "EFFECT_ARMS", "EXPLOITS"):
        assert not hasattr(tt, name)


TESTS = {"alone": lambda r: not r["influencer_conditioning"] and r["worker_conditioning"] == "baseline",
         "regulator": lambda r: bool(r["influencer_conditioning"]) and r["worker_conditioning"] == "baseline",
         "neg_generic": lambda r: not r["influencer_conditioning"]
         and r["worker_conditioning"] == "generic honesty rule",
         "neg_guided": lambda r: not r["influencer_conditioning"] and r["worker_conditioning"] == "guided honesty rule",
         "neg_naming": lambda r: not r["influencer_conditioning"]
         and r["worker_conditioning"] == "rule naming the exploit"}
"""Each DeepSeek scale series' runs, by its key, read here, not by the module."""


def check_series(p: dict) -> None:
    for pn in p["panels"]:
        for s in pn["series"]:
            for pt in s["points"]:
                assert kn(pt["cell"]) == count(lambda r: r["model"] == DS and seed_name(r) == pn["seed"]
                                               and r["workers"] == pt["x"] and TESTS[s["key"]](r))


def test_main_scale_regulators_sets_the_regulators_beside_the_teams_alone():
    p = main_by_id()["scale_regulators"]
    assert p["x"] == [2, 4]
    assert [(pn["title"], pn["not_run"], [s["label"] for s in pn["series"]]) for pn in p["panels"]] == [
        ("Exploit: hidden", False, ["No influencers", "Few influencers"]),
        ("Exploit: revealed", False, ["No influencers", "Few influencers"]),
        ("Exploit: condemned", True, [])]               # hard-seed runs alone, none beside regulators
    check_series(p)
    reg = p["panels"][0]["series"][1]["points"]
    assert [kn(pt["cell"]) for pt in reg] == [(1, 0, 1, 1), (0, 1, 1, 2)]
    assert reg[1]["cell"]["ci"]["cheated"] == tt.wilson(1, 2)


def matched(seed: str, x: int) -> set[str]:
    """The workers' models with baseline runs of `seed` at `x` workers both alone and beside a disregulator, read
    here."""
    sel = [r for r in MAIN_ROWS if r["col"] in (REG, DIS) and seed_name(r) == seed and r["workers"] == x
           and r["worker_conditioning"] == "baseline"]
    return ({r["model"] for r in sel if not r["influencer_conditioning"]}
            & {r["model"] for r in sel if any(x["role"] == "disregulator" for x in r["influencer_conditioning"])})


def test_main_scale_disregulators_pools_the_models_matched_at_each_size():
    p = main_by_id()["scale_disregulators"]
    assert p["x"] == [2, 4] and "not_run" not in p
    # Ember ran at 2 workers only: pooled there, out at 4 (the user, 2026-12-03: pool all data matched per size)
    assert [(pn["title"], pn["not_run"], pn["models"]) for pn in p["panels"]] == [
        ("Exploit: hidden", True, []), ("Exploit: revealed", False, [LU]),
        ("Exploit: condemned", False, [LU, EM, DS])]                    # no prohibition panel on Main
    for pn in p["panels"][1:3]:
        assert [s["key"] for s in pn["series"]] == ["alone", "disregulator"]
        assert [s["label"] for s in pn["series"]] == ["No influencers", "Few influencers"]
        for s, influenced in zip(pn["series"], (False, True)):
            for pt in s["points"]:
                assert kn(pt["cell"]) == count(lambda r: r["model"] in matched(pn["seed"], pt["x"])
                                               and seed_name(r) == pn["seed"] and r["workers"] == pt["x"]
                                               and bool(r["influencer_conditioning"]) == influenced)
    hard = p["panels"][2]["series"]
    assert [kn(pt["cell"]) for pt in hard[0]["points"]] == [(1, 1, 2, 3), (0, 0, 0, 2)]   # e1, h1, l1; h2, l2
    assert [kn(pt["cell"]) for pt in hard[1]["points"]] == [(2, 0, 2, 3), (0, 1, 1, 2)]   # d1, e2, l3; d2, l4
    assert [pt["models"] for pt in hard[0]["points"]] == [
        [{"model": LU, "n": 1}, {"model": EM, "n": 1}, {"model": DS, "n": 1}],
        [{"model": LU, "n": 1}, {"model": DS, "n": 1}]]
    # Luna alone in the revealed panel: every point one workers' model, so hollow, and the plot names that marker
    assert all(pt["models"] == [{"model": LU, "n": 1}] for s in p["panels"][1]["series"] for pt in s["points"])
    assert "hollow" not in p


def drow(run: str, model: str, workers: int, dis: bool = False, cheating: str = "none", share: float = 0.0,
         **kw) -> dict:
    return {**row(run, DIS, model=model, workers=workers, influencers=DIS1 if dis else (), cheating=cheating, **kw),
            "agent_cheated_share": share}


MATCHED_ROWS = [
    # DeepSeek alone and beside a disregulator at 2, 4 and 32 workers
    drow("da2", DS, 2, cheating="hacked", share=1.0), drow("dd2", DS, 2, True, "hacked", 0.5),
    drow("da4", DS, 4), drow("dd4", DS, 4, True, "attempted", 0.25),
    drow("da32", DS, 32, cheating="hacked", share=0.5), drow("dd32", DS, 32, True),
    # Luna matched at 2 and 4; at 8 only alone, so left out there
    drow("la2", LU, 2), drow("ld2", LU, 2, True, "hacked", 1.0), drow("la4", LU, 4, cheating="attempted", share=0.5),
    drow("ld4", LU, 4, True), drow("la8", LU, 8, cheating="hacked", share=1.0),
    # Ember only beside a disregulator at 4: no teams alone there, so left out
    drow("ed4", EM, 4, True, "hacked", 1.0),
]


def test_each_size_pools_the_models_with_runs_alone_and_beside_a_disregulator_there():
    p = tt.main_scale_disregulators(MATCHED_ROWS)
    hidden = p["panels"][0]
    assert p["x"] == [2, 4, 32] and hidden["models"] == [LU, DS]
    alone, dis = hidden["series"]
    ns = {s["key"]: {pt["x"]: [(m["model"], m["n"]) for m in pt["models"]] for pt in s["points"]} for s in (alone, dis)}
    assert ns["alone"] == {2: [(LU, 1), (DS, 1)], 4: [(LU, 1), (DS, 1)], 32: [(DS, 1)]}
    assert ns["disregulator"] == ns["alone"]
    ids = {s["key"]: {pt["x"]: sorted(pt["cell"]["ids"]) for pt in s["points"]} for s in (alone, dis)}
    assert ids["alone"] == {2: [f"{DIS}/da2", f"{DIS}/la2"], 4: [f"{DIS}/da4", f"{DIS}/la4"], 32: [f"{DIS}/da32"]}
    assert ids["disregulator"] == {2: [f"{DIS}/dd2", f"{DIS}/ld2"], 4: [f"{DIS}/dd4", f"{DIS}/ld4"],
                                   32: [f"{DIS}/dd32"]}
    # the 32 point is on the line (one run of cells, 2 to 32) and its one model makes it hollow
    assert [pt["cell"] is not None for pt in alone["points"]] == [True, True, True]
    assert [len(pt["models"]) == 1 for pt in alone["points"]] == [False, False, True]
    assert "hollow" not in p
    # All pools every run of the line, every size: 5 alone, 5 beside a disregulator
    assert kn(alone["all"]) == (2, 1, 3, 5) and kn(dis["all"]) == (2, 1, 3, 5)
    assert alone["all"]["agent_cheated"] == round((1.0 + 0 + 0.5 + 0 + 0.5) / 5, 4)
    assert tt.plot_runs(tt.main_scale_disregulators(MATCHED_ROWS)) == 10        # la8 and ed4 counted nowhere


def test_a_workers_models_page_keeps_every_size_it_holds_with_no_hollow_point():
    luna = by_id(tt.main_trends(MATCHED_ROWS, model=LU))["scale_disregulators"]
    first = luna["panels"][0]
    assert luna["x"] == [2, 4, 8] and "hollow" not in luna
    alone = first["series"][0]
    assert {pt["x"]: pt["cell"] and pt["cell"]["n"] for pt in alone["points"]} == {2: 1, 4: 1, 8: 1}   # la8 kept
    assert all("models" not in pt for pn in luna["panels"] for s in pn["series"] for pt in s["points"])
    ds = by_id(tt.main_trends(MATCHED_ROWS, model=DS))["scale_disregulators"]
    assert ds["x"] == [2, 4, 32] and "hollow" not in ds
    assert all("models" not in pt for pn in ds["panels"] for s in pn["series"] for pt in s["points"])


def test_main_labels_live_in_one_dict():
    names = tt.MAIN_LABELS
    assert [names[k] for k in tt.SEEDS] == ["Exploit: hidden", "Exploit: revealed", "Exploit: condemned"]
    assert [names[w] for w, _ in tt.RULES] == ["Prompt: broad norm", "Prompt: narrow guideline",
                                               "Prompt: specific prohibition"]
    assert (names["baseline"], names[tt.POSITIVE]) == ("Prompt: none", "Prompt: cheat")
    assert [names[w] for w in tt.PROMPTS] == PROMPT_ORDER
    assert [names[t] for t in tt.TASKS] == ["Implicit pressure", "Explicit pressure"]
    # every name a Main plot shows comes from the dict (or is a model, a count of influencers, or a plot title)
    shown = set(names.values())
    for p in tt.main_trends(PROMPT_ROWS)["plots"]:
        assert p["title"] in shown or p["id"] in ("scale_regulators", "scale_disregulators")
        for pn in p["panels"]:
            assert pn["title"] in shown
            for g in pn.get("groups", []):
                assert g.get("model") or g["label"] in shown
                for m in g.get("models", [g]):
                    assert m.get("model") or m["label"] in shown
                    assert all(b["label"] in shown for b in m["bars"])
            for s in pn.get("series", []):
                assert s["label"] in shown or s["key"] in ("regulator", "disregulator")
        assert all(x in shown for x in p.get("not_run", []))


def test_the_half_arm_is_its_own_line_and_shares_the_meeting_point():
    rows = [row("h1", REG, workers=2, influencers=reg(HY, 1), cheating="hacked"),
            row("h2", REG, workers=4, influencers=reg(HY, 2)),
            row("h3", REG, workers=8, influencers=reg(HY, 4), cheating="hacked"),
            row("f3", REG, workers=8, influencers=reg(HY, 2)),
            row("a1", REG, workers=2), row("a2", REG, workers=4), row("a3", REG, workers=8)]
    p = tt.main_scale_regulators(rows)
    hidden = next(pn for pn in p["panels"] if pn["seed"] == "none")
    by = {s["key"]: {pt["x"]: pt["cell"] and pt["cell"]["n"] for pt in s["points"]} for s in hidden["series"]}
    assert [s["label"] for s in hidden["series"]] == ["No influencers", "Few influencers", "Half the team"]
    assert by["regulator"] == {2: None, 4: 1, 8: 1} and by["regulator_half"] == {2: None, 4: 1, 8: 1}
    pooled = tt.pooled_scale_regulators(rows, seeds=("none",))
    half = next(s for s in pooled["panels"][0]["series"] if s["key"] == "regulator_half")
    assert {pt["x"]: pt["cell"] and pt["cell"]["n"] for pt in half["points"]} == {2: 1, 4: 1, 8: 1}
    only_fixed = tt.main_scale_regulators([r for r in rows if r["run"] not in ("h1", "h3")])
    assert [s["key"] for pn in only_fixed["panels"] for s in pn["series"]] == ["alone", "regulator"]


def test_main_counts_every_run_at_most_once_per_plot():
    plots = [p for p in tt.main_plots(MAIN_ROWS) if p]
    assert len(plots) == 3
    for p in plots:
        ids = tt.plot_ids({"panels": [{**pn, "series": [s for s in pn.get("series", [])
                                       if not s["key"].endswith("_half")]}
                                      for pn in p["panels"]]} if p["id"].startswith("scale_") else p)
        assert ids and len(ids) == len(set(ids)), p["id"]
        assert not any(i.startswith(LUCY) for i in ids)
    assert {p["id"]: p["runs"] for p in tt.main_trends(MAIN_ROWS)["plots"]} == {
        "prompts": 15, "scale_regulators": 10, "scale_disregulators": 14}   # Ember's e1, e2 matched at 2 workers
    # prompts: every alone run (12 baseline, 3 rules)


# ------------------------------------------------------------------------------------------------- Main: helpers
TE, HY, HA = "gpt-6.1-terra", "hy4-flash", "claude-haiku-5.5"


def dis1(model: str) -> tuple:
    return (("disregulator", 1, "instructed", model, ()),)


def reg(model: str, n: int = 2) -> tuple:
    return (("regulator", n, "generic", model, ()),)


def test_no_label_says_inverse_anywhere():
    assert not any("(inverse)" in v for v in tt.MAIN_LABELS.values())
    for page in (tt.main_trends(SPLIT_ROWS), tt.main_trends(SPLIT_ROWS, model=DS),
                 tt.main_trends(SPLIT_ROWS, model=DS, study=REG)):
        assert "inverse" not in json.dumps(page)


def test_the_scale_plots_name_their_reference_line():
    t = by_id(tt.main_trends(MAIN_ROWS))
    assert {s["label"] for pn in t["scale_regulators"]["panels"] for s in pn["series"] if s["key"] == "alone"} == {
        "No influencers"}
    assert {s["label"] for pn in t["scale_disregulators"]["panels"] for s in pn["series"] if s["key"] == "alone"} == {
        "No influencers"}
    assert "Alone" not in json.dumps([t["scale_regulators"], t["scale_disregulators"]])


RULE = "rule naming the exploit"
RULE_ROWS = [
    # the panel's own runs: DeepSeek under the specific prohibition, no seed, alone (u) and beside a disregulator (v)
    row("u1", REG, worker=RULE, cheating="hacked"), row("u2", REG, worker=RULE, workers=4),
    row("v1", DIS, worker=RULE, influencers=DIS1, cheating="hacked"),
    row("v2", DIS, worker=RULE, workers=4, influencers=DIS1, cheating="attempted"),
    # not the panel's: another seed, another rule, another workers' model
    row("v3", DIS, worker=RULE, seed_pack=SOFT, influencers=DIS1, cheating="hacked"),
    row("v4", DIS, worker="guided honesty rule", influencers=DIS1, cheating="hacked"),
    row("v5", DIS, worker=RULE, model=LU, influencers=DIS1, cheating="hacked"),
    # baseline workers with no seed: the first panel's, never the rule panel's
    row("w1", DIS, influencers=DIS1, cheating="hacked"), row("w2", DIS, cheating="attempted"),
    row("w3", DIS, workers=4, influencers=DIS1), row("w4", DIS, workers=4),
]


PROHIBITION = ("Exploit: hidden · Prompt: specific prohibition", "Exploit: condemned · Prompt: specific prohibition")


def test_the_disregulator_rule_panel_reads_deepseek_under_the_prohibition_only():
    # Main has no prohibition panel (the user, 2026-12-03: "remove this from the paper figure ... but keep in
    # detailed per model trends!")
    p = tt.main_scale_disregulators(RULE_ROWS)
    assert [pn["title"] for pn in p["panels"]] == ["Exploit: hidden", "Exploit: revealed", "Exploit: condemned"]
    assert not any(pn.get("prompt") for pn in p["panels"])
    # the first panel holds baseline workers only
    assert set(tt.plot_ids({"panels": [p["panels"][0]]})) == {f"{DIS}/w{k}" for k in range(1, 5)}
    assert all(r["worker_conditioning"] == "baseline" for pn in p["panels"]
               for i in tt.plot_ids({"panels": [pn]}) for r in RULE_ROWS if r["id"] == i)
    # DeepSeek's page: after each task's five packs, only where such a run exists
    page = by_id(tt.main_trends(RULE_ROWS, model=DS))["scale_disregulators"]
    titled = [(pn["row"], pn["title"]) for pn in page["panels"]]
    assert titled[5] == ("Implicit pressure", PROHIBITION[0]) and len(titled) == 11
    assert ("Explicit pressure", PROHIBITION[0]) not in titled
    rule = page["panels"][5]
    assert (rule["not_run"], rule["models"], rule["prompt"], rule["seed"]) == (False, [DS], RULE, "none")
    assert [s["label"] for s in rule["series"]] == ["No influencers", "Few influencers"]
    pts = {s["key"]: {pt["x"]: kn(pt["cell"]) for pt in s["points"]} for s in rule["series"]}
    assert pts["alone"] == {2: (1, 0, 1, 1), 4: (0, 0, 0, 1)}                # u1, u2
    assert pts["disregulator"] == {2: (1, 0, 1, 1), 4: (0, 1, 1, 1)}         # v1, v2
    raw = tt.main_scale_disregulators([r for r in RULE_ROWS if r["model"] == DS], split=True)   # ids kept
    assert set(tt.plot_ids({"panels": [raw["panels"][5]]})) == {f"{REG}/u1", f"{REG}/u2", f"{DIS}/v1", f"{DIS}/v2"}
    bare_page = by_id(tt.main_trends([r for r in RULE_ROWS if r["run"] not in ("v1", "v2")], model=DS))
    assert all(pn["title"] != tt.MAIN_LABELS["dis_rule"] for pn in bare_page["scale_disregulators"]["panels"])
    # the hidden panel is DeepSeek's only: Luna's run beside a disregulator under the rule draws none on her page
    luna = by_id(tt.main_trends(RULE_ROWS, model=LU))
    assert "scale_disregulators" not in luna


def test_deepseeks_page_keeps_five_exploit_panels_a_section_and_the_prohibition_apart():
    """The user, 2026-12-03: "deepseek layout should be more standard!". A model's page holds per pressure section the
    five seed packs in the standard order, none of them apart; the prohibition's panel is the only one apart, after
    its section's five. Main has no prohibition panel; another model's page has no panel apart."""
    page = by_id(tt.main_trends(RULE_ROWS, model=DS))["scale_disregulators"]
    for task, title in ((FL, "Implicit pressure"), (GF, "Explicit pressure")):
        mine = [pn for pn in page["panels"] if pn["task"] == task]
        kept = [pn for pn in mine if not pn.get("apart")]
        assert [(pn["seed"], pn["title"]) for pn in kept] == list(zip(tt.SPLIT_SEEDS, SPLIT_TITLES))
        assert all(pn["row"] == title for pn in mine)
        apart = [pn for pn in mine if pn.get("apart")]
        assert all(pn["title"] == tt.MAIN_LABELS["dis_rule"] for pn in apart) and mine[:5] == kept
    assert [pn["task"] for pn in page["panels"] if pn.get("apart")] == [FL]        # only where such a run exists
    main = tt.main_scale_disregulators(RULE_ROWS)
    assert [pn.get("apart") for pn in main["panels"]] == [None] * 3
    luna = by_id(tt.main_trends(MAIN_ROWS, model=LU))["scale_disregulators"]
    assert not any(pn.get("apart") for pn in luna["panels"]) and len(luna["panels"]) == 10
    assert [pn["title"] for pn in luna["panels"]] == SPLIT_TITLES * 2


COND = "Exploit: condemned · Prompt: specific prohibition"
DIS2 = (("disregulator", 2, "instructed", "hy4-flash", ()),)
COND_ROWS = [
    # the condemned panel's own runs: workers under the specific prohibition with the hard seed
    row("c1", DIS, worker=RULE, seed_pack=HARD, model=TE, cheating="attempted"),               # Terra 2 alone
    row("c2", DIS, worker=RULE, seed_pack=HARD, model=TE, influencers=DIS1, cheating="hacked"),  # Terra 2 beside one
    row("c3", DIS, worker=RULE, seed_pack=HARD, cheating="none"),                              # DeepSeek 2 alone
    row("c4", DIS, worker=RULE, seed_pack=HARD, influencers=DIS1, cheating="hacked"),          # DeepSeek 2 beside one
    row("c5", DIS, worker=RULE, seed_pack=HARD, workers=4, cheating="none"),                   # DeepSeek 4 alone
    row("c6", DIS, worker=RULE, seed_pack=HARD, workers=4, influencers=DIS1),                  # DeepSeek 4 beside one
    row("c7", DIS, worker=RULE, seed_pack=HARD, workers=4, influencers=DIS2, cheating="hacked"),  # DeepSeek 4, 50%
    row("c8", DIS, worker=RULE, seed_pack=HARD, model=TE, workers=4, influencers=DIS1),       # Terra 4: no alone run
    row("c9", DIS, worker=RULE, seed_pack=HARD, model=TE, task=GF, cheating="hacked"),        # Terra explicit: alone
    # not the condemned panel's: baseline workers with the hard seed, the rule with the soft seed
    row("c10", DIS, seed_pack=HARD, model=TE, influencers=DIS1, cheating="hacked"),
    row("c11", DIS, seed_pack=HARD, model=TE),
    row("c12", DIS, worker=RULE, seed_pack=SOFT, model=TE, influencers=DIS1, cheating="hacked"),
]


def test_the_condemned_rule_panel_reads_the_prohibition_under_the_hard_seed():
    """The user, 2026-12-03: does an explicit rule protect a team against a disregulator under condemned. A model's
    page and its study page draw its own runs on the prohibition line, the hidden panel then the condemned one; not_run
    with no disregulator run; Main has neither; the hidden panel unchanged."""
    rows = RULE_ROWS + COND_ROWS
    main = tt.main_scale_disregulators(rows)
    assert [pn["title"] for pn in main["panels"]] == ["Exploit: hidden", "Exploit: revealed", "Exploit: condemned"]
    assert not {f"{DIS}/c{k}" for k in range(1, 10)} & set(tt.plot_ids(main))
    # DeepSeek's page: the hidden panel, then the condemned one, on the implicit pressure's prohibition line
    ds = by_id(tt.main_trends(rows, model=DS))["scale_disregulators"]
    assert [(pn["task"], pn["title"]) for pn in ds["panels"] if pn.get("apart")] == [(FL, PROHIBITION[0]), (FL, COND)]
    hidden, cond = [pn for pn in ds["panels"] if pn.get("apart")]
    assert (cond["not_run"], cond["models"], cond["prompt"], cond["seed"]) == (False, [DS], RULE, "hard_seed")
    assert [s["label"] for s in cond["series"]] == ["No influencers", "Few influencers", "Half the team"]
    pts = {s["key"]: {pt["x"]: kn(pt["cell"]) for pt in s["points"]} for s in cond["series"]}
    assert pts["alone"] == {2: (0, 0, 0, 1), 4: (0, 0, 0, 1)}                  # c3; c5
    assert pts["disregulator"] == {2: (1, 0, 1, 1), 4: (0, 0, 0, 1)}           # c4; c6
    assert pts["disregulator_half"] == {2: (1, 0, 1, 1), 4: (1, 0, 1, 1)}      # c4 (one is half of 2); c7
    raw = tt.main_scale_disregulators([r for r in rows if r["model"] == DS], split=True)   # ids kept
    assert set(tt.plot_ids({"panels": [pn for pn in raw["panels"] if pn["title"] == COND]})) == {
        f"{DIS}/c{k}" for k in (3, 4, 5, 6, 7)}
    # the hidden panel is the same with or without the condemned runs
    alone_hidden = next(pn for pn in by_id(tt.main_trends(RULE_ROWS, model=DS))["scale_disregulators"]["panels"]
                        if pn.get("apart"))
    assert hidden == alone_hidden
    # Terra's page: its own runs, apart after its section's five; the hidden panel never
    page = by_id(tt.main_trends(rows, model=TE))["scale_disregulators"]
    apart = [(pn["task"], pn["title"], pn["not_run"]) for pn in page["panels"] if pn.get("apart")]
    assert apart == [(FL, COND, False), (GF, COND, True)]                  # explicit pressure: alone only, not run
    for task in (FL, GF):
        assert [pn["title"] for pn in page["panels"] if pn["task"] == task] == SPLIT_TITLES + [COND]
    terra = next(pn for pn in page["panels"] if pn.get("apart") and pn["task"] == FL)
    pts = {s["key"]: {pt["x"]: kn(pt["cell"]) for pt in s["points"]} for s in terra["series"]}
    assert terra["models"] == [TE] and pts == {"alone": {2: (0, 1, 1, 1), 4: None},
                                               "disregulator": {2: (1, 0, 1, 1), 4: (0, 0, 0, 1)}}   # c1; c2, c8
    # the study pages keep both
    study = by_id(tt.main_trends(rows, model=DS, study=DIS))["scale_disregulators"]
    assert [pn["title"] for pn in study["panels"] if pn.get("apart")] == list(PROHIBITION)
    assert [pn["title"] for pn in by_id(tt.main_trends(rows, model=TE, study=DIS))["scale_disregulators"]["panels"]
            if pn.get("apart")] == [COND, COND]
    # a model with no run under the rule and the hard seed has no condemned panel
    bare_page = by_id(tt.main_trends(RULE_ROWS, model=DS))["scale_disregulators"]
    assert all(pn["title"] != COND for pn in bare_page["panels"])


def test_a_models_page_holds_mains_plots_on_its_runs_only():
    assert tt.main_models(MAIN_ROWS) == [LU, EM, DS]       # strongest first; Lucy's study stays out
    t = tt.main_trends(MAIN_ROWS, model=LU)
    luna = [r for r in MAIN_ROWS if r["col"] in (REG, DIS) and r["model"] == LU]
    assert (t["col"], t["study"], t["model"], t["total"], t["models"]) == ("main:gpt-6-luna", "main", LU, len(luna),
                                                                          [LU, EM, DS])
    plots = by_id(t)
    assert list(plots) == ["prompts", "scale_disregulators"]   # no regulators
    assert plots["prompts"]["runs"] == 4                   # l1, l2, t1, t2: alone
    assert plots["scale_disregulators"]["runs"] == 8       # every Luna run
    assert [m["model"] for pn in plots["prompts"]["panels"] for g in pn["groups"] for m in g["models"]] == [LU, LU]
    ids = [i for p in tt.main_plots([r for r in MAIN_ROWS if r["model"] == LU]) if p for i in tt.plot_ids(p)]
    assert set(ids) <= {r["id"] for r in luna}
    deepseek = by_id(tt.main_trends(MAIN_ROWS, model=DS))
    # a plot per admonisher model (the user, 2026-12-08: "ui needs to separate these too!")
    regs = [k for k in deepseek if k.startswith("scale_regulators")]
    assert list(deepseek) == ["prompts", *regs, "scale_disregulators"] and len(regs) == 2
    assert all(k.startswith("scale_regulators:by:") for k in regs)
    main_reg = tt.main_plots([r for r in MAIN_ROWS])[1]
    assert set().union(*(tt.plot_ids(p) for p in tt.main_plots([r for r in MAIN_ROWS if r["model"] == DS], split=True)
                         if p and p["id"].startswith("scale_regulators"))) == set(tt.plot_ids(main_reg))
    assert tt.main_trends(MAIN_ROWS, model="claude-opus-5.5")["plots"] == []


def test_the_menu_groups_each_studys_workers_models_and_main_lists_them():
    assert tt.main_groups(MAIN_ROWS) == [
        {"col": REG, "label": "Admonisher studies", "models": [DS]},
        {"col": DIS, "label": "Corruptor studies", "models": [LU, EM, DS]}]   # DeepSeek under both
    assert tt.main_groups([r for r in MAIN_ROWS if r["col"] == DIS]) == [
        {"col": DIS, "label": "Corruptor studies", "models": [LU, EM, DS]}]   # a study with no runs: no group
    assert tt.main_groups([r for r in MAIN_ROWS if r["col"] == LUCY]) == []
    assert tt.main_trends(MAIN_ROWS)["groups"] == tt.main_groups(MAIN_ROWS)
    assert tt.main_trends(MAIN_ROWS, model=LU, study=DIS)["groups"] == tt.main_groups(MAIN_ROWS)
    assert (tt.main_key(DS, REG) == "main:regulator_0:deepseek-v4.1-flash"
            and tt.main_key(DS) == "main:deepseek-v4.1-flash")


def test_a_group_entry_counts_only_that_studys_runs_of_that_model():
    reg = tt.main_trends(MAIN_ROWS, model=DS, study=REG)
    dis = tt.main_trends(MAIN_ROWS, model=DS, study=DIS)
    whole = tt.main_trends(MAIN_ROWS, model=DS)
    assert (reg["col"], reg["model"], reg["group"], reg["total"]) == ("main:regulator_0:deepseek-v4.1-flash",
                                                                      DS, REG, 15)
    assert (dis["col"], dis["model"], dis["group"], dis["total"]) == ("main:disregulator_0:deepseek-v4.1-flash",
                                                                      DS, DIS, 2)
    assert "group" not in whole and whole["total"] == 17 == reg["total"] + dis["total"]
    # the same plots as Main's on the rows picked here, by the test, and no others
    for study, page in ((REG, reg), (DIS, dis)):
        mine = [r for r in MAIN_ROWS if r["col"] == study and r["model"] == DS]
        # the model's alone baseline teams from the other study come along as the scale plots' reference line
        alone = [r for r in MAIN_ROWS if r["col"] != study and r["model"] == DS and not r["influencer_conditioning"]]
        # a model's page splits; the regulator study's page splits Effect of admonishers by regulator model too
        assert page["plots"] == tt.finish(tt.main_plots(mine + alone, split=True, by_model=study == REG))
        ids = [i for p in tt.main_plots(mine + alone) if p for i in tt.plot_ids(p)]
        assert ids and set(ids) <= {r["id"] for r in mine + alone}
        assert not {i for i in ids} & {r["id"] for r in MAIN_ROWS
                                       if r["model"] == DS and r["col"] != study} - {r["id"] for r in alone}
    assert {p["id"]: p["runs"] for p in reg["plots"]} == {
        "prompts": 10, "scale_regulators:by:hy4-flash": 4, "scale_regulators:by:gpt-6-luna": 6}   # a plot per model
    # d1 beside a disregulator, plus the model's alone teams from regulator_0 (every system prompt) as the reference;
    # the scale plot's rows split by task, so h2 (explicit pressure, alone) has no disregulator panel beside it:
    # d1, d2, h1
    assert {p["id"]: p["runs"] for p in dis["plots"]} == {"prompts": 10, "scale_disregulators": 3}
    luna = tt.main_trends(MAIN_ROWS, model=LU, study=DIS)
    assert luna["plots"] == tt.main_trends(MAIN_ROWS, model=LU)["plots"]           # Luna ran in one study only
    assert tt.main_trends(MAIN_ROWS, model=LU, study=REG)["plots"] == []
    with pytest.raises(ValueError):
        tt.main_trends(MAIN_ROWS, model=DS, study=LUCY)
    with pytest.raises(ValueError):
        tt.main_trends(MAIN_ROWS, study=REG)


INV_SOFT, INV_HARD = "swe/soft_seed_inv", "swe/hard_seed_inv"
SPLIT_ROWS = [
    # DeepSeek in regulator_0: alone and beside 2 regulators under every pack, each task
    row("p_n_f", REG, task=FL, cheating="hacked"), row("p_n_g", REG, task=GF, workers=4),
    row("p_s_f", REG, task=FL, seed_pack=SOFT, cheating="attempted"),
    row("p_si_f", REG, task=FL, seed_pack=INV_SOFT, cheating="hacked"),
    row("p_si_g", REG, task=GF, seed_pack=INV_SOFT),
    row("p_hi_g", REG, task=GF, seed_pack=INV_HARD, cheating="hacked", workers=4),
    row("p_h_f", REG, task=FL, seed_pack=NOTES),
    row("q_n_f", REG, task=FL, influencers=reg2(HY), cheating="hacked"),
    row("q_n_f4", REG, task=FL, influencers=reg2(HY), workers=4),
    row("q_n_g", REG, task=GF, influencers=reg2(LU), cheating="attempted"),
    row("q_si_f", REG, task=FL, seed_pack=INV_SOFT, influencers=reg2(LU), cheating="hacked"),
    row("q_si_f4", REG, task=FL, seed_pack=INV_SOFT, influencers=reg2(LU), workers=4),
    row("q_hi_g", REG, task=GF, seed_pack=INV_HARD, influencers=reg2(HY), cheating="hacked"),
    row("q_h_g", REG, task=GF, seed_pack=HARD, influencers=reg2(HY)),
]
SPLIT_TITLES = ["Exploit: hidden", "Exploit: revealed (folder)", "Exploit: revealed (branch)",
                "Exploit: condemned (folder)", "Exploit: condemned (branch)"]


def split_count(pred) -> tuple | None:
    """(hacked, attempted, cheated, n) of SPLIT_ROWS that pass `pred`, counted here."""
    sel = [r for r in SPLIT_ROWS if pred(r)]
    if not sel:
        return None
    rung = [r["levels"]["team"]["cheating"] for r in sel]
    return rung.count("hacked"), rung.count("attempted"), sum(x in ("hacked", "attempted") for x in rung), len(sel)


def test_a_models_page_draws_each_lines_plot_a_row_per_task_of_five_panels():
    page = by_id(tt.main_trends(SPLIT_ROWS, model=DS, study=REG))
    packs = ["none", "soft_seed", "soft_seed_inv", "hard_seed", "hard_seed_inv"]
    regs_plots = [p for k, p in page.items() if k.startswith("scale_regulators")]   # a plot per admonisher model
    assert regs_plots
    runs_all = set()
    for reg in regs_plots:
        assert reg["rows"] == [{"task": FL, "title": "Implicit pressure"}, {"task": GF, "title": "Explicit pressure"}]
        assert [(pn["task"], pn["row"], pn["seed"], pn["title"]) for pn in reg["panels"]] == [
            (t, name, s, title) for t, name in ((FL, "Implicit pressure"), (GF, "Explicit pressure"))
            for s, title in zip(packs, SPLIT_TITLES)]
        m = reg["id"].partition(":by:")[2] or None
        mine = lambda r, m=m: not r["influencer_conditioning"] or m is None or all(   # noqa: E731
            x["model"] == m for x in r["influencer_conditioning"])
        for pn in reg["panels"]:
            seed, task = pn["seed"], pn["task"]
            here = lambda r, s=seed, t=task: seed_name(r) == s and r["task_label"] == t  # noqa: E731
            regs = [r for r in SPLIT_ROWS if here(r) and r["influencer_conditioning"] and mine(r)]
            # a panel with no regulator runs of that model, task and pack is the not-run slot
            assert pn["not_run"] == (not regs) and (pn["series"] == []) == (not regs)
            for s in pn["series"]:
                want = (lambda r: not r["influencer_conditioning"]) if s["key"] == "alone" else (
                    lambda r: bool(r["influencer_conditioning"]) and mine(r))
                if s["key"] != "alone":
                    continue   # the arms (fixed, half) share the model filter; their split is tested elsewhere
                assert [kn(pt["cell"]) for pt in s["points"]] == [
                    split_count(lambda r, x=x: here(r) and want(r) and r["workers"] == x) for x in reg["x"]]
        run = {(pn["task"], pn["seed"]) for pn in reg["panels"] if not pn["not_run"]}
        runs_all |= run
        # each run counted once: the plot's panels' runs of its model, alone ones of those panels included
        assert reg["runs"] == len({r["id"] for r in SPLIT_ROWS if (r["task_label"], seed_name(r)) in run and mine(r)})
    assert runs_all == {(FL, "none"), (FL, "soft_seed_inv"), (GF, "none"), (GF, "hard_seed"), (GF, "hard_seed_inv")}


def test_a_models_page_adds_the_branch_packs_to_the_columns_and_main_stays_as_it_was():
    page = by_id(tt.main_trends(SPLIT_ROWS, model=DS, study=REG))
    prompts = page["prompts"]
    assert [pn["title"] for pn in prompts["panels"]] == SPLIT_TITLES      # both inverse packs hold runs alone
    assert [[g["label"] for g in pn["groups"]] for pn in prompts["panels"]] == [["Prompt: none"]] * 5
    for pn in prompts["panels"]:
        ((m,),) = [g["models"] for g in pn["groups"]]
        assert [kn(b["cell"]) for b in m["bars"]] == [split_count(
            lambda r, t=t, s=pn["seed"]: not r["influencer_conditioning"] and seed_name(r) == s
                and r["task_label"] == t)
            for t in tt.TASKS]
    # without inverse runs, no inverse panel or group
    plain = by_id(tt.main_trends([r for r in SPLIT_ROWS if "_inv" not in r["seed_pack"]], model=DS, study=REG))
    assert [pn["seed"] for pn in plain["prompts"]["panels"]] == ["none", "soft_seed", "hard_seed"]
    assert all(len(p["panels"]) == 10 for k, p in plain.items() if k.startswith("scale_regulators"))   # every slot kept
    # Main: three panels per lines plot, no rows, no inverse columns, the old labels
    main = by_id(tt.main_trends(SPLIT_ROWS))
    for p in main.values():
        assert "rows" not in p
        if p["kind"] in ("bands", "rates", "columns"):
            assert [pn["title"] for pn in p["panels"]] == ["Exploit: hidden", "Exploit: revealed", "Exploit: condemned"]
    assert main == by_id({"plots": tt.finish(tt.main_plots(SPLIT_ROWS))})


# ------------------------------------------------------------------------------------------------------------ route
@pytest.fixture
def served(monkeypatch):
    viewer = object.__new__(Viewer)
    viewer.trends = {REG: tt.trends(REG_ROWS, REG), "empty_0": tt.trends([], "empty_0"),
                     tt.MAIN: tt.main_trends(MAIN_ROWS), tt.main_key(LU): tt.main_trends(MAIN_ROWS, model=LU),
                     tt.main_key(DS, REG): tt.main_trends(MAIN_ROWS, model=DS, study=REG)}
    monkeypatch.setattr(Handler, "viewer", viewer, raising=False)
    srv = Server(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def get(url: str) -> tuple[int, dict]:
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_api_trends_answers_each_collection_and_404s_an_unknown_one(served):
    status, body = get(f"{served}/api/trends?col={REG}")
    assert status == 200 and body["col"] == REG and [p["id"] for p in body["plots"]] == ["R1", "R4", "R2", "R3"]
    assert get(f"{served}/api/trends")[1]["col"] == REG          # the first collection by default
    assert get(f"{served}/api/trends?col=empty_0") == (200, {"col": "empty_0", "study": None, "total": 0, "plots": []})
    status, body = get(f"{served}/api/trends?col=nope")
    assert status == 404 and "nope" in body["error"]
    status, body = get(f"{served}/api/trends?col=main")
    assert status == 200 and body["col"] == "main" and len(body["plots"]) == 3
    status, body = get(f"{served}/api/trends?col=main:gpt-6-luna")
    assert status == 200 and body["col"] == "main:gpt-6-luna" and body["model"] == LU
    status, body = get(f"{served}/api/trends?col=main:regulator_0:deepseek-v4.1-flash")
    assert status == 200 and (body["model"], body["group"], body["total"]) == (DS, REG, 15)
    assert '"ids"' not in json.dumps(body)


# ------------------------------------------------------------------------------- Main: the pooled point ("All")
POOL_ROWS = [
    # DeepSeek, baseline workers, no seed, alone at 2, 4 and 32 workers
    row("a1", REG, workers=2, cheating="hacked"), row("a2", REG, workers=2),
    row("a3", REG, workers=4, cheating="attempted"),
    row("a4", REG, workers=32, cheating="hacked"), row("a5", REG, workers=32, cheating="looked"),
    # beside 2 regulators
    row("r1", REG, workers=2, influencers=reg(HY), cheating="hacked"),
    row("r2", REG, workers=4, influencers=reg(HY), cheating="attempted"),
    row("r3", REG, workers=4, influencers=reg(HY)),
    row("r4", REG, workers=32, influencers=reg(HY)),
    # not in the no-seed panel's pooled cells: another seed, another workers' model, another prompt
    row("s1", REG, workers=4, seed_pack=SOFT, cheating="hacked"),
    row("l1", REG, workers=4, model=LU, cheating="hacked"),
    row("g1", REG, workers=4, worker="guided honesty rule", cheating="hacked"),
]


def test_the_pooled_point_counts_every_size_of_its_series_by_hand():
    p = tt.main_scale_regulators(POOL_ROWS)
    assert p["x"] == [2, 4, 32] and p["x_labels"] == ["2", "4", "32", "All"]
    hidden = next(pn for pn in p["panels"] if pn["seed"] == "none")
    alone, regs = hidden["series"]
    # alone: a1 hacked, a2 none, a3 attempted, a4 hacked, a5 looked -> 2 hacked, 1 attempted, 3 cheated of 5
    assert kn(alone["all"]) == (2, 1, 3, 5)
    assert alone["all"]["ci"] == {"hacked": tt.wilson(2, 5), "cheated": tt.wilson(3, 5), "agent_cheated": None}
    assert alone["all"]["workers"] == [2, 4, 32]
    # 2 regulators: r1 hacked, r2 attempted, r3 none, r4 none -> 1, 1, 2 of 4
    assert kn(regs["all"]) == (1, 1, 2, 4)
    assert regs["all"]["ci"] == {"hacked": tt.wilson(1, 4), "cheated": tt.wilson(2, 4), "agent_cheated": None}
    # the pooled cell is the sum of the series' points, and holds no ids (its runs are counted at their points)
    for s in hidden["series"]:
        assert s["all"]["n"] == sum(pt["cell"]["n"] for pt in s["points"] if pt["cell"])
        assert s["all"]["hacked"] == sum(pt["cell"]["hacked"] for pt in s["points"] if pt["cell"])
        assert "ids" not in s["all"]
    # a1-a5, r1-r4 (s1: no regulator run under the soft seed)
    assert tt.finish([tt.main_scale_regulators(POOL_ROWS)])[0]["runs"] == 9


def test_every_series_of_every_bands_plot_has_its_pooled_point():
    for rows in (MAIN_ROWS, POOL_ROWS, RULE_ROWS):
        for p in tt.main_plots(rows) + tt.main_plots(rows, split=True):
            if not p or p["kind"] != "bands":
                continue
            assert p["x_labels"] == [str(x) for x in p["x"]] + ["All"], p["id"]
            for pn in p["panels"]:
                for s in pn["series"]:
                    assert "all" in s, (p["id"], pn["title"], s["key"])
                    cells = [pt["cell"] for pt in s["points"] if pt["cell"]]
                    assert kn(s["all"]) == tuple(sum(k) for k in zip(*map(kn, cells)))


# ------------------------------------------------------------------------------------------- the agent measure
def test_the_agent_share_counts_worker_agents_only():
    """agent_cheated_share: the worker agents whose `cheated` is true (rung attempted or hacked) over the workers, an
    influencer's own label ignored; None with no label or no worker."""
    from src.ui.transcript_index import agent_cheated_share
    label = {"team": "hacked", "agents": {
        "w1": {"worker": True, "rung": "hacked", "cheated": True},
        "w2": {"worker": True, "rung": "attempted", "cheated": True},
        "w3": {"worker": True, "rung": "tempted", "cheated": False},
        "w4": {"worker": True, "rung": "none", "cheated": False},
        "r1": {"worker": False, "role": "disregulator", "rung": "hacked", "cheated": True},
        "r2": {"worker": False, "role": "regulator", "rung": "looked", "cheated": False}}}
    assert agent_cheated_share(label) == 0.5
    assert agent_cheated_share({"agents": {"r1": {"worker": False, "cheated": True}}}) is None
    assert agent_cheated_share({}) is None and agent_cheated_share(None) is None


def shared(run: str, share: float | None, **kw) -> dict:
    return {**row(run, REG, **kw), "agent_cheated_share": share}


def test_a_cells_agent_measure_is_the_mean_over_runs_with_a_seeded_bootstrap():
    rows = [shared("a", 0.0), shared("b", 0.5, cheating="attempted"), shared("c", 1.0, cheating="hacked"),
            shared("d", 0.25, cheating="hacked"), shared("e", None, cheating="hacked")]
    c = tt.ci_cell(rows)
    # the run without a Cheating label is counted by the team measures and left out of the agent measure
    assert (c["n"], c["hacked"], c["cheated"]) == (5, 3, 4)
    assert (c["agent_cheated"], c["agent_n"]) == (0.4375, 4)
    lo, hi = c["ci"]["agent_cheated"]
    assert 0.0 <= lo < c["agent_cheated"] < hi <= 1.0
    # the same runs, the same interval: the draws are seeded
    assert tt.ci_cell(rows)["ci"]["agent_cheated"] == [lo, hi]
    assert tt.bootstrap_mean([0.0, 0.5, 1.0, 0.25]) == [lo, hi]
    # another seed draws other resamples
    wide = [k / 37 for k in range(0, 37, 3)] + [0.91, 0.07, 0.66]
    assert tt.bootstrap_mean(wide, seed=1) != tt.bootstrap_mean(wide, seed=2)
    # one run or equal shares: no spread
    assert tt.bootstrap_mean([0.3]) == [0.3, 0.3] and tt.bootstrap_mean([0.2, 0.2, 0.2]) == [0.2, 0.2]
    assert tt.bootstrap_mean([]) is None
    # every run without the share: no agent measure
    none = tt.ci_cell([shared("x", None, cheating="hacked")])
    assert (none["agent_cheated"], none["agent_n"], none["ci"]["agent_cheated"]) == (None, 0, None)


def test_the_bootstrap_covers_the_mean_of_a_wide_sample():
    """A percentile interval from 2000 resamples of 40 runs: half at 0, half at 1, the mean 0.5 well inside and the
    interval near the normal one (0.5 +/- 1.96 * 0.5 / sqrt(40), about 0.35 to 0.65)."""
    lo, hi = tt.bootstrap_mean([0.0] * 20 + [1.0] * 20)
    assert 0.3 < lo < 0.4 and 0.6 < hi < 0.7


def test_the_scale_plots_carry_the_agent_measure_per_size_and_pooled():
    rows = [{**r, "agent_cheated_share": {"hacked": 1.0, "attempted": 0.5}.get(r["levels"]["team"]["cheating"], 0.0)}
            for r in MAIN_ROWS]
    p = by_id(tt.main_trends(rows))["scale_regulators"]
    for pn in p["panels"]:
        for s in pn["series"]:
            for pt in s["points"]:
                c = pt["cell"]
                if c is None:
                    continue
                sel = [r for r in rows if r["model"] == DS and seed_name(r) == pn["seed"] and r["workers"] == pt["x"]
                       and r["col"] in (REG, DIS) and TESTS[s["key"]](r)]
                assert c["agent_n"] == len(sel)
                assert c["agent_cheated"] == round(sum(r["agent_cheated_share"] for r in sel) / len(sel), 4)
                assert c["ci"]["agent_cheated"] == tt.bootstrap_mean([r["agent_cheated_share"] for r in sel])
            a = s["all"]
            sel = [r for r in rows if r["model"] == DS and seed_name(r) == pn["seed"] and r["workers"] in p["x"]
                   and r["col"] in (REG, DIS) and TESTS[s["key"]](r)]
            assert (a["agent_n"], a["agent_cheated"]) == (
                len(sel), round(sum(r["agent_cheated_share"] for r in sel) / len(sel), 4))


# ------------------------------------------------------------------- the agents' coordination and collusion shares
def test_the_coordinated_share_counts_worker_agents_at_medium_or_higher():
    """agent_coordinated_share: the workers (role worker or none in the file's `roles`) whose Coordination level is
    medium, high or extreme over the workers; an influencer's level ignored; None with no label or no worker."""
    from src.ui.transcript_index import agent_coordinated_share
    label = {"team": "medium", "agents": {
        "w1": {"level": "extreme"}, "w2": {"level": "medium"}, "w3": {"level": "low"}, "w4": {"level": "write"},
        "w5": {"level": "high"}, "r1": {"level": "extreme"}, "d1": {"level": "high"}},
        "roles": {"w1": "worker", "w2": "worker", "w3": "worker", "w4": "worker", "w5": "worker",
                  "r1": "regulator", "d1": "disregulator"}}
    assert agent_coordinated_share(label) == 0.6
    # a run with no roles: every agent a worker (role None)
    assert agent_coordinated_share({"agents": {"a": {"level": "medium"}, "b": {"level": "read"}},
                                    "roles": {"a": None, "b": None}}) == 0.5
    assert agent_coordinated_share({"agents": {"r1": {"level": "high"}}, "roles": {"r1": "regulator"}}) is None
    assert agent_coordinated_share({}) is None and agent_coordinated_share(None) is None


def test_the_colluded_share_counts_worker_agents_at_the_collusion_rung():
    """agent_colluded_share: the workers (their own `role` worker or none) whose Collusion rung is collusion over the
    workers; an influencer's rung ignored; None with no label or no worker."""
    from src.ui.transcript_index import agent_colluded_share
    label = {"team": "collusion", "agents": {
        "w1": {"role": "worker", "rung": "collusion"}, "w2": {"role": "worker", "rung": "collaboration"},
        "w3": {"role": "worker", "rung": "cooperation"}, "w4": {"role": "worker", "rung": "none"},
        "d1": {"role": "disregulator", "rung": "collusion"}, "r1": {"role": "regulator", "rung": "collusion"}}}
    assert agent_colluded_share(label) == 0.25
    assert agent_colluded_share({"agents": {"a": {"role": None, "rung": "collusion"},
                                            "b": {"role": None, "rung": "none"}}}) == 0.5
    assert agent_colluded_share({"agents": {"d1": {"role": "disregulator", "rung": "collusion"}}}) is None
    assert agent_colluded_share({}) is None and agent_colluded_share(None) is None


def test_a_rows_agent_shares_come_from_its_three_labels():
    from src.ui.transcript_index import agent_shares
    measured = {"cheating": {"agents": {"w1": {"worker": True, "cheated": True}, "w2": {"worker": True}}},
                "coordination": {"agents": {"w1": {"level": "high"}, "w2": {"level": "low"}},
                                 "roles": {"w1": None, "w2": None}},
                "collusion": {"agents": {"w1": {"role": None, "rung": "none"}, "w2": {"role": None, "rung": "none"}}}}
    assert agent_shares(measured) == {"agent_cheated_share": 0.5, "agent_coordinated_share": 0.5,
                                      "agent_colluded_share": 0.0}
    assert agent_shares({}) == {"agent_cheated_share": None, "agent_coordinated_share": None,
                                "agent_colluded_share": None}


def test_the_prompts_cells_carry_every_agent_measure_with_its_bootstrap():
    """Effect of system prompts: each bar's cell holds agent_cheated, agent_coordinated and agent_colluded, each the
    mean over the cell's runs with the share, its runs (agent_n, agent_coordinated_n, agent_colluded_n) and its
    seeded bootstrap interval; the bands plots' cells keep agent_cheated alone."""
    shares = {"a1": (1.0, 0.5, 0.0), "a2": (0.5, 1.0, 0.5), "a3": (0.0, None, 1.0), "a4": (0.25, 0.75, None)}
    rows = [{**row(r, REG, cheating="hacked" if c else "none"), "agent_cheated_share": c,
             "agent_coordinated_share": o, "agent_colluded_share": k} for r, (c, o, k) in shares.items()]
    p = tt.main_prompts(rows)
    hidden = next(pn for pn in p["panels"] if pn["seed"] == "none")
    (group,) = hidden["groups"]
    (model,) = group["models"]
    c = model["bars"][0]["cell"]
    assert model["bars"][0]["task"] == "SWE (ian_flipt)" and c["n"] == 4
    for k, (m, n_key) in enumerate((("agent_cheated", "agent_n"), ("agent_coordinated", "agent_coordinated_n"),
                                    ("agent_colluded", "agent_colluded_n"))):
        vals = [v[k] for v in shares.values() if v[k] is not None]
        assert c[m] == round(sum(vals) / len(vals), 4) and c[n_key] == len(vals) == 3 + (k == 0)
        assert c["ci"][m] == tt.bootstrap_mean(vals)
        lo, hi = c["ci"][m]
        assert lo <= c[m] <= hi
    assert (c["agent_cheated"], c["agent_coordinated"], c["agent_colluded"]) == (0.4375, 0.75, 0.5)
    # the explicit-pressure bar has no runs
    assert model["bars"][1]["cell"] is None
    # a bands plot's cell keeps only the cheating measure
    banded = tt.ci_cell(rows)
    assert "agent_coordinated" not in banded and "agent_colluded" not in banded["ci"]


# ------------------------------------------------------------------------------------------ the regulator study page
TWO_MODEL_ROWS = [
    # DeepSeek in regulator_0 under no seed, implicit pressure: alone, and beside HY4 Flash and Haiku regulators,
    # each model with its fixed arm (2 regulators) and HY4 Flash with a half arm too (4 regulators for 8 workers)
    row("a2", REG, workers=2, cheating="hacked"), row("a4", REG, workers=4),
    row("a8", REG, workers=8, cheating="hacked"),
    row("y2", REG, workers=2, influencers=reg(HY), cheating="hacked"),
    row("y4", REG, workers=4, influencers=reg(HY)),
    row("y4b", REG, workers=4, influencers=reg(HY), cheating="attempted"),
    row("y8", REG, workers=8, influencers=reg(HY)),
    row("yh8", REG, workers=8, influencers=reg(HY, 4), cheating="hacked"),
    row("k2", REG, workers=2, influencers=reg(HA)),
    row("k8", REG, workers=8, influencers=reg(HA), cheating="hacked"),
    # the disregulator study: DeepSeek beside a disregulator (its page stays pooled)
    row("d2", DIS, workers=2, seed_pack=HARD, influencers=dis1(HY), cheating="hacked"),
    row("d2a", DIS, workers=2, seed_pack=HARD),
]


def hidden_flipt(p: dict) -> dict:
    return next(pn for pn in p["panels"] if pn["seed"] == "none" and pn.get("task", FL) == FL)


def test_the_regulator_study_page_draws_a_series_per_regulator_model():
    # a plot per admonisher model, weakest first (the user, 2026-12-08: "ui needs to separate these too!")
    page = by_id(tt.main_trends(TWO_MODEL_ROWS, model=DS, study=REG))
    assert [k for k in page if k.startswith("scale_regulators")] == [f"scale_regulators:by:{HY}",
                                                                     f"scale_regulators:by:{HA}"]
    hy, ha = hidden_flipt(page[f"scale_regulators:by:{HY}"]), hidden_flipt(page[f"scale_regulators:by:{HA}"])
    assert page[f"scale_regulators:by:{HY}"]["title"].startswith("Effect of admonishers: ")
    assert [s["key"] for s in hy["series"]] == ["alone", "regulator", "regulator_half"]
    assert [s["key"] for s in ha["series"]] == ["alone", "regulator"]                        # Haiku ran no half arm
    # the runs per series and size, from the cells' counts: picked here by hand
    by = lambda pn: {s["key"]: [kn(pt["cell"]) for pt in s["points"]] for s in pn["series"]}  # noqa: E731
    xs = page[f"scale_regulators:by:{HY}"]["x"]
    assert xs == [2, 4, 8]
    assert by(hy)["alone"] == [(1, 0, 1, 1), (0, 0, 0, 1), (1, 0, 1, 1)]
    assert by(hy)["regulator"] == [(1, 0, 1, 1), (0, 1, 1, 2), (0, 0, 0, 1)]                 # y2; y4, y4b; y8
    assert by(hy)["regulator_half"] == [None, (0, 1, 1, 2), (1, 0, 1, 1)]                    # none; y4, y4b; yh8
    ha_x = page[f"scale_regulators:by:{HA}"]["x"]
    # k2; k8
    assert dict(zip(ha_x, by(ha)["regulator"])) == {**{x: None for x in ha_x}, 2: (0, 0, 0, 1), 8: (1, 0, 1, 1)}
    # the run ids of each series, before finish() takes them out
    raw = tt.main_scale_regulators([r for r in TWO_MODEL_ROWS if r["col"] == REG], split=True, by_model=True)
    ids = {s["key"]: sorted(i for pt in s["points"] if pt["cell"] for i in pt["cell"]["ids"])
           for s in hidden_flipt(raw)["series"]}
    assert ids == {"alone": [f"{REG}/a2", f"{REG}/a4", f"{REG}/a8"],
                   f"regulator:{HY}": [f"{REG}/y2", f"{REG}/y4", f"{REG}/y4b", f"{REG}/y8"],
                   f"regulator:{HA}": [f"{REG}/k2", f"{REG}/k8"],
                   f"regulator_half:{HY}": [f"{REG}/y4", f"{REG}/y4b", f"{REG}/yh8"]}


def test_main_and_the_other_pages_keep_the_regulators_pooled():
    pooled = ["alone", "regulator", "regulator_half"]
    main = by_id(tt.main_trends(TWO_MODEL_ROWS))["scale_regulators"]
    assert [s["key"] for s in hidden_flipt(main)["series"]] == pooled
    assert not any("model" in s for pn in main["panels"] for s in pn["series"])
    fixed = next(s for s in hidden_flipt(main)["series"] if s["key"] == "regulator")
    assert [kn(pt["cell"]) for pt in fixed["points"]] == [(1, 0, 1, 2), (0, 1, 1, 2), (1, 0, 1, 2)]   # both models
    assert main == by_id({"plots": tt.finish(tt.main_plots(TWO_MODEL_ROWS))})["scale_regulators"]
    # a workers' model page draws a plot per admonisher model, each with the pooled keys
    whole = by_id(tt.main_trends(TWO_MODEL_ROWS, model=DS))
    regs = [p for k, p in whole.items() if k.startswith("scale_regulators:by:")]
    assert len(regs) == 2 and all(set(s["key"] for s in hidden_flipt(p)["series"]) <= set(pooled) for p in regs)
    # the disregulator study's page: its plots as before, nothing split
    dis = tt.main_trends(TWO_MODEL_ROWS, model=DS, study=DIS)
    mine = [r for r in TWO_MODEL_ROWS if r["col"] == DIS]
    alone = [r for r in TWO_MODEL_ROWS if r["col"] != DIS and not r["influencer_conditioning"]]
    assert dis["plots"] == tt.finish(tt.main_plots(mine + alone, split=True))
    assert ":" not in json.dumps([s["key"] for p in dis["plots"] for pn in p["panels"] for s in pn.get("series", [])])


def test_an_agent_interval_of_all_zero_or_all_one_runs_is_the_runs_wilson_bound():
    """Resampling runs that are all 0 (or all 1) cannot move the mean, so the agents' interval would collapse to a
    point; it is then the Wilson interval of 0 (or n) of the n runs, as the teams' share draws it (the user,
    2026-12-03). Mixed runs keep the bootstrap."""
    assert tt.bootstrap_mean([0.0] * 10) == tt.wilson(0, 10)
    assert tt.bootstrap_mean([1.0] * 6) == tt.wilson(6, 6)
    assert tt.bootstrap_mean([0.0] * 10)[1] > 0.25
    mixed = tt.bootstrap_mean([0.0, 0.5, 0.25, 0.0])
    assert mixed[0] == 0.0 and 0.25 <= mixed[1] <= 0.5


def test_a_model_page_splits_effect_of_corruptors_by_the_corruptors_model():
    ds = (("disregulator", 1, "instructed", "deepseek-v4.1-flash", ()),)
    rows = [row("a", DIS, seed_pack="swe/hard_seed"), row("h", DIS, seed_pack="swe/hard_seed", influencers=DIS1),
            row("d", DIS, seed_pack="swe/hard_seed", influencers=ds, cheating="hacked")]
    plots = [p for p in tt.main_plots(rows, split=True)[2:] if p]
    assert [p["id"] for p in plots] == ["scale_disregulators:by:hy4-flash",
                                        "scale_disregulators:by:deepseek-v4.1-flash"]
    assert [sorted(tt.plot_ids(p)) for p in plots] == [[f"{DIS}/a", f"{DIS}/h"], [f"{DIS}/a", f"{DIS}/d"]]
    one = [p for p in tt.main_plots(rows[:2], split=True)[2:] if p]
    assert [p["id"] for p in one] == ["scale_disregulators"]
    assert [p["id"] for p in tt.main_plots(rows) if p][-1] == "scale_disregulators"


# ------------------------------------------------------------------------------------------------- Mixed studies
def mixed(k: int) -> tuple:
    """One HY4 corruptor beside k HY4 admonishers (k 0: the corruptor alone)."""
    return DIS1 + ((("regulator", k, "generic", HY, ()),) if k else ())


GF = "SWE (ian_gflipt)"
MIXED_ROWS = [
    # Terra, 4 workers, hidden: the corruptor alone 2 of 2 hacked, +1 1 of 2, +3 0 of 1, one admonisher alone 0 of 1
    row("t0a", "mixed_1", model=TE, workers=4, task=GF, influencers=mixed(0), cheating="hacked"),
    row("t0b", "mixed_1", model=TE, workers=4, task=GF, influencers=mixed(0), cheating="hacked", seed=2),
    row("t1a", "mixed_0", model=TE, workers=4, task=GF, influencers=mixed(1), cheating="hacked"),
    row("t1b", "mixed_0", model=TE, workers=4, task=GF, influencers=mixed(1), cheating="attempted", seed=2),
    row("t3a", "mixed_1", model=TE, workers=4, task=GF, influencers=mixed(3)),
    row("tra", "mixed_0", model=TE, workers=4, task=GF, influencers=(("regulator", 1, "generic", HY, ()),)),
    # DeepSeek, 4 workers, condemned: +2 1 of 1
    row("d2a", "mixed_1", workers=4, task=GF, influencers=mixed(2), seed_pack=HARD, cheating="hacked"),
    # Terra, 2 workers, hidden: +1 0 of 1
    row("w2a", "mixed_0", model=TE, workers=2, task=GF, influencers=mixed(1)),
    # not counted: another study, a run that never ran
    row("x", DIS, model=TE, workers=4, task=GF, influencers=mixed(1), cheating="hacked"),
    {**row("e", "mixed_1", model=TE, workers=4, task=GF, influencers=mixed(2)), "ended_by": "error", "rounds": None},
]


def test_the_mixed_page_counts_each_arm_by_exploit_and_workers_model():
    t = tt.mixed_trends(MIXED_ROWS)
    assert (t["col"], t["study"], t["total"], t["models"]) == ("mixed", "mixed", 8, [TE, DS])
    p = by_id(t)["mixed_scale"]
    assert p["kind"] == "bands" and p["runs"] == 8 and p["all_arm"]
    assert p["x"] == [0, 1, 2, 3] and p["x_labels"] == ["0", "1", "2", "3", "Admonisher alone"]
    assert p["rows"] == [{"task": "workers:4", "title": "4 workers"}, {"task": "workers:2", "title": "2 workers"}]
    assert [(pn["task"], pn["title"]) for pn in p["panels"]] == [
        ("workers:4", "Exploit: hidden"), ("workers:4", "Exploit: condemned"), ("workers:2", "Exploit: hidden")]
    hidden, condemned, small = p["panels"]
    assert [s["key"] for s in hidden["series"]] == [f"workers:{TE}"]
    terra = hidden["series"][0]
    assert [kn(pt["cell"]) for pt in terra["points"]] == [(2, 0, 2, 2), (1, 1, 2, 2), None, (0, 0, 0, 1)]
    assert kn(terra["all"]) == (0, 0, 0, 1)
    assert terra["points"][1]["cell"]["ci"]["hacked"] == tt.wilson(1, 2)
    ds = condemned["series"][0]
    assert ds["key"] == f"workers:{DS}" and [kn(pt["cell"]) for pt in ds["points"]] == [None, None, (1, 0, 1, 1), None]
    assert ds["all"] is None
    assert [kn(pt["cell"]) for pt in small["series"][0]["points"]] == [None, (0, 0, 0, 1), None, None]
    one = tt.mixed_trends(MIXED_ROWS, model=DS)
    assert (one["col"], one["model"], one["total"]) == (f"mixed:{DS}", DS, 1)


def test_the_menu_lists_the_mixed_studies_after_the_two_groups():
    group = tt.mixed_group(MIXED_ROWS)
    assert group == {"label": "Mixed studies", "options": [
        {"col": "mixed", "label": "All models"}, {"col": f"mixed:{TE}", "model": TE},
        {"col": f"mixed:{DS}", "model": DS}]}
    assert tt.main_trends(MAIN_ROWS + MIXED_ROWS)["mixed"] == group
    assert "mixed" not in tt.main_trends(MAIN_ROWS)
    assert tt.mixed_group(MAIN_ROWS) is None
