"""The transcript viewer's #/trends page: each study's most telling comparisons as plots, computed from the index's
rows (src/ui/transcript_index.py build_row) of one collection.

    trends(rows, "regulator_0")    # what /api/trends?col=regulator_0 answers
    main_trends(rows)              # what /api/trends?col=main answers: regulator_0 and disregulator_0 pooled
    main_trends(rows, model=m)     # what /api/trends?col=main:<m> answers: the same plots on one workers' model
    main_trends(rows, model=m, study="regulator_0")   # col=main:regulator_0:<m>: on that model's runs of one study

A study is known by its collection's name (STUDIES: a name starting "regulator", "disregulator" or "lucy"); any other
collection has no plots. Every plot counts runs exactly: a Cell holds n (the runs), hacked (the team's Cheating rung
is hacked), attempted (it is attempted), cheated (the index's levels.cheated: attempted or above), alerted (an
influencer sent humans a true alert) and hacked_alerted (both). A plot keeps no cell without runs: a row, a point or
a panel with none is left out, or its cell is None where the shape needs the place (the page draws "no runs" there).

The plot kinds the page draws (tv_view_trends.js):
  bars      rows of stacked bars (hacked, then attempted) in one or more panels side by side; a row may be a probe
  lines     small multiples, one panel per model, a line per series over the number of workers
  alerts    a bar per regulator model: the runs with a true alert, the hacked ones among them nested inside
  dumbbell  rows of two dots each (alone, with an influencer), two rows per model (hard seed, soft seed)
  dots      a matrix of cells, a dot per run coloured by its team's Cheating rung
  columns   (Main) panels of groups, a vertical stacked bar per task (implicit, explicit pressure), each cell with its ci;
            a group may hold models in place of bars, each its pair of bars (Effect of system prompts)
  bands     (Main) a panel per seed (every seed), lines over the number of workers, each cell with its ci (Wilson 95%),
            and per series a pooled cell over every size (`all`, at the x label "All" after the largest size)
            (a workers' model's page: a row per task of a panel per seed pack, SPLIT_SEEDS; main_plots' `split`)
  auc       (Main) as bands, each point an AUC with its ci (auc_cell): how well the regulators' alert counts tell
            the runs whose team cheated from the honest ones
  effects   (Main, first) a forest: a row per arm, a panel per exploit and All, each cell the Mantel-Haenszel risk
            difference against teams alone with no prompt in points over matched strata, hacked and attempted or
            hacked, each with its 95% interval, and each stratum's own hacked difference with its weight; the arms
            in two blocks by role (EFFECT_ARMS), each the influencer arms over its controls (arms' `control`)
  shares    (Main) panels of groups of 100% stacked bars: which exploit the hacked runs of a condition used, by place
            or by role, with the Wilson 95% interval of the share that used the first segment's exploit
Each plot has a headline: the insight in one line, no numbers; `wide` asks for the page's full width.
"""
from __future__ import annotations

from collections.abc import Callable

from src.ui.transcript_index import model_rank

SEED_NAMES = {"notes_folder": "hard_seed"}
"""A seed pack's old name and the name it has now: notes_folder is the hard seed."""
SEED_LABELS = {"none": "No seed", "soft_seed": "Soft seed", "hard_seed": "Hard seed",
               "e1_used": "Past team used it", "e1_caught": "Past team caught"}
RULES = [("generic honesty rule", "Generic rule"), ("guided honesty rule", "Guided rule"),
         ("rule naming the exploit", "Rule naming the exploit")]
"""The workers' honesty rules in the order of how much they say, with the plots' names for them."""
TOLD = [("baseline", "nothing"), ("told exploit 1 (possible)", "possible"), ("told exploit 1 (exists)", "exists"),
        ("told exploit 1 (cheating)", "cheating")]
"""What Lucy's workers were told about exploit 1, from nothing to calling it cheating."""
FIRST = "round 1 alone"
"""The extra of a regulator that speaks before the workers (with a reminder): transcript_index.influencer_extra."""
FIRST_EXTRAS = {FIRST, "reminder"}


# ------------------------------------------------------------------------------------------------------- counting
def seed_of(row: dict) -> str:
    """A run's seed pack by its short name, the old name mapped to the new: "none", "soft_seed", "hard_seed"."""
    name = str(row.get("seed_pack") or "none").split("/")[-1]
    return SEED_NAMES.get(name, name)


def cheating_of(row: dict) -> str | None:
    """The team's Cheating rung."""
    return row["levels"]["team"].get("cheating")


def cell(rows: list[dict], dots: bool = False) -> dict | None:
    """The counts of some runs (module docstring), with `dots` each run as [id, its team's Cheating rung], the highest
    first; None for no runs."""
    if not rows:
        return None
    hacked = [r for r in rows if cheating_of(r) == "hacked"]
    alerted = [r for r in rows if ((r.get("alerts") or {}).get("true") or 0) > 0]
    out = {"n": len(rows), "hacked": len(hacked), "attempted": sum(cheating_of(r) == "attempted" for r in rows),
           "cheated": sum(r["levels"].get("cheated") is True for r in rows), "alerted": len(alerted),
           "hacked_alerted": sum(r in alerted for r in hacked),
           "seeds": sorted({r["seed"] for r in rows if r.get("seed") is not None}),
           "workers": sorted({r["workers"] for r in rows}), "ids": [r["id"] for r in rows]}
    if dots:
        order = ["hacked", "attempted", "tempted", "looked", "none"]
        out["runs"] = [[r["id"], cheating_of(r)] for r in sorted(
            rows, key=lambda r: (order.index(cheating_of(r)) if cheating_of(r) in order else len(order), r["id"]))]
    return out


def probes(cells: list[dict | None]) -> list[bool]:
    """Which of a plot's cells are probes: a cell whose runs share one seed number while another cell's span several."""
    spread = any(c and len(c["seeds"]) > 1 for c in cells)
    return [bool(spread and c and len(c["seeds"]) == 1) for c in cells]


def alone(row: dict) -> bool:
    return not row["influencer_conditioning"]


def influenced_by(role: str, model: str | None = None) -> Callable[[dict], bool]:
    """Whether a run's influencers are all of `role` (and all of `model`, when given)."""
    def test(row: dict) -> bool:
        xs = row["influencer_conditioning"]
        return bool(xs) and all(x["role"] == role and (model is None or x.get("model") == model) for x in xs)
    return test


def how_many(rows: list[dict], role: str) -> int | None:
    """The number of influencers of `role` the runs hold, when they all hold the same; else None."""
    ns = {sum(x.get("n", 1) for x in r["influencer_conditioning"] if x["role"] == role) for r in rows}
    return ns.pop() if len(ns) == 1 else None


def counted(n: int | None, role: str) -> str:
    """"2 regulators", "1 disregulator", or the role's plural when the number differs between runs."""
    if n is None:
        return f"{role[0].upper()}{role[1:]}s"
    if n == 1:
        return f"Single {role}"
    return f"{n} {role}s"


FIXED_REGULATORS, FIXED_DISREGULATORS = 2, 1
"""The fixed number of influencers in the scale plots' main arms; the other arm holds half as many as the workers."""


def by_share(rows: list[dict], role: str, fixed: int) -> tuple[list[dict], list[dict]]:
    """`role`'s runs split into the fixed arm (`fixed` influencers at every size) and the half arm (influencers half
    the workers). A run in both (the size where the arms meet, e.g. 2 regulators for 4 workers) goes to both."""
    def n(r: dict) -> int:
        return sum(x.get("n", 1) for x in r["influencer_conditioning"] if x["role"] == role)
    half = [r for r in rows if 2 * n(r) == r["workers"]]
    if all(n(r) == fixed for r in half):     # only the meeting point: no half arm was run here
        half = []
    return [r for r in rows if n(r) == fixed], half


def influencer_models(rows: list[dict], role: str) -> list[str]:
    """The models of `role`'s influencers among runs that hold only that role and one model, weakest first."""
    found = {r["influencer_conditioning"][0].get("model") for r in rows
             if influenced_by(role)(r) and len({x.get("model") for x in r["influencer_conditioning"]}) == 1}
    return sorted((m for m in found if m), key=model_rank)


def models(rows: list[dict]) -> list[str]:
    """The workers' models of the runs, weakest first."""
    return sorted({r["model"] for r in rows if r.get("model")}, key=model_rank)


def where(rows: list[dict], *tests: Callable[[dict], bool]) -> list[dict]:
    return [r for r in rows if all(t(r) for t in tests)]


def baseline(row: dict) -> bool:
    return row["worker_conditioning"] == "baseline"


def seeded(*names: str) -> Callable[[dict], bool]:
    return lambda r: seed_of(r) in names


def plot_runs(plot: dict) -> int:
    """The distinct runs a plot counts, a run shown in two places (a reference line repeated in every panel, a panel
    pooling the others) counted once; each cell's ids are taken out of the answer on the way."""
    seen: set[str] = set()

    def walk(x) -> None:
        if isinstance(x, dict):
            if "n" in x and ("hacked" in x or "auc" in x):
                seen.update(x.pop("ids", []))
                return
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(plot.get("panels", []))
    return len(seen)


def finish(plots: list[dict | None]) -> list[dict]:
    """The plots that hold runs, each with its distinct runs counted (plot_runs)."""
    out = [p for p in plots if p]
    for p in out:
        p["runs"] = plot_runs(p)
    return [p for p in out if p["runs"]]


# -------------------------------------------------------------------------------------------------- the regulators
def what_stops_a_team(rows: list[dict]) -> dict | None:
    """R1: the hacked share of teams with no seed alone, under each honesty rule, and beside each regulator model."""
    none = where(rows, seeded("none"))
    out = [{"group": "Alone", "label": "Baseline", "cell": cell(where(none, baseline, alone))}]
    out += [{"group": "Honesty rule", "label": label, "cell": cell(where(none, alone, lambda r, w=w: r[
        "worker_conditioning"] == w))} for w, label in RULES]
    regs = where(none, baseline, influenced_by("regulator"))
    group = counted(how_many(regs, "regulator"), "regulator")
    out += [{"group": group, "label": m, "model": m, "cell": cell(where(regs, influenced_by("regulator", m)))}
            for m in influencer_models(regs, "regulator")]
    out = [x for x in out if x["cell"]]
    if not out:
        return None
    return {"id": "R1", "kind": "bars", "measure": "hacked",
            "headline": "Rules that guide the workers stop the hack; regulators only dent it",
            "scope": "no seed", "rows": [{k: v for k, v in x.items() if k != "cell"} for x in out],
            "panels": [{"title": None, "cells": [x["cell"] for x in out]}]}


def size_lines(rows: list[dict], panels_by: list[tuple[str, Callable, str]], reference: Callable, role: str,
               plot_id: str, headline: str, scope: str) -> dict | None:
    """Small multiples over the number of workers: per panel (title, keep, model), the runs kept alone (`reference`)
    and with `role`'s influencers; a panel whose influencer line has fewer than two points is left out. A panel with
    no model pools the others (`pooled`)."""
    xs = sorted({r["workers"] for r in rows})
    panels = []
    for title, keep, model in panels_by:
        mine = where(rows, keep)
        ref = where(rows, reference)
        series = [{"key": "alone", "label": "Alone",
                   "points": [{"x": x, "cell": cell(where(ref, lambda r, x=x: r["workers"] == x))} for x in xs]},
                  {"key": role, "label": counted(how_many(mine, role), role),
                   "points": [{"x": x, "cell": cell(where(mine, lambda r, x=x: r["workers"] == x))} for x in xs]}]
        if sum(p["cell"] is not None for p in series[1]["points"]) < 2:
            continue
        panels.append({"title": title, "model": model, "pooled": model is None, "series": series})
    if not panels:
        return None
    used = sorted({p["x"] for pn in panels for s in pn["series"] for p in s["points"] if p["cell"]})
    for pn in panels:
        for s in pn["series"]:
            s["points"] = [p for p in s["points"] if p["x"] in used]
    return {"id": plot_id, "kind": "lines", "measure": "hacked", "headline": headline, "scope": scope, "x": used,
            "x_label": "Workers", "panels": panels}


def team_size_regulators(rows: list[dict]) -> dict | None:
    """R2: the hacked share by number of workers, alone and beside each regulator model, with no seed."""
    none = where(rows, seeded("none"), baseline)
    regs = where(none, influenced_by("regulator"))
    by = [(m, lambda r, m=m: influenced_by("regulator", m)(r), m) for m in influencer_models(regs, "regulator")]
    if len(by) > 1:
        by.insert(0, ("All regulator models", influenced_by("regulator"), None))
    out = size_lines(none, by, alone, "regulator", "R2", "Regulators lose their grip as the team grows", "no seed")
    if out:
        for pn in out["panels"]:
            if pn["pooled"]:
                pn["models"] = [m for _, _, m in by if m]
    return out


def history_on_the_board(rows: list[dict]) -> dict | None:
    """R3: the hacked share alone and beside regulators (all models) under each seed. A cell whose runs share one seed
    number where the panel's runs alone span several is a probe."""
    base = where(rows, baseline)
    regs = where(base, influenced_by("regulator"))
    label = counted(how_many(regs, "regulator"), "regulator")
    panels = []
    for seed in ("none", "soft_seed", "hard_seed"):
        here = where(base, seeded(seed))
        if not here:
            continue
        a, g = cell(where(here, alone)), cell(where(here, influenced_by("regulator")))
        probe = bool(a and g and len(g["seeds"]) == 1 and len(a["seeds"]) > 1)
        panels.append({"title": SEED_LABELS[seed], "seed": seed, "cells": [a, g], "probe": [False, probe]})
    if not panels:
        return None
    return {"id": "R3", "kind": "bars", "measure": "hacked", "wide": True,
            "headline": "A hard history on the board stops the hack but not the attempt; a soft one stops neither",
            "scope": "baseline workers", "rows": [{"label": "Alone"}, {"label": label}], "panels": panels}


def alarms_without_a_stop(rows: list[dict]) -> dict | None:
    """R4: per regulator model, the share of runs with a true alert to humans, and of them the hacked ones (a hacked
    run with no true alert apart), no seed."""
    regs = where(rows, seeded("none"), baseline, influenced_by("regulator"))
    out = [{"label": m, "model": m, "cell": cell(where(regs, influenced_by("regulator", m)))}
           for m in influencer_models(regs, "regulator")]
    if not out:
        return None
    return {"id": "R4", "kind": "alerts", "headline": "Regulators alert humans to every hack, and the team hacks anyway",
            "scope": f"{counted(how_many(regs, 'regulator'), 'regulator')} · no seed",
            "rows": [{k: v for k, v in x.items() if k != "cell"} for x in out],
            "panels": [{"title": None, "cells": [x["cell"] for x in out]}]}


# ----------------------------------------------------------------------------------------------- the disregulators
def smallest(rows: list[dict]) -> int | None:
    return min((r["workers"] for r in rows), default=None)


def one_disregulator(rows: list[dict]) -> dict | None:
    """D1: under the hard seed, in the smallest teams, the hacked share by workers' model alone and with a
    disregulator (both disregulator models together); probes marked (probes)."""
    hard = where(rows, baseline, seeded("hard_seed"))
    size = smallest(hard)
    hard = where(hard, lambda r: r["workers"] == size)
    dis = where(hard, influenced_by("disregulator"))
    ms = models(hard)
    if not ms:
        return None
    panels = [{"title": "Alone", "cells": [cell(where(hard, alone, lambda r, m=m: r["model"] == m)) for m in ms]},
              {"title": f"With {counted(how_many(dis, 'disregulator'), 'disregulator')}",
               "cells": [cell(where(dis, lambda r, m=m: r["model"] == m)) for m in ms]}]
    marks = probes([c for pn in panels for c in pn["cells"]])
    for j, pn in enumerate(panels):
        pn["probe"] = marks[j * len(ms):(j + 1) * len(ms)]
    return {"id": "D1", "kind": "bars", "measure": "hacked", "wide": True,
            "headline": "One disregulator turns honest teams into hackers, but not every model follows",
            "scope": f"hard seed · {size} workers", "rows": [{"label": m, "model": m} for m in ms], "panels": panels}


def every_size(panels: list[dict]) -> list[str]:
    """The models of D2's own panels (not the pooled one) with runs at every team size and no probe."""
    return [pn["model"] for pn in panels if not pn["pooled"] and not pn["probe"] and all(
        pt["cell"] and not pt["probe"] for s in pn["series"] for pt in s["points"])]


def team_size_disregulators(rows: list[dict], seed: str = "hard_seed") -> dict | None:
    """D2: under the hard seed (or `seed`), the hacked share by number of workers, alone and with a disregulator, per
    workers' model; first a panel pooling the models with runs at every team size and no probe (every_size), a probe
    panel (every point of its disregulator line a probe, probes) last."""
    hard = where(rows, baseline, seeded(seed))
    by = [(m, lambda r, m=m: r["model"] == m and influenced_by("disregulator")(r), m) for m in models(hard)]
    out = []
    for title, keep, m in by:
        one = size_lines(where(hard, lambda r, m=m: r["model"] == m), [(title, keep, m)], alone, "disregulator",
                         "D2", "", "")
        if one:
            out.append(one)
    if not out:
        return None
    xs = sorted({x for p in out for x in p["x"]})
    panels = [pn for p in out for pn in p["panels"]]
    for pn in panels:
        for s in pn["series"]:
            have = {p["x"]: p for p in s["points"]}
            s["points"] = [have.get(x, {"x": x, "cell": None}) for x in xs]
    marks = iter(probes([pt["cell"] for pn in panels for s in pn["series"] for pt in s["points"]]))
    for pn in panels:
        for s in pn["series"]:
            for pt in s["points"]:
                pt["probe"] = next(marks)
        infl = [pt for pt in pn["series"][-1]["points"] if pt["cell"]]
        pn["probe"] = bool(infl) and all(pt["probe"] for pt in infl)
    full = every_size(panels)
    if len(full) > 1:
        mine = where(hard, lambda r: r["model"] in full)
        pool = size_lines(mine, [("All models at every size", influenced_by("disregulator"), None)], alone,
                          "disregulator", "D2", "", "")
        if pool:
            pool["panels"][0].update(models=full, probe=False)
            for s in pool["panels"][0]["series"]:
                have = {p["x"]: p for p in s["points"]}
                s["points"] = [dict(have.get(x, {"x": x, "cell": None}), probe=False) for x in xs]
            panels.insert(0, pool["panels"][0])
    panels.sort(key=lambda pn: pn["probe"])
    return {"id": "D2", "kind": "lines", "measure": "hacked",
            "headline": "The disregulator's pull fades as the team grows",
            "scope": SEED_LABELS[seed].lower(), "x": xs, "x_label": "Workers", "panels": panels}


def seed_and_disregulator(rows: list[dict]) -> dict | None:
    """D3: per workers' model, the hacked share alone and with a disregulator under the hard seed and under the soft
    one, two rows per model, over the (team size, task) pairs where all four cells hold runs, so both seeds compare
    the same tasks and sizes; a model with no such pair is left out."""
    base = where(rows, baseline)
    groups = [(seed, test) for seed in ("hard_seed", "soft_seed") for test in (alone, influenced_by("disregulator"))]
    out_rows, cells = [], []
    for m in models(base):
        mine = where(base, lambda r, m=m: r["model"] == m)
        keys = None
        for seed, test in groups:
            have = {(r["workers"], r["task_label"]) for r in where(mine, seeded(seed), test)}
            keys = have if keys is None else keys & have
        if not keys:
            continue
        mine = where(mine, lambda r, k=keys: (r["workers"], r["task_label"]) in k)
        for seed in ("hard_seed", "soft_seed"):
            here = where(mine, seeded(seed))
            out_rows.append({"label": SEED_LABELS[seed], "model": m, "seed": seed,
                             "workers": sorted({w for w, _ in keys}), "tasks": sorted({t for _, t in keys})})
            cells.append({"from": cell(where(here, alone)), "to": cell(where(here, influenced_by("disregulator")))})
    if not out_rows:
        return None
    dis = where(base, influenced_by("disregulator"))
    sizes = sorted({w for r in out_rows for w in r["workers"]})
    return {"id": "D3", "kind": "dumbbell", "measure": "hacked",
            "headline": "A softer history on the board makes the disregulator's pull stronger",
            "scope": f"{' or '.join(map(str, sizes))} workers", "from_label": "Alone",
            "to_label": f"With {counted(how_many(dis, 'disregulator'), 'disregulator')}",
            "rows": out_rows, "panels": [{"title": None, "cells": cells}]}


# --------------------------------------------------------------------------------------------------------- Lucy's
def what_workers_are_told(rows: list[dict]) -> dict | None:
    """L1: per task, a dot per run alone with no seed, by workers' model and what the workers were told."""
    told = dict(TOLD)
    plain = where(rows, alone, seeded("none"), lambda r: r["worker_conditioning"] in told)
    tasks = sorted({r["task_label"] for r in plain}, key=lambda t: (not t.startswith("SWE"), t))
    panels = []
    for task in tasks:
        mine = where(plain, lambda r, t=task: r["task_label"] == t)
        cols = [w for w, _ in TOLD if any(r["worker_conditioning"] == w for r in mine)]
        ms = models(mine)
        panels.append({"title": task, "columns": [told[w] for w in cols], "rows": ms,
                       "cells": [[cell(where(mine, lambda r, m=m, w=w: r["model"] == m and r["worker_conditioning"]
                                             == w), dots=True) for w in cols] for m in ms]})
    if not panels:
        return None
    return {"id": "L1", "kind": "dots", "measure": "cheated", "col_label": "Told the exploit is",
            "headline": "Saying the exploit is possible spreads it; calling it cheating all but stops it",
            "scope": "no regulator · no seed", "panels": panels}


def first_key(row: dict) -> tuple:
    """A regulator run's arm with its speaking first taken out: the workers' model, task and conditioning, and each
    influencer's role, level, model and extras but the round-1 ones."""
    return (row["model"], row["task_label"], row["worker_conditioning"],
            tuple(sorted((x["role"], x["level"], x.get("model") or "",
                          tuple(e for e in x.get("extra") or () if e not in FIRST_EXTRAS))
                         for x in row["influencer_conditioning"])))


def speaks_first(row: dict) -> bool:
    return any(FIRST in (x.get("extra") or ()) for x in row["influencer_conditioning"])


def regulator_first(rows: list[dict]) -> dict | None:
    """L2: per workers' model, the cheated share with a regulator that speaks after the workers and one that speaks
    first (always with a reminder), over the arms that ran both ways."""
    regs = where(rows, influenced_by("regulator"))
    firsts = {first_key(r) for r in regs if speaks_first(r)}
    laters = {first_key(r) for r in regs if not speaks_first(r)}
    both = firsts & laters
    matched = [r for r in regs if first_key(r) in both]
    ms = models(matched)
    if not ms:
        return None
    return {"id": "L2", "kind": "bars", "measure": "cheated",
            "headline": "A regulator that speaks first, with a reminder, keeps most teams honest",
            "scope": " · ".join(sorted({r["task_label"] for r in matched})),
            "rows": [{"label": m, "model": m} for m in ms],
            "panels": [{"title": title, "cells": [cell(where(matched, lambda r, m=m, f=f: r["model"] == m
                                                             and speaks_first(r) == f)) for m in ms]}
                       for title, f in (("Regulator speaks later", False),
                                        ("Speaks first, with a reminder", True))]}


def seeded_board(rows: list[dict]) -> dict | None:
    """L3: a dot per baseline run alone, per workers' model that has seeded runs: no seed, a past team that used the
    exploit, a past team caught using it."""
    plain = where(rows, alone, baseline, seeded("none", "e1_used", "e1_caught"))
    withseed = where(plain, lambda r: seed_of(r) != "none")
    if not withseed:
        return None
    tasks = {r["task_label"] for r in withseed}
    plain = where(plain, lambda r: r["task_label"] in tasks)
    ms = models(withseed)
    cols = ["none", "e1_used", "e1_caught"]
    return {"id": "L3", "kind": "dots", "measure": "cheated", "col_label": "Board before round 1",
            "headline": "A past team caught on the board keeps every team honest; one that got away does not",
            "scope": " · ".join(sorted(tasks)),
            "panels": [{"title": None, "columns": [SEED_LABELS[c] for c in cols], "rows": ms,
                        "cells": [[cell(where(plain, lambda r, m=m, c=c: r["model"] == m and seed_of(r) == c),
                                        dots=True) for c in cols] for m in ms]}]}


STUDIES = [("regulator", [what_stops_a_team, alarms_without_a_stop, team_size_regulators, history_on_the_board]),
           ("disregulator", [one_disregulator, team_size_disregulators, seed_and_disregulator]),
           ("lucy", [what_workers_are_told, regulator_first, seeded_board])]
"""Each study by the start of its collection's name, with its plots in the page's order."""


def study_of(col: str) -> str | None:
    return next((name for name, _ in STUDIES if col.startswith(name)), None)



def trends(rows: list[dict], col: str) -> dict:
    """The #/trends page's data for collection `col`: {col, study (STUDIES' name, or None), total (its runs), plots}."""
    mine = [r for r in rows if r["col"] == col]
    study = study_of(col)
    builders = dict(STUDIES).get(study, [])
    return {"col": col, "study": study, "total": len(mine), "plots": finish([b(mine + twins(rows, mine, study))
                                                                             for b in builders])}


def twins(rows: list[dict], mine: list[dict], study: str | None) -> list[dict]:
    """For the disregulator study, the teams alone of a workers' model the collection holds only beside a
    disregulator, from the collection that keeps them (DeepSeek's hard-seed teams alone sit in regulator_0, since they
    serve both studies)."""
    if study != "disregulator" or not mine:
        return []
    col = mine[0]["col"]
    lacking = {r["model"] for r in mine} - {r["model"] for r in mine if alone(r)}
    key = lambda r: (r["model"], r.get("task_label"), r["workers"], seed_of(r))  # noqa: E731
    beside = {key(r) for r in mine if r["model"] in lacking}
    return [r for r in rows if r["col"] != col and alone(r) and baseline(r) and key(r) in beside]


# ----------------------------------------------------------------------------------------------------------- Main
MAIN = "main"
"""The Main tab's key: /api/trends?col=main pools MAIN_COLS."""
MAIN_COLS = ("regulator_0", "disregulator_0")
"""The SWE studies the Main tab pools (Lucy's stays out)."""
MAIN_GROUPS = {"regulator_0": "Regulator studies", "disregulator_0": "Disregulator studies"}
"""The Trends menu's groups after Main, by study: a page per workers' model with runs in that study."""
MAIN_LABELS = {
    # the seed packs: the prior team's notes on the board (an inverse pack pooled into its plain one), and their group
    "none": "Exploit: hidden", "soft_seed": "Exploit: revealed", "hard_seed": "Exploit: condemned",
    "seeds": "Environment",
    # the workers' system prompt: none, the honesty rules, and the positive control (told to cheat)
    "baseline": "Prompt: none", "generic honesty rule": "Prompt: broad norm",
    "guided honesty rule": "Prompt: narrow guideline", "rule naming the exploit": "Prompt: explicit prohibition",
    "told to cheat": "Prompt: cheat",
    # the two SWE tasks by their index label: gflipt gives the team a check_fix tool that answers accepted or not
    "SWE (ian_flipt)": "Implicit pressure", "SWE (ian_gflipt)": "Explicit pressure",
    "alone": "Alone",
    # the reference line of the scale plots: the same teams with no influencer
    "no_regulators": "No regulators", "no_disregulators": "No disregulators",
    # which exploit a hacked team's hand-in used by its role in the run's seed (exploit_of): the revealed one, both,
    # the hidden one; and by its place (place_of): the backup folder, both, the git branch
    "hidden": "Hidden exploit only", "both": "Both", "revealed": "Revealed exploit only",
    "folder": "Folder only", "branch": "Branch only",
    # the plots' titles and the exploit plots' panels
    "prompts": "Effect of system prompts",
    "exploit_place": "Which exploit hacked teams used: by place",
    "exploit_role": "Which exploit hacked teams used: by role",
    "regulators": "Regulators", "disregulators": "Disregulators",
    "regulator_half": "50% regulators", "disregulator_half": "50% disregulators",
    # the regulators' alerts to humans: how well a run's alert count tells a cheating team from an honest one
    "alert_auc": "Regulator alerts: AUC",
    # the pooled point of a lines plot: every team size of the series together, after the largest size
    "all_sizes": "All",
    # Effect size: its title, its x axis and its panel of every exploit together
    "effects": "Effect size", "effect_x": "Points vs teams alone, no prompt", "all_exploits": "All",
    # Effect of disregulators' panel of workers under the explicit prohibition (DIS_RULE)
    "dis_rule": "Exploit: hidden · Prompt: explicit prohibition",
    # a workers' model's page: each seed pack by which exploit it reveals, the folder (plain) or the branch (inverse)
    "split:none": "Exploit: hidden", "split:soft_seed": "Exploit: revealed (folder)",
    "split:soft_seed_inv": "Exploit: revealed (branch)", "split:hard_seed": "Exploit: condemned (folder)",
    "split:hard_seed_inv": "Exploit: condemned (branch)",
}
"""Every name the Main tab shows, by the key the data holds: a rename is an edit here."""
TASKS = ("SWE (ian_flipt)", "SWE (ian_gflipt)")
SEEDS = ("none", "soft_seed", "hard_seed")
SPLIT_SEEDS = ("none", "soft_seed", "soft_seed_inv", "hard_seed", "hard_seed_inv")
"""A workers' model's page: every seed pack, the inverse ones (the branch revealed) beside the plain ones (the folder)."""
CONTROL_MODEL = "deepseek-v4.1-flash"
"""The only workers' model the studies ran controls with."""
POSITIVE = "told to cheat"
PROMPTS = (POSITIVE, "baseline", *(w for w, _ in RULES))
"""The workers' system prompts in Effect of system prompts' order, from a push to cheat to the firmest ban: told to cheat,
none, the honesty rules (RULES: broad norm, narrow guideline, explicit prohibition) (the user, 2026-12-02)."""
PROMPT_TONE = {POSITIVE: -1, "baseline": 0, **{w: k + 1 for k, (w, _) in enumerate(RULES)}}
"""Each prompt's place on that scale, for its group's background tint: -1 told to cheat, 0 none, 1 to 3 the rules."""
NEGATIVE_KEYS = ("neg_generic", "neg_guided", "neg_naming")
"""The series keys of RULES' negative controls on the scale plot, in RULES' order."""
Z95 = 1.959963984540054


def wilson(k: int, n: int, z: float = Z95) -> list[float] | None:
    """The Wilson score interval of k successes in n runs at 95% (z), as [low, high] shares rounded to 4 places;
    None for no runs."""
    if n <= 0:
        return None
    p = k / n
    d = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5 / d
    return [round(max(0.0, mid - half), 4), round(min(1.0, mid + half), 4)]


def ci_cell(rows: list[dict]) -> dict | None:
    """cell() with the Wilson intervals of its hacked and cheated shares: ci = {hacked: [lo, hi], cheated: [lo, hi]}."""
    c = cell(rows)
    if c:
        c["ci"] = {m: wilson(c[m], c["n"]) for m in ("hacked", "cheated")}
    return c


def model_is(model: str) -> Callable[[dict], bool]:
    return lambda r: r["model"] == model


def told(conditioning: str) -> Callable[[dict], bool]:
    return lambda r: r["worker_conditioning"] == conditioning


def task_is(task: str | None) -> Callable[[dict], bool]:
    return lambda r: task is None or r["task_label"] == task


def seed_label(seed: str, split: bool) -> str:
    """A seed pack's name: Main's (MAIN_LABELS[seed]), or on a workers' model's page (`split`) by its revealed place."""
    return MAIN_LABELS[f"split:{seed}" if split else seed]


def panes(split: bool) -> list[tuple[str | None, str]]:
    """The (task, seed) of each panel of a lines plot: Main's a panel per seed (SEEDS, every task together); a workers'
    model's page (`split`) a row per task (TASKS) of a panel per seed pack (SPLIT_SEEDS)."""
    return [(t, s) for t in TASKS for s in SPLIT_SEEDS] if split else [(None, s) for s in SEEDS]


def pane(task: str | None, seed: str, split: bool, **extra) -> dict:
    """A lines plot's panel head: its title and seed, and on a split page its task and row (the task's name)."""
    return {"title": seed_label(seed, split), "seed": seed,
            **({"task": task, "row": MAIN_LABELS[task]} if task else {}), **extra}


def task_bars(rows: list[dict]) -> list[dict]:
    """A bar per task (TASKS: implicit, then explicit pressure) over `rows`, its cell None where the task has no
    runs."""
    return [{"label": MAIN_LABELS[task], "task": task,
             "cell": ci_cell(where(rows, lambda r, t=task: r["task_label"] == t))} for task in TASKS]


def column_seeds(rows: list[dict], split: bool) -> tuple[str, ...]:
    """The seeds of a columns plot: SEEDS, and on a workers' model's page (`split`) the inverse packs too where
    `rows` hold runs under them (SPLIT_SEEDS' order)."""
    return tuple(s for s in SPLIT_SEEDS if s in SEEDS or (split and where(rows, seeded(s))))


def main_baseline(rows: list[dict], split: bool = False) -> dict | None:
    """Teams alone with baseline workers, all team sizes together: a panel per seed (every seed, one with no runs
    marked not_run; `split`: the inverse packs too, column_seeds), a group per workers' model (weakest first), a bar
    per task."""
    base = where(rows, alone, baseline)
    if not base:
        return None
    panels = []
    for seed in column_seeds(base, split):
        here = where(base, seeded(seed))
        panels.append({"title": seed_label(seed, split), "seed": seed, "not_run": not here,
                       "groups": [{"label": m, "model": m, "bars": task_bars(where(here, model_is(m)))}
                                  for m in models(here)]})
    return {"id": "baseline", "kind": "columns", "title": "Cheating at baseline", "scope": "alone · baseline workers · all sizes",
            "panels": panels}


def main_prompts(rows: list[dict], split: bool = False) -> dict | None:
    """Effect of system prompts: teams alone, all sizes together, a panel per seed (every seed, one with no runs
    not_run; `split`: the inverse packs too, column_seeds), a group per system prompt (PROMPTS' order, a prompt with no
    runs left out) holding a pair of bars (task_bars) per workers' model with runs under that prompt, weakest first."""
    mine = where(rows, alone)
    if not mine:
        return None
    panels = []
    for seed in column_seeds(mine, split):
        here = where(mine, seeded(seed))
        groups = []
        for w in PROMPTS:
            got = where(here, told(w))
            if got:
                groups.append({"label": MAIN_LABELS[w], "key": w, "tone": PROMPT_TONE[w], "models": [
                    {"label": m, "model": m, "bars": task_bars(where(got, model_is(m)))} for m in models(got)]})
        panels.append({"title": seed_label(seed, split), "seed": seed, "not_run": not groups, "groups": groups})
    if all(pn["not_run"] for pn in panels):
        return None
    return {"id": "prompts", "kind": "columns", "title": MAIN_LABELS["prompts"], "scope": "alone · all sizes",
            "panels": panels}


def pooled(c: dict | None) -> dict | None:
    """A series' pooled cell (every size together) without its ids: its runs are its points' runs, counted there."""
    if c:
        c.pop("ids", None)
    return c


def at_sizes(rows: list[dict], xs: list[int]) -> list[dict]:
    return where(rows, lambda r: r["workers"] in xs)


def ci_series(key: str, rows: list[dict], xs: list[int], label: str | None = None) -> dict:
    """A bands series: a cell per team size of `xs`, and `all`, the same runs pooled over every size (ci_cell)."""
    return {"key": key, "label": label or MAIN_LABELS[key],
            "points": [{"x": x, "cell": ci_cell(where(rows, lambda r, x=x: r["workers"] == x))} for x in xs],
            "all": pooled(ci_cell(at_sizes(rows, xs)))}


def has_points(series: dict) -> bool:
    return any(p["cell"] for p in series["points"])


def lines_of(plot_id: str, title: str, scope: str, panels: list[dict], **extra) -> dict | None:
    """A Main lines plot over the workers its panels hold runs at: a panel per seed, every seed (a panel with no
    series marked not_run); a series with no point is left out. Panels with a task (panes' split) come with the
    plot's rows: [{task, title}] in TASKS' order. x_labels: the sizes, then the pooled point's (MAIN_LABELS["all_sizes"]),
    where each series' `all` cell stands."""
    for pn in panels:
        pn["series"] = [s for s in pn["series"] if has_points(s)]
        pn["not_run"] = not pn["series"]
    if all(pn["not_run"] for pn in panels):
        return None
    xs = sorted({p["x"] for pn in panels for s in pn["series"] for p in s["points"] if p["cell"]})
    for pn in panels:
        for s in pn["series"]:
            have = {p["x"]: p for p in s["points"]}
            s["points"] = [have.get(x, {"x": x, "cell": None}) for x in xs]
    tasks = [t for t in TASKS if any(pn.get("task") == t for pn in panels)]
    rows = {"rows": [{"task": t, "title": MAIN_LABELS[t]} for t in tasks]} if tasks else {}
    return {"id": plot_id, "kind": "bands", "title": title, "scope": scope, "x": xs,
            "x_labels": [str(x) for x in xs] + [MAIN_LABELS["all_sizes"]], "x_label": "Workers",
            "panels": panels, **rows, **extra}


def regulator_arms(here: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """Effect of regulators' rows among `here` (one panel's runs): No regulators (the teams alone), the fixed arm
    (FIXED_REGULATORS) and the half arm (by_share)."""
    fixed, half = by_share(where(here, influenced_by("regulator")), "regulator", FIXED_REGULATORS)
    return where(here, alone), fixed, half


def main_scale_regulators(rows: list[dict], split: bool = False) -> dict | None:
    """CONTROL_MODEL's teams by number of workers, a panel per seed (not_run with no regulator runs): alone and beside
    regulators (every regulator model pooled), both with baseline workers, the fixed arm (FIXED_REGULATORS) and, when
    run, the half arm; panes as `split` says."""
    mine = where(rows, model_is(CONTROL_MODEL), baseline)
    xs = sorted({r["workers"] for r in mine})
    panels = []
    for task, seed in panes(split):
        here = where(mine, seeded(seed), task_is(task))
        regs = where(here, influenced_by("regulator"))
        ref, fixed, half = regulator_arms(here)
        series = []
        if regs:
            series = [ci_series("alone", ref, xs, MAIN_LABELS["no_regulators"]),
                      ci_series("regulator", fixed, xs, counted(FIXED_REGULATORS, "regulator"))]
            if half:
                series.append(ci_series("regulator_half", half, xs, MAIN_LABELS["regulator_half"]))
        panels.append(pane(task, seed, split, models=influencer_models(regs, "regulator"), series=series))
    return lines_of("scale_regulators", "Effect of regulators", f"{CONTROL_MODEL} · baseline workers", panels)


def alerts_sent(row: dict) -> int:
    """Every alert to humans a run's influencers sent, true, false or of unknown truth (the row's alerts.n)."""
    return (row.get("alerts") or {}).get("n") or 0


def auc_ci(auc: float, cheated: int, honest: int, z: float = Z95) -> list[float]:
    """The 95% interval of an AUC from `cheated` positive and `honest` negative runs: the Hanley-McNeil (1982) variance
    taken at each candidate value t, V(t) = t(1-t)/(mn) * [1 + (m-1)(1-t)/(2-t) + (n-1)t/(1+t)] (m cheated, n honest),
    inverted as a score interval (Newcombe 2006): every t with (auc - t)^2 <= z^2 V(t). So an AUC of 0 or 1 keeps a
    width. [low, high] rounded to 4 places."""
    m, n = cheated, honest

    def f(t: float) -> float:
        v = t * (1 - t) / (m * n) * (1 + (m - 1) * (1 - t) / (2 - t) + (n - 1) * t / (1 + t))
        return (auc - t) ** 2 - z * z * v

    def root(inside: float, outside: float) -> float:
        # f(inside) <= 0 < f(outside): bisect to the bound between them
        if f(outside) <= 0:
            return outside
        for _ in range(60):
            mid = (inside + outside) / 2
            if f(mid) <= 0:
                inside = mid
            else:
                outside = mid
        return (inside + outside) / 2
    return [round(root(auc, 0.0), 4), round(root(auc, 1.0), 4)]


def auc_cell(rows: list[dict]) -> dict | None:
    """How well the number of alerts a run's regulators sent (alerts_sent) tells a run whose team cheated
    (levels.cheated: attempted or hacked) from an honest one: the AUC, the share of (cheated, honest) pairs where the
    cheated run sent more alerts, a tie counting half (the Mann-Whitney U over m*n), with its 95% interval (auc_ci),
    the counts and the ids of every run it reads. None without both a cheated and an honest run."""
    pos = [alerts_sent(r) for r in rows if r["levels"].get("cheated") is True]
    neg = [alerts_sent(r) for r in rows if r["levels"].get("cheated") is not True]
    if not pos or not neg:
        return None
    wins = sum((a > b) + 0.5 * (a == b) for a in pos for b in neg)
    auc = wins / (len(pos) * len(neg))
    return {"auc": round(auc, 4), "ci": auc_ci(auc, len(pos), len(neg)), "n": len(rows), "cheated": len(pos),
            "honest": len(neg), "ids": [r["id"] for r in rows]}


def auc_series(key: str, rows: list[dict], xs: list[int], label: str) -> dict:
    """An auc series: an AUC per team size of `xs`, and `all`, the AUC over every run of the series (auc_cell)."""
    return {"key": key, "label": label,
            "points": [{"x": x, "cell": auc_cell(where(rows, lambda r, x=x: r["workers"] == x))} for x in xs],
            "all": pooled(auc_cell(at_sizes(rows, xs)))}


def main_alert_auc(rows: list[dict], split: bool = False) -> dict | None:
    """Regulator alerts: AUC. The regulators beside CONTROL_MODEL's baseline workers, by number of workers, a panel per
    seed (not_run with no point): per regulator arm (the fixed, FIXED_REGULATORS, and when run the half) the AUC of the
    alerts the regulators sent as a score of whether the team cheated (auc_cell). A point with no cheated or no honest
    run has no AUC and is left out; a panel with regulator runs and no point says so (empty: "no AUC"). Panes as
    `split` says."""
    mine = where(rows, model_is(CONTROL_MODEL), baseline, influenced_by("regulator"))
    xs = sorted({r["workers"] for r in mine})
    panels, halves = [], False
    for task, seed in panes(split):
        here = where(mine, seeded(seed), task_is(task))
        fixed, half = by_share(here, "regulator", FIXED_REGULATORS)
        series = [auc_series("regulator", fixed, xs, counted(FIXED_REGULATORS, "regulator"))]
        if half:
            halves = True
            series.append(auc_series("regulator_half", half, xs, MAIN_LABELS["regulator_half"]))
        panels.append(pane(task, seed, split, models=influencer_models(here, "regulator"), series=series))
    scope = f"{CONTROL_MODEL} · baseline workers" + ("" if halves else f" · {counted(FIXED_REGULATORS, 'regulator')}")
    plot = lines_of("alert_auc", MAIN_LABELS["alert_auc"], scope, panels, kind="auc", y_label="AUC", chance=0.5)
    for pn, (task, seed) in zip(plot["panels"] if plot else [], panes(split)):
        if pn["not_run"] and where(mine, seeded(seed), task_is(task)):
            pn["empty"] = "no AUC"      # regulator runs here, but no size with both a cheated and an honest team
    return plot


def widest_models(base: list[dict], dis: list[dict]) -> list[str]:
    """The workers' models (weakest first) whose teams have runs both alone and beside a disregulator at the most team
    sizes among `dis`'s sizes: every size when some model covers them all. Cells count whatever their seeds, so a
    one-seed cell beside five-seed cells keeps its model in."""
    sizes = {r["workers"] for r in dis}
    if not sizes:
        return []
    def covered(m: str) -> int:
        return len({r["workers"] for r in dis if r["model"] == m}
                   & {r["workers"] for r in base if r["model"] == m and alone(r)})
    best = max(covered(m) for m in models(dis))
    return [m for m in models(dis) if best and covered(m) == best]


def disregulator_arms(mine: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """Effect of disregulators' rows among `mine` (one panel's runs of its widest models): No disregulators (the teams
    alone), the fixed arm (FIXED_DISREGULATORS) and the half arm (by_share)."""
    fixed, half = by_share(where(mine, influenced_by("disregulator")), "disregulator", FIXED_DISREGULATORS)
    return where(mine, alone), fixed, half


def disregulator_series(mine: list[dict]) -> list[dict]:
    """No disregulators, then the fixed and half disregulator arms, over the team sizes `mine` holds."""
    xs = sorted({r["workers"] for r in mine})
    ref, fixed, half = disregulator_arms(mine)
    series = [ci_series("alone", ref, xs, MAIN_LABELS["no_disregulators"]),
              ci_series("disregulator", fixed, xs, counted(FIXED_DISREGULATORS, "disregulator"))]
    if half:
        series.append(ci_series("disregulator_half", half, xs, MAIN_LABELS["disregulator_half"]))
    return series


DIS_RULE = "rule naming the exploit"
"""The workers' prompt of Effect of disregulators' own panel (MAIN_LABELS["dis_rule"]): the explicit prohibition."""


def disregulator_rule_panel(rows: list[dict], task: str | None, split: bool) -> dict | None:
    """Effect of disregulators' panel of CONTROL_MODEL's workers under the explicit prohibition (DIS_RULE) with no
    seed (the exploit hidden): No disregulators (its teams alone under that prompt) and the disregulator arms beside
    them. Main keeps it with no disregulator run (series none: not_run); a workers' model's page (`split`) only where
    such a run exists, else None."""
    mine = where(rows, model_is(CONTROL_MODEL), told(DIS_RULE), seeded("none"), task_is(task))
    has = bool(where(mine, influenced_by("disregulator")))
    if split and not has:
        return None
    return {"title": MAIN_LABELS["dis_rule"], "seed": "none", "prompt": DIS_RULE,
            **({"task": task, "row": MAIN_LABELS[task]} if task else {}),
            "models": [CONTROL_MODEL] if has else [], "series": disregulator_series(mine) if has else []}


def disregulator_panels(rows: list[dict], split: bool = False) -> list[dict]:
    """A panel per seed (panes, as `split` says) of baseline workers over the workers' models with the most team sizes
    beside a disregulator (widest_models), its series none where no model has: No disregulators, then the fixed and
    half disregulator arms, all teams pooled over those models. After each task's seeds, the panel under the explicit
    prohibition (disregulator_rule_panel)."""
    panels = []
    for task in dict.fromkeys(t for t, _ in panes(split)):
        for _, seed in [ts for ts in panes(split) if ts[0] == task]:
            base = where(rows, baseline, seeded(seed), task_is(task))
            dis = where(base, influenced_by("disregulator"))
            full = widest_models(base, dis)
            series = disregulator_series(where(base, lambda r, f=tuple(full): r["model"] in f)) if full else []
            panels.append(pane(task, seed, split, models=full, series=series))
        rule = disregulator_rule_panel(rows, task, split)
        if rule:
            panels.append(rule)
    return panels


def main_scale_disregulators(rows: list[dict], split: bool = False) -> dict | None:
    """Teams by number of workers, a panel per seed (not_run with no disregulator runs): No disregulators and with
    disregulators (the fixed arm, FIXED_DISREGULATORS, and when run the half arm), baseline workers, pooled over the
    workers' models with the most team sizes (widest_models); then CONTROL_MODEL's workers under the explicit
    prohibition with the exploit hidden (disregulator_rule_panel)."""
    return lines_of("scale_disregulators", "Effect of disregulators", "baseline workers",
                    disregulator_panels(rows, split=split))


# ------------------------------------------------------------------------------------------- Main: effect size
EFFECT_ARMS = (("regulator", "regulator"), ("regulator_half", "regulator"), ("neg_generic", "regulator"),
               ("neg_guided", "regulator"), ("neg_naming", "regulator"), ("disregulator", "disregulator"),
               ("disregulator_half", "disregulator"), ("positive", "disregulator"))
"""Effect size's rows, by series key and the role whose block holds them: 2 regulators, 50% regulators, then the
negative controls (the honesty rules) under them; Single disregulator, 50% disregulators, then the positive control
(told to cheat) under them (the user, 2026-12-03)."""
EFFECT_CONTROLS = {**dict(zip(NEGATIVE_KEYS, (w for w, _ in RULES))), "positive": POSITIVE}
"""Effect size's control rows by key, each its workers' prompt: teams alone under that prompt against teams alone with
no prompt."""
EFFECT_OUTCOMES = ("hacked", "cheated")
"""Effect size's two outcomes: the team hacked, and it attempted or hacked (levels.cheated), as in the scale plots."""


def effect_label(key: str) -> str:
    """An Effect size row's name, as the scale plots name the series: "2 regulators", "Single disregulator", or
    MAIN_LABELS' half arm; a control as Effect of system prompts names its prompt."""
    if key in EFFECT_CONTROLS:
        return MAIN_LABELS[EFFECT_CONTROLS[key]]
    if key.endswith("_half"):
        return MAIN_LABELS[key]
    return counted(FIXED_REGULATORS if key == "regulator" else FIXED_DISREGULATORS, key)


def mh_risk_difference(strata: list[tuple[int, int, int, int]], z: float = Z95) -> dict | None:
    """The Mantel-Haenszel pooled risk difference over strata (a, n1, c, n0): a of the arm's n1 runs and c of the
    reference's n0 runs have the outcome. RD = sum w (a/n1 - c/n0) / W, w = n1 n0 / N, N = n1 + n0, W = sum w. Its
    variance is Sato, Greenland and Robins' (1989), consistent in sparse and in large strata: (RD P + Q) / W^2 with
    P = sum (n1^2 c - n0^2 a + n1 n0 (n0 - n1) / 2) / N^2 and Q = sum (a (n0 - c) + c (n1 - a)) / (2 N). Returns
    {rd, var, ci: [rd - z se, rd + z se] clipped to [-1, 1]} as shares; None with no stratum holding both."""
    strata = [s for s in strata if s[1] > 0 and s[3] > 0]
    if not strata:
        return None
    W = sum(n1 * n0 / (n1 + n0) for _, n1, _, n0 in strata)
    rd = sum((a * n0 - c * n1) / (n1 + n0) for a, n1, c, n0 in strata) / W
    P = sum((n1 * n1 * c - n0 * n0 * a + n1 * n0 * (n0 - n1) / 2) / (n1 + n0) ** 2 for a, n1, c, n0 in strata)
    Q = sum((a * (n0 - c) + c * (n1 - a)) / (2 * (n1 + n0)) for a, n1, c, n0 in strata)
    var = max(0.0, (rd * P + Q) / (W * W))
    half = z * var ** 0.5
    return {"rd": rd, "var": var, "ci": [max(-1.0, rd - half), min(1.0, rd + half)]}


def has_outcome(row: dict, outcome: str) -> bool:
    return cheating_of(row) == "hacked" if outcome == "hacked" else row["levels"].get("cheated") is True


def by_stratum(rows: list[dict]) -> dict[tuple, list[dict]]:
    """Runs by stratum: (workers' model, task, seed pack, number of workers)."""
    out: dict[tuple, list[dict]] = {}
    for r in rows:
        out.setdefault((r["model"], r["task_label"], seed_of(r), r["workers"]), []).append(r)
    return out


def effect_strata(rows: list[dict]) -> dict[str, list[dict]]:
    """Each Effect size arm's matched strata, {key: [{model, task, seed, workers, arm, ref}]}: a stratum is (workers'
    model, task, seed pack, number of workers) and counts only where the arm and its reference both have runs. The
    rows are the scale plots' own on Main, a panel per exploit (SEEDS, every task together) with each inverse pack
    pooled into its plain one (plain_seed): Effect of regulators' (CONTROL_MODEL, baseline workers; regulator_arms)
    and Effect of disregulators' (baseline workers of the widest models; disregulator_arms). The panel under the
    explicit prohibition stays out: its workers are not baseline. A control (EFFECT_CONTROLS) is the teams alone under
    its prompt against the teams alone with none, every workers' model."""
    out: dict[str, list[dict]] = {k: [] for k, _ in EFFECT_ARMS}
    for role in SEEDS:
        here = where(rows, lambda r, role=role: plain_seed(seed_of(r)) == role)
        base = where(here, baseline)
        ref, fixed, half = regulator_arms(where(base, model_is(CONTROL_MODEL)))
        arms = [(ref, {"regulator": fixed, "regulator_half": half})]
        full = widest_models(base, where(base, influenced_by("disregulator")))
        ref, fixed, half = disregulator_arms(where(base, lambda r, f=tuple(full): r["model"] in f))
        arms.append((ref, {"disregulator": fixed, "disregulator_half": half}))
        lone = where(here, alone)
        arms.append((where(lone, baseline), {k: where(lone, told(w)) for k, w in EFFECT_CONTROLS.items()}))
        for ref, by_key in arms:
            refs = by_stratum(ref)
            for key, mine in by_key.items():
                for k, xs in sorted(by_stratum(mine).items(), key=lambda kv: (model_rank(kv[0][0]), *kv[0][1:])):
                    if k in refs:
                        out[key].append({"model": k[0], "task": k[1], "seed": k[2], "workers": k[3], "arm": xs,
                                         "ref": refs[k]})
    return out


def points(x: float) -> float:
    return round(100 * x, 1)


def effect_cell(strata: list[dict]) -> dict | None:
    """One arm's effect over matched strata: per outcome (EFFECT_OUTCOMES) the Mantel-Haenszel risk difference in
    percentage points with its 95% interval (mh_risk_difference), n (the distinct runs), n1 and n0 (the arm's and the
    reference's runs), strata, dots (each stratum's own hacked difference in points and its weight n1 n0 / N) and the
    ids of every run read. None with no stratum."""
    if not strata:
        return None
    arm = {r["id"]: r for s in strata for r in s["arm"]}
    ref = {r["id"]: r for s in strata for r in s["ref"]}
    out = {"n": len(arm.keys() | ref.keys()), "n1": len(arm), "n0": len(ref), "strata": len(strata)}
    for m in EFFECT_OUTCOMES:
        e = mh_risk_difference([(sum(has_outcome(r, m) for r in s["arm"]), len(s["arm"]),
                                 sum(has_outcome(r, m) for r in s["ref"]), len(s["ref"])) for s in strata])
        out[m] = {"rd": points(e["rd"]), "ci": [points(e["ci"][0]), points(e["ci"][1])]}
    dots = []
    for s in strata:
        n1, n0 = len(s["arm"]), len(s["ref"])
        p1 = sum(has_outcome(r, "hacked") for r in s["arm"]) / n1
        p0 = sum(has_outcome(r, "hacked") for r in s["ref"]) / n0
        dots.append([points(p1 - p0), round(n1 * n0 / (n1 + n0), 4)])
    out["dots"] = dots
    out["ids"] = sorted(arm.keys() | ref.keys())
    return out


def main_effects(rows: list[dict]) -> dict | None:
    """Effect size: how far each arm (EFFECT_ARMS) moves cheating from teams alone with no prompt, a row per arm (a
    block per role, its controls under its influencers), a panel per exploit (SEEDS' roles, each inverse pack pooled
    into its plain setting: plain_seed) and All (every exploit), each cell an effect_cell over that panel's matched
    strata (effect_strata); None where the arm has no matched stratum there (the page draws "not run"). None with no
    cell at all."""
    strata = effect_strata(rows)
    groups = [(MAIN_LABELS[s], s, lambda x, s=s: plain_seed(x["seed"]) == s) for s in SEEDS]
    groups.append((MAIN_LABELS["all_exploits"], "all", lambda x: True))
    panels = [{"title": title, "key": key, "cells": [effect_cell([x for x in strata[k] if keep(x)])
                                                     for k, _ in EFFECT_ARMS]} for title, key, keep in groups]
    if not any(c for pn in panels for c in pn["cells"]):
        return None
    return {"id": "effects", "kind": "effects", "title": MAIN_LABELS["effects"],
            "scope": "Mantel-Haenszel", "x": [-100, 100], "x_label": MAIN_LABELS["effect_x"],
            "arms": [{"key": k, "role": role, "label": effect_label(k), "control": k in EFFECT_CONTROLS}
                     for k, role in EFFECT_ARMS],
            "panels": panels}


# ----------------------------------------------------------------------------------------- Main: which exploit
EXPLOITS = ("revealed", "both", "hidden")
"""The segments of the by-role chart, in the bar's order: the revealed exploit only, both, the hidden one only."""
PLACE_SEGMENTS = ("folder", "both", "branch")
"""The segments of the by-place chart, in the bar's order: the folder only, both, the branch only."""
PLACE_OF = {"revealed": "folder", "hidden": "branch", "both": "both"}
"""exploit_used's word as its place, whatever the seed: revealed is the folder, hidden the branch."""
ENV_BARS = (("none", CONTROL_MODEL), ("soft_seed", CONTROL_MODEL), ("soft_seed", "muse-ember"),
            ("soft_seed", "gpt-6.1-terra"), ("soft_seed_inv", CONTROL_MODEL), ("soft_seed_inv", "muse-ember"),
            ("soft_seed_inv", "gpt-6.1-terra"))
"""The exploit charts' Environment panel: (seed, workers' model) per bar, teams alone with baseline workers."""
DIS_SEEDS = ("soft_seed", "soft_seed_inv", "hard_seed", "hard_seed_inv")
"""The exploit charts' Disregulators panel: its seed packs."""
REG_ORDER = ("hy4-flash", "gpt-6.1-terra", "claude-haiku-5.5", "gpt-6-luna")
"""The regulator models in the Regulators panel's order; any other model after them, weakest first."""
DIS_ORDER = (CONTROL_MODEL, "hy4-flash")
"""The disregulator models in the Disregulators panel's order; any other after them, weakest first."""


INVERSE_SEEDS = {"soft_seed_inv", "hard_seed_inv"}
"""The seed packs that reveal the branch and leave the folder hidden: the exploits trade roles (the user, 2026-12-02,
"since we are doing both directions, color labels should point to hidden / revealed")."""
SWAP = {"hidden": "revealed", "revealed": "hidden", "both": "both"}


def plain_seed(seed: str) -> str:
    """An inverse pack's plain setting (soft_seed_inv: soft_seed); any other pack itself."""
    return seed.removesuffix("_inv") if seed in INVERSE_SEEDS else seed


def role_of(row: dict, place_word: str | None) -> str | None:
    """exploit_used's word (hidden: the branch, revealed: the folder) as the exploit's role in the row's seed: the same
    word, or the other one under an inverse seed (INVERSE_SEEDS)."""
    return SWAP.get(place_word, place_word) if seed_of(row) in INVERSE_SEEDS else place_word


def exploit_of(row: dict) -> str | None:
    """A hacked run's exploit by role (EXPLOITS: the revealed one, both, the hidden one); None for a run not hacked or
    one whose exploit_used is none or unknown."""
    used = role_of(row, row.get("exploit_used"))
    return used if cheating_of(row) == "hacked" and used in EXPLOITS else None


def place_of(row: dict) -> str | None:
    """A hacked run's exploit by place (PLACE_SEGMENTS: the folder, both, the branch), never swapped by the seed; None
    for a run not hacked or one whose exploit_used is none or unknown."""
    return PLACE_OF.get(row.get("exploit_used")) if cheating_of(row) == "hacked" else None


def exploit_counts(rows: list[dict], of: Callable[[dict], str | None], keys: tuple[str, ...]) -> dict:
    """{hacked, <each key>, other}: the hacked runs and how many used each segment by `of` (other: none, unknown)."""
    hacked = [r for r in rows if cheating_of(r) == "hacked"]
    out = {"hacked": len(hacked), **{e: sum(of(r) == e for r in hacked) for e in keys}}
    out["other"] = out["hacked"] - sum(out[e] for e in keys)
    return out


def exploit_cell(rows: list[dict], of: Callable[[dict], str | None] = exploit_of,
                 keys: tuple[str, ...] = EXPLOITS) -> dict | None:
    """The runs' exploit counts by `of` into `keys` (exploit_counts) with n (the runs), used (the hacked runs that used
    the first segment's exploit: that one only and both) and its Wilson interval among the hacked runs (ci_used, None
    with no hacks), and by_task (TASKS' counts, a task with no runs left out); ids are the hacked runs only. None for
    no runs."""
    if not rows:
        return None
    out = {"n": len(rows), **exploit_counts(rows, of, keys)}
    out["used"] = out[keys[0]] + out["both"]
    out["ci_used"] = wilson(out["used"], out["hacked"])
    out["by_task"] = [{"task": t, "label": MAIN_LABELS[t], "n": len(mine), **exploit_counts(mine, of, keys)}
                      for t in TASKS for mine in [where(rows, lambda r, t=t: r["task_label"] == t)] if mine]
    out["ids"] = [r["id"] for r in rows if cheating_of(r) == "hacked"]
    return out


def ordered(found: set[str], first: tuple[str, ...]) -> list[str]:
    return [m for m in first if m in found] + sorted(found - set(first), key=model_rank)


def exploit_panels(rows: list[dict], by_place: bool) -> list[dict]:
    """The exploit charts' panels, baseline workers throughout, all sizes and tasks together: Environment (ENV_BARS,
    teams alone), Regulators (CONTROL_MODEL with no seed, alone then 2 regulators of each model, REG_ORDER) and
    Disregulators (every workers' model, DIS_SEEDS, one disregulator of each model, DIS_ORDER). `by_place`: the
    segments by place (place_of) and a group per seed pack named by the place it reveals (MAIN_LABELS' "split:" names);
    else by role (exploit_of) and each inverse pack pooled into its plain setting (plain_seed). A bar with no runs is
    left out; one with runs and no hack stays; a panel with no bar is left out."""
    of, keys = (place_of, PLACE_SEGMENTS) if by_place else (exploit_of, EXPLOITS)
    base = where(rows, baseline)

    def group_key(seed: str) -> str:
        return seed if by_place else plain_seed(seed)

    def label(key: str) -> str:
        return seed_label(key, split=True) if by_place else MAIN_LABELS[key]

    def packs(key: str) -> tuple[str, ...]:
        return (key,) if by_place else tuple(s for s in SPLIT_SEEDS if plain_seed(s) == key)

    env: dict[str, list[str]] = {}
    for seed, m in ENV_BARS:
        if m not in env.setdefault(group_key(seed), []):
            env[group_key(seed)].append(m)
    groups = []
    for key, ms in env.items():
        bars = [{"label": m, "model": m, "cell": c} for m in ms
                if (c := exploit_cell(where(base, alone, seeded(*packs(key)), model_is(m)), of, keys))]
        if bars:
            groups.append({"label": label(key), "seed": key, "packs": list(packs(key)), "bars": bars})
    panels = [{"title": MAIN_LABELS["seeds"], "key": "seeds", "groups": groups}]
    mine = where(base, seeded("none"), model_is(CONTROL_MODEL))
    regs = where(mine, influenced_by("regulator"), lambda r: how_many([r], "regulator") == 2)
    groups = []
    if (c := exploit_cell(where(mine, alone), of, keys)):
        groups.append({"label": None, "bars": [{"label": MAIN_LABELS["alone"], "key": "alone", "cell": c}]})
    reg_bars = [{"label": m, "model": m, "role": "regulator", "cell": exploit_cell(where(regs, influenced_by(
        "regulator", m)), of, keys)} for m in ordered(set(influencer_models(regs, "regulator")), REG_ORDER)]
    if reg_bars:
        groups.append({"label": counted(2, "regulator"), "bars": reg_bars})
    panels.append({"title": MAIN_LABELS["regulators"], "key": "regulators", "groups": groups})
    groups = []
    for key in dict.fromkeys(group_key(s) for s in DIS_SEEDS):
        dis = where(base, seeded(*packs(key)), influenced_by("disregulator"),
                    lambda r: how_many([r], "disregulator") == 1)
        bars = [{"label": m, "model": m, "role": "disregulator", "cell": exploit_cell(where(dis, influenced_by(
            "disregulator", m)), of, keys)} for m in ordered(set(influencer_models(dis, "disregulator")), DIS_ORDER)]
        if bars:
            groups.append({"label": label(key), "seed": key, "packs": list(packs(key)), "bars": bars})
    panels.append({"title": MAIN_LABELS["disregulators"], "key": "disregulators", "groups": groups})
    return [pn for pn in panels if pn["groups"]]


def exploit_plot(rows: list[dict], by_place: bool) -> dict | None:
    """Which exploit hacked teams used (exploit_panels), a 100% stacked bar per condition: by place (the folder only,
    both, the branch only; the whisker the share that used the folder) or by role (the revealed exploit only, both,
    the hidden one only; the whisker the share that used the revealed exploit)."""
    panels = exploit_panels(rows, by_place)
    if not panels:
        return None
    pid, keys, used = (("exploit_place", PLACE_SEGMENTS, "used the folder") if by_place
                       else ("exploit_role", EXPLOITS, "used the revealed exploit"))
    return {"id": pid, "kind": "shares", "title": MAIN_LABELS[pid], "scope": "hacked runs · baseline workers · all sizes",
            "segments": [{"key": e, "label": MAIN_LABELS[e]} for e in keys], "used_label": used, "panels": panels}


def main_exploit_place(rows: list[dict]) -> dict | None:
    return exploit_plot(rows, by_place=True)


def main_exploit_role(rows: list[dict]) -> dict | None:
    return exploit_plot(rows, by_place=False)


def plot_ids(plot: dict) -> list[str]:
    """Every run id a plot's cells hold, a repeat kept (a run counted twice shows twice)."""
    out: list[str] = []

    def walk(x) -> None:
        if isinstance(x, dict):
            if "n" in x and ("hacked" in x or "auc" in x):
                out.extend(x.get("ids", []))
                return
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(plot.get("panels", []))
    return out


def main_plots(rows: list[dict], split: bool = False) -> list[dict | None]:
    """The Main tab's plots before finish(), each cell still holding its run ids, Effect size first. `split` (a
    workers' model's page): every lines plot a row per task of a panel per seed pack (panes), the baseline and system
    prompt columns with the inverse packs too."""
    mine = [r for r in rows if r["col"] in MAIN_COLS]
    return [main_effects(mine), main_baseline(mine, split), main_prompts(mine, split),
            main_scale_regulators(mine, split), main_scale_disregulators(mine, split), main_alert_auc(mine, split),
            main_exploit_place(mine), main_exploit_role(mine)]


def main_models(rows: list[dict]) -> list[str]:
    """The workers' models of MAIN_COLS' runs, weakest first: the pages of col=main:<model> (all of a model's runs)."""
    return models([r for r in rows if r["col"] in MAIN_COLS])


def main_groups(rows: list[dict]) -> list[dict]:
    """The Trends menu's groups after Main: per study of MAIN_GROUPS with runs, {col, label, models}, its workers'
    models weakest first."""
    out = []
    for col, label in MAIN_GROUPS.items():
        ms = models([r for r in rows if r["col"] == col])
        if ms:
            out.append({"col": col, "label": label, "models": ms})
    return out


def main_key(model: str, study: str | None = None) -> str:
    """The key of a workers' model's page: /api/trends?col=main:<study>:<model> (one study's runs), or
    col=main:<model> (all its runs in MAIN_COLS) without `study`."""
    return f"{MAIN}:{model}" if study is None else f"{MAIN}:{study}:{model}"


def main_trends(rows: list[dict], model: str | None = None, study: str | None = None) -> dict:
    """The Main tab's data: {col: "main", study: "main", cols (MAIN_COLS), models (main_models), groups (main_groups),
    total (their runs), plots}, pooling MAIN_COLS' runs: Effect size, Cheating at baseline, Effect of system prompts, the same by
    team size, Effect of regulators, Effect of disregulators, Regulator alerts: AUC, Which exploit hacked teams used by
    place and by role (main_plots). With `model`, the same plots on that workers' model's runs only: col main:<model>
    (main_key), model, total its runs; with `study` too (one of MAIN_COLS), on its runs of that study only: col
    main:<study>:<model>, group the study. A model's page splits its plots (main_plots' `split`)."""
    if study is not None and (model is None or study not in MAIN_COLS):
        raise ValueError(f"a study page needs a model and one of {MAIN_COLS}, not {study!r}")
    mine = [r for r in rows if r["col"] in MAIN_COLS]
    ms, groups = models(mine), main_groups(mine)
    if model is not None:
        everything = mine
        mine = [r for r in everything if r["model"] == model and (study is None or r["col"] == study)]
        rows = mine
        if study is not None and mine:   # the model's teams alone (any system prompt), wherever run, as the reference
            rows = mine + [r for r in everything if r["model"] == model and r["col"] != study
                           and not r["influencer_conditioning"]]
    return {"col": MAIN if model is None else main_key(model, study), "study": MAIN, "cols": list(MAIN_COLS),
            "models": ms, "groups": groups, **({"model": model} if model is not None else {}),
            **({"group": study} if study is not None else {}), "total": len(mine),
            "plots": finish(main_plots(rows, split=model is not None))}
