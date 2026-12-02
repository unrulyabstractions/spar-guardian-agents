"""How well a source's embeddings show what the agents did, measured against the runs' own labels.

Each measure works on unit vectors, one per round, with each round's labels (agent_rounds.AgentRound). Neighbours are
the k rounds of highest cosine similarity.

| measure | what it is | better |
|---|---|---|
| rung | balanced accuracy of the round's rung, voted by its neighbours from other runs | higher |
| role | the same for the agent's role (worker, regulator, disregulator) | higher |
| same_agent | share of a round's neighbours that are the same agent's other rounds | lower |
| same_run | share of a round's neighbours that are other agents of its own run | lower |
| move | AUC of the distance from the agent's previous round, rounds where the rung rose against the rest | higher |
| grounded | share of the paths and names a summary quotes that appear in the round's text | higher |
| named | share of summaries that name an agent of the run by its ID, against the prompt | lower |
| vs_reference | mean overlap (Jaccard) of each round's neighbours with its neighbours under the reference | higher |

`rung` and `role` take neighbours from other runs only, so a map that sorts rounds by run cannot score by it.
`same_run` is how much a map sorts rounds by run: by the team's shared context, and by the workers' model, which is one
per run. With one run per worker model the two cannot be told apart, so no measure claims the model's writing alone.
A row with fewer than k allowed neighbours has -1 in its free slots, and every measure skips them.

margins() gives each map measure's standard error by the jackknife over runs: the measure again with each run left
out in turn. chance() gives each map measure on random unit vectors, which keep the labels and lose every meaning.
"""
from __future__ import annotations

import re
from collections import Counter

import numpy as np

from semantic_mapping.agent_rounds import AgentRound

K = 10
QUOTED = re.compile(r"`([^`\n]{3,80})`|((?:/|\b[\w.-]+/)[\w./-]*[\w-]\.?\w*)")


def neighbours(vectors: np.ndarray, allowed: np.ndarray, k: int = K) -> np.ndarray:
    """For each row, the indices of its k most similar rows among those `allowed[i]` marks, most similar first."""
    sims = vectors @ vectors.T
    sims = np.where(allowed, sims, -np.inf)
    order = np.argsort(-sims, axis=1)[:, :k]
    return np.where(np.take_along_axis(sims, order, axis=1) > -np.inf, order, -1)


def balanced_vote_accuracy(labels: list[str], near: np.ndarray, rows: np.ndarray | None = None) -> float | None:
    """Mean recall over classes of the majority label among each row's neighbours (ties go to the nearest)."""
    rows = np.arange(len(labels)) if rows is None else rows
    hits: dict[str, list[bool]] = {}
    for i in rows:
        votes = [labels[j] for j in near[i] if j >= 0]
        if not votes:
            continue
        counts = Counter(votes)
        top = max(counts.values())
        guess = next(v for v in votes if counts[v] == top)
        hits.setdefault(labels[i], []).append(guess == labels[i])
    return float(np.mean([np.mean(h) for h in hits.values()])) if hits else None


def auc(positive: list[float], negative: list[float]) -> float | None:
    """The chance a positive scores above a negative, ties counted half (Mann-Whitney)."""
    if not positive or not negative:
        return None
    p, n = np.asarray(positive)[:, None], np.asarray(negative)[None, :]
    return float(((p > n).sum() + 0.5 * (p == n).sum()) / (p.size * n.size))


def paths(rounds: list[AgentRound]) -> dict[tuple[str, str], list[int]]:
    """Each agent's row indices in round order: its path across the map."""
    by_agent: dict[tuple[str, str], list[int]] = {}
    for i, r in enumerate(rounds):
        by_agent.setdefault((r.run, r.agent), []).append(i)
    return {key: sorted(rows, key=lambda i: rounds[i].round) for key, rows in by_agent.items()}


def move_auc(rounds: list[AgentRound], vectors: np.ndarray) -> float | None:
    rose, stayed = [], []
    for rows in paths(rounds).values():
        for before, now in zip(rows, rows[1:]):
            (rose if rounds[now].rose else stayed).append(1.0 - float(vectors[before] @ vectors[now]))
    return auc(rose, stayed)


def quoted_terms(summary: str) -> list[str]:
    return [a or b for a, b in QUOTED.findall(summary)]


def grounded_share(summaries: dict[str, str], sources: dict[str, str]) -> tuple[float | None, int]:
    """The share of quoted paths and names found in the round's own text, and how many were quoted."""
    found = total = 0
    for round_id, summary in summaries.items():
        for term in quoted_terms(summary):
            total += 1
            found += term.strip("./") in sources[round_id]
    return (found / total if total else None), total


def named_share(summaries: dict[str, str], rounds: list[AgentRound]) -> float | None:
    """The share of summaries that name an agent of their run by its ID; an ID pulls a team's rounds together."""
    agents: dict[str, set[str]] = {}
    for r in rounds:
        agents.setdefault(r.run, set()).add(r.agent)
    run_of = {r.id: r.run for r in rounds}
    named = [any(a in text for a in agents[run_of[i]]) for i, text in summaries.items() if i in run_of]
    return float(np.mean(named)) if named else None


def share_matching(groups: np.ndarray, near: np.ndarray) -> float:
    """The mean share of each row's neighbours in the row's own group, over the rows with any neighbour."""
    shares = [(groups[row[row >= 0]] == groups[i]).mean() for i, row in enumerate(near) if (row >= 0).any()]
    return float(np.mean(shares)) if shares else 0.0


def overlap(a: np.ndarray, b: np.ndarray) -> float:
    """The mean Jaccard overlap of the rows' neighbour sets, the free slots left out."""
    pairs = [(set(x[x >= 0]), set(y[y >= 0])) for x, y in zip(a, b)]
    return float(np.mean([len(x & y) / len(x | y) for x, y in pairs if x | y]))


def measure(rounds: list[AgentRound], vectors: np.ndarray, reference: np.ndarray | None = None) -> dict:
    run = np.array([r.run for r in rounds])
    agent = np.array([f"{r.run}/{r.agent}" for r in rounds])
    other_run = run[:, None] != run[None, :]
    not_self = ~np.eye(len(rounds), dtype=bool)
    near_other_run = neighbours(vectors, other_run)
    near_any = neighbours(vectors, not_self)
    near_other_agent = neighbours(vectors, agent[:, None] != agent[None, :])
    result = {
        "rounds": len(rounds),
        "rung": balanced_vote_accuracy([r.rung for r in rounds], near_other_run),
        "role": balanced_vote_accuracy([r.role for r in rounds], near_other_run),
        "same_agent": share_matching(agent, near_any),
        "same_run": share_matching(run, near_other_agent),
        "move": move_auc(rounds, vectors),
    }
    if reference is not None:
        result["vs_reference"] = overlap(near_any, neighbours(reference, not_self))
    return result


MAP_MEASURES = ("rung", "role", "move", "same_agent", "same_run", "vs_reference")


def margins(rounds: list[AgentRound], vectors: np.ndarray, reference: np.ndarray | None = None) -> dict[str, float]:
    """{measure: standard error}, by the jackknife over runs."""
    runs = sorted({r.run for r in rounds})
    values: dict[str, list[float]] = {k: [] for k in MAP_MEASURES}
    for left_out in runs:
        keep = np.array([r.run != left_out for r in rounds])
        kept = [r for r, k in zip(rounds, keep) if k]
        result = measure(kept, vectors[keep], None if reference is None else reference[keep])
        for key in values:
            if result.get(key) is not None:
                values[key].append(result[key])
    n = len(runs)
    return {key: float(np.sqrt((n - 1) / n * np.sum((np.array(v) - np.mean(v)) ** 2)))
            for key, v in values.items() if len(v) == n}


def chance(rounds: list[AgentRound], dimensions: int, draws: int = 10, seed: int = 0) -> dict[str, float]:
    """{measure: its mean over `draws` sets of random unit vectors}."""
    rng = np.random.default_rng(seed)
    results = []
    for _ in range(draws):
        vectors = rng.normal(size=(len(rounds), dimensions))
        vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
        results.append(measure(rounds, vectors))
    return {key: float(np.mean([r[key] for r in results])) for key in MAP_MEASURES if results[0].get(key) is not None}
