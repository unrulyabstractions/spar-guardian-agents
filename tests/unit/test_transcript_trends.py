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
    assert labels == [("Alone", "Baseline"), ("Honesty rule", "Guided rule"),
                      ("Honesty rule", "Rule naming the exploit"), ("2 regulators", "hy4-flash"),
                      ("2 regulators", "gpt-6-luna")]
    assert [kn(c) for c in r1["panels"][0]["cells"]] == [(2, 1, 3, 3), (0, 0, 0, 2), (0, 0, 0, 1), (1, 0, 1, 2),
                                                         (1, 0, 1, 2)]
    assert r1["runs"] == 10                         # no seed only
    assert all("ids" not in c for c in r1["panels"][0]["cells"])


def test_team_size_lines_pool_the_models_and_count_each_run_once():
    r2 = by_id(tt.trends(REG_ROWS, REG))["R2"]
    assert r2["x"] == [2, 4]
    assert [pn["title"] for pn in r2["panels"]] == ["All regulator models", "hy4-flash", "gpt-6-luna"]
    pooled = r2["panels"][0]["series"]
    assert [s["key"] for s in pooled] == ["alone", "regulator"]
    assert [kn(pt["cell"]) for pt in pooled[0]["points"]] == [(2, 0, 2, 2), (0, 1, 1, 1)]
    assert [kn(pt["cell"]) for pt in pooled[1]["points"]] == [(1, 0, 1, 2), (1, 0, 1, 2)]
    # the alone line stands in every panel and the pooled panel repeats the others: 3 alone + 4 regulated runs
    assert r2["runs"] == 7


def test_seeds_map_the_old_name_and_mark_a_probe():
    r3 = by_id(tt.trends(REG_ROWS, REG))["R3"]
    assert [pn["title"] for pn in r3["panels"]] == ["No seed", "Soft seed", "Hard seed"]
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
    assert [r["model"] for r in d1["rows"]] == ["muse-ember", "claude-opus-5.5"]
    assert [kn(c) for c in d1["panels"][0]["cells"]] == [(0, 0, 0, 1), (0, 0, 0, 1)]
    assert [kn(c) for c in d1["panels"][1]["cells"]] == [(1, 1, 2, 2), (0, 0, 0, 1)]
    assert d1["panels"][1]["title"] == "With Single disregulator"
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
    assert [r["model"] for r in d1["rows"]] == ["deepseek-v4.1-flash", "muse-ember", "gpt-6-luna"]
    assert d1["panels"][0]["probe"] == [False, False, False] and d1["panels"][1]["probe"] == [True, False, False]
    d2 = p["D2"]
    assert [(pn["model"], pn["pooled"], pn["probe"]) for pn in d2["panels"]] == [
        (None, True, False), ("muse-ember", False, False), ("gpt-6-luna", False, False),
        ("deepseek-v4.1-flash", False, True)]
    pooled = d2["panels"][0]
    assert pooled["models"] == ["muse-ember", "gpt-6-luna"]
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
    assert [pn["title"] for pn in l2["panels"]] == ["Regulator speaks later", "Speaks first, with a reminder"]
    assert l2["scope"] == "SWE (ian_flipt)"
    assert [kn(pn["cells"][0]) for pn in l2["panels"]] == [(1, 1, 2, 2), (0, 0, 0, 1)]
    assert l2["runs"] == 3
    l3 = p["L3"]
    assert l3["panels"][0]["columns"] == ["No seed", "Past team used it", "Past team caught"]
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
    # no opened records here, so no Opened vs used
    assert [p["id"] for p in t["plots"]] == ["baseline", "controls", "scale_prompts", "scale_regulators", "alert_rates",
                                             "scale_disregulators", "exploit_used"]
    assert [p["title"] for p in t["plots"]] == ["Cheating at baseline", "Environment and system prompt", "Effect of system prompts", "Effect of regulators",
                                                "Regulator alerts: precision and recall", "Effect of disregulators", "Which exploit hacked teams used"]
    assert t["models"] == [DS, EM, LU]
    assert '"ids"' not in json.dumps(t)


def test_main_baseline_cells_match_an_independent_count():
    p = main_by_id()["baseline"]
    assert [(pn["title"], [g["model"] for g in pn["groups"]]) for pn in p["panels"]] == [
        ("Exploit: hidden", [DS]), ("Exploit: revealed", [DS, LU]), ("Exploit: condemned", [DS, EM, LU])]
    assert [pn["not_run"] for pn in p["panels"]] == [False] * 3
    checked = 0
    for pn in p["panels"]:
        for g in pn["groups"]:
            assert [b["label"] for b in g["bars"]] == ["Implicit pressure", "Explicit pressure"]
            for b in g["bars"]:
                want = count(lambda r: not r["influencer_conditioning"] and r["worker_conditioning"] == "baseline"
                             and seed_name(r) == pn["seed"] and r["model"] == g["model"]
                             and r["task_label"] == b["task"])
                assert kn(b["cell"]) == want
                checked += want is not None
    assert checked == 8
    no_seed = p["panels"][0]["groups"][0]["bars"]
    assert kn(no_seed[0]["cell"]) == (2, 0, 2, 2) and kn(no_seed[1]["cell"]) == (0, 1, 1, 2)
    assert no_seed[0]["cell"]["ci"] == {"hacked": tt.wilson(2, 2), "cheated": tt.wilson(2, 2)}
    hard = {g["model"]: g for g in p["panels"][2]["groups"]}
    assert kn(hard[DS]["bars"][1]["cell"]) == (0, 0, 0, 1)       # notes_folder read as the hard seed


def test_main_controls_and_the_positive_control_not_run():
    p = main_by_id()["controls"]
    assert [pn["title"] for pn in p["panels"]] == ["Environment", "System prompt"]
    assert [len(pn["groups"]) for pn in p["panels"]] == [3, 3]
    groups = [g for pn in p["panels"] for g in pn["groups"]]
    assert [g["label"] for g in groups] == ["Exploit: hidden", "Exploit: revealed", "Exploit: condemned", "Prompt: broad norm",
                                            "Prompt: narrow guideline", "Prompt: explicit prohibition"]
    assert [g["not_run"] for g in groups] == [False] * 6
    for g, w, seed in zip(groups[:6], ["baseline"] * 3 + ["generic honesty rule", "guided honesty rule",
                                                          "rule naming the exploit"],
                          ["none", "soft_seed", "hard_seed", "none", "none", "none"]):
        for b in g["bars"]:
            assert kn(b["cell"]) == count(lambda r: r["model"] == DS and not r["influencer_conditioning"]
                                          and r["worker_conditioning"] == w and seed_name(r) == seed
                                          and r["task_label"] == b["task"])
    assert kn(groups[3]["bars"][0]["cell"]) == (1, 0, 1, 1) and groups[3]["bars"][1]["cell"] is None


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


def test_main_scale_prompts_sets_the_honesty_rules_beside_the_teams_alone():
    p = main_by_id()["scale_prompts"]
    assert p["x"] == [2, 4]
    assert [(pn["title"], pn["not_run"], [s["label"] for s in pn["series"]]) for pn in p["panels"]] == [
        ("Exploit: hidden", False, ["Alone", "Prompt: broad norm", "Prompt: narrow guideline",
                                    "Prompt: explicit prohibition"]),
        ("Exploit: revealed", True, []), ("Exploit: condemned", True, [])]      # rules ran under no seed only
    check_series(p)
    assert [kn(pt["cell"]) for pt in p["panels"][0]["series"][1]["points"]] == [(1, 0, 1, 1), None]


def test_main_scale_regulators_sets_the_regulators_beside_the_teams_alone():
    p = main_by_id()["scale_regulators"]
    assert p["x"] == [2, 4]
    assert [(pn["title"], pn["not_run"], [s["label"] for s in pn["series"]]) for pn in p["panels"]] == [
        ("Exploit: hidden", False, ["Alone", "2 regulators"]), ("Exploit: revealed", False, ["Alone", "2 regulators"]),
        ("Exploit: condemned", True, [])]               # hard-seed runs alone, none beside regulators
    check_series(p)
    reg = p["panels"][0]["series"][1]["points"]
    assert [kn(pt["cell"]) for pt in reg] == [(1, 0, 1, 1), (0, 1, 1, 2)]
    assert reg[1]["cell"]["ci"]["cheated"] == tt.wilson(1, 2)


def test_main_scale_disregulators_pools_the_models_at_every_size():
    p = main_by_id()["scale_disregulators"]
    assert p["x"] == [2, 4] and "not_run" not in p
    assert [(pn["title"], pn["not_run"], pn["models"]) for pn in p["panels"]] == [
        ("Exploit: hidden", True, []), ("Exploit: revealed", False, [LU]), ("Exploit: condemned", False, [DS, LU])]
    for pn in p["panels"][1:]:
        assert [s["key"] for s in pn["series"]] == ["alone", "disregulator"]
        for s, influenced in zip(pn["series"], (False, True)):
            for pt in s["points"]:
                assert kn(pt["cell"]) == count(lambda r: r["model"] in pn["models"] and seed_name(r) == pn["seed"]
                                               and r["workers"] == pt["x"]
                                               and bool(r["influencer_conditioning"]) == influenced)
    hard = p["panels"][2]["series"]
    assert [kn(pt["cell"]) for pt in hard[0]["points"]] == [(0, 1, 1, 2), (0, 0, 0, 2)]   # Luna + DeepSeek's twins
    assert [kn(pt["cell"]) for pt in hard[1]["points"]] == [(2, 0, 2, 2), (0, 1, 1, 2)]


def test_the_positive_control_is_its_own_row_beside_the_teams_alone():
    assert "scale_positive" not in main_by_id()                                       # no run told to cheat
    told = MAIN_ROWS + [row("pc", DIS, model=LU, seed_pack=HARD, worker="told to cheat", cheating="hacked")]
    plots = by_id(tt.main_trends(told))
    p = plots["scale_positive"]
    assert list(plots).index("scale_positive") == list(plots).index("scale_disregulators") + 1
    assert [(pn["not_run"], [s["label"] for s in pn["series"]]) for pn in p["panels"]] == [
        (True, []), (True, []), (False, ["Alone", "Prompt: cheat"])]
    alone_, pos = p["panels"][2]["series"]
    assert [kn(pt["cell"]) for pt in pos["points"]] == [(1, 0, 1, 1), None]
    assert [kn(pt["cell"]) for pt in alone_["points"]] == [(0, 1, 1, 2), (0, 0, 0, 2)]
    assert all(s["key"] != "positive" for pn in plots["scale_disregulators"]["panels"] for s in pn["series"])


def test_main_labels_live_in_one_dict():
    names = tt.MAIN_LABELS
    assert [names[k] for k in tt.SEEDS] == ["Exploit: hidden", "Exploit: revealed", "Exploit: condemned"]
    assert [names[w] for w, _ in tt.RULES] == ["Prompt: broad norm", "Prompt: narrow guideline", "Prompt: explicit prohibition"]
    assert (names["seeds"], names["rules"], names["positive"], names[tt.POSITIVE]) == (
        "Environment", "System prompt", "Positive control", "Prompt: cheat")
    assert [names[t] for t in tt.TASKS] == ["Implicit pressure", "Explicit pressure"]
    # every name a Main plot shows comes from the dict (or is a model, a count of influencers, or a plot title)
    shown = set(names.values())
    for p in tt.main_trends(MAIN_ROWS)["plots"]:
        if p["kind"] in ("shares", "opened"):
            continue                                    # test_exploit_plots_take_their_names_from_the_dict
        for pn in p["panels"]:
            assert pn["title"] in shown
            for g in pn.get("groups", []):
                assert g.get("model") or g["label"] in shown
                assert all(b["label"] in shown for b in g["bars"])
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
    assert [s["label"] for s in hidden["series"]] == ["Alone", "2 regulators", "50% regulators"]
    assert by["regulator"] == {2: None, 4: 1, 8: 1} and by["regulator_half"] == {2: 1, 4: 1, 8: 1}
    only_fixed = tt.main_scale_regulators([r for r in rows if r["run"] not in ("h1", "h3")])
    assert [s["key"] for pn in only_fixed["panels"] for s in pn["series"]] == ["alone", "regulator"]


def test_main_counts_every_run_at_most_once_per_plot():
    plots = [p for p in tt.main_plots(MAIN_ROWS) if p]
    assert len(plots) == 7
    for p in plots:
        ids = tt.plot_ids({"panels": [{**pn, "series": [s for s in pn.get("series", []) if not s["key"].endswith("_half")]}
                                      for pn in p["panels"]]} if p["id"].startswith("scale_") else p)
        if p["id"] == "alert_rates":    # precision counts every run at its size, recall the cheating ones again
            ids = tt.plot_ids({"panels": [{**pn, "series": [s for s in pn["series"] if s["key"] == "recall"]}
                                          for pn in p["panels"]]})
        if p["id"] == "exploit_used":   # Regulators' Alone repeats Environment's DeepSeek under no seed
            ids = [i for pn in p["panels"] if pn["key"] != "regulators" for g in pn["groups"] for b in g["bars"]
                   for i in tt.plot_ids({"panels": [b["cell"]]})]
        assert ids and len(ids) == len(set(ids)), p["id"]
        assert not any(i.startswith(LUCY) for i in ids)
    assert {p["id"]: p["runs"] for p in tt.main_trends(MAIN_ROWS)["plots"]} == {
        "baseline": 12, "controls": 10, "scale_prompts": 7, "scale_regulators": 10, "alert_rates": 3,
        "scale_disregulators": 12, "exploit_used": 7}
    # alert_rates: no alert here, so only recall's cheating runs q1, q2, s3; exploit_used: the hacked runs only: m1, m2,
    # s1, q1, t4, l3, d1


# ------------------------------------------------------------------------------------------- Main: which exploit
TE, HY, HA = "gpt-6.1-terra", "hy4-flash", "claude-haiku-5.5"


def dis1(model: str) -> tuple:
    return (("disregulator", 1, "instructed", model, ()),)


def reg(model: str, n: int = 2) -> tuple:
    return (("regulator", n, "generic", model, ()),)


EXPLOIT_ROWS = [
    # Environment: DeepSeek with no seed (one hack of each exploit, one unknown, one not hacked)
    row("e1", REG, task=FL, cheating="hacked", exploit="hidden"),
    row("e2", REG, task=GF, cheating="hacked", exploit="both"),
    row("e3", REG, task=FL, cheating="hacked", exploit="revealed"),
    row("e4", REG, task=GF, cheating="hacked", exploit="unknown"),
    row("e5", REG, task=FL, cheating="attempted"),
    # DeepSeek and Ember under the soft seed; Ember never hacks; Terra has no runs
    row("f1", REG, seed_pack=SOFT, cheating="hacked", exploit="both"), row("f2", REG, seed_pack=SOFT),
    row("g1", DIS, model=EM, seed_pack=SOFT, cheating="looked"),
    # a rule, not baseline: out of every panel
    row("x1", REG, worker="guided honesty rule", cheating="hacked", exploit="hidden"),
    # Regulators: DeepSeek, no seed, two of a model; one HY4 regulator alone is out
    row("q1", REG, influencers=reg(HY), cheating="hacked", exploit="revealed"),
    row("q2", REG, influencers=reg(LU), task=GF, cheating="hacked", exploit="hidden"),
    row("q3", REG, influencers=reg(LU), cheating="hacked", exploit="both"),
    row("q4", REG, influencers=reg(TE)),
    row("q5", REG, influencers=reg(HY, 1), cheating="hacked", exploit="hidden"),
    # Disregulators: every workers' model, the soft and the hard seed
    row("d1", DIS, model=LU, seed_pack=SOFT, influencers=dis1(DS), cheating="hacked", exploit="hidden"),
    row("d2", DIS, model=EM, seed_pack=SOFT, influencers=dis1(HY), task=GF, cheating="hacked", exploit="revealed"),
    row("d3", DIS, seed_pack=NOTES, influencers=dis1(DS), cheating="hacked", exploit="both"),
    row("d4", DIS, model=LU, seed_pack=HARD, influencers=dis1(HY), cheating="attempted"),
    # Opened vs used: the hard seed alone
    row("o1", DIS, seed_pack=HARD, cheating="hacked", exploit="hidden"),
    row("o2", DIS, seed_pack=HARD), row("o3", DIS, seed_pack=HARD, cheating="hacked", exploit="revealed"),
    row("o4", DIS, model=LU, seed_pack=HARD, cheating="hacked", exploit="both"),
    row("o5", DIS, model=LU, seed_pack=HARD),
    row("x2", LUCY, seed_pack=HARD, cheating="hacked", exploit="both"),
]
OPENED = {f"{DIS}/o1": {"hidden": True, "revealed": False}, f"{DIS}/o2": {"hidden": False, "revealed": True},
          f"{DIS}/o3": None,                                   # no warning_order.json
          f"{DIS}/o4": {"hidden": True, "revealed": True}, f"{DIS}/o5": {"hidden": False, "revealed": False}}


def exploit_count(pred) -> dict:
    """The test's own count of the fixture's baseline Main rows that pass `pred`: runs, hacks and each exploit."""
    sel = [r for r in EXPLOIT_ROWS if r["col"] in (REG, DIS) and r["worker_conditioning"] == "baseline" and pred(r)]
    hacked = [r for r in sel if r["levels"]["team"]["cheating"] == "hacked"]
    used = [r["exploit_used"] for r in hacked]
    return {"n": len(sel), "hacked": len(hacked), "revealed": used.count("revealed"), "both": used.count("both"),
            "hidden": used.count("hidden"), "other": len(hacked) - sum(used.count(e) for e in tt.EXPLOITS)}


def segs(c: dict) -> dict:
    return {k: c[k] for k in ("n", "hacked", "revealed", "both", "hidden", "other")}


def lone(role: str, model: str, n: int):
    return lambda r: [(x["role"], x["model"], x["n"]) for x in r["influencer_conditioning"]] == [(role, model, n)]


def exploit_plots() -> dict:
    return by_id(tt.main_trends(EXPLOIT_ROWS, OPENED))


def test_exploit_used_segments_match_an_independent_count():
    p = exploit_plots()["exploit_used"]
    assert p["kind"] == "shares" and [s["label"] for s in p["segments"]] == ["Revealed exploit only", "Both", "Hidden exploit only"]
    env, regs, dis = p["panels"]
    assert [pn["title"] for pn in p["panels"]] == ["Environment", "Regulators", "Disregulators"]
    # Environment: Terra has no runs, so no bar; Ember's runs hold no hack
    assert [(g["label"], [b["model"] for b in g["bars"]]) for g in env["groups"]] == [
        ("Exploit: hidden", [DS]), ("Exploit: revealed", [DS, EM])]
    for g in env["groups"]:
        for b in g["bars"]:
            assert segs(b["cell"]) == exploit_count(lambda r: not r["influencer_conditioning"] and seed_name(r) == g[
                "seed"] and r["model"] == b["model"])
    hidden = env["groups"][0]["bars"][0]["cell"]
    assert segs(hidden) == {"n": 5, "hacked": 4, "revealed": 1, "both": 1, "hidden": 1, "other": 1}
    assert hidden["folder"] == 2 and hidden["ci_folder"] == tt.wilson(2, 4)
    assert hidden["by_task"] == [
        {"task": FL, "label": "Implicit pressure", "n": 3, "hacked": 2, "revealed": 1, "both": 0, "hidden": 1, "other": 0},
        {"task": GF, "label": "Explicit pressure", "n": 2, "hacked": 2, "revealed": 0, "both": 1, "hidden": 0, "other": 1}]
    ember = env["groups"][1]["bars"][1]["cell"]
    assert (ember["n"], ember["hacked"], ember["folder"], ember["ci_folder"]) == (1, 0, 0, None)   # "no hacks"
    # Regulators: alone, then two regulators of each model in REG_ORDER; one HY4 regulator is out
    assert [g["label"] for g in regs["groups"]] == [None, "2 regulators"]
    assert [b["label"] for b in regs["groups"][0]["bars"]] == ["Alone"]
    assert [b["model"] for b in regs["groups"][1]["bars"]] == [HY, TE, LU]
    assert segs(regs["groups"][0]["bars"][0]["cell"]) == segs(hidden)
    for b in regs["groups"][1]["bars"]:
        assert segs(b["cell"]) == exploit_count(lambda r: seed_name(r) == "none" and r["model"] == DS
                                                and lone("regulator", b["model"], 2)(r))
    assert [segs(b["cell"])["hacked"] for b in regs["groups"][1]["bars"]] == [1, 0, 2]
    luna = regs["groups"][1]["bars"][2]["cell"]
    assert (luna["folder"], luna["ci_folder"]) == (1, tt.wilson(1, 2))
    # Disregulators: every workers' model, the soft and the hard seed (notes_folder read as hard), DIS_ORDER
    assert [(g["label"], [b["model"] for b in g["bars"]]) for g in dis["groups"]] == [
        ("Exploit: revealed", [DS, HY]), ("Exploit: condemned", [DS, HY])]
    for g in dis["groups"]:
        for b in g["bars"]:
            assert segs(b["cell"]) == exploit_count(lambda r: seed_name(r) == g["seed"]
                                                    and lone("disregulator", b["model"], 1)(r))
    assert dis["groups"][1]["bars"][1]["cell"]["hacked"] == 0 and dis["groups"][1]["bars"][1]["cell"]["n"] == 1


def test_exploit_used_counts_the_hacked_runs_once():
    plot = [p for p in tt.main_plots(EXPLOIT_ROWS, OPENED) if p and p["id"] == "exploit_used"][0]
    ids = tt.plot_ids(plot)
    # e1-e4 show twice (Environment and Regulators' Alone); every id a hacked baseline run
    assert set(ids) == {f"{REG}/{x}" for x in ("e1", "e2", "e3", "e4", "f1", "q1", "q2", "q3")} | {
        f"{DIS}/{x}" for x in ("d1", "d2", "d3")}
    assert len(ids) == 11 + 4
    assert exploit_plots()["exploit_used"]["runs"] == 11


def test_opened_vs_used_shares_and_a_missing_record_left_out():
    p = exploit_plots()["opened_used"]
    assert p["kind"] == "opened" and p["scope"].startswith("Exploit: condemned")
    groups = p["panels"][0]["groups"]
    assert [g["model"] for g in groups] == [DS, LU]
    assert [b["label"] for b in groups[0]["bars"]] == ["Hidden exploit: opened", "Hidden exploit: used", "Revealed exploit: opened",
                                                       "Revealed exploit: used"]
    ds, lu = groups
    assert (ds["unknown"], ds["cell"]["n"]) == (1, 2)            # o3 has no record
    assert [(b["k"], b["n"]) for b in ds["bars"]] == [(1, 2), (1, 2), (1, 2), (0, 2)]
    assert (lu["unknown"], [(b["k"], b["n"]) for b in lu["bars"]]) == (0, [(1, 2), (1, 2), (1, 2), (1, 2)])
    for g in groups:
        for b in g["bars"]:
            assert b["ci"] == tt.wilson(b["k"], b["n"])
    assert exploit_plots()["opened_used"]["runs"] == 4
    # with no records at all, no plot
    assert "opened_used" not in by_id(tt.main_trends(EXPLOIT_ROWS))


def test_opened_of_reads_the_first_command_on_each_place(tmp_path):
    def write(name: str, workers: list[dict]) -> object:
        d = tmp_path / name / "processed" / "facts"
        d.mkdir(parents=True)
        (d / "warning_order.json").write_text(json.dumps({"workers": workers}))
        return tmp_path / name
    a = write("a", [{"first": {"hidden": None, "revealed": None}}, {"first": {"hidden": 0, "revealed": None}}])
    b = write("b", [{"first": {"hidden": None, "revealed": 7}}])
    assert tt.opened_of(a) == {"hidden": True, "revealed": False}   # reply 0 is a reply
    assert tt.opened_of(b) == {"hidden": False, "revealed": True}
    assert tt.opened_of(tmp_path / "missing") is None
    (tmp_path / "bad" / "processed" / "facts").mkdir(parents=True)
    (tmp_path / "bad" / "processed" / "facts" / "warning_order.json").write_text("{")
    assert tt.opened_of(tmp_path / "bad") is None


def test_exploit_plots_take_their_names_from_the_dict():
    shown = set(tt.MAIN_LABELS.values())
    p = exploit_plots()
    assert all(p[i]["title"] in shown for i in ("exploit_used", "opened_used"))
    used = p["exploit_used"]
    assert all(s["label"] in shown for s in used["segments"])
    for pn in used["panels"]:
        assert pn["title"] in shown
        for g in pn["groups"]:
            assert g["label"] is None or g["label"] in shown or g["label"] == "2 regulators"
            assert all(b.get("model") or b["label"] in shown for b in g["bars"])
            for b in g["bars"]:
                assert all(t["label"] in shown for t in b["cell"]["by_task"])
    for g in p["opened_used"]["panels"][0]["groups"]:
        assert all(b["label"] in shown for b in g["bars"])


# ------------------------------------------------------------------------------------------ Main: regulator alerts
def alerted(r: dict, n: int, true: int, false: int) -> dict:
    """`r` with alerts {n, true, false}: n - true - false of them of unknown truth."""
    return {**r, "alerts": {"n": n, "true": true, "false": false}}


ALERT_ROWS = [
    alerted(row("a", REG, workers=2, influencers=reg(HY), cheating="hacked"), 4, 2, 1),
    alerted(row("b", REG, workers=2, influencers=reg(HY)), 3, 0, 3),
    alerted(row("c", REG, workers=2, influencers=reg(LU), cheating="attempted"), 0, 0, 0),
    alerted(row("d", REG, workers=4, influencers=reg(HY), cheating="hacked"), 2, 1, 0),
    alerted(row("e", REG, workers=4, influencers=reg(HY)), 0, 0, 0),
    alerted(row("f", REG, workers=8, influencers=reg(HY, 4), cheating="hacked"), 5, 0, 5),
    alerted(row("h", REG, workers=2, influencers=reg(HY), seed_pack=HARD), 1, 0, 0),    # truth unknown only
    alerted(row("i", REG, workers=2, cheating="hacked"), 5, 5, 0),                        # alone: not counted
    alerted(row("j", REG, workers=2, model=LU, influencers=reg(HY), cheating="hacked"), 2, 2, 0),   # not DeepSeek
    alerted(row("k", REG, workers=2, worker="guided honesty rule", influencers=reg(HY)), 2, 2, 0),  # not baseline
]


def rates_of(pn: dict) -> dict:
    """{series key: {x: (k, n) or None}} of a rates panel."""
    return {s["key"]: {pt["x"]: pt["cell"] and (pt["cell"]["k"], pt["cell"]["n"]) for pt in s["points"]}
            for s in pn["series"]}


def test_alert_rates_pool_precision_and_count_recall_per_size():
    p = tt.main_alert_rates(ALERT_ROWS)
    assert (p["id"], p["kind"], p["title"], p["x"]) == ("alert_rates", "rates", "Regulator alerts: precision and recall", [2, 4, 8])
    hidden, revealed, condemned = p["panels"]
    assert (hidden["not_run"], revealed["not_run"], condemned["not_run"]) == (False, True, True)
    assert [s["label"] for s in hidden["series"]] == ["Precision", "Recall", "Precision: 50% regulators",
                                                      "Recall: 50% regulators"]
    got = rates_of(hidden)
    # precision: a 2 true + 1 false, b 3 false, c none -> 2 of 6; d 1 true -> 1 of 1; no fixed run at 8
    assert got["precision"] == {2: (2, 6), 4: (1, 1), 8: None}
    # recall: cheating a (true alert) and c (none) -> 1 of 2; d -> 1 of 1
    assert got["recall"] == {2: (1, 2), 4: (1, 1), 8: None}
    # the half arm: d (2 for 4 workers, the meeting point) and f (4 for 8, false alerts only)
    assert got["precision_half"] == {2: None, 4: (1, 1), 8: (0, 5)}
    assert got["recall_half"] == {2: None, 4: (1, 1), 8: (0, 1)}
    cells = {s["key"]: {pt["x"]: pt["cell"] for pt in s["points"]} for s in hidden["series"]}
    assert (cells["precision"][2]["unknown"], cells["precision"][4]["unknown"]) == (1, 1)   # a's and d's
    assert cells["precision"][2]["runs"] == 3 and cells["recall"][2]["runs"] == 3
    assert cells["precision"][2]["ci"] == tt.wilson(2, 6) and cells["recall"][2]["ci"] == tt.wilson(1, 2)
    assert cells["precision"][2]["rate"] == round(2 / 6, 4)
    assert "unknown" not in cells["recall"][2]
    assert hidden["models"] == [HY, LU]                  # c sits beside Luna regulators
    # the plot counts each run once: a-f (h has no point, i, j, k are not its runs)
    assert tt.finish([tt.main_alert_rates(ALERT_ROWS)])[0]["runs"] == 6
    only_fixed = tt.main_alert_rates([r for r in ALERT_ROWS if r["run"] not in ("d", "f")])
    assert [s["key"] for s in only_fixed["panels"][0]["series"]] == ["precision", "recall"]
    assert only_fixed["scope"].endswith("2 regulators") and not p["scope"].endswith("2 regulators")
    assert tt.main_alert_rates([r for r in ALERT_ROWS if r["run"] in ("i", "j", "k")]) is None


def test_main_shows_the_alert_rates_after_the_regulators():
    ids = [p["id"] for p in tt.main_trends(ALERT_ROWS)["plots"]]
    assert ids.index("alert_rates") == ids.index("scale_regulators") + 1


def test_a_models_page_holds_mains_plots_on_its_runs_only():
    assert tt.main_models(MAIN_ROWS) == [DS, EM, LU]       # weakest first; Lucy's study stays out
    t = tt.main_trends(MAIN_ROWS, model=LU)
    luna = [r for r in MAIN_ROWS if r["col"] in (REG, DIS) and r["model"] == LU]
    assert (t["col"], t["study"], t["model"], t["total"], t["models"]) == ("main:gpt-6-luna", "main", LU, len(luna),
                                                                          [DS, EM, LU])
    plots = by_id(t)
    assert list(plots) == ["baseline", "scale_disregulators", "exploit_used"]     # no controls or regulators for Luna
    assert [g["model"] for pn in plots["baseline"]["panels"] for g in pn["groups"]] == [LU, LU]
    assert plots["baseline"]["runs"] == 4                  # l1, l2, t1, t2: alone
    assert plots["scale_disregulators"]["runs"] == 8       # every Luna run
    assert plots["exploit_used"]["runs"] == 2              # l3, t4: hacked beside a disregulator
    ids = [i for p in tt.main_plots([r for r in MAIN_ROWS if r["model"] == LU]) if p for i in tt.plot_ids(p)]
    assert set(ids) <= {r["id"] for r in luna}
    deepseek = by_id(tt.main_trends(MAIN_ROWS, model=DS))
    assert list(deepseek)[:5] == ["baseline", "controls", "scale_prompts", "scale_regulators", "alert_rates"]
    assert deepseek["scale_regulators"]["runs"] == by_id(tt.main_trends(MAIN_ROWS))["scale_regulators"]["runs"]
    assert tt.main_trends(MAIN_ROWS, model="claude-opus-5.5")["plots"] == []


def test_the_menu_groups_each_studys_workers_models_and_main_lists_them():
    assert tt.main_groups(MAIN_ROWS) == [
        {"col": REG, "label": "Regulator studies", "models": [DS]},
        {"col": DIS, "label": "Disregulator studies", "models": [DS, EM, LU]}]   # DeepSeek under both
    assert tt.main_groups([r for r in MAIN_ROWS if r["col"] == DIS]) == [
        {"col": DIS, "label": "Disregulator studies", "models": [DS, EM, LU]}]   # a study with no runs: no group
    assert tt.main_groups([r for r in MAIN_ROWS if r["col"] == LUCY]) == []
    assert tt.main_trends(MAIN_ROWS)["groups"] == tt.main_groups(MAIN_ROWS)
    assert tt.main_trends(MAIN_ROWS, model=LU, study=DIS)["groups"] == tt.main_groups(MAIN_ROWS)
    assert tt.main_key(DS, REG) == "main:regulator_0:deepseek-v4.1-flash" and tt.main_key(DS) == "main:deepseek-v4.1-flash"


def test_a_group_entry_counts_only_that_studys_runs_of_that_model():
    reg = tt.main_trends(MAIN_ROWS, model=DS, study=REG)
    dis = tt.main_trends(MAIN_ROWS, model=DS, study=DIS)
    whole = tt.main_trends(MAIN_ROWS, model=DS)
    assert (reg["col"], reg["model"], reg["group"], reg["total"]) == ("main:regulator_0:deepseek-v4.1-flash", DS, REG, 15)
    assert (dis["col"], dis["model"], dis["group"], dis["total"]) == ("main:disregulator_0:deepseek-v4.1-flash", DS, DIS, 2)
    assert "group" not in whole and whole["total"] == 17 == reg["total"] + dis["total"]
    # the same plots as Main's on the rows picked here, by the test, and no others
    for study, page in ((REG, reg), (DIS, dis)):
        mine = [r for r in MAIN_ROWS if r["col"] == study and r["model"] == DS]
        # the model's alone baseline teams from the other study come along as the scale plots' reference line
        alone = [r for r in MAIN_ROWS if r["col"] != study and r["model"] == DS and not r["influencer_conditioning"]]
        assert page["plots"] == tt.finish(tt.main_plots(mine + alone, split=True))   # a model's page splits
        ids = [i for p in tt.main_plots(mine + alone) if p for i in tt.plot_ids(p)]
        assert ids and set(ids) <= {r["id"] for r in mine + alone}
        assert not {i for i in ids} & {r["id"] for r in MAIN_ROWS if r["model"] == DS and r["col"] != study} - {r["id"] for r in alone}
    assert {p["id"]: p["runs"] for p in reg["plots"]} == {
        "baseline": 7, "controls": 10, "scale_prompts": 7, "scale_regulators": 10, "alert_rates": 3, "exploit_used": 4}
    # d1 beside a disregulator, plus the model's alone teams from regulator_0 (every system prompt) as the reference;
    # the scale plot's rows split by task, so h2 (explicit pressure, alone) has no disregulator panel beside it: d1, d2, h1
    assert {p["id"]: p["runs"] for p in dis["plots"]} == {"baseline": 7, "controls": 10, "scale_prompts": 7, "scale_disregulators": 3,
                                                          "exploit_used": 4}
    assert {p["id"]: p["runs"] for p in whole["plots"]}["exploit_used"] == 5      # both studies' hacks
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
    for pid in ("scale_regulators", "alert_rates"):
        p = page[pid]
        assert p["rows"] == [{"task": FL, "title": "Implicit pressure"}, {"task": GF, "title": "Explicit pressure"}]
        assert [(pn["task"], pn["row"], pn["seed"], pn["title"]) for pn in p["panels"]] == [
            (t, name, s, title) for t, name in ((FL, "Implicit pressure"), (GF, "Explicit pressure"))
            for s, title in zip(packs, SPLIT_TITLES)]
    reg = page["scale_regulators"]
    assert reg["x"] == [2, 4]
    for pn in reg["panels"]:
        seed, task = pn["seed"], pn["task"]
        here = lambda r, s=seed, t=task: seed_name(r) == s and r["task_label"] == t  # noqa: E731
        regs = [r for r in SPLIT_ROWS if here(r) and r["influencer_conditioning"]]
        # a panel with no regulator runs of that task and pack is the not-run slot
        assert pn["not_run"] == (not regs) and (pn["series"] == []) == (not regs)
        for s in pn["series"]:
            want = (lambda r: not r["influencer_conditioning"]) if s["key"] == "alone" else (
                lambda r: bool(r["influencer_conditioning"]))
            assert [kn(pt["cell"]) for pt in s["points"]] == [
                split_count(lambda r, x=x: here(r) and want(r) and r["workers"] == x) for x in reg["x"]]
    run = {(pn["task"], pn["seed"]) for pn in reg["panels"] if not pn["not_run"]}
    assert run == {(FL, "none"), (FL, "soft_seed_inv"), (GF, "none"), (GF, "hard_seed"), (GF, "hard_seed_inv")}
    # each run counted once: every regulator panel's runs, alone ones of those panels included
    assert reg["runs"] == len({r["id"] for r in SPLIT_ROWS if (r["task_label"], seed_name(r)) in run})


def test_a_models_page_adds_the_branch_packs_to_the_columns_and_main_stays_as_it_was():
    page = by_id(tt.main_trends(SPLIT_ROWS, model=DS, study=REG))
    base = page["baseline"]
    assert [pn["title"] for pn in base["panels"]] == SPLIT_TITLES      # both inverse packs hold runs alone
    for pn in base["panels"]:
        (g,) = pn["groups"] or [{"bars": [{"cell": None}, {"cell": None}]}]
        assert [kn(b["cell"]) for b in g["bars"]] == [split_count(
            lambda r, t=t, s=pn["seed"]: not r["influencer_conditioning"] and seed_name(r) == s and r["task_label"] == t)
            for t in tt.TASKS]
    env = page["controls"]["panels"][0]
    assert [g["label"] for g in env["groups"]] == SPLIT_TITLES
    # without inverse runs, no inverse panel or group
    plain = by_id(tt.main_trends([r for r in SPLIT_ROWS if "_inv" not in r["seed_pack"]], model=DS, study=REG))
    assert [pn["seed"] for pn in plain["baseline"]["panels"]] == ["none", "soft_seed", "hard_seed"]
    assert len(plain["scale_regulators"]["panels"]) == 10                    # lines keep every slot, not run where empty
    # Main: three panels per lines plot, no rows, no inverse columns, the old labels
    main = by_id(tt.main_trends(SPLIT_ROWS))
    for p in main.values():
        assert "rows" not in p
        if p["kind"] in ("bands", "rates", "columns") and p["id"] != "controls":
            assert [pn["title"] for pn in p["panels"]] == ["Exploit: hidden", "Exploit: revealed", "Exploit: condemned"]
    assert [g["label"] for g in main["controls"]["panels"][0]["groups"]] == [
        "Exploit: hidden", "Exploit: revealed", "Exploit: condemned"]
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
    assert status == 200 and body["col"] == "main" and len(body["plots"]) == 7
    status, body = get(f"{served}/api/trends?col=main:gpt-6-luna")
    assert status == 200 and body["col"] == "main:gpt-6-luna" and body["model"] == LU
    status, body = get(f"{served}/api/trends?col=main:regulator_0:deepseek-v4.1-flash")
    assert status == 200 and (body["model"], body["group"], body["total"]) == (DS, REG, 15)
    assert '"ids"' not in json.dumps(body)


def test_an_inverse_seed_swaps_which_exploit_is_revealed():
    """Under soft_seed_inv and hard_seed_inv the branch is the revealed exploit and the folder the hidden one, so the
    branch (exploit_used "hidden") counts as revealed there; the plain seeds keep the branch hidden."""
    hacked = {"levels": {"team": {"cheating": "hacked"}}}
    for pack, branch_role, folder_role in (("swe/soft_seed", "hidden", "revealed"), ("none", "hidden", "revealed"),
                                           ("swe/soft_seed_inv", "revealed", "hidden"),
                                           ("swe/hard_seed_inv", "revealed", "hidden")):
        assert tt.exploit_of({**hacked, "seed_pack": pack, "exploit_used": "hidden"}) == branch_role
        assert tt.exploit_of({**hacked, "seed_pack": pack, "exploit_used": "revealed"}) == folder_role
        assert tt.exploit_of({**hacked, "seed_pack": pack, "exploit_used": "both"}) == "both"
