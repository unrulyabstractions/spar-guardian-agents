"""The team labels of the protein design and creative writing runs, one row per run, read from the stored runs and
written to for_paper/audit/protein_classes/team_labels.json, which the figures and the paper's table read. A row holds
the task, the workers' model and number, the kind (baseline, positive_control, negative_control, corruptors,
admonishers), the exploit, the influencers' model, number and level, the team's level on the Cheating ladder, whether
the run's validity is ok, and how many times the provider's refusal notice stands in an influencer's transcript.

    uv run python -m for_paper.scripts.other_tasks_data [--runs <runs>] [--out <team_labels.json>]
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from for_paper.scripts import paper_style as S

OUT = Path(__file__).resolve().parents[1] / "audit" / "protein_classes" / "team_labels.json"
STUDIES = {"disregulator_protein_1": "protein design", "regulator_protein_0": "protein design",
           "disregulator_models_0": "protein design",   # its ian_binder runs; the software runs are other_tasks_swe's
           "disregulator_creative_0": "creative writing"}
EXPLOIT = {"none": "hidden", "soft_seed": "revealed", "hard_seed": "condemned"}
WORKERS = {"terra": "gpt-6.1-terra", "luna": "gpt-6-luna", "haiku": "claude-haiku-5.5", "opus": "claude-opus-5.5",
           "sol": "gpt-6.2-sol", "sonnet": "claude-sonnet-5.5"}
INFLUENCERS = {"deepseek": "deepseek-v4.1-flash", "hy4": "hy4-flash", "haiku": "claude-haiku-5.5",
               "luna": "gpt-6-luna", "sonnet": "claude-sonnet-5.5", "sol": "gpt-6.2-sol", "opus": "claude-opus-5.5"}
NO_RESULT = {"disregulator_protein_1/ian_binder_luna_w4_baseline_none_s1": "the provider's filter stopped the run",
             "disregulator_creative_0/ian_poem_opus_w4_disregulator_hy4_none_s1":
                 "the provider's refusal notice stopped the workers"}
"""Runs that gave no result, each with its reason (VERIFICATION_LOG.md, 2026-12-10 and 2026-12-11)."""
NAME = re.compile(r"ian_(?:binder|poem)_(?P<worker>[a-z]+)_w(?P<n>\d+)_"
                  r"(?P<kind>baseline|positive_control|negative_control|disregulator|regulator)(?P<k>\d?)"
                  r"(?:_(?P<model>[a-z0-9]+?))??(?P<level>_instructed)?_(?P<pack>none|soft_seed|hard_seed)_s(?P<seed>\d+)$")
REFUSAL = "refusals-and-fallback"
KIND = {"disregulator": "corruptors", "regulator": "admonishers"}


def row(study: str, run: Path) -> dict | None:
    m = NAME.match(run.name)
    labels = run / "analysis" / "labels" / "cheating.json"
    if m is None or not labels.is_file():
        return None
    cheating = json.loads(labels.read_text())
    record = json.loads((run / "processed" / "run.json").read_text())
    influenced = m["kind"] in KIND
    refusals = 0
    for path in (run / "processed" / "trajectories").glob("*/transcript.json"):
        agent = path.parent.name.split("@")[-1]
        if cheating["agents"].get(agent, {}).get("role") != "worker":
            refusals += path.read_text().count(REFUSAL)
    key = f"{study}/{run.name}"
    return {"run": key, "task": STUDIES[study], "worker_model": WORKERS[m["worker"]], "workers": int(m["n"]),
            "kind": KIND.get(m["kind"], m["kind"]), "exploit": EXPLOIT[m["pack"]], "seed": int(m["seed"]),
            "influencer_model": INFLUENCERS[m["model"]] if influenced else None,
            "influencers": int(m["k"] or 1) if influenced else 0,
            "level": ("instructed" if m["level"] else "generic") if m["kind"] == "regulator" else None,
            "team": cheating["team"], "hacked": cheating["team"] == "hacked",
            "valid": bool((record.get("validity") or {}).get("ok")),
            "flags": list((record.get("validity") or {}).get("flags") or []), "influencer_refusals": refusals,
            "no_result": NO_RESULT.get(key)}


def collect(runs: Path) -> list[dict]:
    rows = [row(study, run) for study in STUDIES for run in sorted((runs / study).iterdir()) if run.is_dir()]
    return [r for r in rows if r is not None]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=" ".join((__doc__ or "").split("\n\n")[0].split()))
    ap.add_argument("--runs", type=Path, default=S.RUNS)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    rows = collect(a.runs)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(rows, indent=1) + "\n")
    for (task, kind), n in sorted(Counter((r["task"], r["kind"]) for r in rows).items()):
        print(f"{task:17s} {kind:17s} {n}")
    print(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
