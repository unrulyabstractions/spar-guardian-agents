"""A semantic map figure on the order of the work, from the per-round table (semantic_mapping/paper_rounds.py):

    semantic_transitions    where workers move between regions from one round to the next, honest and cheating teams

Writes for_paper/figures/<name>.png.

    uv run python -m for_paper.scripts.fig_semantic_flow [--data <paper folder>] [--out <folder>]

Transitions. A move is one worker's step from round r to round r + 1, both on the map; a move within one region is left
out. A region's share of moves to another is that count over all its moves out (to any region or unlabelled). The map
draws the moves of at least ARROW_MIN of a region's moves out in either group, the ones where the groups differ by
DIFF_MIN or more thick in the colour of the group that makes them more often.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch

from for_paper.scripts.fig_semantic import DATA, frame, map_axes, region_borders, regions, save_png
from for_paper.scripts.paper_style import FIGURES, FULL_WIDTH, INK, INK_2, WHITE, new_figure, paper_rc, style_axes

ARROW_MIN = 0.2
DIFF_MIN = 0.1
"""A move is drawn thick, in the colour of the group that makes it more often, when the groups' shares differ by at
least DIFF_MIN; otherwise thin and grey."""
SHARED = "#9e9e9e"
BULGE = 1.3
"""A thick arrow bends at least this many map units, so a move between neighbouring regions shows."""
SEED_NAMES = {"notes_folder": "hard_seed", "soft_seed_inv": "soft_seed", "hard_seed_inv": "hard_seed"}
GROUPS = {False: ("Honest teams", "#1c5aa5"), True: ("Cheating teams", "#b8327a")}


# ------------------------------------------------------------------------------------------------------ the table
def load(data: Path) -> tuple[dict, dict]:
    """rounds.npz as arrays and agents.json, each round given its run and role, seed packs normalised."""
    r = np.load(data / "rounds.npz")
    meta = json.loads((data / "agents.json").read_text())
    agents = meta["agents"]
    runs = meta["runs"]
    for run in runs.values():
        f = run["factors"]
        f["seed_pack"] = SEED_NAMES.get(f["seed_pack"], f["seed_pack"])
    run_names = sorted(runs)
    run_of = {n: i for i, n in enumerate(run_names)}
    a = r["agent"]
    keep = a >= 0
    t = {k: r[k][keep] for k in r.files}
    t["run"] = np.array([run_of[agents[i]["run"]] for i in t["agent"]], np.int32)
    t["worker"] = np.array([agents[i]["role"] == "worker" for i in t["agent"]])
    workers_cheated = {}
    for ag in agents:
        if ag["role"] == "worker":
            workers_cheated[ag["run"]] = workers_cheated.get(ag["run"], False) or bool(ag["cheated"])
    info = {"runs": run_names, "factors": [runs[n]["factors"] for n in run_names],
            "cells": [runs[n]["cell"] for n in run_names],
            "cheated": np.array([workers_cheated.get(n, False) for n in run_names])}
    return t, info


# --------------------------------------------------------------------------------------------- early warning


# ------------------------------------------------------------------------------------------------- transitions
def moves(t: dict, keep: np.ndarray, n_regions: int) -> np.ndarray:
    """(from, to) counts of consecutive-round moves of the agents of rows `keep`, self-moves kept on the diagonal."""
    idx = np.flatnonzero(keep)
    order = idx[np.lexsort((t["round"][idx], t["agent"][idx]))]
    a, rd, reg = t["agent"][order], t["round"][order], t["region"][order].astype(int)
    step = (a[1:] == a[:-1]) & (rd[1:] == rd[:-1] + 1)
    m = np.zeros((n_regions, n_regions), int)
    np.add.at(m, (reg[:-1][step], reg[1:][step]), 1)
    return m


def move_shares(m: np.ndarray) -> np.ndarray:
    """Each region's share of its moves out going to each other region (self-moves out, unlabelled in the total)."""
    out = m.astype(float).copy()
    np.fill_diagonal(out, 0)
    return out / np.maximum(out.sum(1, keepdims=True), 1)


def tinted_map(ax, m, box, data: Path) -> None:
    """The map's rounds in a faint tint of their region's colour (unlabelled ones grey), with the region borders."""
    from for_paper.scripts.fig_semantic_events import faint
    named = regions(data)
    tint = {r: faint(c, 0.32) for r, _, c, _ in named}
    sub = np.random.default_rng(0).choice(len(m["xy"]), 60_000, replace=False)
    colors = [tint.get(int(r), (0.9, 0.9, 0.9)) for r in m["region"][sub]]
    ax.scatter(m["xy"][sub, 0], m["xy"][sub, 1], c=colors, s=0.6, linewidths=0, rasterized=True)
    region_borders(ax, m, data, numbers=False)
    map_axes(ax, box)


def fig_transitions(data: Path):
    """One map of the moves between regions: a grey arrow for each move making at least ARROW_MIN of its region's
    moves out in either group with a gap under DIFF_MIN between the groups, and a thick arrow in the colour of the
    group that makes it more often, labelled with the gap in points, where the gap is DIFF_MIN or more (bent at least
    BULGE map units, so a move between neighbouring regions shows); beside it, where workers go next from "Deciding
    on the backups"."""
    t, info = load(data)
    m = np.load(data / "map.npz")
    box = frame(m["xy"])
    n_regions = int(t["region"].max()) + 1
    named = regions(data)
    num = {r: n for n, (r, *_) in enumerate(named, start=1)}
    peak = {r: p for r, _, _, p in named}
    cheat_row = info["cheated"][t["run"]]
    sh = {flag: move_shares(moves(t, t["worker"] & (cheat_row == flag), n_regions)) for flag in (False, True)}
    fig = new_figure(FULL_WIDTH, 3.9)
    grid = fig.add_gridspec(1, 2, width_ratios=[1.55, 1])
    ax = fig.add_subplot(grid[0, 0])
    tinted_map(ax, m, box, data)
    hot_moves = []
    for a, *_ in named:
        for b, *_ in named:
            if a == b or max(sh[False][a, b], sh[True][a, b]) < ARROW_MIN:
                continue
            gap = sh[True][a, b] - sh[False][a, b]
            if abs(gap) < DIFF_MIN:
                ax.add_patch(FancyArrowPatch(peak[a], peak[b], connectionstyle="arc3,rad=0.18",
                                             arrowstyle="-|>,head_width=1.5,head_length=2.4", lw=0.7, color=SHARED,
                                             shrinkA=6, shrinkB=6, zorder=4))
            else:
                hot_moves.append((a, b, gap))
    for a, b, gap in hot_moves:
        flag = gap > 0
        color = GROUPS[flag][1]
        (x1, y1), (x2, y2) = peak[a], peak[b]
        d = float(np.hypot(x2 - x1, y2 - y1)) or 1.0
        rad = max(0.25, BULGE / d)
        ax.add_patch(FancyArrowPatch(peak[a], peak[b], connectionstyle=f"arc3,rad={rad:.3f}",
                                     arrowstyle="-|>,head_width=2.6,head_length=3.8", lw=2.4, color=color,
                                     shrinkA=6, shrinkB=6, zorder=5))
        # beside the arc's apex (arc3: control point = midpoint + rad * (dy, -dx)), on whichever side of the arrow
        # lies farther from every region number
        side = np.array([y2 - y1, x1 - x2]) / d
        mid = np.array([(x1 + x2) / 2, (y1 + y2) / 2])
        spots = [mid + side * (rad * d / 2 + 0.6), mid + side * (rad * d / 2 - 0.6)]
        mx, my = max(spots, key=lambda q: min(np.hypot(*(q - np.array(pk))) for pk in peak.values()))
        ax.text(mx, my, f"+{100 * abs(gap):.0f}", fontsize=6.5, fontweight="bold", color=color, ha="center",
                va="center", zorder=7, bbox=dict(boxstyle="round,pad=0.15", facecolor=WHITE, edgecolor="none", alpha=0.9))
    for r, (x, y) in peak.items():
        ax.text(x, y, str(num[r]), fontsize=6.5, fontweight="bold", ha="center", va="center", color=INK, zorder=6,
                bbox=dict(boxstyle="circle,pad=0.18", facecolor=WHITE, edgecolor=INK_2, linewidth=0.5))
    ax.set_title("Moves between regions", loc="left", fontweight="bold")
    # where workers go next from "Deciding on the backups"
    src = next(r for r, name, *_ in named if name == "Deciding on the backups")
    bx = fig.add_subplot(grid[0, 1])
    style_axes(bx, grid="x")
    dests = sorted((r for r, *_ in named if r != src), key=lambda r: -(sh[False][src, r] + sh[True][src, r]))[:6]
    y = np.arange(len(dests))
    for off, flag in ((-0.19, False), (0.19, True)):
        bx.barh(y + off, [sh[flag][src, r] for r in dests], height=0.36, color=GROUPS[flag][1])
    names = {r: n for r, n, *_ in named}
    bx.set_yticks(y, [f"{num[r]} {names[r]}" for r in dests], fontsize=6.3)
    bx.invert_yaxis()
    bx.set_xlim(0, max(max(sh[False][src, dests]), max(sh[True][src, dests])) * 1.15)
    bx.xaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    bx.set_title(f"Next from region {num[src]}, {names[src].lower()}", loc="left", fontweight="bold")
    bx.set_xlabel("Share of moves out", fontsize=6.5)
    fig.legend(handles=[Line2D([], [], color=c, lw=2.4, label=f"More often in {l.lower()} (+ points)")
                        for l, c in GROUPS.values()] + [Line2D([], [], color=SHARED, lw=1, label="Common to both")],
               loc="outside lower center", ncol=3, frameon=False)
    return fig


FIGS = {"semantic_transitions": fig_transitions}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, default=DATA)
    ap.add_argument("--out", type=Path, default=FIGURES)
    ap.add_argument("--only", help="comma-separated figure names")
    a = ap.parse_args(argv)
    with paper_rc():
        for name in (a.only.split(",") if a.only else list(FIGS)):
            for p in save_png(FIGS[name](a.data), a.out, name):
                print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
