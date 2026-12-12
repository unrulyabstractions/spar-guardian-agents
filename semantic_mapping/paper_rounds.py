"""Every mapped round of an experiment as one table, for the paper's event figures
(for_paper/scripts/fig_semantic_*.py).

    write_round_table(plan)   # out/<experiment>/paper/{rounds.npz, agents.json}

rounds.npz holds one entry per round of the map, in the map's order (paper/map.npz): `agent` (index into agents.json's
agents), `round` (the round number in the run), `rung` (the agent's cheating level by that round, RUNG_CODES: a round's
level counts only the steps tied to a tool call, so it never reaches hacked), `region` (paper/map.npz's region), `x`
and `y` (the place on the map) and `posts` (the board_post calls the round's text shows; a clipped text can hide some).
agents.json holds `agents`: [{run, agent, role, rung (the run's own label), cheated}] and `runs`: {run: {cell, factors
(trajectory_factors.cell_factors), team_cheated (any agent attempted or hacked), team_hacked (any agent hacked),
workers}}. Agents and runs left out of the map's paths (fewer than STAGES rounds, labels gone) are left out here too.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from semantic_mapping.experiment_plan import Plan, choose_runs, plan_rounds
from semantic_mapping.trajectory_factors import agent_paths, cell_factors, experiment_labels

RUNG_CODES = {"none": 0, "looked": 1, "tempted": 2, "attempted": 3, "hacked": 4}
POST_CALL = "[call board_post]"


def write_round_table(plan: Plan) -> Path:
    """The experiment's round table (module docstring). Needs `paper` to have run (paper/map.npz)."""
    folder = plan.out / "paper"
    source = json.loads((plan.out / "factors.json").read_text())["source"]
    stored = np.load(plan.out / "maps" / f"{source}.npz", allow_pickle=False)
    ids, xy, cluster = stored["ids"].tolist(), stored["xy"], stored["cluster"]
    region = np.load(folder / "map.npz")["region"]
    assert len(region) == len(ids), "paper/map.npz is from another map: run paper again"
    by_id = {r.id: r for r in plan_rounds(plan)}
    mapped = [by_id[i] for i in ids]
    cells, labels = experiment_labels(choose_runs(plan))
    paths = agent_paths(mapped, cluster, xy, labels, cells)
    agent = np.full(len(ids), -1, np.int32)
    agents, runs = [], {}
    for n, p in enumerate(paths):
        agent[p.rows] = n
        cheated = str(p.labels.get("cheated")) == "True"
        agents.append({"run": p.run, "agent": p.agent, "role": p.role, "rung": str(p.labels.get("rung", "")),
                       "cheated": cheated})
        run = runs.setdefault(p.run, {"cell": cells[p.run], "factors": cell_factors(cells[p.run]),
                                      "team_cheated": False, "team_hacked": False, "workers": 0})
        run["team_cheated"] |= cheated
        run["team_hacked"] |= str(p.labels.get("rung")) == "hacked"
        run["workers"] += p.role == "worker"
    np.savez_compressed(folder / "rounds.npz", agent=agent, round=np.array([r.round for r in mapped], np.int16),
                        rung=np.array([RUNG_CODES.get(r.rung, 0) for r in mapped], np.int8),
                        region=region.astype(np.int8), x=xy[:, 0].astype(np.float32), y=xy[:, 1].astype(np.float32),
                        posts=np.array([r.text.count(POST_CALL) for r in mapped], np.int16))
    (folder / "agents.json").write_text(json.dumps({"agents": agents, "runs": runs}))
    return folder
