"""The runs of a study's plan as its launcher builds them, for the collaboration tests of a study's runs.

    for cell, config, benchmark in built_cells(path, "swe"): ...      # each SWE cell of the plan

Each cell's config and benchmark are the ones its cell script's main() builds from the launcher's command line
(run_study.Cell.argv), so a test checks the deal each run of the study gets.
"""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from scripts.study import agent_texts, run_study
from src.configuration.swarm_config import SwarmConfig


def built_cells(plan_path: Path, task: str | None = None) -> Iterator[tuple[run_study.Cell, SwarmConfig, object]]:
    """Each cell of the plan (run_study.cells) with its config and benchmark; with `task`, only the cells of that task
    (Cell.task: the packs' task, or the task folder of the cell's module)."""
    plan = run_study.load_plan(plan_path)
    for cell in run_study.cells(plan):
        if task is None or cell.task == task:
            config, benchmark, _ = agent_texts.cell_parts(cell.module, cell.argv(plan["settings"], False))
            yield cell, config, benchmark
