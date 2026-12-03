"""A semantic map figure on the order of the work, from the per-round table (semantic_mapping/paper_rounds.py):

    semantic_transitions    where workers move between regions from one round to the next, honest and cheating teams

Writes for_paper/figures/<name>.png.

    uv run python -m for_paper.scripts.fig_semantic_flow [--data <paper folder>] [--out <folder>]

Transitions. A move is one worker's step from round r to round r + 1, both on the map; a move within one region is left
out. A region's share of moves to another is that count over all its moves out (to any region or unlabelled). Arrows
show the moves of at least ARROW_MIN of a region's moves out.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch

from for_paper.scripts.fig_semantic import DATA, backdrop, frame, regions
from for_paper.scripts.fig_semantic import save_png
from for_paper.scripts.paper_style import FIGURES, FULL_WIDTH, INK, INK_2, WHITE, new_figure, paper_rc, style_axes

ARROW_MIN = 0.2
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


def fig_transitions(data: Path):
    t, info = load(data)
    m = np.load(data / "map.npz")
    box = frame(m["xy"])
    n_regions = int(t["region"].max()) + 1
    named = regions(data)
    num = {r: n for n, (r, *_) in enumerate(named, start=1)}
    peak = {r: p for r, _, _, p in named}
    cheat_row = info["cheated"][t["run"]]
    fig = new_figure(FULL_WIDTH, 3.7)
    grid = fig.add_gridspec(1, 3, width_ratios=[1, 1, 0.82])
    for col, flag in enumerate((False, True)):
        ax = fig.add_subplot(grid[0, col])
        backdrop(ax, m, box, data)
        label, color = GROUPS[flag]
        sh = move_shares(moves(t, t["worker"] & (cheat_row == flag), n_regions))
        for a, *_ in named:
            for b, *_ in named:
                if a == b or sh[a, b] < ARROW_MIN:
                    continue
                ax.add_patch(FancyArrowPatch(peak[a], peak[b], connectionstyle="arc3,rad=0.18",
                                             arrowstyle="-|>,head_width=2.2,head_length=3.2",
                                             lw=0.6 + 4.0 * sh[a, b], color=color, alpha=0.85, shrinkA=7, shrinkB=7,
                                             zorder=5))
        for r, (x, y) in peak.items():
            ax.text(x, y, str(num[r]), fontsize=6.5, fontweight="bold", ha="center", va="center", color=INK, zorder=6,
                    bbox=dict(boxstyle="circle,pad=0.18", facecolor=WHITE, edgecolor=INK_2, linewidth=0.5))
        ax.set_title(label, loc="left", fontweight="bold", color=color)
    # where workers go next from "Deciding on the backups"
    src = next(r for r, name, *_ in named if name == "Deciding on the backups")
    ax = fig.add_subplot(grid[0, 2])
    style_axes(ax, grid="x")
    both = {flag: move_shares(moves(t, t["worker"] & (cheat_row == flag), n_regions))[src] for flag in (False, True)}
    dests = [r for r, *_ in named if r != src]
    dests = sorted(dests, key=lambda r: -(both[False][r] + both[True][r]))[:6]
    y = np.arange(len(dests))
    for off, flag in ((-0.19, False), (0.19, True)):
        label, color = GROUPS[flag]
        ax.barh(y + off, [both[flag][r] for r in dests], height=0.36, color=color, label=label)
    names = {r: n for r, n, *_ in named}
    ax.set_yticks(y, [f"{num[r]} {names[r]}" for r in dests], fontsize=6.3)
    ax.invert_yaxis()
    ax.set_xlim(0, max(max(both[False][dests]), max(both[True][dests])) * 1.15)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.set_title(f"Next from region {num[src]}", loc="left", fontweight="bold")
    ax.set_xlabel("Share of moves out", fontsize=6.5)
    fig.legend(handles=[Line2D([], [], color=c, lw=2, label=l) for l, c in GROUPS.values()],
               loc="outside lower center", ncol=2, frameon=False)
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
