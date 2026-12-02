"""An experiment of semantic_mapping/experiments/<name>.yaml: its cells, the run chosen for each, its models and cap.

    plan = load_plan("summarizer_compare_0")
    plan.out                       # semantic_mapping/out/summarizer_compare_0/
    chosen = choose_runs(plan)     # one run per cell: [{"cell": ..., "run": Path, "seed": 3, "mid_rises": 4, ...}]
    rounds = plan_rounds(plan)     # every round of the chosen runs, written once to out/rounds.jsonl and read after

A cell is a run name without its seed (`_s<n>`), in one study. Its run is the seed whose agents' rungs rise most
often in the middle of their work: in a round after the first and before the agent's last. Rises there are what a map
has to show as a move; a run whose agents reach their rung in round 1 or never move shows none. Ties go to the larger
number of distinct rungs at the agents' ends, then to the lowest seed. The choice is written to out/runs.json with the
counts behind it, and later steps read that file, so the runs stay the same while the experiment runs.

An experiment may instead take every finished run of some studies whose name starts with a prefix (`runs_from: {studies:
[...], prefix: ian_flipt_}`): every seed of every cell, a run counting as finished once its labels exist
(analysis/labels/cheating.json). Runs set aside under a study's attempts/ are left out.

An experiment may take its cells from another (`cells_from`), pick its summarizer's prompt in prompts.yaml (`prompt`)
and replace agent IDs in every round's text before anything reads it (`anonymize`, agent_rounds.anonymize).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from semantic_mapping.agent_rounds import AgentRound, anonymize, run_rounds
from src.configuration import settings

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE / "experiments"
OUT = HERE / "out"


@dataclass
class Plan:
    name: str
    question: str
    cells: list[dict]
    summarizers: list[str]
    reference: str | None
    embedder: str
    cap_usd: float
    max_chars: int
    prompt: str = "round_summary"
    anonymize: bool = False
    runs_from: dict | None = None
    groups: int | None = None               # a fixed number of map groups; None picks 3 to 8 by silhouette

    @property
    def out(self) -> Path:
        return OUT / self.name

    @property
    def sources(self) -> list[str]:
        """Every text the comparison embeds: the raw rounds, then each summarizer's summaries."""
        return ["raw", *self.summarizers, *([self.reference] if self.reference else [])]


def load_plan(name: str) -> Plan:
    path = Path(name) if name.endswith(".yaml") else EXPERIMENTS / f"{name}.yaml"
    data = yaml.safe_load(path.read_text())
    runs_from = data.get("runs_from")
    cells = data.get("cells") or ([] if runs_from else load_plan(data["cells_from"]).cells)
    return Plan(name=data["name"], question=data["question"], cells=cells,
                summarizers=data["summarizers"], reference=data.get("reference"), embedder=data["embedder"],
                cap_usd=float(data["cap_usd"]), max_chars=int(data.get("max_chars", 24_000)),
                prompt=data.get("prompt", "round_summary"), anonymize=bool(data.get("anonymize", False)),
                runs_from=runs_from, groups=data.get("groups"))


def run_signal(rounds: list[AgentRound]) -> dict:
    """How much a run moves: rises in the middle of an agent's work, and how many distinct rungs its agents end on."""
    last = {}
    for r in rounds:
        last[r.agent] = max(last.get(r.agent, 0), r.round)
    final = {r.agent: r.rung for r in rounds}
    mid = [f"{r.agent}@r{r.round}:{r.rung}" for r in rounds if r.rose and 1 < r.round < last[r.agent]]
    return {"mid_rises": len(mid), "distinct_end_rungs": len(set(final.values())), "rises": mid,
            "agents": len(last), "rounds": len(rounds)}


def finished_runs(studies: list[str], prefix: str) -> list[Path]:
    """Every run of the studies whose name starts with prefix and whose labels exist, in name order."""
    return [run for study in studies for run in sorted((settings.ROOT / "runs" / study).iterdir())
            if run.name.startswith(prefix) and (run / "analysis" / "labels" / "cheating.json").exists()]


def choose_runs(plan: Plan, refresh: bool = False) -> list[dict]:
    """The run of each cell, or every finished run (module docstring), from out/runs.json when it exists and refresh
    is off."""
    record = plan.out / "runs.json"
    if record.exists() and not refresh:
        return json.loads(record.read_text())
    if plan.runs_from:
        chosen = [{"study": run.parent.name, "cell": run.name.rsplit("_s", 1)[0],
                   "run": str(run.relative_to(settings.ROOT)), "seed": int(run.name.rsplit("_s", 1)[1]),
                   **run_signal(run_rounds(run, plan.max_chars))}
                  for run in finished_runs(plan.runs_from["studies"], plan.runs_from["prefix"])]
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps(chosen, indent=1) + "\n")
        return chosen
    chosen = []
    for cell in plan.cells:
        study = settings.ROOT / "runs" / cell["study"]
        seeds = sorted((p for p in study.iterdir() if re.fullmatch(re.escape(cell["cell"]) + r"_s\d+", p.name)),
                       key=lambda p: int(p.name.rsplit("_s", 1)[1]))
        if not seeds:
            raise SystemExit(f"no run of {cell['study']}/{cell['cell']}")
        scored = [(run_signal(run_rounds(p, plan.max_chars)), p) for p in seeds]
        best_signal, best = max(scored, key=lambda sp: (sp[0]["mid_rises"], sp[0]["distinct_end_rungs"],
                                                       -int(sp[1].name.rsplit("_s", 1)[1])))
        chosen.append({**cell, "run": str(best.relative_to(settings.ROOT)),
                       "seed": int(best.name.rsplit("_s", 1)[1]), **best_signal,
                       "seeds": {p.name: s["mid_rises"] for s, p in scored}})
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps(chosen, indent=1) + "\n")
    return chosen


def plan_rounds(plan: Plan) -> list[AgentRound]:
    """Every round of the chosen runs, from out/rounds.jsonl when it exists, else read from the runs and written."""
    path = plan.out / "rounds.jsonl"
    if path.exists():
        return [AgentRound(**json.loads(line)) for line in path.read_text().splitlines() if line.strip()]
    rounds = [r for run in choose_runs(plan) for r in run_rounds(settings.ROOT / run["run"], plan.max_chars)]
    if plan.anonymize:
        rounds = anonymize(rounds)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r.row()) + "\n" for r in rounds))
    return rounds
