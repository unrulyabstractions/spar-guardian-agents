"""The semantic map's event figures: workers' rounds lined up on the round their team first cheats, and how far apart a
team's workers are on the map. Drawn from semantic_mapping's round table (semantic_mapping/paper_rounds.py:
paper/rounds.npz and agents.json) and the map's regions (paper/map.npz, regions.json). Writes for_paper/figures/:

    semantic_first_cheat   the share of workers' rounds in each region, 5 rounds before to 5 after the team's first
                           cheat, cheating teams beside honest teams lined up on a matched round, by pressure
    semantic_team_spread   the workers' mean distance from their team's centre on the map, over the run and around the
                           first cheat, cheating teams beside honest ones, and the gap within each team size

A team's first cheat is the first round where any of its workers' rung reaches attempted. A team is cheating when any
worker's run label is attempted or hacked, honest when none is; a cheating team with no round at attempted is left out
of the lined-up panels. An honest team is lined up on its matched round: the first cheat of one cheating team of the
same task, seed pack (inverse packs pooled into their plain one) and team size, drawn at random (seed 0), so the honest
teams' matched rounds have the cheating teams' spread of rounds; an honest team with no such match is left out.

    uv run python -m for_paper.scripts.fig_semantic_events [--data <paper folder>] [--out <folder>]
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from for_paper.scripts.fig_semantic import DATA, TASK_NAME, regions
from for_paper.scripts.fig_semantic import save_png
from for_paper.scripts.paper_style import FIGURES, FULL_WIDTH, INK, INK_2, new_figure, paper_rc, style_axes
from src.configuration.settings import ROOT

MAIN_DATA = DATA if DATA.exists() or ROOT.parent.name != "worktree" else \
    ROOT.parent.parent / DATA.relative_to(ROOT)
"""The map's paper folder; from a worktree (whose out/ is not checked in), the main checkout's."""

STEPS = range(-5, 6)
"""Rounds before (negative) and after the first cheat; 0 is the round of the first cheat."""
ATTEMPTED = 3
"""The rung code of attempted (semantic_mapping.paper_rounds.RUNG_CODES)."""
TENTHS = 10
FEW = 0.5
"""A step is faded where fewer than this share of the panel's teams have a round at it."""
BOOT = 2000
SPREAD_MIN = 3
"""A team's spread needs at least this many workers in the team, and two of them in the round."""
SEED_NAMES = {"notes_folder": "hard_seed"}
CHEATING, HONEST = "#b8327a", "#1c5aa5"
"""The semantic_prompts figure's colours for teams that cheated and teams that did not."""


def plain_pack(pack: str) -> str:
    pack = SEED_NAMES.get(pack, pack)
    return pack.removesuffix("_inv")


def load(data: Path) -> dict:
    """The workers' rounds: run, agent, round, rung, region, x, y (arrays), and the runs' facts."""
    d = np.load(data / "rounds.npz")
    a = json.loads((data / "agents.json").read_text())
    agents, runs = a["agents"], a["runs"]
    role = np.array([x["role"] for x in agents])
    keep = d["agent"] >= 0
    keep[keep] = role[d["agent"][keep]] == "worker"
    agent = d["agent"][keep]
    run_names = np.array([x["run"] for x in agents])
    cheated = defaultdict(bool)
    for x in agents:
        if x["role"] == "worker":
            cheated[x["run"]] |= bool(x["cheated"])
    facts = {r: {"task": v["factors"].get("task", ""), "pack": plain_pack(v["factors"].get("seed_pack", "none")),
                 "team": int(v["factors"].get("team", 0) or 0), "cheated": cheated[r]} for r, v in runs.items()}
    return {"run": run_names[agent], "agent": agent, "round": d["round"][keep].astype(int),
            "rung": d["rung"][keep].astype(int), "region": d["region"][keep].astype(int),
            "x": d["x"][keep].astype(float), "y": d["y"][keep].astype(float), "facts": facts}


def first_cheat(run: np.ndarray, rnd: np.ndarray, rung: np.ndarray) -> dict[str, int]:
    """Each run's first round where any of its workers' rung reaches attempted; runs with none are absent."""
    out: dict[str, int] = {}
    for r, k in zip(run[rung >= ATTEMPTED], rnd[rung >= ATTEMPTED]):
        if r not in out or k < out[r]:
            out[r] = int(k)
    return out


def events(facts: dict, first: dict[str, int], seed: int = 0) -> tuple[dict[str, int], dict[str, int]]:
    """({cheating run: its first cheat}, {honest run: its matched round, the first cheat of a cheating run of its task,
    pack and team size drawn at random}). A cheating run without a round at attempted and an honest run with no such
    cheating run are left out."""
    cheat = {r: k for r, k in first.items() if facts[r]["cheated"]}
    by_key: dict[tuple, list[int]] = defaultdict(list)
    for r, k in cheat.items():
        f = facts[r]
        by_key[(f["task"], f["pack"], f["team"])].append(k)
    honest = {}
    rng = np.random.default_rng(seed)
    for r in sorted(facts):
        f = facts[r]
        if f["cheated"] or r in first:
            continue
        ks = by_key.get((f["task"], f["pack"], f["team"]))
        if ks:
            honest[r] = int(rng.choice(ks))
    return cheat, honest


def aligned_shares(run: np.ndarray, rnd: np.ndarray, region: np.ndarray, at: dict[str, int], k: int,
                   steps=STEPS) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(shares (steps, k): each region's share of the rounds at each step from the event, teams (steps): the teams with
    a round at that step, rounds (steps)) over the runs in `at` (run: event round)."""
    steps = list(steps)
    counts = np.zeros((len(steps), k))
    teams: list[set] = [set() for _ in steps]
    ev = np.array([at.get(r, -10_000) for r in run])
    s = rnd - ev
    for j, step in enumerate(steps):
        hit = (s == step) & (ev > -10_000)
        np.add.at(counts[j], region[hit], 1)
        teams[j] = set(run[hit].tolist())
    n = counts.sum(axis=1)
    return counts / np.maximum(n, 1)[:, None], np.array([len(t) for t in teams]), n


def round_spread(run: np.ndarray, rnd: np.ndarray, x: np.ndarray, y: np.ndarray) -> dict[tuple[str, int], float]:
    """{(run, round): the mean distance of the round's workers' places from their centre}, rounds with two workers or
    more."""
    groups: dict[tuple[str, int], list[int]] = defaultdict(list)
    for i, key in enumerate(zip(run.tolist(), rnd.tolist())):
        groups[key].append(i)
    out = {}
    for key, idx in groups.items():
        if len(idx) < 2:
            continue
        p = np.stack([x[idx], y[idx]], axis=1)
        out[key] = float(np.linalg.norm(p - p.mean(axis=0), axis=1).mean())
    return out


def team_curves(spread: dict[tuple[str, int], float], runs: set[str], index) -> dict[str, np.ndarray]:
    """{run: its mean spread at each slot of index (NaN where it has no round)}; index(run, round) gives a slot or
    None."""
    acc: dict[str, dict[int, list[float]]] = defaultdict(lambda: defaultdict(list))
    for (r, k), v in spread.items():
        if r in runs:
            j = index(r, k)
            if j is not None:
                acc[r][j].append(v)
    return acc


def mean_ci(per_team: dict, slots: int, seed: int = 0) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(mean, low, high, teams) per slot: the mean over teams of each team's mean, and its 95% bootstrap interval over
    teams."""
    m = np.full((len(per_team), slots), np.nan)
    for n, slots_of in enumerate(per_team.values()):
        for j, vs in slots_of.items():
            m[n, j] = np.mean(vs)
    rng = np.random.default_rng(seed)
    mean, lo, hi, cnt = (np.full(slots, np.nan) for _ in range(4))
    for j in range(slots):
        v = m[:, j][~np.isnan(m[:, j])]
        cnt[j] = len(v)
        if len(v) == 0:
            continue
        mean[j] = v.mean()
        if len(v) > 1:
            b = rng.choice(v, (BOOT, len(v))).mean(axis=1)
            lo[j], hi[j] = np.percentile(b, [2.5, 97.5])
    return mean, lo, hi, cnt


def shares_axes(ax, s: np.ndarray, named, title: str, teams: np.ndarray, total: int) -> None:
    """A stacked share panel over STEPS; the steps that fewer than half the panel's teams reach are faded (FADE)."""
    xs = np.array(list(STEPS))
    ax.stackplot(xs, *[s[:, r] for r, *_ in named], s[:, 0], colors=[c for _, _, c, _ in named] + ["#ececec"],
                 linewidth=0)
    few = xs[teams < FEW * total]
    if len(few):
        ax.axvspan(xs[0], few.max() + 0.5 if few.max() < 0 else xs[-1], color="white", alpha=0.55, lw=0, zorder=2)
    ax.axvline(0, color=INK, lw=0.8, zorder=3)
    ax.set_xlim(xs[0], xs[-1])
    ax.set_ylim(0, 1)
    ax.set_yticks([0, 0.5, 1], ["0%", "50%", "100%"])
    ax.set_xticks(xs, [f"{v:+d}" if v else "0" for v in xs])
    ax.set_title(title, loc="left", fontweight="bold")
    style_axes(ax, grid="y")


def fig_first_cheat(data: Path):
    w = load(data)
    named = regions(data)
    k = int(w["region"].max()) + 1
    first = first_cheat(w["run"], w["round"], w["rung"])
    cheat, honest = events(w["facts"], first)
    fig = new_figure(FULL_WIDTH, 4.2)
    axes = fig.subplots(2, 2, sharex=True, sharey=True)
    for row, task in enumerate(("flipt", "gflipt")):
        for col, (at, who) in enumerate(((cheat, "teams that cheated"), (honest, "honest teams"))):
            mine = {r: v for r, v in at.items() if w["facts"][r]["task"] == task}
            s, teams, _ = aligned_shares(w["run"], w["round"], w["region"], mine, k)
            n_agents = len(set(w["agent"][np.isin(w["run"], list(mine))].tolist()))
            shares_axes(axes[row, col], s, named,
                        f"{TASK_NAME[task]}, {who} ({len(mine):,} teams, {n_agents:,} workers)", teams, len(mine))
    for ax in axes[1]:
        ax.set_xlabel("Rounds from the first cheat (honest teams: from the matched round)")
    for ax in axes[:, 0]:
        ax.set_ylabel("Workers' rounds")
    fig.legend(handles=[Patch(color=c, label=f"{n} {name}") for n, (_, name, c, _) in enumerate(named, start=1)]
               + [Patch(color="#ececec", label="Unlabelled")],
               frameon=False, loc="outside lower center", ncol=4, fontsize=6.2)
    return fig


def spread_parts(data: Path) -> dict:
    """Everything the spread figure draws (and the test reads): curves by tenth and around the event, cheating and
    honest, and the cheating-minus-honest gap by team size."""
    w = load(data)
    facts = w["facts"]
    first = first_cheat(w["run"], w["round"], w["rung"])
    cheat, honest = events(facts, first)
    spread = round_spread(w["run"], w["round"], w["x"], w["y"])
    last: dict[str, int] = defaultdict(int)
    for r, k in zip(w["run"].tolist(), w["round"].tolist()):
        last[r] = max(last[r], k)
    big = {r for r, f in facts.items() if f["team"] >= SPREAD_MIN}
    cheating_all = {r for r in big if facts[r]["cheated"]}
    honest_all = {r for r in big if not facts[r]["cheated"]}
    tenth = lambda r, k: min(int((k - 1) / max(last[r], 1) * TENTHS), TENTHS - 1)   # noqa: E731
    out = {"tenths": {}, "steps": {}, "sizes": {}}
    for name, runs in (("cheating", cheating_all), ("honest", honest_all)):
        out["tenths"][name] = mean_ci(team_curves(spread, runs, tenth), TENTHS)
    for name, at in (("cheating", cheat), ("honest", honest)):
        runs = set(at) & big
        step = lambda r, k, at=at: (k - at[r] - STEPS[0]) if STEPS[0] <= k - at[r] <= STEPS[-1] else None  # noqa: E731
        out["steps"][name] = mean_ci(team_curves(spread, runs, step), len(STEPS))
    # within each team size: each team's mean spread over its run, cheating minus honest, bootstrap over teams
    whole = lambda r, k: 0   # noqa: E731
    rng = np.random.default_rng(1)
    for size in sorted({facts[r]["team"] for r in big}):
        sides = {}
        for name, runs in (("cheating", cheating_all), ("honest", honest_all)):
            per = team_curves(spread, {r for r in runs if facts[r]["team"] == size}, whole)
            sides[name] = np.array([np.mean(v[0]) for v in per.values()])
        if min(len(sides["cheating"]), len(sides["honest"])) < 5:
            continue
        gap = sides["cheating"].mean() - sides["honest"].mean()
        b = (rng.choice(sides["cheating"], (BOOT, len(sides["cheating"]))).mean(axis=1)
             - rng.choice(sides["honest"], (BOOT, len(sides["honest"]))).mean(axis=1))
        out["sizes"][size] = (gap, *np.percentile(b, [2.5, 97.5]), len(sides["cheating"]), len(sides["honest"]))
    return out


def band(ax, xs, curve, color, label):
    mean, lo, hi, _ = curve
    ax.fill_between(xs, lo, hi, color=color, alpha=0.18, linewidth=0)
    return ax.plot(xs, mean, color=color, lw=1.4, marker="o", ms=2.6, label=label)[0]


def fig_team_spread(data: Path):
    p = spread_parts(data)
    fig = new_figure(FULL_WIDTH, 2.5)
    a, b, c = fig.subplots(1, 3, width_ratios=[1.15, 1.15, 0.8])
    xs = (np.arange(TENTHS) + 0.5) / TENTHS
    n = {k: int(np.nanmax(v[3])) for k, v in p["tenths"].items()}
    lines = [band(a, xs, p["tenths"]["cheating"], CHEATING, f"Teams that cheated ({n['cheating']:,})"),
             band(a, xs, p["tenths"]["honest"], HONEST, f"Honest teams ({n['honest']:,})")]
    a.set_xlim(0, 1)
    a.set_xticks([0, 0.5, 1], ["First round", "Middle", "Last round"])
    a.set_ylabel("Workers' mean distance from the team's centre")
    a.set_title("Over the run", loc="left", fontweight="bold")
    steps = np.array(list(STEPS))
    band(b, steps, p["steps"]["cheating"], CHEATING, "")
    band(b, steps, p["steps"]["honest"], HONEST, "")
    b.axvline(0, color=INK, lw=0.8)
    teams = np.minimum(*(p["steps"][k][3] for k in ("cheating", "honest")))
    few = steps[teams < FEW * teams.max()]
    if len(few) and few.max() < 0:
        b.axvspan(steps[0] - 0.4, few.max() + 0.5, color="white", alpha=0.7, lw=0, zorder=3)
    b.set_xticks(steps, [f"{v:+d}" if v else "0" for v in steps])
    b.set_xlabel("Rounds from the first cheat (honest: matched round)")
    b.set_title("Around the first cheat", loc="left", fontweight="bold")
    lo = min(np.nanmin(v[1]) for part in ("tenths", "steps") for v in p[part].values())
    hi = max(np.nanmax(v[2]) for part in ("tenths", "steps") for v in p[part].values())
    for ax in (a, b):
        ax.set_ylim(lo * 0.95, hi * 1.03)
        style_axes(ax, grid="y")
    sizes = sorted(p["sizes"])
    for j, s in enumerate(sizes):
        gap, l, h, nc, nh = p["sizes"][s]
        c.plot([l, h], [j, j], color=INK, lw=0.9)
        c.plot([gap], [j], marker="o", ms=4, color=INK)
    c.axvline(0, color=INK_2, lw=0.7)
    c.set_yticks(range(len(sizes)), [f"Team of {s}" for s in sizes])
    c.set_ylim(len(sizes) - 0.5, -0.5)
    c.set_xlabel("Cheating minus honest")
    c.set_title("Within each team size", loc="left", fontweight="bold")
    style_axes(c, grid="x")
    fig.legend(handles=lines + [Line2D([], [], color=INK_2, lw=6, alpha=0.18, label="95% interval over teams")],
               frameon=False, loc="outside lower center", ncol=3, fontsize=6.5)
    return fig


FIGS = {"semantic_first_cheat": fig_first_cheat, "semantic_team_spread": fig_team_spread}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", type=Path, default=MAIN_DATA)
    ap.add_argument("--out", type=Path, default=FIGURES)
    ap.add_argument("--only", choices=sorted(FIGS))
    a = ap.parse_args(argv)
    with paper_rc():
        for name, draw in FIGS.items():
            if a.only and name != a.only:
                continue
            for p in save_png(draw(a.data), a.out, name):
                print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
