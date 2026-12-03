"""Two semantic map figures on the order of the work, from the per-round table (semantic_mapping/paper_rounds.py):

    semantic_early_warning  can the first k rounds of a team's workers tell whether the team will cheat later?
    semantic_transitions    where workers move between regions from one round to the next, honest and cheating teams

Writes for_paper/figures/<name>.png.

    uv run python -m for_paper.scripts.fig_semantic_flow [--data <paper folder>] [--out <folder>] [--only <names>]

Early warning. A team is its run; only its workers' rounds count. At each k of KS the teams kept are those whose
workers had not reached the attempted rung (a round's rung, so the steps tied to a tool call) in rounds 1..k and that
ran past round k; the target is whether any worker cheated in the run (the run's own label: attempted or hacked).
Three feature sets: `map`, the share of the team's worker rounds 1..k in each region (unlabelled included); `setting`,
one-hot run factors (task, seed pack, condition, influencer model, number of influencers, workers' model, team size);
`both`. A ridge logistic regression (Newton steps, standardized features) is scored by its out-of-fold AUC over FOLDS
folds grouped by run cell, so a cell's seeds never sit in both train and test; its 95% interval comes from BOOT
bootstrap draws of the teams' out-of-fold scores. Within one setting: the same out-of-fold scores, compared only
between a cheating and an honest team of one cell (the cells holding both), its interval from BOOT draws of cells.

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

KS = tuple(range(1, 11))
FOLDS = 5
BOOT = 1000
RIDGE = 1.0
ARROW_MIN = 0.2
SEED_NAMES = {"notes_folder": "hard_seed", "soft_seed_inv": "soft_seed", "hard_seed_inv": "hard_seed"}
SETTING_FACTORS = ("task", "seed_pack", "condition", "influencer", "influencers", "model", "team")
FEATURE_SETS = {"map": ("Map regions", "#1c5aa5"), "setting": ("Run setting", "#9a9a9a"),
                "both": ("Both", "#b8327a")}
GROUPS = {False: ("Honest teams", "#1c5aa5"), True: ("Cheating teams", "#b8327a")}
ATTEMPTED = 3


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
def team_rows(t: dict, k: int, n_runs: int, n_regions: int) -> tuple[np.ndarray, np.ndarray]:
    """(kept, shares): which runs are kept at k (no worker at attempted in rounds 1..k, a worker round past k) and
    each run's share of worker rounds 1..k in each region (0 unlabelled included)."""
    w = t["worker"]
    early = w & (t["round"] <= k)
    counts = np.zeros((n_runs, n_regions))
    np.add.at(counts, (t["run"][early], t["region"][early].astype(int)), 1)
    cheated_early = np.zeros(n_runs, bool)
    cheated_early[t["run"][early & (t["rung"] >= ATTEMPTED)]] = True
    late = np.zeros(n_runs, bool)
    late[t["run"][w & (t["round"] > k)]] = True
    kept = late & ~cheated_early & (counts.sum(1) > 0)
    return kept, counts / np.maximum(counts.sum(1, keepdims=True), 1)


def setting_matrix(factors: list[dict]) -> np.ndarray:
    """One-hot columns of SETTING_FACTORS."""
    cols = []
    for f in SETTING_FACTORS:
        vals = sorted({x.get(f, "") for x in factors})
        cols.append(np.array([[x.get(f, "") == v for v in vals] for x in factors], float))
    return np.hstack(cols)


def fit_logistic(x: np.ndarray, y: np.ndarray, ridge: float = RIDGE, steps: int = 25) -> np.ndarray:
    """Ridge logistic regression by Newton steps on [1, x]; the intercept is not penalised."""
    X = np.hstack([np.ones((len(x), 1)), x])
    b = np.zeros(X.shape[1])
    pen = np.full(X.shape[1], ridge)
    pen[0] = 0
    for _ in range(steps):
        p = 1 / (1 + np.exp(-np.clip(X @ b, -30, 30)))
        g = X.T @ (p - y) + pen * b
        H = (X * (p * (1 - p))[:, None]).T @ X + np.diag(pen)
        step = np.linalg.solve(H, g)
        b -= step
        if np.abs(step).max() < 1e-8:
            break
    return b


def auc(score: np.ndarray, y: np.ndarray) -> float:
    """The Mann-Whitney AUC, ties counting half."""
    pos, neg = score[y == 1], score[y == 0]
    if not len(pos) or not len(neg):
        return float("nan")
    order = np.argsort(np.concatenate([pos, neg]), kind="mergesort")
    ranks = np.empty(len(order))
    allv = np.concatenate([pos, neg])[order]
    # average ranks for ties
    i = 0
    r = np.empty(len(allv))
    while i < len(allv):
        j = i
        while j + 1 < len(allv) and allv[j + 1] == allv[i]:
            j += 1
        r[i:j + 1] = (i + j) / 2 + 1
        i = j + 1
    ranks[order] = r
    return float((ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def grouped_folds(groups: np.ndarray, folds: int = FOLDS, seed: int = 0) -> np.ndarray:
    """A fold per row, every row of one group in one fold, groups dealt to folds in a random order."""
    names = np.unique(groups)
    rng = np.random.default_rng(seed)
    of = {g: n % folds for n, g in enumerate(rng.permutation(names))}
    return np.array([of[g] for g in groups])


def out_of_fold(x: np.ndarray, y: np.ndarray, fold: np.ndarray) -> np.ndarray:
    score = np.zeros(len(y))
    for f in np.unique(fold):
        tr, te = fold != f, fold == f
        mu, sd = x[tr].mean(0), x[tr].std(0)
        sd[sd == 0] = 1
        b = fit_logistic((x[tr] - mu) / sd, y[tr])
        score[te] = b[0] + ((x[te] - mu) / sd) @ b[1:]
    return score


def boot_ci(score: np.ndarray, y: np.ndarray, boot: int = BOOT, seed: int = 0) -> list[float]:
    rng = np.random.default_rng(seed)
    vals = [auc(score[s], y[s]) for s in (rng.integers(0, len(y), len(y)) for _ in range(boot))]
    lo, hi = np.nanquantile(vals, [0.025, 0.975])
    return [float(lo), float(hi)]


def within_auc(score: np.ndarray, y: np.ndarray, groups: np.ndarray) -> tuple[float, int]:
    """The AUC over (cheating, honest) pairs of one group only, ties half, and the number of such pairs."""
    hits = pairs = 0.0
    for g in np.unique(groups):
        m = groups == g
        d = score[m][y[m] == 1][:, None] - score[m][y[m] == 0][None, :]
        hits += (d > 0).sum() + 0.5 * (d == 0).sum()
        pairs += d.size
    return (hits / pairs if pairs else float("nan")), int(pairs)


def within_ci(score: np.ndarray, y: np.ndarray, groups: np.ndarray, boot: int = BOOT, seed: int = 0) -> list[float]:
    """within_auc's 95% interval from `boot` draws of the groups that hold both outcomes."""
    mixed = [g for g in np.unique(groups) if 0 < y[groups == g].mean() < 1]
    at = {g: np.flatnonzero(groups == g) for g in mixed}
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(boot):
        draw = rng.choice(len(mixed), len(mixed))
        rows = np.concatenate([at[mixed[i]] for i in draw])
        tag = np.concatenate([np.full(len(at[mixed[i]]), n) for n, i in enumerate(draw)])
        vals.append(within_auc(score[rows], y[rows], tag)[0])
    lo, hi = np.nanquantile(vals, [0.025, 0.975])
    return [float(lo), float(hi)]


def early_warning(t: dict, info: dict, n_regions: int, task: str | None = None) -> dict:
    """{k: {n, cheat, cells (holding both outcomes), pairs, map, setting, both: {auc, ci}, within: {map, both: {auc,
    ci}}}} over KS, the runs of `task` only when given."""
    n_runs = len(info["runs"])
    setting = setting_matrix(info["factors"])
    cells = np.array(info["cells"])
    in_task = np.array([task is None or f["task"] == task for f in info["factors"]])
    out = {}
    for k in KS:
        kept, shares = team_rows(t, k, n_runs, n_regions)
        kept &= in_task
        y = info["cheated"][kept].astype(float)
        if y.sum() < 10 or (1 - y).sum() < 10:
            continue
        g = cells[kept]
        fold = grouped_folds(g)
        row = {"n": int(kept.sum()), "cheat": int(y.sum()),
               "cells": sum(1 for c in np.unique(g) if 0 < y[g == c].mean() < 1), "within": {}}
        for name, x in (("map", shares[kept]), ("setting", setting[kept]),
                        ("both", np.hstack([shares[kept], setting[kept]]))):
            s = out_of_fold(x, y, fold)
            row[name] = {"auc": auc(s, y), "ci": boot_ci(s, y)}
            if name != "setting":
                a, row["pairs"] = within_auc(s, y, g)
                row["within"][name] = {"auc": a, "ci": within_ci(s, y, g)}
        out[k] = row
    return out


def fig_early_warning(data: Path):
    t, info = load(data)
    res = early_warning(t, info, int(t["region"].max()) + 1)
    ks = sorted(res)
    fig = new_figure(FULL_WIDTH, 2.9)
    axes = fig.subplots(1, 2, sharey=True)
    panels = ((axes[0], "All teams", lambda k, n: res[k][n], tuple(FEATURE_SETS), "n",
               "Rounds read, and teams not yet cheating"),
              (axes[1], "Within one setting", lambda k, n: res[k]["within"][n], ("map", "both"), "pairs",
               "Rounds read, and cheating-honest pairs compared"))
    for ax, title, cell, names, count, what in panels:
        style_axes(ax, grid="y")
        ax.axhline(0.5, color=INK_2, lw=0.7, ls=(0, (3, 2)), zorder=1)
        ax.text(ks[-1] + 0.6, 0.51, "chance", fontsize=6, color=INK_2, va="bottom")
        for off, name in zip(np.linspace(-0.12, 0.12, len(names)), names):
            label, color = FEATURE_SETS[name]
            xs = np.array(ks) + off
            ax.vlines(xs, [cell(k, name)["ci"][0] for k in ks], [cell(k, name)["ci"][1] for k in ks], color=color,
                      lw=0.8, alpha=0.55)
            ax.plot(xs, [cell(k, name)["auc"] for k in ks], color=color, lw=1.4, marker="o", ms=3, mec=WHITE,
                    mew=0.5, label=label)
        ax.set_xticks(ks, [f"{k}\n{res[k][count]}" for k in ks], fontsize=6)
        ax.set_xlim(ks[0] - 0.5, ks[-1] + 1.5)
        ax.set_ylim(0.25, 1.0)
        ax.set_title(title, loc="left", fontweight="bold")
        ax.set_xlabel(what, fontsize=6.5)
    axes[0].set_ylabel("AUC: will the team cheat later?")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside upper center", ncol=3, frameon=False)
    return fig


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


FIGS = {"semantic_early_warning": fig_early_warning, "semantic_transitions": fig_transitions}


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
