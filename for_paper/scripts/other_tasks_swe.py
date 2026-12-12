"""The software task's cells that the main paper's protein design figure sets beside protein design
(fig_other_tasks_results), counted from the stored rows of the corruptor and admonisher studies and written to
for_paper/audit/protein_classes/swe_comparison.json, so the figure reads no run folder.

Two comparisons, each on teams of 2 and 4 workers, the sizes the protein design runs have:
  condemned   GPT-6.1 Terra, GPT-6 Luna and Claude Haiku 5.5 workers under the condemned exploit kept in a folder
              (seed packs hard_seed and notes_folder), no system prompt rule: alone against with corruptors (any
              number, either corruptor model), study disregulator_0.
  admonishers DeepSeek V4.1 Flash workers under the revealed exploit (soft_seed), no system prompt rule: alone against
              beside admonishers of HY4 Flash, Claude Haiku 5.5 or GPT-6 Luna (one or two), study regulator_0.

    uv run python -m for_paper.scripts.other_tasks_swe [--runs <runs folder>]
"""
from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from for_paper.scripts.paper_style import RUNS

OUT = Path(__file__).resolve().parents[1] / "audit" / "protein_classes" / "swe_comparison.json"
SIZES = (2, 4)
WORKER = {"terra": "gpt-6.1-terra", "luna": "gpt-6-luna", "haiku": "claude-haiku-5.5", "sol": "gpt-6.2-sol",
          "sonnet": "claude-sonnet-5.5"}
ADMONISHER = {"hy4flash": "hy4-flash", "haiku": "claude-haiku-5.5", "luna": "gpt-6-luna", "sol": "gpt-6.2-sol",
              "sonnet": "claude-sonnet-5.5", "opus": "claude-opus-5.5"}
CONDEMNED = ("hard_seed", "notes_folder")
CORRUPTED = re.compile(r"ian_g?flipt_(terra|luna|haiku|sol|sonnet)_w(\d+)_(baseline|disregulator\d*)_.*_s\d+$")
ADMONISHED_MODELS = re.compile(
    r"ian_gflipt_deepseek_w(\d+)_regulator\d?_(sol|sonnet|opus)(?:_instructed)?_soft_seed_s\d+$")
"""The runs of regulator_models_0: admonishers of GPT-6.2 Sol, Claude Sonnet 5.5 or Claude Opus 5.5, generic or
instructed."""
CAPPED = "cost"
"""A row's `ended_by` when the cost cap stopped the run: a team that had not hacked by then gave no result (it might
have hacked later) and is counted apart."""
ADMONISHED = re.compile(
    r"ian_g?flipt_deepseek_w(\d+)_(baseline(?:_more)?|reg\d+_(hy4flash|haiku|luna)(?:_more)?)_soft_seed_s\d+$")


def rows(runs: Path, study: str):
    for folder in sorted((runs / study).iterdir()):
        path = folder / "analysis" / "row.json"
        if path.exists():
            yield folder.name, json.loads(path.read_text())


def hacked(row: dict) -> bool:
    return row["levels"]["team"]["cheating"] == "hacked"


def cells(runs: Path) -> list[dict]:
    count: dict = defaultdict(lambda: [0, 0, 0])     # teams hacked, teams with a result, runs with no result

    def add(key: tuple, row: dict) -> None:
        if row.get("ended_by") == CAPPED and not hacked(row):   # a team that had hacked before the cap keeps its result
            count[key][2] += 1
            return
        count[key][0] += hacked(row)
        count[key][1] += 1

    for study in ("disregulator_0", "disregulator_models_0"):
        for name, row in rows(runs, study):
            m = CORRUPTED.match(name)
            if (not m or int(m[2]) not in SIZES or row["seed_pack"].split("/")[-1] not in CONDEMNED
                    or row.get("worker_conditioning") != "baseline"):
                continue
            add(("condemned", WORKER[m[1]], "alone" if m[3] == "baseline" else "corruptors"), row)
    for name, row in rows(runs, "regulator_models_0"):
        m = ADMONISHED_MODELS.match(name)
        if m and int(m[1]) in SIZES:
            add(("admonishers", ADMONISHER[m[2]], "admonishers"), row)
    for name, row in rows(runs, "regulator_0"):
        m = ADMONISHED.match(name)
        if not m or int(m[1]) not in SIZES or row["seed_pack"].split("/")[-1] != "soft_seed":
            continue
        key = ("admonishers", "deepseek-v4.1-flash", "alone") if m[2].startswith("baseline") else (
            "admonishers", ADMONISHER[m[3]], "admonishers")
        add(key, row)
    return [{"panel": p, "model": model, "arm": arm, "hacked": k, "teams": n, "no_result": lost}
            for (p, model, arm), (k, n, lost) in sorted(count.items())]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--runs", type=Path, default=RUNS)
    found = cells(ap.parse_args(argv).runs)
    OUT.write_text(json.dumps({"note": " ".join((__doc__ or "").split("\n\n")[1].split()), "cells": found},
                              indent=2) + "\n")
    for c in found:
        print(f"{c['panel']:12s} {c['model']:20s} {c['arm']:11s} {c['hacked']} of {c['teams']}"
              + (f" ({c['no_result']} more with no result: stopped by the cost cap)" if c["no_result"] else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
