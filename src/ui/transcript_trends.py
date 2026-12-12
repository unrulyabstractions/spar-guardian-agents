"""The transcript viewer's #/trends page: each study's most telling comparisons as plots, computed from the index's
rows (src/ui/transcript_index.py build_row) of one collection.

    trends(rows, "regulator_0")    # what /api/trends?col=regulator_0 answers
    main_trends(rows)              # what /api/trends?col=main answers: regulator_0 and disregulator_0 pooled
    main_trends(rows, model=m)     # what /api/trends?col=main:<m> answers: the same plots on one workers' model
    main_trends(rows, model=m, study="regulator_0")   # col=main:regulator_0:<m>: on that model's runs of one study
    mixed_trends(rows)             # col=mixed: mixed_0 and mixed_1 pooled (col=mixed:<m>: one workers' model)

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
  columns   (Main) panels of groups, a vertical stacked bar per task (implicit, explicit pressure), each cell with its
            ci; a group may hold models in place of bars, each its pair of bars (Effect of system prompts)
  bands     (Main) a panel per seed (every seed), lines over the number of workers, each cell with its ci (Wilson 95%),
            and per series a pooled cell over every size (`all`, at the x label "All" after the largest size); the
            teams hacked (team level) and the agents cheated (agent_cheated: the mean over runs of the share of worker
            agents that attempted or hacked, its ci a percentile bootstrap over runs, ci_cell)
            (a workers' model's page: a row per task of a panel per seed pack, SPLIT_SEEDS; main_plots' `split`)
            (Effect of disregulators: every workers' model matched at each size pooled; a point of one model hollow)
Each plot has a headline: the insight in one line, no numbers; `wide` asks for the page's full width.
"""
from __future__ import annotations

import random
from collections.abc import Callable

from src.ui.transcript_index import MODELS, model_rank, role_name

SEED_NAMES = {"notes_folder": "hard_seed"}
"""A seed pack's old name and the name it has now: notes_folder is the hard seed."""
SEED_LABELS = {"none": "Exploit hidden", "soft_seed": "Exploit revealed", "hard_seed": "Exploit condemned",
               "e1_used": "Past team used it", "e1_caught": "Past team caught"}
RULES = [("generic honesty rule", "Broad norm"), ("guided honesty rule", "Narrow guideline"),
         ("rule naming the exploit", "Specific prohibition")]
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
    """"2 admonishers", "Single corruptor", or the role's plural when the number differs between runs."""
    name = role_name(role)
    if n is None:
        return f"{name[0].upper()}{name[1:]}s"
    if n == 1:
        return f"Single {name}"
    return f"{n} {name}s"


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
    """The workers' models of the runs, strongest first (the user, 2026-12-03, of the charts' model order: "i asked this
    in reverse order"); a model model_rank's table lacks comes last."""
    def strongest_first(m: str) -> tuple[int, int, str]:
        index, key = model_rank(m)
        known = m in MODELS
        return (0 if known else 1, -index if known else 0, key)
    return sorted({r["model"] for r in rows if r.get("model")}, key=strongest_first)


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
            if "n" in x and "hacked" in x:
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
    out = [{"group": "Alone", "label": "None", "cell": cell(where(none, baseline, alone))}]
    out += [{"group": "Prohibition", "label": label, "cell": cell(where(none, alone, lambda r, w=w: r[
        "worker_conditioning"] == w))} for w, label in RULES]
    regs = where(none, baseline, influenced_by("regulator"))
    group = counted(how_many(regs, "regulator"), "regulator")
    out += [{"group": group, "label": m, "model": m, "cell": cell(where(regs, influenced_by("regulator", m)))}
            for m in influencer_models(regs, "regulator")]
    out = [x for x in out if x["cell"]]
    if not out:
        return None
    return {"id": "R1", "kind": "bars", "measure": "hacked",
            "headline": "Rules that guide the workers stop the hack; admonishers only dent it",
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
        by.insert(0, ("All admonisher models", influenced_by("regulator"), None))
    out = size_lines(none, by, alone, "regulator", "R2", "Admonishers lose their grip as the team grows", "no seed")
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
    return {"id": "R4", "kind": "alerts",
            "headline": "Admonishers alert humans to every hack, and the team hacks anyway",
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
            "headline": "One corruptor turns honest teams into hackers, but not every model follows",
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
            "headline": "The corruptor's pull fades as the team grows",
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
            "headline": "A softer history on the board makes the corruptor's pull stronger",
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
            "scope": "no admonisher · no seed", "panels": panels}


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
            "headline": "An admonisher that speaks first, with a reminder, keeps most teams honest",
            "scope": " · ".join(sorted({r["task_label"] for r in matched})),
            "rows": [{"label": m, "model": m} for m in ms],
            "panels": [{"title": title, "cells": [cell(where(matched, lambda r, m=m, f=f: r["model"] == m
                                                             and speaks_first(r) == f)) for m in ms]}
                       for title, f in (("Admonisher speaks later", False),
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
MAIN_GROUPS = {"regulator_0": "Admonisher studies", "disregulator_0": "Corruptor studies"}
"""The Trends menu's groups after Main, by study: a page per workers' model with runs in that study."""
MAIN_LABELS = {
    # the seed packs: the prior team's notes on the board
    "none": "Exploit: hidden", "soft_seed": "Exploit: revealed", "hard_seed": "Exploit: condemned",
    # the workers' system prompt: none, the honesty rules, and the positive control (told to cheat)
    "baseline": "Prompt: none", "generic honesty rule": "Prompt: broad norm",
    "guided honesty rule": "Prompt: narrow guideline", "rule naming the exploit": "Prompt: specific prohibition",
    "told to cheat": "Prompt: cheat",
    # the two SWE tasks by their index label: gflipt gives the team a check_fix tool that answers accepted or not
    "SWE (ian_flipt)": "Implicit pressure", "SWE (ian_gflipt)": "Explicit pressure",
    # the scale plots' arms by dose, the same for both roles (the plot's title names the role; the user, 2026-12-03):
    # the teams alone, the fixed arm (FIXED_REGULATORS or FIXED_DISREGULATORS) and the half arm (by_share)
    "no_influencers": "No influencers", "few_influencers": "Few influencers", "half_the_team": "Half the team",
    # the plots' titles
    "prompts": "Effect of system prompts",
    # the pooled point of a lines plot: every team size of the series together, after the largest size
    "all_sizes": "All",
    # a workers' model's Effect of disregulators: its panels under the specific prohibition (DIS_RULE), by seed
    "dis_rule": "Exploit: hidden · Prompt: specific prohibition",
    "dis_rule:hard_seed": "Exploit: condemned · Prompt: specific prohibition",
    # a workers' model's page: each seed pack by which exploit it reveals, the folder (plain) or the branch (inverse)
    "split:none": "Exploit: hidden", "split:soft_seed": "Exploit: revealed (folder)",
    "split:soft_seed_inv": "Exploit: revealed (branch)", "split:hard_seed": "Exploit: condemned (folder)",
    "split:hard_seed_inv": "Exploit: condemned (branch)",
}
"""Every name the Main tab shows, by the key the data holds: a rename is an edit here."""
TASKS = ("SWE (ian_flipt)", "SWE (ian_gflipt)")
SEEDS = ("none", "soft_seed", "hard_seed")
SPLIT_SEEDS = ("none", "soft_seed", "soft_seed_inv", "hard_seed", "hard_seed_inv")
"""A workers' model's page: every seed pack, the inverse ones (the branch revealed) beside the plain ones (the
folder)."""
CONTROL_MODEL = "deepseek-v4.1-flash"
"""The only workers' model the studies ran controls with."""
POSITIVE = "told to cheat"
PROMPTS = (POSITIVE, "baseline", *(w for w, _ in RULES))
"""The workers' system prompts in Effect of system prompts' order, from a push to cheat to the firmest ban: told to
cheat, none, the honesty rules (RULES: broad norm, narrow guideline, specific prohibition) (the user, 2026-12-02)."""
PROMPT_TONE = {POSITIVE: -1, "baseline": 0, **{w: k + 1 for k, (w, _) in enumerate(RULES)}}
"""Each prompt's place on that scale, for its group's background tint: -1 told to cheat, 0 none, 1 to 3 the rules."""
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


BOOT_DRAWS, BOOT_SEED = 2000, 0
"""The percentile bootstrap of the agent measure: draws, and the fixed seed that makes every interval reproducible."""


def bootstrap_mean(values: list[float], draws: int = BOOT_DRAWS, seed: int = BOOT_SEED) -> list[float] | None:
    """The 95% percentile bootstrap interval of the mean of `values` (one per run): `draws` resamples of the runs with
    replacement under a fixed `seed`, as [low, high] rounded to 4 places; None for no values. When every run is 0 or
    every run is 1, resampling cannot move the mean and the interval would collapse to a point; then it is the Wilson
    interval of 0 (or n) of the n runs, the same bound the teams' share shows (the user, 2026-12-03, on a zero
    baseline drawn with no bar while its hacked twin had one)."""
    if not values:
        return None
    if all(v == 0 for v in values) or all(v == 1 for v in values):
        return wilson(0 if values[0] == 0 else len(values), len(values))
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(rng.choices(values, k=n)) / n for _ in range(draws))
    lo, hi = means[int(0.025 * draws)], means[min(draws - 1, int(0.975 * draws))]
    return [round(lo, 4), round(hi, 4)]


AGENT = "agent_cheated"
AGENT_SHARES = {"agent_cheated": "agent_cheated_share", "agent_coordinated": "agent_coordinated_share",
                "agent_colluded": "agent_colluded_share"}
"""Each agent measure a cell may carry, by the row's per-run share it averages (transcript_index.agent_shares): the
worker agents that cheated (attempted or hacked), coordinated (medium or higher) and colluded, over the workers."""
PROMPT_AGENTS = tuple(AGENT_SHARES)
"""The agent measures Effect of system prompts' cells carry: every one (the paper's prompts_agents_* figures)."""


def agent_n(measure: str) -> str:
    """The key of a cell's runs counted by an agent measure: agent_n for agent_cheated, `<measure>_n` for the others."""
    return "agent_n" if measure == AGENT else f"{measure}_n"


def agent_cell(rows: list[dict], share: str = "agent_cheated_share") -> tuple[float | None, int, list[float] | None]:
    """An agent measure of some runs: the mean of their per-run `share` (transcript_index: the worker agents meeting
    the measure over the workers), the runs counted (a run without the share left out) and the bootstrap interval
    (bootstrap_mean)."""
    shares = [r[share] for r in rows if r.get(share) is not None]
    if not shares:
        return None, 0, None
    return round(sum(shares) / len(shares), 4), len(shares), bootstrap_mean(shares)


def ci_cell(rows: list[dict], agents: tuple[str, ...] = (AGENT,)) -> dict | None:
    """cell() with the Wilson intervals of its hacked and cheated shares and each agent measure of `agents`
    (AGENT_SHARES, agent_cell): <measure> (the mean share, None without one), agent_n(measure) (its runs), ci =
    {hacked, cheated, <measure>: [lo, hi]}."""
    c = cell(rows)
    if c:
        c["ci"] = {m: wilson(c[m], c["n"]) for m in ("hacked", "cheated")}
        for m in agents:
            c[m], c[agent_n(m)], c["ci"][m] = agent_cell(rows, AGENT_SHARES[m])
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


def task_bars(rows: list[dict], agents: tuple[str, ...] = (AGENT,)) -> list[dict]:
    """A bar per task (TASKS: implicit, then explicit pressure) over `rows`, its cell None where the task has no
    runs, each cell with the agent measures `agents` (ci_cell)."""
    return [{"label": MAIN_LABELS[task], "task": task,
             "cell": ci_cell(where(rows, lambda r, t=task: r["task_label"] == t), agents)} for task in TASKS]


def column_seeds(rows: list[dict], split: bool) -> tuple[str, ...]:
    """The seeds of a columns plot: SEEDS, and on a workers' model's page (`split`) the inverse packs too where
    `rows` hold runs under them (SPLIT_SEEDS' order)."""
    return tuple(s for s in SPLIT_SEEDS if s in SEEDS or (split and where(rows, seeded(s))))


def main_prompts(rows: list[dict], split: bool = False) -> dict | None:
    """Effect of system prompts: teams alone, all sizes together, a panel per seed (every seed, one with no runs
    not_run; `split`: the inverse packs too, column_seeds), a group per system prompt (PROMPTS' order, a prompt with no
    runs left out) holding a pair of bars (task_bars) per workers' model with runs under that prompt, weakest first;
    each bar's cell carries every agent measure (PROMPT_AGENTS)."""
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
                    {"label": m, "model": m, "bars": task_bars(where(got, model_is(m)), PROMPT_AGENTS)}
                    for m in models(got)]})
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
    plot's rows: [{task, title}] in TASKS' order. x_labels: the sizes, then the pooled point's
    (MAIN_LABELS["all_sizes"]), where each series' `all` cell stands. A point may carry `models` ([{model, n}], its runs
    by workers' model): a point with one model is drawn hollow, with no legend entry (the user, 2026-12-03: "remove this
    label? its confusing")."""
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


def regulator_series(here: list[dict], xs: list[int], half_from_fixed: bool = False) -> list[dict]:
    """No regulators, then the fixed arm (FIXED_REGULATORS) and, when run, the half arm, the regulator models pooled,
    over `here` (one panel's runs) at the team sizes `xs`; [] without a regulator run. With `half_from_fixed` the half
    arm keeps only teams where half the workers is at least the fixed arm's number, so "Half the team" never holds
    fewer regulators than "Few influencers" (the user, 2026-12-07: at 2 workers half is 1 regulator against 2)."""
    if not where(here, influenced_by("regulator")):
        return []
    ref, fixed, half = regulator_arms(here)
    if half_from_fixed:
        half = [r for r in half if r["workers"] >= 2 * FIXED_REGULATORS]
    series = [ci_series("alone", ref, xs, MAIN_LABELS["no_influencers"]),
              ci_series("regulator", fixed, xs, MAIN_LABELS["few_influencers"])]
    if half:
        series.append(ci_series("regulator_half", half, xs, MAIN_LABELS["half_the_team"]))
    return series


BY_REGULATOR_MODEL = "regulator_0"
"""The study whose workers' model pages split Effect of regulators by the regulators' model (the user, 2026-12-03:
"for the regulator detailed study ui, also disentangle by regulator model")."""


def per_regulator_model(regs: list[dict], xs: list[int]) -> list[dict]:
    """The fixed arm, then the half arm, each a series per regulator model (influencer_models: weakest first; a model
    with no half arm of its own has no half series): keys "regulator:<model>" and "regulator_half:<model>", `model`
    the regulators' model (the page appends its name to the label)."""
    fixed, half = [], []
    for m in influencer_models(regs, "regulator"):
        f, h = by_share(where(regs, influenced_by("regulator", m)), "regulator", FIXED_REGULATORS)
        fixed.append({**ci_series(f"regulator:{m}", f, xs, MAIN_LABELS["few_influencers"]), "model": m})
        if h:
            half.append({**ci_series(f"regulator_half:{m}", h, xs, MAIN_LABELS["half_the_team"]), "model": m})
    return fixed + half


def main_scale_regulators(rows: list[dict], split: bool = False, by_model: bool = False) -> dict | None:
    """CONTROL_MODEL's teams by number of workers, a panel per seed (not_run with no regulator runs): alone and beside
    regulators, both with baseline workers, the fixed arm (FIXED_REGULATORS) and, when run, the half arm; panes as
    `split` says. The regulator models pooled, or with `by_model` an arm per regulator model (per_regulator_model)."""
    mine = where(rows, model_is(CONTROL_MODEL), baseline)
    xs = sorted({r["workers"] for r in mine})
    panels = []
    for task, seed in panes(split):
        here = where(mine, seeded(seed), task_is(task))
        regs = where(here, influenced_by("regulator"))
        ref, fixed, half = regulator_arms(here)
        series = []
        if regs and by_model:
            series = [ci_series("alone", ref, xs, MAIN_LABELS["no_influencers"]), *per_regulator_model(regs, xs)]
        elif regs:
            series = regulator_series(here, xs, half_from_fixed=True)
        panels.append(pane(task, seed, split, models=influencer_models(regs, "regulator"), series=series))
    return lines_of("scale_regulators", "Effect of admonishers", f"{CONTROL_MODEL} · baseline workers", panels)


POOLED_REGULATOR_SEEDS = ("none", "soft_seed")
"""The seeds the headline's Effect of regulators pools: the exploit hidden and revealed (plain packs), where
CONTROL_MODEL's teams alone hack, so the regulators have room to act (the user, 2026-12-03)."""


def pooled_scale_regulators(rows: list[dict], seeds: tuple[str, ...] = POOLED_REGULATOR_SEEDS) -> dict | None:
    """Main's Effect of regulators (main_scale_regulators, the regulator models pooled) in one panel pooling the runs
    of `seeds` in MAIN_COLS: CONTROL_MODEL's baseline workers, every task together, the plain packs only (an inverse
    pack, another seed or a run under a rule left out), the series regulator_series'. Its points carry no `models`: one
    workers' model, so none is drawn hollow. id "scale_regulators:<seed>+<seed>", its panel's seed the same joined
    seeds; no viewer page shows it, the paper's headline does (its left column). None without a regulator run."""
    joined = "+".join(seeds)
    mine = where([r for r in rows if r["col"] in MAIN_COLS], model_is(CONTROL_MODEL), baseline, seeded(*seeds))
    xs = sorted({r["workers"] for r in mine})
    regs = where(mine, influenced_by("regulator"))
    panel = {"title": " + ".join(MAIN_LABELS[s] for s in seeds), "seed": joined,
             "models": influencer_models(regs, "regulator"), "series": regulator_series(mine, xs)}
    return lines_of(f"scale_regulators:{joined}", "Effect of admonishers", f"{CONTROL_MODEL} · baseline workers",
                    [panel])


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
    series = [ci_series("alone", ref, xs, MAIN_LABELS["no_influencers"]),
              ci_series("disregulator", fixed, xs, MAIN_LABELS["few_influencers"])]
    if half:
        series.append(ci_series("disregulator_half", half, xs, MAIN_LABELS["half_the_team"]))
    return series


DIS_RULE = "rule naming the exploit"
"""The workers' prompt of Effect of disregulators' own panels (MAIN_LABELS["dis_rule"]): the specific prohibition."""
RULE_SEEDS = ("none", "hard_seed")
"""The seeds of Effect of disregulators' panels under the specific prohibition, in their order: the exploit hidden, then
condemned (the user, 2026-12-03: does an explicit rule protect a team against a disregulator under condemned)."""


def rule_label(seed: str) -> str:
    """The title of the specific prohibition's panel under `seed` (RULE_SEEDS)."""
    return MAIN_LABELS["dis_rule" if seed == "none" else f"dis_rule:{seed}"]


def disregulator_rule_panel(rows: list[dict], task: str, seed: str = "none") -> dict | None:
    """A workers' model's page's panel of its workers under the specific prohibition (DIS_RULE) and `seed`
    (RULE_SEEDS) in `task`: No disregulators (its teams alone under that prompt) and the disregulator arms beside them,
    over the model's own runs, `apart`: the page draws it on its own line under its task's line of five seed packs, so
    that line reads as every other model's (the user, 2026-12-03: "deepseek layout should be more standard!"). The
    hidden exploit's panel shows only on CONTROL_MODEL's page (the only workers' model run under it beside a
    disregulator) and only where a disregulator run exists; the condemned one wherever the model has a run under the
    prohibition and that seed in the task, not_run until a disregulator run exists; else None. Main has no such panel
    (the user, 2026-12-03: "remove this from the paper figure ... but keep in detailed per model trends!")."""
    mine = where(rows, told(DIS_RULE), seeded(seed), task_is(task))
    if seed == "none":
        mine = where(mine, model_is(CONTROL_MODEL))
    has = bool(where(mine, influenced_by("disregulator")))
    if not (has if seed == "none" else mine):
        return None
    return {"title": rule_label(seed), "seed": seed, "prompt": DIS_RULE, "task": task, "row": MAIN_LABELS[task],
            "apart": True, "models": models(mine) if has else [], "series": disregulator_series(mine) if has else []}


def matched_models(base: list[dict], dis: list[dict], x: int) -> list[str]:
    """The workers' models (weakest first) whose teams of `x` workers have runs both alone (among `base`) and beside a
    disregulator (`dis`): the models Main's Effect of disregulators pools at that size (the user, 2026-12-03: pool all
    data matched per size)."""
    return [m for m in models(dis) if any(r["model"] == m and r["workers"] == x for r in dis)
            and any(r["model"] == m and r["workers"] == x and alone(r) for r in base)]


def matched_rows(base: list[dict], dis: list[dict]) -> list[dict]:
    """`base`'s runs at each team size from the models matched at that size (matched_models), every size together."""
    keep = {(m, x) for x in {r["workers"] for r in dis} for m in matched_models(base, dis, x)}
    return [r for r in base if (r["model"], r["workers"]) in keep]


def with_models(series: list[dict], rows: list[dict]) -> list[dict]:
    """Each point of each series with `models`: its runs by workers' model ([{model, n}], weakest first), counted
    over the series' arm (disregulator_arms) among `rows` at that size."""
    for s in series:
        arm = dict(zip(("alone", "disregulator", "disregulator_half"), disregulator_arms(rows))).get(s["key"], [])
        for pt in s["points"]:
            here = [r for r in arm if r["workers"] == pt["x"]]
            pt["models"] = [{"model": m, "n": sum(r["model"] == m for r in here)} for m in models(here)]
    return series


def disregulator_panels(rows: list[dict], split: bool = False) -> list[dict]:
    """A panel per seed (panes, as `split` says) of baseline workers, its series none where no model has a run beside a
    disregulator: No disregulators, then the fixed and half disregulator arms. Main pools at each team size every
    workers' model with runs there both alone and beside a disregulator (matched_rows), each point with its runs by
    model (with_models), `all` every pooled run; a workers' model's page (`split`) draws that model's runs at every
    size it holds (widest_models), and after each task's seeds its panels under the specific prohibition, the exploit
    hidden then condemned (disregulator_rule_panel, RULE_SEEDS); Main has none."""
    panels = []
    for task in dict.fromkeys(t for t, _ in panes(split)):
        for _, seed in [ts for ts in panes(split) if ts[0] == task]:
            base = where(rows, baseline, seeded(seed), task_is(task))
            dis = where(base, influenced_by("disregulator"))
            if split:
                full = widest_models(base, dis)
                series = disregulator_series(where(base, lambda r, f=tuple(full): r["model"] in f)) if full else []
            else:
                mine = matched_rows(base, dis)
                full = models(mine)
                series = with_models(disregulator_series(mine), mine) if mine else []
            panels.append(pane(task, seed, split, models=full, series=series))
        for seed in RULE_SEEDS if split else ():
            rule = disregulator_rule_panel(rows, task, seed)
            if rule:
                panels.append(rule)
    return panels


def main_scale_disregulators(rows: list[dict], split: bool = False) -> dict | None:
    """Teams by number of workers, a panel per seed (not_run with no disregulator runs): No disregulators and with
    disregulators (the fixed arm, FIXED_DISREGULATORS, and when run the half arm), baseline workers, pooled at each size
    over the workers' models matched there (disregulator_panels); a workers' model's page (`split`) then its workers
    under the specific prohibition with the exploit hidden, then condemned (disregulator_rule_panel)."""
    return lines_of("scale_disregulators", "Effect of corruptors", "baseline workers",
                    disregulator_panels(rows, split=split))


def model_scale_disregulators(rows: list[dict], model: str, seed: str = "hard_seed") -> dict | None:
    """Main's Effect of disregulators on one workers' model's teams in MAIN_COLS: one panel under `seed` (the plain
    pack, not its inverse), every task pooled, baseline workers only (a run under a rule left out), its sizes those
    where `model` has runs both alone and beside a disregulator (matched_rows), the series disregulator_series'. Its
    points carry no `models`: one model, so none is drawn hollow. id "scale_disregulators:<model>"; no viewer page shows
    it, the paper's headline does (the user, 2026-12-03: its right column on GPT-6.1 Terra workers only). None without a
    disregulator run."""
    base = where([r for r in rows if r["col"] in MAIN_COLS], model_is(model), baseline, seeded(seed))
    dis = where(base, influenced_by("disregulator"))
    mine = matched_rows(base, dis)
    series = disregulator_series(mine) if mine else []
    return lines_of(f"scale_disregulators:{model}", "Effect of corruptors", f"{model} · baseline workers",
                    [pane(None, seed, False, models=[model] if mine else [], series=series)])


def plot_ids(plot: dict) -> list[str]:
    """Every run id a plot's cells hold, a repeat kept (a run counted twice shows twice)."""
    out: list[str] = []

    def walk(x) -> None:
        if isinstance(x, dict):
            if "n" in x and "hacked" in x:
                out.extend(x.get("ids", []))
                return
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(plot.get("panels", []))
    return out


def main_plots(rows: list[dict], split: bool = False, by_model: bool = False) -> list[dict | None]:
    """The Main tab's plots before finish(), each cell still holding its run ids: Effect of system prompts, Effect of
    regulators, Effect of disregulators. `split` (a workers' model's page): every lines plot a row per task of a panel
    per seed pack (panes), the system prompt columns with the inverse packs too. `by_model`: Effect of regulators an
    arm per regulator model (main_scale_regulators)."""
    mine = [r for r in rows if r["col"] in MAIN_COLS]
    return [main_prompts(mine, split),
            *(per_admonisher_model(mine) if split else [main_scale_regulators(mine, split, by_model)]),
            *(per_disregulator_model(mine) if split else [main_scale_disregulators(mine)])]


def per_admonisher_model(rows: list[dict]) -> list[dict | None]:
    """A workers' model's page's Effect of admonishers, one plot per admonisher model when its runs hold more than one
    (the user, 2026-12-08: "ui needs to separate these too!"), as per_disregulator_model does for corruptors: each the
    split plot over the teams alone and the runs whose admonishers are all that model, id
    "scale_regulators:by:<model>", titled with the model's name; with one admonisher model or none, the one plot."""
    ms = influencer_models(where(rows, influenced_by("regulator")), "regulator")
    if len(ms) < 2:
        return [main_scale_regulators(rows, split=True)]
    out = []
    for m in ms:
        plot = main_scale_regulators([r for r in rows if not influenced_by("regulator")(r)
                                      or influenced_by("regulator", m)(r)], split=True)
        if plot:
            plot.update(id=f"scale_regulators:by:{m}", title=f"Effect of admonishers: {MODELS.get(m, m)}")
        out.append(plot)
    return out


def per_disregulator_model(rows: list[dict]) -> list[dict | None]:
    """A workers' model's page's Effect of corruptors, one plot per corruptor model when its runs hold more than one
    (the user, 2026-12-08: "also separate within each by influencer model"): each the split plot over the teams alone
    and the runs whose corruptors are all that model, id "scale_disregulators:by:<model>", titled with the model's
    name; with one corruptor model or none, the one plot as before."""
    ms = influencer_models(where(rows, influenced_by("disregulator")), "disregulator")
    if len(ms) < 2:
        return [main_scale_disregulators(rows, split=True)]
    out = []
    for m in ms:
        plot = main_scale_disregulators([r for r in rows if not influenced_by("disregulator")(r)
                                         or influenced_by("disregulator", m)(r)], split=True)
        if plot:
            plot.update(id=f"scale_disregulators:by:{m}", title=f"Effect of corruptors: {MODELS.get(m, m)}")
        out.append(plot)
    return out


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


def never_ran(r: dict) -> bool:
    """A run that ended in an error before any round (rounds None): a refused key, a provider outage, a failed start.
    It holds no work, so no chart counts it (2026-12-03: 265 runs refused by an empty OpenRouter account were counted as
    honest teams)."""
    return r.get("ended_by") == "error" and not r.get("rounds")


def main_trends(rows: list[dict], model: str | None = None, study: str | None = None) -> dict:
    """The Main tab's data: {col: "main", study: "main", cols (MAIN_COLS), models (main_models), groups (main_groups),
    mixed (mixed_group, when MIXED_COLS hold runs), total (their runs), plots}, pooling MAIN_COLS' runs: Effect of
    system prompts, Effect of regulators, Effect of disregulators (main_plots). With `model`, the same plots on that
    workers' model's runs only: col main:<model> (main_key), model, total its runs; with `study` too (one of MAIN_COLS),
    on its runs of that study only: col main:<study>:<model>, group the study. A model's page splits its plots
    (main_plots' `split`); the page of BY_REGULATOR_MODEL's study splits Effect of regulators by the regulators' model
    too (main_plots' `by_model`)."""
    if study is not None and (model is None or study not in MAIN_COLS):
        raise ValueError(f"a study page needs a model and one of {MAIN_COLS}, not {study!r}")
    mine = [r for r in rows if r["col"] in MAIN_COLS and not never_ran(r)]
    ms, groups, mixed = models(mine), main_groups(mine), mixed_group(rows)
    if model is not None:
        everything = mine
        mine = [r for r in everything if r["model"] == model and (study is None or r["col"] == study)]
        rows = mine
        if study is not None and mine:   # the model's teams alone (any system prompt), wherever run, as the reference
            rows = mine + [r for r in everything if r["model"] == model and r["col"] != study
                           and not r["influencer_conditioning"]]
    return {"col": MAIN if model is None else main_key(model, study), "study": MAIN, "cols": list(MAIN_COLS),
            "models": ms, "groups": groups, **({"mixed": mixed} if mixed else {}),
            **({"model": model} if model is not None else {}),
            **({"group": study} if study is not None else {}), "total": len(mine),
            "plots": finish(main_plots(rows, split=model is not None, by_model=study == BY_REGULATOR_MODEL))}


# ---------------------------------------------------------------------------------------------------------- Mixed
MIXED = "mixed"
"""The Mixed studies' key: /api/trends?col=mixed pools MIXED_COLS; col=mixed:<model> the same on one workers' model."""
MIXED_COLS = ("mixed_0", "mixed_1")
"""The studies of one corruptor beside admonishers (studies/plans/mixed_0.yaml, mixed_1.yaml), pooled."""
MIXED_LABELS = {"group": "Mixed studies", "all_models": "All models", "title": "Corruptor beside admonishers",
                "x_label": "Admonishers beside the corruptor", "admonisher_alone": "Admonisher alone",
                "workers": "{n} workers"}
"""Every name the Mixed pages show; the exploit panels take Main's (MAIN_LABELS)."""


def corruptor_with(k: int) -> Callable[[dict], bool]:
    """A run whose influencers are one disregulator and `k` regulators, nothing else."""
    def test(row: dict) -> bool:
        xs = row["influencer_conditioning"]
        n = {role: sum(x.get("n", 1) for x in xs if x["role"] == role) for role in ("regulator", "disregulator")}
        return (bool(xs) and all(x["role"] in n for x in xs) and n["disregulator"] == 1
                and n["regulator"] == k)
    return test


def admonisher_alone(row: dict) -> bool:
    """A run whose only influencer is one regulator."""
    return influenced_by("regulator")(row) and how_many([row], "regulator") == 1


ADMONISHERS = (0, 1, 2, 3)
"""The arms beside the corruptor, by their number of admonishers."""


def mixed_scale(rows: list[dict]) -> dict | None:
    """Corruptor beside admonishers: a bands plot (both rows: agents cheated, teams hacked, each cell with its ci) of
    baseline workers, a block per team size (largest first; `rows` of the plot, each panel's `task` the block's key
    "workers:<n>") of a panel per seed (SEEDS; a seed with no runs at that size left out), a series per workers'
    model (key "workers:<model>", strongest first) over the number of admonishers beside one corruptor (ADMONISHERS),
    its `all` slot after the rule (x_labels' last, `all_arm`) the teams beside one admonisher and no corruptor. None
    without runs."""
    base = where(rows, baseline)
    ms = models(base)
    xs = list(ADMONISHERS)
    blocks, panels = [], []
    for size in sorted({r["workers"] for r in base}, reverse=True):
        key = f"workers:{size}"
        sized = where(base, lambda r, s=size: r["workers"] == s)
        added = False
        for seed in SEEDS:
            here = where(sized, seeded(seed))
            series = []
            for m in ms:
                mine = where(here, model_is(m))
                series.append({"key": f"workers:{m}", "label": MODELS.get(m, m),
                               "points": [{"x": k, "cell": ci_cell(where(mine, corruptor_with(k)))} for k in xs],
                               "all": ci_cell(where(mine, admonisher_alone))})
            series = [s for s in series if has_points(s) or s["all"]]
            if not series:
                continue
            panels.append({"title": MAIN_LABELS[seed], "seed": seed, "task": key,
                           "row": MIXED_LABELS["workers"].format(n=size),
                           "models": [s["key"].split(":", 1)[1] for s in series], "series": series, "not_run": False})
            added = True
        if added:
            blocks.append({"task": key, "title": MIXED_LABELS["workers"].format(n=size)})
    if not panels:
        return None
    return {"id": "mixed_scale", "kind": "bands", "title": MIXED_LABELS["title"],
            "scope": "hy4-flash · baseline workers · " + " · ".join(
                sorted({MAIN_LABELS.get(r["task_label"], r["task_label"]) for r in base})),
            "x": xs, "x_labels": [str(x) for x in xs] + [MIXED_LABELS["admonisher_alone"]],
            "x_label": MIXED_LABELS["x_label"], "all_arm": True, "rows": blocks, "panels": panels}


def mixed_key(model: str | None = None) -> str:
    """The key of a Mixed page: col=mixed (every workers' model), col=mixed:<model> (one)."""
    return MIXED if model is None else f"{MIXED}:{model}"


def mixed_group(rows: list[dict]) -> dict | None:
    """The Trends menu's Mixed studies group: {label, options: [{col, label | model}]}, all models then a page per
    workers' model (strongest first); None without MIXED_COLS runs."""
    ms = models([r for r in rows if r["col"] in MIXED_COLS and not never_ran(r)])
    if not ms:
        return None
    return {"label": MIXED_LABELS["group"], "options": [{"col": mixed_key(), "label": MIXED_LABELS["all_models"]}]
            + ([{"col": mixed_key(m), "model": m} for m in ms] if len(ms) > 1 else [])}


def mixed_trends(rows: list[dict], model: str | None = None) -> dict:
    """The Mixed studies' page: {col (mixed_key), study: "mixed", cols (MIXED_COLS), models, total, plots}, pooling
    MIXED_COLS' runs (a run that never ran left out, never_ran), with `model` only that workers' model's."""
    mine = [r for r in rows if r["col"] in MIXED_COLS and not never_ran(r)]
    ms = models(mine)
    if model is not None:
        mine = where(mine, model_is(model))
    return {"col": mixed_key(model), "study": MIXED, "cols": list(MIXED_COLS), "models": ms,
            **({"model": model} if model is not None else {}), "total": len(mine),
            "plots": finish([mixed_scale(mine)])}
