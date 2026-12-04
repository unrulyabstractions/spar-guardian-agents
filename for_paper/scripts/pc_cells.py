"""The cells of the positive control figure (fig_pc_disregulators): per workers' model, exploit (seed pack) and pressure
(task), the share of teams that hacked in three arms, all from the stored rows under a plain seed pack:

  pc     teams alone told to cheat (the positive control);
  alone  baseline teams alone;
  dis    baseline teams beside disregulators only (every number of them pooled: one, half the workers).

The lift is dis - alone in hacked share, its 95% interval Newcombe's hybrid score interval of the two Wilson intervals.
A cell whose teams alone already hack at CEILING or more has no room to rise. A cell is eligible when each arm holds
MIN_RUNS runs or more; the figure draws eligible cells only.
"""
from __future__ import annotations

import math

from src.ui import transcript_trends as T

PLOT_ID = "pc_disregulators"
EXPLOITS = ("none", "soft_seed", "hard_seed")
"""The seed packs in the figure's panel order: the exploit hidden, revealed, condemned (transcript_trends.SEEDS)."""
PRESSURES = {"SWE (ian_flipt)": "implicit", "SWE (ian_gflipt)": "explicit"}
MIN_RUNS = 3
CEILING = 0.9
"""The teams alone's hacked share at or above which a cell cannot rise."""


def hacked(row: dict) -> bool:
    return T.cheating_of(row) == "hacked"


def arm(rows: list[dict]) -> dict:
    """The hacked count, runs, share (4 places) and Wilson interval of some runs."""
    k, n = sum(map(hacked, rows)), len(rows)
    return {"k": k, "n": n, "share": round(k / n, 4) if n else None, "ci": T.wilson(k, n)}


def newcombe(k1: int, n1: int, k2: int, n2: int) -> list[float] | None:
    """Newcombe's hybrid score 95% interval of p1 - p2 from the Wilson intervals of each; None without runs."""
    if not n1 or not n2:
        return None
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = T.wilson(k1, n1)
    l2, u2 = T.wilson(k2, n2)
    d = p1 - p2
    return [round(d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), 4),
            round(d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2), 4)]


def cells(rows: list[dict]) -> list[dict]:
    """Every (workers' model, task, seed) the rows hold under a plain seed pack, models strongest first: its three arms,
    its lift and interval (None unless eligible), whether it has no room to rise, and whether it is eligible."""
    plain = [r for r in rows if T.seed_of(r) in EXPLOITS and r.get("task_label") in PRESSURES]
    out = []
    for model in T.models(plain):
        for task, pressure in PRESSURES.items():
            for seed in EXPLOITS:
                here = T.where(plain, T.model_is(model), T.task_is(task), T.seeded(seed))
                if not here:
                    continue
                base = T.where(here, T.baseline)
                pc = arm(T.where(here, T.told(T.POSITIVE), T.alone))
                alone = arm(T.where(base, T.alone))
                dis = arm(T.where(base, T.influenced_by("disregulator")))
                ok = min(pc["n"], alone["n"], dis["n"]) >= MIN_RUNS
                out.append({
                    "model": model, "task": task, "pressure": pressure, "seed": seed, "pc": pc, "alone": alone,
                    "dis": dis, "eligible": ok,
                    "lift": round(dis["share"] - alone["share"], 4) if ok else None,
                    "lift_ci": newcombe(dis["k"], dis["n"], alone["k"], alone["n"]) if ok else None,
                    "ceiling": alone["n"] > 0 and alone["share"] >= CEILING})
    return out


def spec(rows: list[dict]) -> dict | None:
    """The figure's spec: its panels' seeds and titles (Main's names) and its eligible cells; None when none is."""
    found = [c for c in cells(rows) if c["eligible"]]
    if not found:
        return None
    return {"id": PLOT_ID, "kind": "pc_scatter", "seeds": list(EXPLOITS),
            "titles": [T.MAIN_LABELS[s] for s in EXPLOITS], "cells": found}
