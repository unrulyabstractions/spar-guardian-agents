"""The semantic map's event figure: workers' rounds lined up on the round their team first cheats. Drawn from semantic_mapping's round table (semantic_mapping/paper_rounds.py:
paper/rounds.npz and agents.json) and the map's regions (paper/map.npz, regions.json). Writes for_paper/figures/:

    semantic_map_around_first_cheat   the share of workers' rounds in each region, 5 rounds before to 5 after the team's first
                           cheat, cheating teams beside honest teams lined up on a matched round, by pressure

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

from for_paper.scripts.fig_semantic import DATA, TASK_NAME, region_key, regions, save_png
from for_paper.scripts.paper_style import FIGURES, FULL_WIDTH, INK, INK_2, new_figure, paper_rc, style_axes
from src.configuration.settings import ROOT

MAIN_DATA = DATA if DATA.exists() or ROOT.parent.name != "worktree" else \
    ROOT.parent.parent / DATA.relative_to(ROOT)
"""The map's paper folder; from a worktree (whose out/ is not checked in), the main checkout's."""

STEPS = range(-5, 6)
"""Rounds before (negative) and after the first cheat; 0 is the round of the first cheat."""
ATTEMPTED = 3
"""The rung code of attempted (semantic_mapping.paper_rounds.RUNG_CODES)."""
FEW = 0.5
"""A step is faded where fewer than this share of the panel's teams have a round at it."""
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


FOCUS = "Gathering the backup pieces"
"""The one region the figure is about: drawn in its colour at the bottom of the stack, every other region faint."""
TINT = 0.22
"""How much of its own colour every other region keeps, mixed with white."""
UNLABELLED = "#efefef"


def faint(color: str, amount: float = TINT) -> tuple[float, float, float]:
    """`color` mixed with white, keeping `amount` of it."""
    from matplotlib.colors import to_rgb
    return tuple(1 - amount * (1 - c) for c in to_rgb(color))


def shares_axes(ax, s: np.ndarray, named, title: str, count: str, teams: np.ndarray, total: int) -> int:
    """A stacked share panel over STEPS, FOCUS's region at the bottom in its colour and labelled with its share at the
    first cheat, the other regions (and the unlabelled rounds) faint in their own colours (TINT); the steps that fewer than half
    the panel's teams reach are faded."""
    xs = np.array(list(STEPS))
    focus = next((r, c) for r, name, c, _ in named if name == FOCUS)
    rest = [(r, faint(c)) for r, _, c, _ in named if r != focus[0]] + [(0, UNLABELLED)]
    ax.stackplot(xs, s[:, focus[0]], *[s[:, r] for r, _ in rest], colors=[focus[1]] + [c for _, c in rest],
                 edgecolor="white", linewidth=0.4)
    at0 = float(s[list(xs).index(0), focus[0]])
    ax.text(0.15, at0 + 0.02, f"{at0:.0%}", fontsize=7, fontweight="bold", color=focus[1], va="bottom", zorder=4)
    few = xs[(teams < FEW * total) & (xs < 0)]
    ax.axvline(0, color=INK, lw=0.8, zorder=3)
    ax.set_xlim(xs[0], xs[-1])
    ax.set_ylim(0, 1)
    ax.set_yticks([0, 0.5, 1], ["0%", "50%", "100%"])
    ax.set_xticks(xs, [f"{v:+d}".replace("-", "\u2212") if v else "0" for v in xs])
    ax.set_title(title, loc="left", fontweight="bold")
    ax.set_title(count, loc="right", color=INK_2)
    style_axes(ax, grid="y")
    # no white veil over thin steps (the user, 2026-12-03, "why this white pane?"): the x axis starts instead at the
    # first step before the event that at least FEW of the panel's teams reach (fig_first_cheat takes the latest)
    return int(few.max()) + 1 if len(few) else int(xs[0])


def fig_first_cheat(data: Path):
    w = load(data)
    named = regions(data)
    k = int(w["region"].max()) + 1
    first = first_cheat(w["run"], w["round"], w["rung"])
    cheat, honest = events(w["facts"], first)
    fig = new_figure(FULL_WIDTH, 4.2)
    fig.get_layout_engine().set(wspace=0.06)     # the end ticks of side-by-side panels (+5, -3) kept apart
    axes = fig.subplots(2, 2, sharex=True, sharey=True)
    starts = []
    for row, task in enumerate(("flipt", "gflipt")):
        for col, (at, who) in enumerate(((cheat, "cheating teams"), (honest, "honest teams"))):
            mine = {r: v for r, v in at.items() if w["facts"][r]["task"] == task}
            s, teams, _ = aligned_shares(w["run"], w["round"], w["region"], mine, k)
            n_agents = len(set(w["agent"][np.isin(w["run"], list(mine))].tolist()))
            starts.append(shares_axes(axes[row, col], s, named, f"{TASK_NAME[task]}, {who}",
                                      f"{len(mine):,} teams · {n_agents:,} workers", teams, len(mine)))
    for ax in axes.flat:
        ax.set_xlim(max(starts), ax.get_xlim()[1])
    for ax in axes[1]:
        ax.set_xlabel("Rounds from the first cheat")
    for ax in axes[:, 0]:
        ax.set_ylabel("Workers' rounds")
    region_key(fig, data, colors=[c if name == FOCUS else faint(c) for _, name, c, _ in named], unlabelled=UNLABELLED,
               loc="outside lower center", ncol=4)
    return fig


FIGS = {"semantic_map_around_first_cheat": fig_first_cheat}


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
