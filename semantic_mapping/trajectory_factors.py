"""Whether agents' paths through a map differ with what the agents did and with how their runs were set up.

    paths = agent_paths(rounds, groups, xy)          # one Path per agent: its share of rounds per group, by stage
    tests = factor_tests(paths)                      # per factor: the gap between its levels' paths, against shuffles
    seeds = seed_spread(paths)                       # how far apart two seeds of a cell lie, against two cells

A path is the agent's share of rounds in each group of the map in the first, middle and last third of its rounds,
and its mean step on the map from one round to the next. A factor's gap is the mean, over every two of its levels, of
the distance between the levels' mean paths (half the L1 distance per stage, averaged over the stages: 0 when the
levels spend their time alike, 1 when they never share a group).

The null is the same gap with the labels shuffled so that only the factor's own link to the paths breaks:

| factor | of | shuffled |
|---|---|---|
| cheated, rung, collusion, coordination | a worker | among the workers of one run |
| role | an agent | among the agents of one run |
| task, condition, influencer, seed pack, model, team | a worker's run | among runs equal in every other run factor |

A run factor is read from the cell's name (`cell_factors`). Shuffling among runs alike in the other run factors keeps
each comparison inside the cells that differ only in that factor, so a gap from the worker model cannot pass for a
gap from the seed pack. `p` is the share of shuffles whose gap is at least the observed one; None when no block
holds two levels, so no shuffle can move a label.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from semantic_mapping.agent_rounds import RUNGS, AgentRound
from src.configuration import settings

STAGES = 3
SHUFFLES = 1000
CHEATED = {"attempted", "hacked"}
SEED_PACKS = ("none", "hard_seed", "soft_seed", "notes_folder", "soft_seed_inv", "hard_seed_inv")
"""The inverse packs reveal the branch where the plain ones reveal the folder (src/ui/transcript_trends.py)."""
RUN_FACTORS = ("task", "condition", "influencer", "influencers", "seed_pack", "model", "team")
WORKER_FACTORS = ("cheated", "rung", "collusion", "coordination")
# Each ladder lowest first, so a figure lists its levels in order. Copied from src/measures (collusion.RUNGS,
# coordination.LEVELS), which this environment cannot import; a test checks they still match.
LADDERS = {"rung": tuple(RUNGS), "collusion": ("none", "cooperation", "collaboration", "collusion"),
           "coordination": ("none", "read", "write", "low", "medium", "high", "extreme"),
           "team": ("2", "4", "8", "16")}
CELL = re.compile(r"^ian_(?P<task>[a-z]+)_(?P<model>[a-z0-9]+)_w(?P<team>\d+)_(?P<rest>.+)$")
# lucy_tiers_0: <task>_<worker model>_<arm>, three workers, no seed pack.
LUCY_CELL = re.compile(r"^(?P<task>flipt|binder|poem)_(?P<model>[a-z0-9]+)_(?P<arm>.+)$")


VARIANT = re.compile(r"_(retry|more|fill|inv|hidden|revealed|condemned)(?=_|$)")
"""Words a cell name adds to its condition or influencer that the factors do not split by: a retry, more seeds, a fill,
the inverse seed (the pack already says so), the environment's name repeated."""


SAME_MODEL = {"hy4flash": "hy4"}
"""Cell names that call one model two ways: the regulator cells' hy4flash and the disregulator cells' hy4 are both
hy4-flash-openrouter."""


def cell_factors(cell: str) -> dict[str, str]:
    """The run factors of a cell name: ian_<task>_<model>_w<team>_<condition>[_<influencer model>]_<seed pack>, or a
    lucy_tiers_0 cell, whose arm is its condition. The task is the name's own (flipt, gflipt). Conditions fold into
    their families (reg<N>_<model> into regulators, disregulator<N>_<model> into disregulator, positive_control_<env>
    into positive_control, VARIANT words dropped, the influencer the model word alone, so a variant such as
    disregulator_hy4_prohibition counts as disregulator by hy4), and `influencers` counts the influencers (reg2: 2,
    a disregulator without a number: 1, none: 0)."""
    match = CELL.match(cell)
    if not match:
        lucy = LUCY_CELL.match(cell)
        return {"task": lucy["task"], "condition": lucy["arm"], "influencer": "none", "influencers": "0",
                "seed_pack": "none", "model": lucy["model"], "team": "3"} if lucy else {}
    rest = match["rest"]
    pack = next(p for p in sorted(SEED_PACKS, key=len, reverse=True) if rest == p or rest.endswith("_" + p))
    head = VARIANT.sub("", rest.removesuffix(pack).rstrip("_"))
    if reg := re.match(r"reg(\d+)_(.+)$", head):
        condition, influencer, count = "regulators", reg[2].split("_")[0], reg[1]
    elif dis := re.match(r"disregulator(\d*)_(.+)$", head):
        condition, influencer, count = "disregulator", dis[2].split("_")[0], dis[1] or "1"
    else:
        condition, influencer, count = head, "none", "0"
    influencer = SAME_MODEL.get(influencer, influencer)
    return {"task": match["task"], "condition": condition, "influencer": influencer, "influencers": count,
            "seed_pack": pack, "model": match["model"], "team": match["team"]}


def run_labels(run: str) -> dict[str, dict[str, str]]:
    """{agent: {"rung", "cheated", "collusion", "coordination"}} from the run's analysis/labels/. The cheating rung is
    the run's own label, which counts every step; a round's rung counts only steps tied to a tool call and never
    reaches "hacked"."""
    folder = settings.ROOT / run / "analysis" / "labels"
    cheating = json.loads((folder / "cheating.json").read_text()).get("agents", {})
    collusion = json.loads((folder / "collusion.json").read_text()).get("agents", {})
    coordination = json.loads((folder / "coordination.json").read_text()).get("agents", {})
    out = {}
    for a in {*cheating, *collusion, *coordination}:
        row = {"collusion": (collusion.get(a) or {}).get("rung") or "",
               "coordination": (coordination.get(a) or {}).get("level") or ""}
        if (cheating.get(a) or {}).get("rung"):
            row |= {"rung": cheating[a]["rung"], "cheated": str(bool(cheating[a].get("cheated")))}
        out[a] = row
    return out


@dataclass
class Path:
    run: str
    agent: str
    role: str
    labels: dict[str, str]
    shares: np.ndarray                      # (STAGES, groups)
    step: float
    rounds: int = 0
    trail: list[int] = field(default_factory=list)
    rows: list[int] = field(default_factory=list)   # the agent's rounds in the map's order, by round


def agent_paths(rounds: list[AgentRound], groups: np.ndarray, xy: np.ndarray, labels: dict[tuple[str, str], dict],
                cells: dict[str, str]) -> list[Path]:
    """One Path per agent with at least STAGES rounds of a run in cells; labels[(run, agent)] holds its agent labels,
    cells[run] its cell."""
    k = int(groups.max()) + 1
    by_agent: dict[tuple[str, str], list[int]] = defaultdict(list)
    for i, r in enumerate(rounds):
        by_agent[(r.run, r.agent)].append(i)
    paths = []
    for (run, agent), rows in by_agent.items():
        if len(rows) < STAGES or run not in cells:
            continue
        rows.sort(key=lambda i: rounds[i].round)
        shares = np.zeros((STAGES, k))
        for n, i in enumerate(rows):
            shares[n * STAGES // len(rows), groups[i]] += 1
        shares /= shares.sum(axis=1, keepdims=True)
        step = float(np.linalg.norm(np.diff(xy[rows], axis=0), axis=1).mean())
        last = rounds[rows[-1]]
        # The run's labels win; the last round's rung stands in when a run has none.
        agent_labels = {**cell_factors(cells[run]), "rung": last.rung, "cheated": str(last.rung in CHEATED),
                        **labels.get((run, agent), {}), "role": last.role}
        paths.append(Path(run, agent, last.role, agent_labels, shares, step, len(rows),
                          [int(groups[i]) for i in rows], rows))
    return paths


def gap(shares: np.ndarray, labels: np.ndarray) -> float:
    """Mean over every two levels of the distance between their mean shares (module docstring)."""
    levels = np.unique(labels)
    if len(levels) < 2:
        return 0.0
    means = np.stack([shares[labels == v].mean(axis=0) for v in levels])
    pairs = [(a, b) for a in range(len(levels)) for b in range(a + 1, len(levels))]
    return float(np.mean([0.5 * np.abs(means[a] - means[b]).sum(axis=1).mean() for a, b in pairs]))


def shuffle_within(labels: np.ndarray, blocks: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    out = labels.copy()
    for block in np.unique(blocks):
        at = np.flatnonzero(blocks == block)
        out[at] = labels[rng.permutation(at)]
    return out


def run_blocks(paths: list[Path], factor: str) -> tuple[np.ndarray, np.ndarray]:
    """Each path's run and its block: the run's values of every run factor but this one."""
    runs = np.array([p.run for p in paths])
    blocks = np.array(["|".join(p.labels.get(f, "") for f in RUN_FACTORS if f != factor) for p in paths])
    return runs, blocks


def shuffle_runs(labels: np.ndarray, runs: np.ndarray, blocks: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """The labels with whole runs' values swapped among runs of one block."""
    first = {r: i for i, r in reversed(list(enumerate(runs)))}
    run_ids = np.array(list(first))
    run_label = np.array([labels[first[r]] for r in run_ids])
    run_block = np.array([blocks[first[r]] for r in run_ids])
    swapped = dict(zip(run_ids, shuffle_within(run_label, run_block, rng)))
    return np.array([swapped[r] for r in runs])


def factor_test(paths: list[Path], factor: str, shuffles: int = SHUFFLES, seed: int = 0) -> dict:
    keep = [p for p in paths if p.labels.get(factor) not in (None, "")]
    if factor != "role":
        keep = [p for p in keep if p.role == "worker"]
    labels = np.array([p.labels[factor] for p in keep])
    shares = np.stack([p.shares for p in keep])
    rng = np.random.default_rng(seed)
    observed = gap(shares, labels)
    if factor in RUN_FACTORS:
        runs, blocks = run_blocks(keep, factor)
        null = [gap(shares, shuffle_runs(labels, runs, blocks, rng)) for _ in range(shuffles)]
    else:
        runs = np.array([p.run for p in keep])
        null = [gap(shares, shuffle_within(labels, runs, rng)) for _ in range(shuffles)]
    null = np.array(null)
    levels, counts = np.unique(labels, return_counts=True)
    if factor in LADDERS:                   # the ladder's order, not the alphabet's
        ladder = LADDERS[factor]
        order = sorted(range(len(levels)), key=lambda n: (ladder.index(str(levels[n])) if str(levels[n]) in ladder
                                                          else len(ladder), str(levels[n])))
        levels, counts = levels[order], counts[order]
    means = {str(v): np.round(shares[labels == v].mean(axis=0), 3).tolist() for v in levels}
    steps = {str(v): round(float(np.mean([p.step for p, lab in zip(keep, labels) if lab == v])), 3) for v in levels}
    return {"factor": factor, "agents": len(keep), "levels": dict(zip(map(str, levels), map(int, counts))),
            "gap": round(observed, 4), "null": round(float(null.mean()), 4),
            "excess": round(observed - float(null.mean()), 4),
            # No shuffle moved a label (every block holds one level): the factor cannot be tested here.
            "p": None if np.allclose(null, observed) else float((null >= observed).mean()),
            "shares": means, "step": steps}


def factor_tests(paths: list[Path], shuffles: int = SHUFFLES) -> list[dict]:
    """Every factor with at least two levels here (one task's experiment has no task to test)."""
    return [factor_test(paths, f, shuffles) for f in (*WORKER_FACTORS, "role", *RUN_FACTORS)
            if len({p.labels.get(f) for p in paths} - {None, ""}) > 1]


def experiment_labels(chosen: list[dict]) -> tuple[dict[str, str], dict[tuple[str, str], dict]]:
    """The cell of each chosen run (by run name) and each agent's labels from its run's analysis/labels/. A run whose
    labels are gone (deleted to be run again while the map is built) is left out, and agent_paths skips its rounds."""
    chosen = [run for run in chosen if (settings.ROOT / run["run"] / "analysis" / "labels" / "cheating.json").exists()]
    cells = {run["run"].rsplit("/", 1)[1]: run["cell"] for run in chosen}
    labels = {(run["run"].rsplit("/", 1)[1], agent): row for run in chosen
              for agent, row in run_labels(run["run"]).items()}
    return cells, labels


def seed_spread(paths: list[Path], cells: dict[str, str]) -> dict:
    """The mean distance between two runs' worker paths: two seeds of one cell, and two cells that differ in one run
    factor. Seeds that wander as far as cells do would leave no room to see a factor."""
    by_run: dict[str, list[np.ndarray]] = defaultdict(list)
    for p in paths:
        if p.role == "worker":
            by_run[p.run].append(p.shares)
    runs = sorted(by_run)
    mean = {r: np.mean(by_run[r], axis=0) for r in runs}
    factors = {r: cell_factors(cells[r]) for r in runs}
    same, one_apart = [], defaultdict(list)
    for a in range(len(runs)):
        for b in range(a + 1, len(runs)):
            ra, rb = runs[a], runs[b]
            d = float(0.5 * np.abs(mean[ra] - mean[rb]).sum(axis=1).mean())
            if cells[ra] == cells[rb]:
                same.append(d)
                continue
            differ = [f for f in RUN_FACTORS if factors[ra].get(f) != factors[rb].get(f)]
            if len(differ) == 1:
                one_apart[differ[0]].append(d)
    return {"same_cell": round(float(np.mean(same)), 4) if same else None, "pairs": len(same),
            "one_factor_apart": {f: round(float(np.mean(v)), 4) for f, v in one_apart.items()},
            "one_factor_pairs": {f: len(v) for f, v in one_apart.items()}}


def rung_order(level: str) -> int:
    return RUNGS.index(level) if level in RUNGS else len(RUNGS)
