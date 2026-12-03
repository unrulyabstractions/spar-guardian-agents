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
    assert [p["id"] for p in t["plots"]] == ["effects", "baseline", "prompts", "scale_regulators",
                                             "scale_disregulators", "alert_auc", "exploit_place", "exploit_role"]
    assert [p["title"] for p in t["plots"]] == [
        "Effect size", "Cheating at baseline", "Effect of system prompts",
        "Effect of regulators", "Effect of disregulators", "Regulator alerts: AUC",
        "Which exploit hacked teams used: by place", "Which exploit hacked teams used: by role"]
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


PROMPT_ROWS = MAIN_ROWS + [
    # the positive control: Luna and Ember under the hard seed, DeepSeek under no seed; one beside a disregulator (out)
    row("pc1", DIS, model=LU, seed_pack=HARD, worker="told to cheat", cheating="hacked"),
    row("pc2", DIS, model=LU, seed_pack=HARD, worker="told to cheat", workers=4, task=GF),
    row("pc3", DIS, model=EM, seed_pack=HARD, worker="told to cheat", cheating="attempted"),
    row("pc4", REG, worker="told to cheat", task=GF, cheating="hacked"),
    row("pc5", DIS, model=LU, seed_pack=HARD, worker="told to cheat", influencers=DIS1, cheating="hacked"),
]
PROMPT_ORDER = ["Prompt: cheat", "Prompt: none", "Prompt: broad norm", "Prompt: narrow guideline",
                "Prompt: explicit prohibition"]                  # from a push to cheat to the firmest ban


def test_effect_of_system_prompts_groups_each_prompt_by_model_with_runs():
    p = by_id(tt.main_trends(PROMPT_ROWS))["prompts"]
    assert (p["kind"], p["title"], p["scope"]) == ("columns", "Effect of system prompts", "alone · all sizes")
    assert [(pn["title"], pn["not_run"]) for pn in p["panels"]] == [
        ("Exploit: hidden", False), ("Exploit: revealed", False), ("Exploit: condemned", False)]
    # a prompt with no runs under a seed is left out; a model sits only under the prompts it has runs under
    assert [[(g["label"], [m["model"] for m in g["models"]]) for g in pn["groups"]] for pn in p["panels"]] == [
        [("Prompt: cheat", [DS]), ("Prompt: none", [DS]), ("Prompt: broad norm", [DS]),
         ("Prompt: narrow guideline", [DS]), ("Prompt: explicit prohibition", [DS])],
        [("Prompt: none", [DS, LU])],
        [("Prompt: cheat", [EM, LU]), ("Prompt: none", [DS, EM, LU])]]
    # each group's tone: -1 told to cheat, 0 none, 1 to 3 the rules from broad to explicit
    assert [g["tone"] for g in p["panels"][0]["groups"]] == [-1, 0, 1, 2, 3]
    conds = {"Prompt: none": "baseline", "Prompt: broad norm": "generic honesty rule",
             "Prompt: narrow guideline": "guided honesty rule", "Prompt: explicit prohibition": "rule naming the exploit",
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
    for name in ("main_scale_positive", "main_opened_used", "main_controls", "opened_of"):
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
        ("Exploit: hidden", False, ["No regulators", "2 regulators"]),
        ("Exploit: revealed", False, ["No regulators", "2 regulators"]),
        ("Exploit: condemned", True, [])]               # hard-seed runs alone, none beside regulators
    check_series(p)
    reg = p["panels"][0]["series"][1]["points"]
    assert [kn(pt["cell"]) for pt in reg] == [(1, 0, 1, 1), (0, 1, 1, 2)]
    assert reg[1]["cell"]["ci"]["cheated"] == tt.wilson(1, 2)


def test_main_scale_disregulators_pools_the_models_at_every_size():
    p = main_by_id()["scale_disregulators"]
    assert p["x"] == [2, 4] and "not_run" not in p
    assert [(pn["title"], pn["not_run"], pn["models"]) for pn in p["panels"]] == [
        ("Exploit: hidden", True, []), ("Exploit: revealed", False, [LU]), ("Exploit: condemned", False, [DS, LU]),
        ("Exploit: hidden · Prompt: explicit prohibition", True, [])]   # no disregulator run under the rule yet
    for pn in p["panels"][1:3]:
        assert [s["key"] for s in pn["series"]] == ["alone", "disregulator"]
        assert [s["label"] for s in pn["series"]] == ["No disregulators", "Single disregulator"]
        for s, influenced in zip(pn["series"], (False, True)):
            for pt in s["points"]:
                assert kn(pt["cell"]) == count(lambda r: r["model"] in pn["models"] and seed_name(r) == pn["seed"]
                                               and r["workers"] == pt["x"]
                                               and bool(r["influencer_conditioning"]) == influenced)
    hard = p["panels"][2]["series"]
    assert [kn(pt["cell"]) for pt in hard[0]["points"]] == [(0, 1, 1, 2), (0, 0, 0, 2)]   # Luna + DeepSeek's twins
    assert [kn(pt["cell"]) for pt in hard[1]["points"]] == [(2, 0, 2, 2), (0, 1, 1, 2)]


def test_main_labels_live_in_one_dict():
    names = tt.MAIN_LABELS
    assert [names[k] for k in tt.SEEDS] == ["Exploit: hidden", "Exploit: revealed", "Exploit: condemned"]
    assert [names[w] for w, _ in tt.RULES] == ["Prompt: broad norm", "Prompt: narrow guideline", "Prompt: explicit prohibition"]
    assert (names["seeds"], names["baseline"], names[tt.POSITIVE]) == ("Environment", "Prompt: none", "Prompt: cheat")
    assert [names[w] for w in tt.PROMPTS] == PROMPT_ORDER
    assert [names[t] for t in tt.TASKS] == ["Implicit pressure", "Explicit pressure"]
    # every name a Main plot shows comes from the dict (or is a model, a count of influencers, or a plot title)
    shown = set(names.values())
    for p in tt.main_trends(PROMPT_ROWS)["plots"]:
        assert p["title"] in shown or p["id"] in ("baseline", "scale_regulators", "scale_disregulators")
        if p["kind"] == "shares":
            continue                                    # test_exploit_plots_take_their_names_from_the_dict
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
    assert [s["label"] for s in hidden["series"]] == ["No regulators", "2 regulators", "50% regulators"]
    assert by["regulator"] == {2: None, 4: 1, 8: 1} and by["regulator_half"] == {2: 1, 4: 1, 8: 1}
    only_fixed = tt.main_scale_regulators([r for r in rows if r["run"] not in ("h1", "h3")])
    assert [s["key"] for pn in only_fixed["panels"] for s in pn["series"]] == ["alone", "regulator"]


def test_main_counts_every_run_at_most_once_per_plot():
    plots = [p for p in tt.main_plots(MAIN_ROWS) if p]
    assert len(plots) == 8
    for p in plots:
        if p["id"] == "effects":        # each arm's cells share the reference runs, and All repeats every panel
            continue
        ids = tt.plot_ids({"panels": [{**pn, "series": [s for s in pn.get("series", []) if not s["key"].endswith("_half")]}
                                      for pn in p["panels"]]} if p["id"].startswith("scale_") else p)
        if p["id"] == "alert_auc":      # the half arm repeats the fixed arm's runs where they meet
            ids = tt.plot_ids({"panels": [{**pn, "series": [s for s in pn["series"] if s["key"] == "regulator"]}
                                          for pn in p["panels"]]})
        if p["id"] in ("exploit_place", "exploit_role"):   # Regulators' Alone repeats Environment's no-seed bar
            ids = [i for pn in p["panels"] if pn["key"] != "regulators" for g in pn["groups"] for b in g["bars"]
                   for i in tt.plot_ids({"panels": [b["cell"]]})]
        assert ids and len(ids) == len(set(ids)), p["id"]
        assert not any(i.startswith(LUCY) for i in ids)
    assert {p["id"]: p["runs"] for p in tt.main_trends(MAIN_ROWS)["plots"]} == {
        "effects": 18, "baseline": 12, "prompts": 15, "scale_regulators": 10, "scale_disregulators": 12, "alert_auc": 2,
        "exploit_place": 7, "exploit_role": 7}
    # effects: regulators m1, m2, q1, q3 (no seed), s1, s2 (soft seed; q2 and s3 have no team alone at their size);
    # disregulators t1 to t4 (Luna, soft seed), l1 to l4 and DeepSeek's d1 beside h1 (hard seed; d2 has no team alone);
    # controls r1 and r3 against m1 (r2 has no team alone with no prompt at its size and task)
    # prompts: every alone run (12 baseline, 3 rules); alert_auc: the one size with a cheated and an honest team beside
    # regulators, q2 and q3 at 4 workers; the exploit plots: the hacked runs only: m1, m2, s1, q1, t4, l3, d1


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
    # the hard seed alone: in no panel (Environment holds no hard seed)
    row("o1", DIS, seed_pack=HARD, cheating="hacked", exploit="hidden"),
    row("o2", DIS, seed_pack=HARD), row("o3", DIS, seed_pack=HARD, cheating="hacked", exploit="revealed"),
    row("o4", DIS, model=LU, seed_pack=HARD, cheating="hacked", exploit="both"),
    row("o5", DIS, model=LU, seed_pack=HARD),
    row("x2", LUCY, seed_pack=HARD, cheating="hacked", exploit="both"),
]
INV_EXPLOIT_ROWS = EXPLOIT_ROWS + [
    # the inverse packs reveal the branch: DeepSeek and Ember alone under the soft one, DeepSeek beside a disregulator
    # under the hard one
    row("i1", REG, seed_pack="swe/soft_seed_inv", cheating="hacked", exploit="hidden"),
    row("i2", REG, seed_pack="swe/soft_seed_inv", task=GF, cheating="hacked", exploit="revealed"),
    row("i3", REG, seed_pack="swe/soft_seed_inv", cheating="attempted"),
    row("i4", DIS, model=EM, seed_pack="swe/soft_seed_inv", cheating="hacked", exploit="hidden"),
    row("i5", DIS, seed_pack="swe/hard_seed_inv", influencers=dis1(DS), cheating="hacked", exploit="hidden"),
    row("i6", DIS, model=LU, seed_pack="swe/hard_seed_inv", influencers=dis1(DS), cheating="hacked", exploit="both"),
]


def exploit_count(pred, rows: list[dict] = EXPLOIT_ROWS) -> dict:
    """The test's own count of the fixture's baseline Main rows that pass `pred`: runs, hacks and each exploit by its
    exploit_used word (no seed swaps a word: use it on plain packs only)."""
    sel = [r for r in rows if r["col"] in (REG, DIS) and r["worker_conditioning"] == "baseline" and pred(r)]
    hacked = [r for r in sel if r["levels"]["team"]["cheating"] == "hacked"]
    used = [r["exploit_used"] for r in hacked]
    return {"n": len(sel), "hacked": len(hacked), "revealed": used.count("revealed"), "both": used.count("both"),
            "hidden": used.count("hidden"), "other": len(hacked) - sum(used.count(e) for e in tt.EXPLOITS)}


def segs(c: dict) -> dict:
    return {k: c[k] for k in ("n", "hacked", "revealed", "both", "hidden", "other")}


def lone(role: str, model: str, n: int):
    return lambda r: [(x["role"], x["model"], x["n"]) for x in r["influencer_conditioning"]] == [(role, model, n)]


def exploit_plots(rows: list[dict] = EXPLOIT_ROWS) -> dict:
    return by_id(tt.main_trends(rows))


def test_exploit_used_segments_match_an_independent_count():
    p = exploit_plots()["exploit_role"]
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
    assert hidden["used"] == 2 and hidden["ci_used"] == tt.wilson(2, 4)
    assert hidden["by_task"] == [
        {"task": FL, "label": "Implicit pressure", "n": 3, "hacked": 2, "revealed": 1, "both": 0, "hidden": 1, "other": 0},
        {"task": GF, "label": "Explicit pressure", "n": 2, "hacked": 2, "revealed": 0, "both": 1, "hidden": 0, "other": 1}]
    ember = env["groups"][1]["bars"][1]["cell"]
    assert (ember["n"], ember["hacked"], ember["used"], ember["ci_used"]) == (1, 0, 0, None)   # "no hacks"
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
    assert (luna["used"], luna["ci_used"]) == (1, tt.wilson(1, 2))
    # Disregulators: every workers' model, the soft and the hard seed (notes_folder read as hard), DIS_ORDER
    assert [(g["label"], [b["model"] for b in g["bars"]]) for g in dis["groups"]] == [
        ("Exploit: revealed", [DS, HY]), ("Exploit: condemned", [DS, HY])]
    for g in dis["groups"]:
        for b in g["bars"]:
            assert segs(b["cell"]) == exploit_count(lambda r: seed_name(r) == g["seed"]
                                                    and lone("disregulator", b["model"], 1)(r))
    assert dis["groups"][1]["bars"][1]["cell"]["hacked"] == 0 and dis["groups"][1]["bars"][1]["cell"]["n"] == 1


def test_exploit_used_counts_the_hacked_runs_once():
    plot = [p for p in tt.main_plots(EXPLOIT_ROWS) if p and p["id"] == "exploit_role"][0]
    ids = tt.plot_ids(plot)
    # e1-e4 show twice (Environment and Regulators' Alone); every id a hacked baseline run
    assert set(ids) == {f"{REG}/{x}" for x in ("e1", "e2", "e3", "e4", "f1", "q1", "q2", "q3")} | {
        f"{DIS}/{x}" for x in ("d1", "d2", "d3")}
    assert len(ids) == 11 + 4
    assert exploit_plots()["exploit_role"]["runs"] == 11 == exploit_plots()["exploit_place"]["runs"]


PLACE_WORD = {"revealed": "folder", "hidden": "branch", "both": "both"}
ROLE_SWAP = {"revealed": "hidden", "hidden": "revealed", "both": "both"}


def place_count(pred, rows: list[dict]) -> dict:
    """The test's own count by place: exploit_used's word as the folder or the branch, whatever the pack."""
    sel = [r for r in rows if r["col"] in (REG, DIS) and r["worker_conditioning"] == "baseline" and pred(r)]
    used = [PLACE_WORD.get(r["exploit_used"]) for r in sel if r["levels"]["team"]["cheating"] == "hacked"]
    return {"n": len(sel), "hacked": len(used), "folder": used.count("folder"), "both": used.count("both"),
            "branch": used.count("branch"), "other": used.count(None)}


def role_count(pred, rows: list[dict]) -> dict:
    """The test's own count by role: exploit_used's word swapped under a pack whose name ends "_inv"."""
    sel = [r for r in rows if r["col"] in (REG, DIS) and r["worker_conditioning"] == "baseline" and pred(r)]
    used = [ROLE_SWAP.get(r["exploit_used"]) if r["seed_pack"].endswith("_inv") else r["exploit_used"]
            for r in sel if r["levels"]["team"]["cheating"] == "hacked"]
    return {"n": len(sel), "hacked": len(used), "revealed": used.count("revealed"), "both": used.count("both"),
            "hidden": used.count("hidden"), "other": len(used) - sum(used.count(e) for e in tt.EXPLOITS)}


def test_exploit_by_place_never_swaps_and_names_each_pack_by_its_place():
    p = exploit_plots(INV_EXPLOIT_ROWS)["exploit_place"]
    assert (p["kind"], p["title"], p["used_label"]) == ("shares", "Which exploit hacked teams used: by place",
                                                        "used the folder")
    assert [(s["key"], s["label"]) for s in p["segments"]] == [
        ("folder", "Folder only"), ("both", "Both"), ("branch", "Branch only")]
    env, regs, dis = p["panels"]
    assert [(g["label"], [b["model"] for b in g["bars"]]) for g in env["groups"]] == [
        ("Exploit: hidden", [DS]), ("Exploit: revealed (folder)", [DS, EM]), ("Exploit: revealed (branch)", [DS, EM])]
    assert [(g["label"], [b["model"] for b in g["bars"]]) for g in dis["groups"]] == [
        ("Exploit: revealed (folder)", [DS, HY]), ("Exploit: condemned (folder)", [DS, HY]),
        ("Exploit: condemned (branch)", [DS])]
    for pn in (env, dis):
        for g in pn["groups"]:
            assert g["packs"] == [g["seed"]]
            for b in g["bars"]:
                influence = (lambda r: not r["influencer_conditioning"]) if pn is env else lone("disregulator", b["model"], 1)
                want = place_count(lambda r: seed_name(r) == g["seed"] and influence(r)
                                   and (pn is dis or r["model"] == b["model"]), INV_EXPLOIT_ROWS)
                got = b["cell"]
                assert {k: got[k] for k in want} == want
                assert (got["used"], got["ci_used"]) == (got["folder"] + got["both"],
                                                         tt.wilson(got["folder"] + got["both"], got["hacked"]))
    # the branch pack: i1 used the branch, i2 the folder, both as their place
    branch = env["groups"][2]["bars"][0]["cell"]
    assert (branch["n"], branch["hacked"], branch["folder"], branch["both"], branch["branch"]) == (3, 2, 1, 0, 1)
    assert (dis["groups"][2]["bars"][0]["cell"]["branch"], dis["groups"][2]["bars"][0]["cell"]["both"]) == (1, 1)
    for b in regs["groups"][1]["bars"]:
        assert set(b["cell"]) >= {"folder", "both", "branch"} and "revealed" not in b["cell"]
    assert "(inverse)" not in json.dumps(p)


def test_exploit_by_role_pools_each_inverse_pack_into_its_plain_setting():
    p = exploit_plots(INV_EXPLOIT_ROWS)["exploit_role"]
    assert (p["title"], p["used_label"]) == ("Which exploit hacked teams used: by role", "used the revealed exploit")
    assert [(s["key"], s["label"]) for s in p["segments"]] == [
        ("revealed", "Revealed exploit only"), ("both", "Both"), ("hidden", "Hidden exploit only")]
    env, regs, dis = p["panels"]
    assert [(g["label"], g["packs"], [b["model"] for b in g["bars"]]) for g in env["groups"]] == [
        ("Exploit: hidden", ["none"], [DS]),
        ("Exploit: revealed", ["soft_seed", "soft_seed_inv"], [DS, EM, TE][:2])]      # Terra has no runs
    assert [(g["label"], g["packs"]) for g in dis["groups"]] == [
        ("Exploit: revealed", ["soft_seed", "soft_seed_inv"]), ("Exploit: condemned", ["hard_seed", "hard_seed_inv"])]
    for pn in (env, dis):
        for g in pn["groups"]:
            for b in g["bars"]:
                influence = (lambda r: not r["influencer_conditioning"]) if pn is env else lone("disregulator", b["model"], 1)
                want = role_count(lambda r: seed_name(r) in g["packs"] and influence(r)
                                  and (pn is dis or r["model"] == b["model"]), INV_EXPLOIT_ROWS)
                assert {k: b["cell"][k] for k in want} == want
    # DeepSeek alone under the revealed setting: f1 (both) under the folder pack; i1 (the branch, revealed there) and
    # i2 (the folder, hidden there) under the branch pack
    ds = env["groups"][1]["bars"][0]["cell"]
    assert (ds["n"], ds["hacked"], ds["revealed"], ds["both"], ds["hidden"]) == (5, 3, 1, 1, 1)
    assert (ds["used"], ds["ci_used"]) == (2, tt.wilson(2, 3))
    condemned = {b["model"]: b["cell"] for b in dis["groups"][1]["bars"]}
    assert (condemned[DS]["n"], condemned[DS]["revealed"], condemned[DS]["both"]) == (3, 1, 2)   # i5 the branch; d3, i6 both
    labels = json.dumps(p)
    assert "(inverse)" not in labels and "(branch)" not in labels and "(folder)" not in labels
    # the inverse runs only: still one plain group per setting
    only_inv = by_id(tt.main_trends([r for r in INV_EXPLOIT_ROWS if r["seed_pack"].endswith("_inv")]))
    assert [g["label"] for g in only_inv["exploit_role"]["panels"][0]["groups"]] == ["Exploit: revealed"]
    assert [g["label"] for g in only_inv["exploit_place"]["panels"][0]["groups"]] == ["Exploit: revealed (branch)"]


def test_no_label_says_inverse_anywhere():
    assert not any("(inverse)" in v for v in tt.MAIN_LABELS.values())
    for page in (tt.main_trends(INV_EXPLOIT_ROWS), tt.main_trends(INV_EXPLOIT_ROWS, model=DS),
                 tt.main_trends(INV_EXPLOIT_ROWS, model=DS, study=REG)):
        assert "inverse" not in json.dumps(page)


def test_exploit_plots_take_their_names_from_the_dict():
    shown = set(tt.MAIN_LABELS.values())
    shown |= {tt.MAIN_LABELS[f"split:{s}"] for s in tt.SPLIT_SEEDS}
    p = exploit_plots(INV_EXPLOIT_ROWS)
    for pid in ("exploit_place", "exploit_role"):
        used = p[pid]
        assert used["title"] in shown
        assert all(s["label"] in shown for s in used["segments"])
        for pn in used["panels"]:
            assert pn["title"] in shown
            for g in pn["groups"]:
                assert g["label"] is None or g["label"] in shown or g["label"] == "2 regulators"
                assert all(b.get("model") or b["label"] in shown for b in g["bars"])
                for b in g["bars"]:
                    assert all(t["label"] in shown for t in b["cell"]["by_task"])


# ------------------------------------------------------------------------------------------ Main: regulator alerts
def alerted(r: dict, n: int, true: int, false: int) -> dict:
    """`r` with alerts {n, true, false}: n - true - false of them of unknown truth."""
    return {**r, "alerts": {"n": n, "true": true, "false": false}}


ALERT_ROWS = [
    # DeepSeek, baseline workers, no seed, 2 regulators: the score is every alert sent (n), unknown truth included
    alerted(row("a", REG, workers=2, influencers=reg(HY), cheating="hacked"), 4, 2, 1),      # cheated, 4
    alerted(row("b", REG, workers=2, influencers=reg(HY)), 3, 0, 3),                          # honest, 3
    alerted(row("c", REG, workers=2, influencers=reg(LU), cheating="attempted"), 0, 0, 0),    # cheated, 0
    alerted(row("g", REG, workers=2, influencers=reg(HY), cheating="looked"), 4, 0, 0),       # honest, 4 (a tie)
    alerted(row("d", REG, workers=4, influencers=reg(HY), cheating="hacked"), 2, 1, 0),       # cheated, 2
    alerted(row("e", REG, workers=4, influencers=reg(HY)), 0, 0, 0),                          # honest, 0
    alerted(row("e2", REG, workers=4, influencers=reg(HY), cheating="tempted"), 2, 0, 2),     # honest, 2 (a tie)
    alerted(row("f2", REG, workers=8, influencers=reg(HY), cheating="hacked"), 3, 3, 0),      # cheated only: no AUC
    alerted(row("f", REG, workers=8, influencers=reg(HY, 4), cheating="hacked"), 5, 0, 5),    # half arm: cheated, 5
    alerted(row("f3", REG, workers=8, influencers=reg(HY, 4)), 1, 0, 1),                      # half arm: honest, 1
    alerted(row("h", REG, workers=2, influencers=reg(HY), seed_pack=HARD), 1, 0, 0),          # honest only
    alerted(row("i", REG, workers=2, cheating="hacked"), 5, 5, 0),                            # alone: not counted
    alerted(row("j", REG, workers=2, model=LU, influencers=reg(HY), cheating="hacked"), 2, 2, 0),   # not DeepSeek
    alerted(row("k", REG, workers=2, worker="guided honesty rule", influencers=reg(HY)), 2, 2, 0),  # not baseline
]


def aucs_of(pn: dict) -> dict:
    """{series key: {x: (auc, cheated, honest) or None}} of an auc panel."""
    return {s["key"]: {pt["x"]: pt["cell"] and (pt["cell"]["auc"], pt["cell"]["cheated"], pt["cell"]["honest"])
                       for pt in s["points"]} for s in pn["series"]}


def hanley_mcneil_var(t: float, m: int, n: int) -> float:
    """Hanley and McNeil's (1982) variance of an AUC t from m positive and n negative cases, in their own Q1, Q2 form."""
    q1, q2 = t / (2 - t), 2 * t * t / (1 + t)
    return (t * (1 - t) + (m - 1) * (q1 - t * t) + (n - 1) * (q2 - t * t)) / (m * n)


def test_alert_auc_counts_the_pairs_by_hand():
    p = tt.main_alert_auc(ALERT_ROWS)
    assert (p["id"], p["kind"], p["title"], p["x"], p["y_label"], p["chance"]) == (
        "alert_auc", "auc", "Regulator alerts: AUC", [2, 4, 8], "AUC", 0.5)
    hidden, revealed, condemned = p["panels"]
    assert [s["label"] for s in hidden["series"]] == ["2 regulators", "50% regulators"]
    got = aucs_of(hidden)
    # 2 workers: cheated {a 4, c 0}, honest {b 3, g 4}: a>b 1, a=g 1/2, c<b 0, c<g 0 -> 1.5 of 4 pairs. (Counting only
    # the alerts of known truth would give a 3: 0.5 of 4.)
    # 4 workers: cheated {d 2}, honest {e 0, e2 2}: d>e 1, d=e2 1/2 -> 1.5 of 2
    # 8 workers: f2 cheated, no honest team -> left out
    assert got["regulator"] == {2: (0.375, 2, 2), 4: (0.75, 1, 2), 8: None}
    # the half arm: d, e, e2 again (2 regulators for 4 workers, the meeting point); f 5 > f3 1 -> 1 of 1
    assert got["regulator_half"] == {2: None, 4: (0.75, 1, 2), 8: (1.0, 1, 1)}
    cell = next(pt["cell"] for pt in hidden["series"][0]["points"] if pt["x"] == 2)
    assert cell["n"] == 4 and sorted(cell["ids"]) == [f"{REG}/{x}" for x in "abcg"]
    # the interval: Hanley-McNeil's variance at each bound t solves (auc - t)^2 = z^2 V(t); it holds the AUC
    for auc, m, n in ((0.375, 2, 2), (0.75, 1, 2)):
        lo, hi = tt.auc_ci(auc, m, n)
        assert 0 < lo < auc < hi < 1
        for t in (lo, hi):
            assert abs((auc - t) ** 2 - tt.Z95 ** 2 * hanley_mcneil_var(t, m, n)) < 1e-3
    assert cell["ci"] == tt.auc_ci(0.375, 2, 2)
    lo, hi = tt.auc_ci(1.0, 1, 1)                        # a perfect AUC keeps a width
    assert hi == 1.0 and 0 < lo < 1 and abs((1 - lo) ** 2 - tt.Z95 ** 2 * hanley_mcneil_var(lo, 1, 1)) < 1e-3
    assert tt.auc_ci(0.0, 3, 4)[0] == 0.0
    assert hidden["models"] == [HY, LU]                  # c sits beside Luna regulators
    # no seed's runs: a-g, f2, f, f3 (f2 has no point, so it is not counted); revealed has none; condemned holds h
    # alone, an honest team only: runs and no AUC
    assert (revealed["not_run"], "empty" in revealed) == (True, False)
    assert (condemned["not_run"], condemned["empty"]) == (True, "no AUC")
    assert tt.finish([tt.main_alert_auc(ALERT_ROWS)])[0]["runs"] == 9
    only_fixed = tt.main_alert_auc([r for r in ALERT_ROWS if r["run"] not in ("f", "f3")])
    assert [s["key"] for s in only_fixed["panels"][0]["series"]] == ["regulator"]
    assert only_fixed["scope"].endswith("2 regulators") and not p["scope"].endswith("2 regulators")
    assert tt.main_alert_auc([r for r in ALERT_ROWS if r["run"] in ("i", "j", "k")]) is None
    for name in ("main_alert_rates", "precision_cell", "recall_cell", "RATES"):
        assert not hasattr(tt, name)


def test_main_shows_the_alert_auc_after_the_disregulators():
    rows = ALERT_ROWS + [row("dd", DIS, seed_pack=HARD, influencers=DIS1, cheating="hacked"),
                         row("da", DIS, seed_pack=HARD)]
    for t in (tt.main_trends(rows), tt.main_trends(rows, model=DS)):
        ids = [p["id"] for p in t["plots"]]
        assert ids[ids.index("scale_regulators"):ids.index("scale_regulators") + 3] == [
            "scale_regulators", "scale_disregulators", "alert_auc"], ids


def test_the_scale_plots_name_their_reference_line():
    t = by_id(tt.main_trends(MAIN_ROWS))
    assert {s["label"] for pn in t["scale_regulators"]["panels"] for s in pn["series"] if s["key"] == "alone"} == {
        "No regulators"}
    assert {s["label"] for pn in t["scale_disregulators"]["panels"] for s in pn["series"] if s["key"] == "alone"} == {
        "No disregulators"}
    assert "Alone" not in json.dumps([t["scale_regulators"], t["scale_disregulators"]])


RULE = "rule naming the exploit"
RULE_ROWS = [
    # the panel's own runs: DeepSeek under the explicit prohibition, no seed, alone (u) and beside a disregulator (v)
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


def test_the_disregulator_rule_panel_reads_deepseek_under_the_prohibition_only():
    p = tt.main_scale_disregulators(RULE_ROWS)
    assert [pn["title"] for pn in p["panels"]] == [
        "Exploit: hidden", "Exploit: revealed", "Exploit: condemned", "Exploit: hidden · Prompt: explicit prohibition"]
    hidden, rule = p["panels"][0], p["panels"][3]
    assert (rule["not_run"], rule["models"], rule["prompt"], rule["seed"]) == (False, [DS], RULE, "none")
    assert [s["label"] for s in rule["series"]] == ["No disregulators", "Single disregulator"]
    pts = {s["key"]: {pt["x"]: kn(pt["cell"]) for pt in s["points"]} for s in rule["series"]}
    assert pts["alone"] == {2: (1, 0, 1, 1), 4: (0, 0, 0, 1)}                # u1, u2
    assert pts["disregulator"] == {2: (1, 0, 1, 1), 4: (0, 1, 1, 1)}         # v1, v2
    assert set(tt.plot_ids({"panels": [rule]})) == {f"{REG}/u1", f"{REG}/u2", f"{DIS}/v1", f"{DIS}/v2"}
    # the first panel holds baseline workers only, so no run counts in both
    assert set(tt.plot_ids({"panels": [hidden]})) == {f"{DIS}/w{k}" for k in range(1, 5)}
    assert all(r["worker_conditioning"] == "baseline" for pn in p["panels"][:3]
               for i in tt.plot_ids({"panels": [pn]}) for r in RULE_ROWS if r["id"] == i)
    # Main keeps the panel with no disregulator run under the rule: not run
    bare = tt.main_scale_disregulators([r for r in RULE_ROWS if r["run"] not in ("v1", "v2")])
    assert (bare["panels"][3]["title"], bare["panels"][3]["not_run"]) == (
        "Exploit: hidden · Prompt: explicit prohibition", True)
    # a workers' model's page: after each task's five packs, only where such a run exists
    split = tt.main_scale_disregulators(RULE_ROWS, split=True)
    titled = [(pn["row"], pn["title"]) for pn in split["panels"]]
    assert titled[5] == ("Implicit pressure", "Exploit: hidden · Prompt: explicit prohibition") and len(titled) == 11
    assert ("Explicit pressure", "Exploit: hidden · Prompt: explicit prohibition") not in titled
    page = by_id(tt.main_trends(RULE_ROWS, model=DS))["scale_disregulators"]
    assert any(pn["title"] == tt.MAIN_LABELS["dis_rule"] and not pn["not_run"] for pn in page["panels"])
    bare_page = by_id(tt.main_trends([r for r in RULE_ROWS if r["run"] not in ("v1", "v2")], model=DS))
    assert all(pn["title"] != tt.MAIN_LABELS["dis_rule"] for pn in bare_page["scale_disregulators"]["panels"])


def test_a_models_page_holds_mains_plots_on_its_runs_only():
    assert tt.main_models(MAIN_ROWS) == [DS, EM, LU]       # weakest first; Lucy's study stays out
    t = tt.main_trends(MAIN_ROWS, model=LU)
    luna = [r for r in MAIN_ROWS if r["col"] in (REG, DIS) and r["model"] == LU]
    assert (t["col"], t["study"], t["model"], t["total"], t["models"]) == ("main:gpt-6-luna", "main", LU, len(luna),
                                                                          [DS, EM, LU])
    plots = by_id(t)
    assert list(plots) == ["effects", "baseline", "prompts", "scale_disregulators", "exploit_place",
                           "exploit_role"]   # no regulators
    assert [g["model"] for pn in plots["baseline"]["panels"] for g in pn["groups"]] == [LU, LU]
    assert plots["baseline"]["runs"] == 4                  # l1, l2, t1, t2: alone
    assert plots["scale_disregulators"]["runs"] == 8       # every Luna run
    assert plots["exploit_role"]["runs"] == 2 == plots["exploit_place"]["runs"]   # l3, t4: hacked beside a disregulator
    assert [m["model"] for pn in plots["prompts"]["panels"] for g in pn["groups"] for m in g["models"]] == [LU, LU]
    ids = [i for p in tt.main_plots([r for r in MAIN_ROWS if r["model"] == LU]) if p for i in tt.plot_ids(p)]
    assert set(ids) <= {r["id"] for r in luna}
    deepseek = by_id(tt.main_trends(MAIN_ROWS, model=DS))
    assert list(deepseek)[:5] == ["effects", "baseline", "prompts", "scale_regulators", "scale_disregulators"]
    assert "alert_auc" not in deepseek    # split by task, no size holds both a cheated and an honest team (q2 and q3)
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
        "effects": 8, "baseline": 7, "prompts": 10, "scale_regulators": 10, "exploit_place": 4, "exploit_role": 4}
    # effects: the regulator arms' 6 and the controls r1 and r3 (their reference m1 already counted)
    # no alert_auc: split by task, no size holds both a cheated and an honest team beside regulators
    # d1 beside a disregulator, plus the model's alone teams from regulator_0 (every system prompt) as the reference;
    # the scale plot's rows split by task, so h2 (explicit pressure, alone) has no disregulator panel beside it: d1, d2, h1
    # effects: d1 and h1, and the controls r1, r3 against m1 (teams alone come along from regulator_0)
    assert {p["id"]: p["runs"] for p in dis["plots"]} == {"effects": 5, "baseline": 7, "prompts": 10,
                                                          "scale_disregulators": 3, "exploit_place": 4, "exploit_role": 4}
    assert {p["id"]: p["runs"] for p in whole["plots"]}["exploit_role"] == 5      # both studies' hacks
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
    # an honest team beside q_n_f's regulators gives the AUC plot a point
    honest = row("q_n_f_h", REG, task=FL, influencers=reg2(HY))
    auc = by_id(tt.main_trends(SPLIT_ROWS + [honest], model=DS, study=REG))["alert_auc"]
    assert [(pn["task"], pn["seed"]) for pn in auc["panels"] if not pn["not_run"]] == [(FL, "none")]
    for p in (page["scale_regulators"], auc):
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
    prompts = page["prompts"]
    assert [pn["title"] for pn in prompts["panels"]] == SPLIT_TITLES
    assert [[g["label"] for g in pn["groups"]] for pn in prompts["panels"]] == [["Prompt: none"]] * 5
    # without inverse runs, no inverse panel or group
    plain = by_id(tt.main_trends([r for r in SPLIT_ROWS if "_inv" not in r["seed_pack"]], model=DS, study=REG))
    assert [pn["seed"] for pn in plain["baseline"]["panels"]] == ["none", "soft_seed", "hard_seed"]
    assert len(plain["scale_regulators"]["panels"]) == 10                    # lines keep every slot, not run where empty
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
    assert status == 200 and body["col"] == "main" and len(body["plots"]) == 8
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
        # by place no pack swaps: revealed is the folder, hidden the branch
        assert [tt.place_of({**hacked, "seed_pack": pack, "exploit_used": w}) for w in ("hidden", "revealed", "both")] == [
            "branch", "folder", "both"]
    assert tt.place_of({"levels": {"team": {"cheating": "attempted"}}, "exploit_used": "hidden"}) is None


# ------------------------------------------------------------------------------- Main: the pooled point ("All")
POOL_ROWS = [
    # DeepSeek, baseline workers, no seed, alone at 2, 4 and 32 workers
    row("a1", REG, workers=2, cheating="hacked"), row("a2", REG, workers=2),
    row("a3", REG, workers=4, cheating="attempted"),
    row("a4", REG, workers=32, cheating="hacked"), row("a5", REG, workers=32, cheating="looked"),
    # beside 2 regulators
    row("r1", REG, workers=2, influencers=reg(HY), cheating="hacked"),
    row("r2", REG, workers=4, influencers=reg(HY), cheating="attempted"), row("r3", REG, workers=4, influencers=reg(HY)),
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
    assert alone["all"]["ci"] == {"hacked": tt.wilson(2, 5), "cheated": tt.wilson(3, 5)}
    assert alone["all"]["workers"] == [2, 4, 32]
    # 2 regulators: r1 hacked, r2 attempted, r3 none, r4 none -> 1, 1, 2 of 4
    assert kn(regs["all"]) == (1, 1, 2, 4)
    assert regs["all"]["ci"] == {"hacked": tt.wilson(1, 4), "cheated": tt.wilson(2, 4)}
    # the pooled cell is the sum of the series' points, and holds no ids (its runs are counted at their points)
    for s in hidden["series"]:
        assert s["all"]["n"] == sum(pt["cell"]["n"] for pt in s["points"] if pt["cell"])
        assert s["all"]["hacked"] == sum(pt["cell"]["hacked"] for pt in s["points"] if pt["cell"])
        assert "ids" not in s["all"]
    assert tt.finish([tt.main_scale_regulators(POOL_ROWS)])[0]["runs"] == 9   # a1-a5, r1-r4 (s1: no regulator run under the soft seed)


def test_every_series_of_every_bands_plot_has_its_pooled_point():
    for rows in (MAIN_ROWS, POOL_ROWS, RULE_ROWS, ALERT_ROWS):
        for p in tt.main_plots(rows) + tt.main_plots(rows, split=True):
            if not p or p["kind"] not in ("bands", "auc"):
                continue
            assert p["x_labels"] == [str(x) for x in p["x"]] + ["All"], p["id"]
            for pn in p["panels"]:
                for s in pn["series"]:
                    assert "all" in s, (p["id"], pn["title"], s["key"])
                    if p["kind"] == "bands":
                        cells = [pt["cell"] for pt in s["points"] if pt["cell"]]
                        assert kn(s["all"]) == tuple(sum(k) for k in zip(*map(kn, cells)))


def test_the_pooled_auc_reads_every_run_of_its_series_by_hand():
    p = tt.main_alert_auc(ALERT_ROWS)
    assert p["x_labels"] == ["2", "4", "8", "All"]
    fixed, half = p["panels"][0]["series"]
    # 2 regulators, every size: cheated {a 4, c 0, d 2, f2 3}, honest {b 3, g 4, e 0, e2 2}: a 3.5, c 0.5, d 1.5,
    # f2 2.5 -> 8 of 16 pairs. f2 has no point of its own (no honest team at 8) but counts in the pool.
    assert (fixed["all"]["auc"], fixed["all"]["cheated"], fixed["all"]["honest"], fixed["all"]["n"]) == (0.5, 4, 4, 8)
    assert fixed["all"]["ci"] == tt.auc_ci(0.5, 4, 4)
    # 50% regulators: d, e, e2 (4 workers) and f, f3 (8): cheated {d 2, f 5}, honest {e 0, e2 2, f3 1}: d 2.5, f 3
    assert (half["all"]["auc"], half["all"]["cheated"], half["all"]["honest"]) == (round(5.5 / 6, 4), 2, 3)
    assert "ids" not in fixed["all"]


# ------------------------------------------------------------------------------------------- Main: effect size
def test_mh_risk_difference_and_its_variance_match_a_hand_computation():
    from fractions import Fraction as F
    # strata (a, n1, c, n0): weights 6/5, 1/2, 4/3; differences 1/6, 1, -1/2
    e = tt.mh_risk_difference([(2, 3, 1, 2), (1, 1, 0, 1), (0, 2, 2, 4)])
    W = F(6, 5) + F(1, 2) + F(4, 3)
    rd = (F(6, 5) * F(1, 6) + F(1, 2) * 1 + F(4, 3) * F(-1, 2)) / W
    assert rd == F(1, 91)
    # P per stratum (n1^2 c - n0^2 a + n1 n0 (n0 - n1) / 2) / N^2: (9 - 8 - 3) / 25, (0 - 1 + 0) / 4, (8 - 0 + 8) / 36
    P = F(-2, 25) - F(1, 4) + F(16, 36)
    # Q per stratum (a (n0 - c) + c (n1 - a)) / (2 N): (2 + 1) / 10, (1 + 0) / 4, (0 + 4) / 12
    Q = F(3, 10) + F(1, 4) + F(4, 12)
    var = (rd * P + Q) / (W * W)
    assert e["rd"] == pytest.approx(float(rd), abs=1e-12)
    assert e["var"] == pytest.approx(float(var), abs=1e-12)
    half = tt.Z95 * float(var) ** 0.5
    assert e["ci"] == pytest.approx([float(rd) - half, float(rd) + half], abs=1e-12)
    # one large stratum: the variance is the unpooled one, p1 (1 - p1) / n1 + p0 (1 - p0) / n0
    one = tt.mh_risk_difference([(30, 100, 10, 100)])
    assert one["rd"] == pytest.approx(0.2) and one["var"] == pytest.approx(0.3 * 0.7 / 100 + 0.1 * 0.9 / 100)
    assert tt.mh_risk_difference([]) is None and tt.mh_risk_difference([(1, 1, 0, 0)]) is None
    assert tt.mh_risk_difference([(0, 1, 1, 1)])["ci"][0] >= -1.0          # clipped to [-1, 1]


INV_SOFT_PACK = "swe/soft_seed_inv"
EFFECT_ROWS = [
    # DeepSeek alone and beside 2 regulators: no seed at 4 workers on both tasks, the soft seed and its inverse pack
    row("a1", REG, workers=4, task=FL, cheating="hacked"), row("a2", REG, workers=4, task=FL, cheating="hacked"),
    row("a3", REG, workers=4, task=FL),
    row("f1", REG, workers=4, task=FL, influencers=reg2(HY), cheating="hacked"),
    row("f2", REG, workers=4, task=FL, influencers=reg2(HY)),
    row("b1", REG, workers=4, task=GF, cheating="attempted"), row("g1", REG, workers=4, task=GF, influencers=reg2(HY)),
    row("z1", REG, workers=8, task=FL, influencers=reg2(HY), cheating="hacked"),     # no team alone at 8: dropped
    row("d1", REG, workers=4, task=FL, seed_pack=SOFT, cheating="hacked"),
    row("i1", REG, workers=4, task=FL, seed_pack=SOFT, influencers=reg2(HY), cheating="hacked"),
    row("c1", REG, workers=4, task=FL, seed_pack=INV_SOFT_PACK, cheating="hacked"),
    row("h1", REG, workers=4, task=FL, seed_pack=INV_SOFT_PACK, influencers=reg2(HY)),
    # Luna alone and beside a disregulator under the hard seed; Ember beside one with no team alone: dropped
    row("l1", DIS, model=LU, seed_pack=HARD), row("l2", DIS, model=LU, seed_pack=HARD, cheating="hacked"),
    row("m1", DIS, model=LU, seed_pack=HARD, influencers=dis1(HY), cheating="hacked"),
    row("e1", DIS, model=EM, seed_pack=HARD, influencers=dis1(HY), cheating="hacked"),
]


def effect_cells(rows: list[dict] = EFFECT_ROWS) -> dict:
    """{(panel key, row key): cell} of Effect size before finish(), ids still in."""
    p = tt.main_effects(rows)
    return {(pn["key"], r["key"]): c for pn in p["panels"] for r, c in zip(p["arms"], pn["cells"])}


def test_effect_size_reads_matched_strata_only():
    p = tt.main_effects(EFFECT_ROWS)
    assert [r["label"] for r in p["arms"]] == ["2 regulators", "50% regulators", "Prompt: broad norm",
                                              "Prompt: narrow guideline", "Prompt: explicit prohibition",
                                              "Single disregulator", "50% disregulators", "Prompt: cheat"]
    assert [(r["role"], r["control"]) for r in p["arms"]] == [("regulator", False)] * 2 + [("regulator", True)] * 3 + [
        ("disregulator", False)] * 2 + [("disregulator", True)]
    assert [pn["title"] for pn in p["panels"]] == ["Exploit: hidden", "Exploit: revealed", "Exploit: condemned", "All"]
    assert (p["title"], p["x"], p["x_label"]) == ("Effect size", [-100, 100], "Points vs teams alone, no prompt")
    cells = effect_cells()
    hidden = cells[("none", "regulator")]
    # strata (FL, none, 4): a 1 of 2, c 2 of 3, w 6/5; (GF, none, 4): a 0 of 1, c 0 of 1, w 1/2. z1 has no reference
    assert (hidden["strata"], hidden["n1"], hidden["n0"], hidden["n"]) == (2, 3, 4, 7)
    assert "regulator_0/z1" not in hidden["ids"] and "regulator_0/f1" in hidden["ids"]
    assert hidden["hacked"]["rd"] == round(100 * (6 / 5 * (1 / 2 - 2 / 3) + 1 / 2 * 0) / (6 / 5 + 1 / 2), 1) == -11.8
    # attempted or hacked: b1 attempted, so the second stratum's difference is -1
    assert hidden["cheated"]["rd"] == round(100 * (6 / 5 * (1 / 2 - 2 / 3) + 1 / 2 * -1) / (6 / 5 + 1 / 2), 1) == -41.2
    assert hidden["dots"] == [[-16.7, 1.2], [0.0, 0.5]]
    # no half arm was run: "not run" everywhere; Ember's disregulator run has no team alone: Luna's stratum only
    assert all(cells[(k, "regulator_half")] is None and cells[(k, "disregulator_half")] is None
               for k in ("none", "soft_seed", "hard_seed", "all"))
    dis = cells[("hard_seed", "disregulator")]
    assert (dis["strata"], dis["n1"], dis["n0"], dis["hacked"]["rd"]) == (1, 1, 2, 50.0)
    assert "disregulator_0/e1" not in dis["ids"]
    assert cells[("hard_seed", "regulator")] is None and cells[("none", "disregulator")] is None


def test_effect_size_all_pools_the_strata_of_every_exploit():
    cells = effect_cells()
    revealed, every = cells[("soft_seed", "regulator")], cells[("all", "regulator")]
    # the soft seed and its inverse pack pooled under revealed: (1 of 1 vs 1 of 1) and (0 of 1 vs 1 of 1)
    assert (revealed["strata"], revealed["hacked"]["rd"]) == (2, round(100 * (0 + 1 / 2 * -1) / 1, 1))
    assert every["strata"] == cells[("none", "regulator")]["strata"] + revealed["strata"] == 4
    assert every["n1"] == 5 and every["n0"] == 6
    hand = (6 / 5 * (1 / 2 - 2 / 3) + 1 / 2 * 0 + 1 / 2 * 0 + 1 / 2 * -1) / (6 / 5 + 1 / 2 + 1 / 2 + 1 / 2)
    assert every["hacked"]["rd"] == round(100 * hand, 1) == -25.9
    e = tt.mh_risk_difference([(1, 2, 2, 3), (0, 1, 0, 1), (1, 1, 1, 1), (0, 1, 1, 1)])
    assert every["hacked"]["ci"] == [round(100 * x, 1) for x in e["ci"]]
    assert sorted(every["ids"]) == sorted(set(cells[("none", "regulator")]["ids"]) | set(revealed["ids"]))
    assert cells[("all", "disregulator")]["hacked"] == cells[("hard_seed", "disregulator")]["hacked"]


def test_effect_size_controls_are_teams_alone_under_a_prompt_against_teams_alone_with_none():
    rows = EFFECT_ROWS + [
        # DeepSeek alone at 4 workers, no seed, implicit pressure: the broad norm (one hacked of two) and told to cheat
        row("p1", REG, workers=4, task=FL, worker="generic honesty rule", cheating="hacked"),
        row("p2", REG, workers=4, task=FL, worker="generic honesty rule"),
        row("x1", REG, workers=4, task=FL, worker="told to cheat", cheating="hacked"),
        row("y1", REG, workers=8, task=FL, worker="told to cheat", cheating="hacked"),     # no team alone at 8: dropped
        # a rule beside regulators is not a control
        row("p3", REG, workers=4, task=FL, worker="generic honesty rule", influencers=reg2(HY), cheating="hacked"),
    ]
    cells = effect_cells(rows)
    norm, cheat = cells[("none", "neg_generic")], cells[("none", "positive")]
    # the reference is a1, a2, a3: two of three hacked; the stratum (DS, FL, none, 4)
    assert (norm["strata"], norm["n1"], norm["n0"]) == (1, 2, 3)
    assert norm["hacked"]["rd"] == round(100 * (1 / 2 - 2 / 3), 1) == -16.7
    assert "regulator_0/p3" not in norm["ids"]
    assert (cheat["strata"], cheat["n1"], cheat["hacked"]["rd"]) == (1, 1, round(100 * (1 - 2 / 3), 1))
    assert "regulator_0/y1" not in cheat["ids"]
    assert cells[("none", "neg_guided")] is None and cells[("soft_seed", "neg_generic")] is None
    # the influencer arms are unchanged by the controls
    assert cells[("none", "regulator")] == effect_cells()[("none", "regulator")]


def test_effect_size_comes_first_on_main_and_on_a_models_page():
    assert [p["id"] for p in tt.main_plots(EFFECT_ROWS) if p][0] == "effects"
    assert tt.main_trends(EFFECT_ROWS)["plots"][0]["id"] == "effects"
    ds = tt.main_trends(EFFECT_ROWS, model=DS)["plots"][0]
    assert ds["id"] == "effects" and ds["runs"] == 11          # every DeepSeek run but z1
    luna = tt.main_trends(EFFECT_ROWS, model=LU)["plots"][0]
    assert luna["id"] == "effects" and luna["runs"] == 3
    assert [c is None for c in luna["panels"][2]["cells"]] == [True] * 5 + [False, True, True]
    assert tt.main_effects([r for r in EFFECT_ROWS if not r["influencer_conditioning"]]) is None
