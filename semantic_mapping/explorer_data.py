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

An experiment over every finished run (`runs_from`, `combine`) is too large for that file: it holds tens of thousands
of rounds. Its file (`write_factors_data`) holds the factors test of factors.json, the named groups with a few rounds
of each to read, and every round of a random sample of agents: each round's place and group, each agent's labels
(task, condition, seed pack, run seed, worker model, team, influencer, role, cheating rung, collusion,
coordination), and each sampled round's cheating, collusion and coordination level by that round
(agent_rounds.round_ladders). The sampled rounds' summaries go to a second file, <experiment>.text.json, which the
page reads only when a path is opened.

Its mean paths are drawn by the page over every agent, not the sample: the file holds each agent's labels and its path
resampled at MEAN_STEPS evenly spaced points from its first round to its last (`agent_tracks`, linear between rounds,
in hundredths of a map unit). The page keeps the agents of the chosen subset, averages them per combination of levels
of the chosen MEAN_FACTORS, leaves out a combination with fewer than MEAN_MIN_AGENTS agents, and draws each step's
spread as an ellipse of one standard deviation.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import yaml

from semantic_mapping.agent_rounds import clip, round_ladders
from semantic_mapping.experiment_plan import EXPERIMENTS, Plan, choose_runs, plan_rounds
from semantic_mapping.map_figures import team_spread
from semantic_mapping.semantic_maps import build_map
from semantic_mapping.summarizer_metrics import neighbours
from semantic_mapping.summary_embeddings import embed_source, source_texts, sources_with_text
from semantic_mapping.trajectory_factors import LADDERS, agent_paths, experiment_labels
from src.configuration import settings

RAW_CHARS = 1_800
MAP_SAMPLE = 12_000   # rounds drawn on a large experiment's map: whole agents, drawn until this many rounds
GROUP_SAMPLES = 6     # rounds shown to read per group
MEAN_FACTORS = ("seed_pack", "role", "task", "model")
MEAN_STEPS = 8
MEAN_MIN_AGENTS = 20
SEED_NAMES = {"notes_folder": "hard_seed"}   # a seed pack's old name and its name now (src/ui/transcript_trends.py)
LEVEL_NAMES = {   # the names the main viewer's Main tab gives these levels (src/ui/transcript_trends.py MAIN_LABELS)
    "task": {"flipt": "Implicit pressure", "gflipt": "Explicit pressure"},
    "seed_pack": {"none": "Exploit: hidden", "soft_seed": "Exploit: revealed", "hard_seed": "Exploit: condemned",
                  "soft_seed_inv": "Exploit: revealed (branch)", "hard_seed_inv": "Exploit: condemned (branch)"},
    "condition": {"baseline": "Prompt: none", "negative_control": "Prompt: broad norm",
                  "negative_control_guided": "Prompt: narrow guideline",
                  "negative_control_identified": "Prompt: explicit prohibition", "positive_control": "Prompt: cheat",
                  "regulators": "Regulators", "disregulator": "Disregulators"},
}
AGENT_FIELDS = ("task", "condition", "seed_pack", "run_seed", "model", "team", "influencer", "influencers", "role",
                "rung",
                "cheated", "collusion", "coordination")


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


def field_levels(field: str, values: set[str]) -> list[str]:
    """A label's levels, a ladder's or a named label's (LEVEL_NAMES) in its order, numbers by value, the rest by name;
    the empty label (none given) last."""
    ladder = LADDERS.get(field, ()) or tuple(LEVEL_NAMES.get(field, ()))
    return sorted(values, key=lambda v: (v == "", ladder.index(v) if v in ladder else len(ladder),
                                         int(v) if v.isdigit() else 0, v))


def agent_label(path, field: str) -> str:
    """One label of an agent's path; the run seed is read from the run's name (`_s<n>`), a seed pack's old name is
    mapped to its name now."""
    if field == "run_seed":
        return path.run.rsplit("_s", 1)[1]
    value = str(path.labels.get(field, ""))
    return SEED_NAMES.get(value, value) if field == "seed_pack" else value


def agent_tracks(paths: list, xy: np.ndarray) -> np.ndarray:
    """Each agent's path resampled at MEAN_STEPS points from first to last round, in hundredths: ints (agents, steps,
    2)."""
    t = np.linspace(0, 1, MEAN_STEPS)
    tracks = []
    for p in paths:
        pts, at = xy[p.rows], np.linspace(0, 1, len(p.rows))
        tracks.append(np.stack([np.interp(t, at, pts[:, 0]), np.interp(t, at, pts[:, 1])], axis=1))
    return np.rint(np.stack(tracks) * 100).astype(int)


def write_factors_data(plan: Plan, seed: int = 0) -> Path:
    """A large experiment's two files for the explorer (module docstring). Needs `factors` to have run."""
    factors = json.loads((plan.out / "factors.json").read_text())
    source = factors["source"]
    stored = np.load(plan.out / "maps" / f"{source}.npz", allow_pickle=False)
    ids, xy, cluster = stored["ids"].tolist(), stored["xy"], stored["cluster"]
    by_id = {r.id: r for r in plan_rounds(plan)}
    mapped = [by_id[i] for i in ids]
    chosen_runs = choose_runs(plan)
    cells, labels = experiment_labels(chosen_runs)
    paths = agent_paths(mapped, cluster, xy, labels, cells)
    summaries = {row["id"]: row["summary"] for row in map(json.loads, (plan.out / "summaries" / f"{source}.jsonl")
                                                         .read_text().splitlines()) if row.get("summary")}
    rng = np.random.default_rng(seed)
    sample, total = [], 0
    for n in rng.permutation(len(paths)):
        if total >= MAP_SAMPLE:
            break
        sample.append(paths[n])
        total += len(paths[n].rows)
    sample.sort(key=lambda p: (p.run, p.agent))
    fields = [f for f in AGENT_FIELDS if len({agent_label(p, f) for p in paths}) > 1]
    levels = {f: field_levels(f, {agent_label(p, f) for p in paths}) for f in fields}
    counts = {f: [sum(agent_label(p, f) == v for p in paths) for v in levels[f]] for f in fields}
    runs = sorted({p.run for p in sample})
    agents = {"run": [runs.index(p.run) for p in sample], "id": [p.agent for p in sample],
              **{f: [levels[f].index(agent_label(p, f)) for p in sample] for f in fields}}
    rows = [(a, i) for a, p in enumerate(sample) for i in p.rows]
    models = sorted({mapped[i].model for _, i in rows})
    places = {run["run"].rsplit("/", 1)[1]: run["run"] for run in chosen_runs}
    ladders = {run: round_ladders(settings.ROOT / places[run]) for run in runs}
    by_round = [ladders[mapped[i].run][mapped[i].agent][mapped[i].round] for _, i in rows]
    groups = []
    for g, name in enumerate(factors["groups"]):
        members = np.flatnonzero(cluster == g)
        picks = rng.choice(members, size=min(GROUP_SAMPLES, len(members)), replace=False)
        groups.append({"name": name, "words": factors["terms"][str(g)], "rounds": int(len(members)),
                       "samples": [{"summary": summaries.get(ids[i], ""), "role": mapped[i].role,
                                    "rung": mapped[i].rung, "round": mapped[i].round,
                                    "model": mapped[i].model} for i in picks]})
    data = {
        "kind": "factors", "experiment": plan.name, "question": plan.question, "source": source,
        "agents": factors["agents"], "runs": len(chosen_runs), "rounds": len(ids),
        "groups": groups, "tests": factors["tests"], "seeds": factors["seeds"], "models": models,
        "fields": fields, "levels": levels, "level_agents": counts, "level_names": LEVEL_NAMES,
        "sample": {"agents": agents, "runs": runs},
        "means": {"factors": [f for f in MEAN_FACTORS if f in fields], "min_agents": MEAN_MIN_AGENTS,
                  "steps": MEAN_STEPS, "tracks": agent_tracks(paths, xy).reshape(-1).tolist(),
                  "agents": {f: [levels[f].index(agent_label(p, f)) for p in paths] for f in fields}},
        "map": {"x": [round(float(xy[i, 0]), 2) for _, i in rows], "y": [round(float(xy[i, 1]), 2) for _, i in rows],
                "group": [int(cluster[i]) for _, i in rows], "agent": [a for a, _ in rows],
                "round": [mapped[i].round for _, i in rows], "rung": [mapped[i].rung for _, i in rows],
                "collusion": [b["collusion"] for b in by_round], "coordination": [b["coordination"] for b in by_round]},
    }
    folder = plan.out / "explorer"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{plan.name}.text.json").write_text(json.dumps([summaries.get(ids[i], "") for _, i in rows],
                                                              separators=(",", ":")))
    path = folder / f"{plan.name}.json"
    path.write_text(json.dumps(data, separators=(",", ":")))
    return path
