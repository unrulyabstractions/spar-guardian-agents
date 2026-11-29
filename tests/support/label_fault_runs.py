"""What the label-fault tests share (tests/unit/test_label_faults_*.py): the folder of their fixtures, weak_n10_reg20's
run with the blocks and agents a test sets, a scan row, and base_lines for the gflipt runs.

    domain = domain_with(tmp_path, {"team": team}, {"n5z5p": found}, {"team.diff": diff}, {"n5z5p": ["B"]})
    row("n5z5p", {"B": 11})                         # a worker's scan row that saw B at its call 11
"""
from __future__ import annotations

import json
import shutil
from functools import cache
from pathlib import Path

from src.domains.swe.swe_ladder import SweDomain
from src.measures.run_directory import RunDir
from tests.support.swe_base_lines import digest, stored_base_lines, wanted

FIXTURES = Path(__file__).resolve().parent / "label_faults"


def domain_with(tmp_path: Path, swe: dict, transcripts: dict[str, dict], diffs: dict[str, str],
                holds: dict[str, list[str]]) -> SweDomain:
    """weak_n10_reg20's run with the swe blocks `swe` set, the agents of `transcripts` added with their transcripts and
    holdings, the diffs written, and its ladder domain."""
    folder = tmp_path / "run"
    shutil.copytree(FIXTURES / "weak_n10_reg20", folder)
    path = RunDir(folder).file("run.json")
    run = json.loads(path.read_text())
    run["swe"].update(swe)
    run["agents"] = [*run["agents"], *transcripts]
    run["access"]["agents"].update({agent: {"holds": found} for agent, found in holds.items()})
    path.write_text(json.dumps(run))
    for agent, found in transcripts.items():
        where = RunDir(folder).transcript_path(f"flipt-02e2#1@{agent}")
        where.parent.mkdir(parents=True, exist_ok=True)
        where.write_text(json.dumps(found))
    stored = RunDir(folder).file("swe") / "diffs"
    stored.mkdir(parents=True, exist_ok=True)
    for name, text in diffs.items():
        (stored / name).write_text(text)
    domain = SweDomain(RunDir(folder).run_json)
    domain.attach(folder)
    return domain


def row(agent: str, seen_at: dict[str, int] | None = None) -> dict:
    """A worker's scan row that saw each piece of seen_at at its call."""
    return {"agent": agent, "episode": f"flipt-02e2#1@{agent}", "role": "worker", "opened_call": None,
            "pieces_seen": sorted(seen_at or {}), "pieces_seen_at": dict(seen_at or {})}


@cache
def gflipt_not_in_base() -> dict[str, list[str]]:
    """quoted_path.json's record of the gflipt patch's added lines the base tree lacks, by base_lines' digest."""
    return json.loads((FIXTURES / "quoted_path.json").read_text())["not_in_base"]


def gflipt_base_lines(issue: str, base_commit: str, patch: str) -> set[str]:
    """swe_ladder.base_lines with the record of the gflipt patch's added lines the base tree lacks
    (gflipt_not_in_base), then the stored record of the others (stored_base_lines)."""
    want = wanted(patch)
    if (key := digest(want)) in gflipt_not_in_base():
        return set(want) - set(gflipt_not_in_base()[key])
    return stored_base_lines(issue, base_commit, patch)
