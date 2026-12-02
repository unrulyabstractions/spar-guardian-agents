"""The data the explorer page (semantic_mapping/explorer/index.html) reads: one JSON file per experiment.

    write_explorer_data(plan)   # out/<experiment>/explorer/<experiment>.json

The file holds every round's labels and the start and end of its text; for every source (the raw rounds and each
summarizer) each round's place on that source's map, its group, its summary, the groups' words and names, and the
workers' spread per round of each run; the chosen runs; and the scores of compare.json when it exists. Group names
come from experiments/<experiment>.groups.yaml ({source: {group: name}}), written after reading the groups' rounds;
a group without one shows its words.
"""
from __future__ import annotations

import json
from pathlib import Path

import yaml

from semantic_mapping.agent_rounds import clip
from semantic_mapping.experiment_plan import EXPERIMENTS, Plan, choose_runs, plan_rounds
from semantic_mapping.map_figures import team_spread
from semantic_mapping.semantic_maps import build_map
from semantic_mapping.summary_embeddings import embed_source, source_texts, sources_with_text

RAW_CHARS = 1_800


def group_names(plan: Plan) -> dict[str, dict[int, str]]:
    path = EXPERIMENTS / f"{plan.name}.groups.yaml"
    names = yaml.safe_load(path.read_text()) if path.exists() else {}
    return {source: {int(g): n for g, n in groups.items()} for source, groups in (names or {}).items()}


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
