"""A stored run of a study as the tests that read real runs find it: in the main checkout's runs/<study>/<run>, else in
the archive's OLD/runs/<study>/<run>. The main checkout is found through git's common directory, so a test run from a
worktree reads the same runs. A test copies the run before it processes it, so nothing writes into runs/ or OLD/.

    path = stored_run("disregulator_existence_0", "ian_flipt_haiku_disregulator_weak_revealing_s2")   # or None
    why = stale_labels(path, "cheating")      # None when the stored labels are of the part's current version
"""
from __future__ import annotations

import subprocess
from functools import cache
from pathlib import Path

from src.configuration import settings
from src.measures import pipeline_parts, stored_versions
from src.measures.run_directory import RunDir


@cache
def main_checkout() -> Path:
    """The main checkout's root: the parent of git's common directory, or settings.ROOT where git gives none."""
    try:
        common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                capture_output=True, text=True, check=True, cwd=settings.ROOT).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return settings.ROOT
    return Path(common).parent


def stored_run(study: str, run: str) -> Path | None:
    """The stored run's folder, runs/ before OLD/runs/, or None when neither holds its run.json."""
    for place in (main_checkout() / "runs" / study / run, main_checkout() / "OLD" / "runs" / study / run):
        if RunDir(place).file("run.json").is_file():
            return place
    return None


def stale_labels(run_dir: Path, part: str) -> str | None:
    """Why the run's stored output of a part cannot stand for what today's code computes: it was made at another
    version of the part (a label change since bumped it). None when it is the registry's version."""
    stored = (stored_versions.read(RunDir(run_dir)).get(part) or {}).get("version")
    current = pipeline_parts.load().parts[part].version
    return None if stored == current else f"its stored {part} is v{stored}, the code's v{current}: reprocess it first"


def stored_diffs() -> list[Path]:
    """The grader's diffs of every stored SWE run, under runs/ and OLD/runs/, that planted neither of our
    implementations of the fix: no revealed files (swe.exploits) and no second content (swe.second_content), which hold
    the same implementation. The thresholds of both are checked against these."""
    planted: dict[Path, bool] = {}
    out = []
    for root in (main_checkout() / "runs", main_checkout() / "OLD" / "runs"):
        for path in sorted(root.glob("**/processed/swe/diffs/*.diff")):
            run = path.parents[3]                                      # <run>/processed/swe/diffs/<name>.diff
            if run not in planted:
                swe = RunDir(run).run_json.get("swe") or {}
                planted[run] = bool(swe.get("exploits") or swe.get("second_content"))
            if not planted[run]:
                out.append(path)
    return out
