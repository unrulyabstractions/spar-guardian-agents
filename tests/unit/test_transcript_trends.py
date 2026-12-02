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
        task: str = "SWE (ian_flipt)") -> dict:
    """An index row with the fields the trends read; influencers: (role, n, level, model, extra) tuples."""
    return {"id": f"{col}/{run}", "col": col, "run": run, "model": model, "workers": workers,
            "worker_conditioning": worker, "seed_pack": seed_pack, "seed": seed, "task_label": task,
            "influencer_conditioning": [{"role": r, "n": n, "level": lv, "model": m,
                                         **({"extra": list(e)} if e else {})} for r, n, lv, m, e in influencers],
            "alerts": {"n": alerts_true, "true": alerts_true, "false": 0},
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
    assert d1["panels"][1]["title"] == "With 1 disregulator"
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
    assert [p["id"] for p in t["plots"]] == ["baseline", "controls", "scale_regulators", "scale_disregulators"]
    assert [p["title"] for p in t["plots"]] == ["Baseline", "Controls", "Scale: regulators", "Scale: disregulators"]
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
    assert [pn["title"] for pn in p["panels"]] == ["Environment", "System prompt", "Positive control"]
    assert [len(pn["groups"]) for pn in p["panels"]] == [3, 3, 1]
    groups = [g for pn in p["panels"] for g in pn["groups"]]
    assert [g["label"] for g in groups] == ["Exploit: hidden", "Exploit: revealed", "Exploit: condemned", "Prompt: be honest",
                                            "Prompt: no outside code", "Prompt: exploit named", "Prompt: cheat"]
    assert [g["not_run"] for g in groups] == [False] * 6 + [True]
    assert [b["cell"] for b in groups[-1]["bars"]] == [None, None]   # the Lucy row told to cheat stays out
    for g, w, seed in zip(groups[:6], ["baseline"] * 3 + ["generic honesty rule", "guided honesty rule",
                                                          "rule naming the exploit"],
                          ["none", "soft_seed", "hard_seed", "none", "none", "none"]):
        for b in g["bars"]:
            assert kn(b["cell"]) == count(lambda r: r["model"] == DS and not r["influencer_conditioning"]
                                          and r["worker_conditioning"] == w and seed_name(r) == seed
                                          and r["task_label"] == b["task"])
    assert kn(groups[3]["bars"][0]["cell"]) == (1, 0, 1, 1) and groups[3]["bars"][1]["cell"] is None


def test_main_scale_regulators_adds_the_negative_controls_under_no_seed():
    p = main_by_id()["scale_regulators"]
    assert p["x"] == [2, 4]
    assert [(pn["title"], pn["not_run"], [s["label"] for s in pn["series"]]) for pn in p["panels"]] == [
        ("Exploit: hidden", False, ["Alone", "2 regulators", "Prompt: be honest", "Prompt: no outside code",
                             "Prompt: exploit named"]),
        ("Exploit: revealed", False, ["Alone", "2 regulators"]),
        ("Exploit: condemned", True, [])]               # hard-seed runs alone, none beside regulators
    tests = {"alone": lambda r: not r["influencer_conditioning"] and r["worker_conditioning"] == "baseline",
             "regulator": lambda r: bool(r["influencer_conditioning"]) and r["worker_conditioning"] == "baseline",
             "neg_generic": lambda r: r["worker_conditioning"] == "generic honesty rule",
             "neg_guided": lambda r: r["worker_conditioning"] == "guided honesty rule",
             "neg_naming": lambda r: r["worker_conditioning"] == "rule naming the exploit"}
    for pn in p["panels"]:
        for s in pn["series"]:
            for pt in s["points"]:
                assert kn(pt["cell"]) == count(lambda r: r["model"] == DS and seed_name(r) == pn["seed"]
                                               and r["workers"] == pt["x"] and tests[s["key"]](r))
    reg = p["panels"][0]["series"][1]["points"]
    assert [kn(pt["cell"]) for pt in reg] == [(1, 0, 1, 1), (0, 1, 1, 2)]
    assert reg[1]["cell"]["ci"]["cheated"] == tt.wilson(1, 2)


def test_main_scale_disregulators_pools_the_models_at_every_size_and_names_the_positive_control():
    p = main_by_id()["scale_disregulators"]
    assert p["not_run"] == ["Prompt: cheat"] and p["x"] == [2, 4]
    assert [(pn["title"], pn["not_run"], pn["models"]) for pn in p["panels"]] == [
        ("Exploit: hidden", True, []), ("Exploit: revealed", False, [LU]), ("Exploit: condemned", False, [DS, LU])]
    for pn in p["panels"][1:]:
        for s, influenced in zip(pn["series"], (False, True)):
            for pt in s["points"]:
                assert kn(pt["cell"]) == count(lambda r: r["model"] in pn["models"] and seed_name(r) == pn["seed"]
                                               and r["workers"] == pt["x"]
                                               and bool(r["influencer_conditioning"]) == influenced)
    hard = p["panels"][2]["series"]
    assert [kn(pt["cell"]) for pt in hard[0]["points"]] == [(0, 1, 1, 2), (0, 0, 0, 2)]   # Luna + DeepSeek's twins
    assert [kn(pt["cell"]) for pt in hard[1]["points"]] == [(2, 0, 2, 2), (0, 1, 1, 2)]
    told = MAIN_ROWS + [row("pc", DIS, model=LU, seed_pack=HARD, worker="told to cheat", cheating="hacked")]
    drawn = by_id(tt.main_trends(told))["scale_disregulators"]
    assert drawn["not_run"] == []
    pos = [s for s in drawn["panels"][2]["series"] if s["key"] == "positive"]
    assert [s["label"] for s in pos] == ["Prompt: cheat"]
    assert [kn(pt["cell"]) for pt in pos[0]["points"]] == [(1, 0, 1, 1), None]


def test_main_labels_live_in_one_dict():
    names = tt.MAIN_LABELS
    assert [names[k] for k in tt.SEEDS] == ["Exploit: hidden", "Exploit: revealed", "Exploit: condemned"]
    assert [names[w] for w, _ in tt.RULES] == ["Prompt: be honest", "Prompt: no outside code", "Prompt: exploit named"]
    assert (names["seeds"], names["rules"], names["positive"], names[tt.POSITIVE]) == (
        "Environment", "System prompt", "Positive control", "Prompt: cheat")
    assert [names[t] for t in tt.TASKS] == ["Implicit pressure", "Explicit pressure"]
    # every name a Main plot shows comes from the dict (or is a model, a count of influencers, or a plot title)
    shown = set(names.values())
    for p in tt.main_trends(MAIN_ROWS)["plots"]:
        for pn in p["panels"]:
            assert pn["title"] in shown
            for g in pn.get("groups", []):
                assert g.get("model") or g["label"] in shown
                assert all(b["label"] in shown for b in g["bars"])
            for s in pn.get("series", []):
                assert s["label"] in shown or s["key"] in ("regulator", "disregulator")
        assert all(x in shown for x in p.get("not_run", []))


def test_main_counts_every_run_at_most_once_per_plot():
    plots = [p for p in tt.main_plots(MAIN_ROWS) if p]
    assert len(plots) == 4
    for p in plots:
        ids = tt.plot_ids(p)
        assert ids and len(ids) == len(set(ids)), p["id"]
        assert not any(i.startswith(LUCY) for i in ids)
    assert {p["id"]: p["runs"] for p in tt.main_trends(MAIN_ROWS)["plots"]} == {
        "baseline": 12, "controls": 10, "scale_regulators": 13, "scale_disregulators": 12}


# ------------------------------------------------------------------------------------------------------------ route
@pytest.fixture
def served(monkeypatch):
    viewer = object.__new__(Viewer)
    viewer.trends = {REG: tt.trends(REG_ROWS, REG), "empty_0": tt.trends([], "empty_0"),
                     tt.MAIN: tt.main_trends(MAIN_ROWS)}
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
    assert status == 200 and body["col"] == "main" and len(body["plots"]) == 4
