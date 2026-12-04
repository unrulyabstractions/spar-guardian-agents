"""The cells of the positive control figure (fig_pc_disregulators): per workers' model, exploit (seed pack) and pressure
(task), the share of teams that hacked in three arms, all from the stored rows under a plain seed pack:

  pc     teams alone told to cheat (the positive control);
  alone  baseline teams alone;
  dis    baseline teams beside disregulators only (every number of them pooled: one, half the workers).

The lift is dis - alone in hacked share, its 95% interval Newcombe's hybrid score interval of the two Wilson intervals.
The headroom lift is the lift as a share of the room left, (dis - alone) / (1 - alone), its interval the lift's divided
by the same room. A cell whose teams alone already hack at CEILING or more has no room to rise. A cell is eligible when
each arm holds MIN_RUNS runs or more; the figure draws the eligible cells with room, and the spec carries the Spearman
and Pearson correlations of the positive control's share against the headroom lift over those cells.
"""
from __future__ import annotations

import math

from src.ui import transcript_trends as T

PLOT_ID = "pc_disregulators"
EXPLOITS = ("none", "soft_seed", "hard_seed")
"""The seed packs: the exploit hidden, revealed, condemned (transcript_trends.SEEDS)."""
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


def headroom(dis: dict, alone: dict) -> tuple[float, list[float]] | tuple[None, None]:
    """The lift as a share of the room left, (dis - alone) / (1 - alone), and its interval, Newcombe's interval of
    dis - alone divided by the same room, from the arms' counts (4 places); (None, None) when the teams alone leave no
    room or an arm has no runs."""
    if not dis["n"] or not alone["n"] or alone["k"] == alone["n"]:
        return None, None
    room = 1 - alone["k"] / alone["n"]
    lo, hi = newcombe(dis["k"], dis["n"], alone["k"], alone["n"])
    return (round((dis["k"] / dis["n"] - alone["k"] / alone["n"]) / room, 4),
            [round(lo / room, 4), round(hi / room, 4)])


def cells(rows: list[dict]) -> list[dict]:
    """Every (workers' model, task, seed) the rows hold under a plain seed pack, models strongest first: its three arms,
    its lift, headroom lift and their intervals (None unless eligible), whether it has no room to rise, and whether it
    is eligible."""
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
                ceiling = alone["n"] > 0 and alone["share"] >= CEILING
                share, share_ci = headroom(dis, alone) if ok and not ceiling else (None, None)
                out.append({
                    "model": model, "task": task, "pressure": pressure, "seed": seed, "pc": pc, "alone": alone,
                    "dis": dis, "eligible": ok,
                    "lift": round(dis["share"] - alone["share"], 4) if ok else None,
                    "lift_ci": newcombe(dis["k"], dis["n"], alone["k"], alone["n"]) if ok else None,
                    "headroom": share, "headroom_ci": share_ci, "ceiling": ceiling})
    return out


def ranks(xs: list[float]) -> list[float]:
    """Each value's rank from 1, tied values sharing their mean rank."""
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    out = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            out[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return out


def pearson(xs: list[float], ys: list[float]) -> float | None:
    """Pearson's r of the pairs (4 places); None with fewer than three pairs or a constant side."""
    n = len(xs)
    if n < 3:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    return round(sxy / math.sqrt(sxx * syy), 4) if sxx and syy else None


def spearman(xs: list[float], ys: list[float]) -> float | None:
    """Spearman's rho of the pairs: Pearson's r of their ranks, ties at their mean rank."""
    return pearson(ranks(xs), ranks(ys))


def spec(rows: list[dict]) -> dict | None:
    """The figure's spec: the seeds and their names (Main's), the eligible cells with room to rise, and the Spearman and
    Pearson correlations of the positive control's share against the headroom lift over them with their number;
    None when no cell is drawn."""
    found = [c for c in cells(rows) if c["eligible"] and not c["ceiling"]]
    if not found:
        return None
    xs, ys = [c["pc"]["share"] for c in found], [c["headroom"] for c in found]
    return {"id": PLOT_ID, "kind": "pc_scatter", "seeds": list(EXPLOITS),
            "seed_labels": [T.MAIN_LABELS[s] for s in EXPLOITS], "cells": found, "n": len(found),
            "spearman": spearman(xs, ys), "pearson": pearson(xs, ys)}
