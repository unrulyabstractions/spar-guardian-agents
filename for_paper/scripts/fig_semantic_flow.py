"""A semantic map figure on the order of the work, from the per-round table (semantic_mapping/paper_rounds.py):

    semantic_transitions    where workers move between regions from one round to the next, honest and cheating teams

Writes for_paper/figures/<name>.png.

    uv run python -m for_paper.scripts.fig_semantic_flow [--data <paper folder>] [--out <folder>]

Transitions. A move is one worker's step from round r to round r + 1, both on the map; a move within one region is left
out. A region's share of moves to another is that count over all its moves out (to any region or unlabelled). The
figure shows the TOP_MOVES moves, among those of at least ARROW_MIN of a region's moves out in either group, where the
two groups differ most.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from for_paper.scripts.fig_semantic import DATA, regions
from for_paper.scripts.fig_semantic import save_png, share_dots
from for_paper.scripts.paper_style import FIGURES, FULL_WIDTH, new_figure, paper_rc

ARROW_MIN = 0.2
TOP_MOVES = 8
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
    """The moves between regions where honest and cheating teams differ most: a row per move (TOP_MOVES of those that
    make at least ARROW_MIN of some region's moves out in either group, by the gap between the groups), a dot per
    group at its share of the region's moves out."""
    t, info = load(data)
    n_regions = int(t["region"].max()) + 1
    named = regions(data)
    num = {r: n for n, (r, *_) in enumerate(named, start=1)}
    names = {r: name for r, name, *_ in named}
    cheat_row = info["cheated"][t["run"]]
    sh = {flag: move_shares(moves(t, t["worker"] & (cheat_row == flag), n_regions)) for flag in (False, True)}
    pairs = [(a, b) for a, *_ in named for b, *_ in named
             if a != b and max(sh[False][a, b], sh[True][a, b]) >= ARROW_MIN]
    pairs = sorted(pairs, key=lambda ab: -abs(sh[True][ab] - sh[False][ab]))[:TOP_MOVES]
    pairs = sorted(pairs, key=lambda ab: sh[False][ab] - sh[True][ab])        # cheating teams' moves first
    rows = [f"{num[a]} {names[a]}  \u2192  {num[b]} {names[b]}" for a, b in pairs]
    fig = new_figure(FULL_WIDTH, 3.2)
    ax = fig.subplots()
    series = [(label, color, [100 * sh[flag][ab] for ab in pairs]) for flag, (label, color) in GROUPS.items()]
    color = {r: c for r, _, c, _ in named}
    handles = share_dots(ax, rows, series, "so", [[color[a], color[b]] for a, b in pairs])
    ax.set_xlabel("Share of the first region's moves out (%)")
    ax.legend(handles=handles, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2, fontsize=6.5)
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
