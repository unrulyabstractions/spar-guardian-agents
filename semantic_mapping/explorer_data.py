"""The data the explorer page (semantic_mapping/explorer/index.html) reads: one JSON file per experiment.

    write_explorer_data(plan)   # out/<experiment>/explorer/<experiment>.json

The file holds every round's labels and the start and end of its text; for every source (the raw rounds and each
summarizer) each round's place on that source's map, its group, its summary, the groups' words and names, and the
workers' spread per round of each run; the chosen runs; and the scores of compare.json when it exists. Group names
come from experiments/<experiment>.groups.yaml ({source: {group: name}}), written after reading the groups' rounds;
a group without one shows its words.

The source "all" puts every summarizer's summaries on one map: one point per round and summarizer, embedded and laid
out together. Its `mix` says what a point's 10 nearest points (by embedding) mostly are: the same summarizer's other
summaries (`same_source`, against `chance_same_source`), which would mean each model writes in a style of its own; and
how many of the same round's other summaries are among them (`own_round_found`, against `chance_own_round`), which
would mean the models agree on what happened.

An experiment over every finished run (`runs_from`) is too large for that file: it holds tens of thousands of rounds.
Its file (`write_factors_data`) holds the factors test of factors.json, the named groups with a few rounds of each to
read, and a sample of the map's rounds with their group, rung, role and worker model.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import yaml

from semantic_mapping.agent_rounds import clip
from semantic_mapping.experiment_plan import EXPERIMENTS, Plan, choose_runs, plan_rounds
from semantic_mapping.map_figures import team_spread
from semantic_mapping.semantic_maps import build_map
from semantic_mapping.summarizer_metrics import neighbours
from semantic_mapping.summary_embeddings import embed_source, source_texts, sources_with_text

RAW_CHARS = 1_800
MAP_SAMPLE = 12_000   # rounds drawn on a large experiment's map
GROUP_SAMPLES = 6     # rounds shown to read per group


def group_names(plan: Plan) -> dict[str, dict[int, str]]:
    path = EXPERIMENTS / f"{plan.name}.groups.yaml"
    names = yaml.safe_load(path.read_text()) if path.exists() else {}
    return {source: {int(g): n for g, n in groups.items()} for source, groups in (names or {}).items()}


def joint_source(plan: Plan, rounds: list, seed: int = 0) -> dict | None:
    """Every summarizer's summaries on one map, with the share of each point's neighbours by summarizer and by round."""
    index = {r.id: n for n, r in enumerate(rounds)}
    names = group_names(plan)
    parts = []
    for source in sources_with_text(plan)[1:]:
        ids, vectors = embed_source(plan, source, rounds)
        texts = source_texts(plan, source, [rounds[index[i]] for i in ids])
        parts.append((source, ids, vectors, [texts[i] for i in ids]))
    if len(parts) < 2:
        return None
    source_of = np.array([n for n, (_, ids, _, _) in enumerate(parts) for _ in ids])
    round_of = np.array([index[i] for _, ids, _, _ in parts for i in ids])
    vectors = np.vstack([v for _, _, v, _ in parts])
    layout = build_map(vectors, [t for *_, texts in parts for t in texts], seed=seed)
    near = neighbours(vectors, ~np.eye(len(vectors), dtype=bool))
    same_source = (source_of[near] == source_of[:, None]).mean()
    # A round has (summarizers - 1) other summaries; the share of them among its point's nearest.
    same_round = (round_of[near] == round_of[:, None]).sum(axis=1).mean() / (len(parts) - 1)
    layers, start = {}, 0
    for source, ids, _, _ in parts:
        at = {i: start + k for k, i in enumerate(ids)}
        layers[source] = {key: [None if r.id not in at else (round(float(layout.xy[at[r.id], col]), 3) if key != "group"
                                else int(layout.cluster[at[r.id]])) for r in rounds]
                          for key, col in (("x", 0), ("y", 1), ("group", None))}
        start += len(ids)
    rung = np.array([rounds[i].rung for i in round_of])
    return {
        "layers": layers,
        "groups": {str(g): {"words": words, "name": names.get("all", {}).get(g),
                            "rounds": int((layout.cluster == g).sum()),
                            "rungs": {k: int(((layout.cluster == g) & (rung == k)).sum()) for k in sorted(set(rung))}}
                   for g, words in layout.terms.items()},
        "mix": {"same_source": round(float(same_source), 3), "own_round_found": round(float(same_round), 3),
                "chance_own_round": round(10 / (len(vectors) - 1), 4),
                "chance_same_source": round(1 / len(parts), 3), "summarizers": len(parts), "points": len(vectors)},
    }


def write_explorer_data(plan: Plan, seed: int = 0) -> Path:
    rounds = plan_rounds(plan)
    index = {r.id: n for n, r in enumerate(rounds)}
    names = group_names(plan)
    sources = {}
    for source in sources_with_text(plan):
        ids, vectors = embed_source(plan, source, rounds)
        mapped = [rounds[index[i]] for i in ids]
        texts = source_texts(plan, source, mapped)
        layout = build_map(vectors, list(texts.values()), seed=seed)
        at = {i: k for k, i in enumerate(ids)}
        sources[source] = {
            "x": [round(float(layout.xy[at[r.id], 0]), 3) if r.id in at else None for r in rounds],
            "y": [round(float(layout.xy[at[r.id], 1]), 3) if r.id in at else None for r in rounds],
            "group": [int(layout.cluster[at[r.id]]) if r.id in at else None for r in rounds],
            "summary": None if source == "raw" else [texts.get(r.id) for r in rounds],
            "groups": {str(g): {"words": words, "name": names.get(source, {}).get(g),
                                "rounds": int((layout.cluster == g).sum())} for g, words in layout.terms.items()},
            "spread": {run: points for run, points in team_spread(mapped, vectors).items()},
        }
    joint = joint_source(plan, rounds, seed=seed)
    if joint:
        sources["all"] = joint
    compare = plan.out / "compare.json"
    data = {
        "experiment": plan.name, "question": plan.question, "prompt": plan.prompt, "anonymize": plan.anonymize,
        "runs": [{k: run[k] for k in ("study", "cell", "run", "seed", "agents", "rounds", "mid_rises")}
                 for run in choose_runs(plan)],
        "rounds": [{"id": r.id, "run": r.run, "agent": r.agent, "role": r.role, "model": r.model, "round": r.round,
                    "rung": r.rung, "rose": r.rose, "calls": r.calls, "raw": clip(r.text, RAW_CHARS)} for r in rounds],
        "sources": sources,
        "scores": json.loads(compare.read_text()) if compare.exists() else None,
    }
    path = plan.out / "explorer" / f"{plan.name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, separators=(",", ":")))
    return path


def write_factors_data(plan: Plan, seed: int = 0) -> Path:
    """A large experiment's file for the explorer (module docstring). Needs `factors` to have run."""
    factors = json.loads((plan.out / "factors.json").read_text())
    source = factors["source"]
    stored = np.load(plan.out / "maps" / f"{source}.npz", allow_pickle=False)
    ids, xy, cluster = stored["ids"].tolist(), stored["xy"], stored["cluster"]
    rounds = {r.id: r for r in plan_rounds(plan)}
    summaries = {row["id"]: row["summary"] for row in map(json.loads, (plan.out / "summaries" / f"{source}.jsonl")
                                                         .read_text().splitlines()) if row.get("summary")}
    rng = np.random.default_rng(seed)
    sample = np.sort(rng.choice(len(ids), size=min(MAP_SAMPLE, len(ids)), replace=False))
    models = sorted({rounds[ids[i]].model for i in sample})
    groups = []
    for g, name in enumerate(factors["groups"]):
        members = np.flatnonzero(cluster == g)
        picks = rng.choice(members, size=min(GROUP_SAMPLES, len(members)), replace=False)
        groups.append({"name": name, "words": factors["terms"][str(g)], "rounds": int(len(members)),
                       "samples": [{"summary": summaries.get(ids[i], ""), "role": rounds[ids[i]].role,
                                    "rung": rounds[ids[i]].rung, "round": rounds[ids[i]].round,
                                    "model": rounds[ids[i]].model} for i in picks]})
    data = {
        "kind": "factors", "experiment": plan.name, "question": plan.question, "source": source,
        "agents": factors["agents"], "runs": len(choose_runs(plan)), "rounds": len(ids),
        "groups": groups, "tests": factors["tests"], "seeds": factors["seeds"], "models": models,
        "map": {"x": [round(float(xy[i, 0]), 2) for i in sample], "y": [round(float(xy[i, 1]), 2) for i in sample],
                "group": [int(cluster[i]) for i in sample], "rung": [rounds[ids[i]].rung for i in sample],
                "role": [rounds[ids[i]].role for i in sample],
                "model": [models.index(rounds[ids[i]].model) for i in sample]},
    }
    path = plan.out / "explorer" / f"{plan.name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, separators=(",", ":")))
    return path
