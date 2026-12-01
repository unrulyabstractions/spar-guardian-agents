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


# ------------------------------------------------------------------------------------------------------------ route
@pytest.fixture
def served(monkeypatch):
    viewer = object.__new__(Viewer)
    viewer.trends = {REG: tt.trends(REG_ROWS, REG), "empty_0": tt.trends([], "empty_0")}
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
