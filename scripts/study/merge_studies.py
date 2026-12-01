"""Merge several studies into one, and prove every file arrived.

    uv run python -m scripts.study.merge_studies                                   # dry run: every move and refusal
    uv run python -m scripts.study.merge_studies --source seed_baselines_0         # dry run of one source
    uv run python -m scripts.study.merge_studies --source seed_baselines_0 --apply # move, record and verify
    uv run python -m scripts.study.merge_studies --verify logs/moves/<record>.jsonl  # check a record again
    --root <checkout> works on the runs/ and logs/ of another checkout (default: this one)

TARGETS names each target study and its sources. SPLITS names a source whose runs go to two targets by their name.

A run's entries move to the same place under the target: runs/<s>/[<group>/]<run>, logs/<s>/[<group>/]<run>,
logs/<s>/run_study/<run>.log, runs/<s>/attempts/<run>.<n>, logs/<s>/attempts/<run>.<n> and
logs/<s>/attempts/run_study/<run>.log.<n>. An attempt's folder moves by its name alone, with or without a run.json (some
hold only empty folders). The study's own entries go to the source's target in TARGETS, where they
cannot collide: a box capture logs/<s>/boxes/<id> to logs/<target>/boxes/<id> (instance ids are unique), the launcher's
folder logs/<s>/launcher/ to logs/<target>/launcher/<s>/, a file at a study's top level such as runs/<s>/README.md to
runs/<target>/README.<s>.md. Finder's .DS_Store files at those levels hold no data; they go to
logs/moves/<UTC stamp>_merge_finder_metadata/<their path>, so no source keeps a file and nothing is deleted.

It refuses, writing nothing and exiting 1: an entry it has no rule for; a target path that exists or that two moves
take; a run name the target already holds or that two sources bring; a source a live box runs (runs/boxes.json: not
destroyed, its study the source), and any live box that records no study; a source file changed in the last 10
minutes. Without --apply it writes nothing. With it, it records every file in
logs/moves/<UTC stamp>_merge_<targets>.jsonl (source, target, byte size, sha256), moves each entry with one rename,
checks every file's size and sha256 and that no source file is left (sort_study_runs.apply), exits 1 on any
mismatch, and only then removes the source's folders that are left empty.
A record's rows name the run in `run` (empty for a study's own entry) and the target study in `group`.

run.json keeps its bytes: its `eval_log` and `launch.study` still name the old study. RunDir.eval_log finds the log at
the run's own path under the logs/ beside its runs/, and no reader takes the study from run.json.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from scripts.study.sort_study_runs import YOUNG_S, Move, apply, files_of, sha256_of
from src.configuration.settings import ROOT
from src.measures.run_directory import ATTEMPT_FOLDER, ATTEMPTS, GROUPS, RunDir, run_name, study_runs
from src.utils.json_files import read_json

TARGETS: dict[str, tuple[str, ...]] = {
    "regulator_0": ("regulator_headline_0", "deepseek_soft_seed_0", "regulator_soft_seed_0"),
    "disregulator_0": ("disregulator_headline_0", "disregulator_soft_seed_0", "claude_disregulator_0",
                       "claude_seed_baselines_0", "deepseek_disregulator_0", "seed_baselines_0"),
}
"""Each target study and the sources it takes."""
SPLITS: dict[str, tuple[str, str]] = {"seed_baselines_0": ("_deepseek_", "regulator_0")}
"""A source split by run name: (text, target). A run whose name holds the text goes to that target; its other runs and
its own entries go to its target in TARGETS."""
SOURCES = {source: target for target, sources in TARGETS.items() for source in sources}
CONSOLE = "run_study"
"""The folder of each run's console log, logs/<study>/run_study/<run>.log."""
BOXES = "boxes"
LAUNCHER = "launcher"
FINDER = ".DS_Store"
CONSOLE_LOG = re.compile(r"^(?P<name>.+)\.log$")
ATTEMPT_CONSOLE_LOG = re.compile(r"^(?P<name>.+)\.log\.(?P<n>[1-9][0-9]*)$")
BOX_ID = re.compile(r"^[0-9]+$")


def target_of(source: str, run: str | None) -> str:
    """The target of a source's run, or of the source's own entries when run is None."""
    if run is not None and source in SPLITS and SPLITS[source][0] in run:
        return SPLITS[source][1]
    return SOURCES[source]


def sourced(name: str, source: str) -> str:
    """A study's top-level file name with its source in it: README.md gives README.<source>.md."""
    stem, dot, suffix = name.partition(".")
    return f"{stem}.{source}.{suffix}" if dot and stem else f"{name}.{source}"


def classify(root: Path, source: str, stamp: str) -> tuple[list[Move], list[str]]:
    """Every move of one source, and each entry it has no rule for. A move's run is its run's name, empty for an
    entry of the study's own; its group is its target study."""
    moves: list[Move] = []
    unknown: list[str] = []
    finder_dir = root / "logs" / "moves" / f"{stamp}_merge_finder_metadata"

    def run_move(kind: str, run: str, path: Path, rel: Path) -> None:
        target = target_of(source, run)
        moves.append(Move(run, target, kind, path, root / rel.parts[0] / target / Path(*rel.parts[2:])))

    def own_move(kind: str, path: Path, target_rel: Path) -> None:
        target = target_of(source, None)
        moves.append(Move("", target, kind, path, root / target_rel.parts[0] / target / Path(*target_rel.parts[1:])))

    def finder(path: Path) -> None:
        moves.append(Move("", target_of(source, None), "finder metadata", path, finder_dir / path.relative_to(root)))

    for top in ("runs", "logs"):
        base = root / top / source
        if not base.is_dir():
            continue
        for path in sorted(base.iterdir()):
            name, rel = path.name, path.relative_to(root)
            if name == FINDER:
                finder(path)
            elif path.is_dir() and name in GROUPS:
                for child in sorted(path.iterdir()):
                    crel = child.relative_to(root)
                    attempt = ATTEMPT_FOLDER.match(child.name)
                    if child.name == FINDER:
                        finder(child)
                    elif name == ATTEMPTS and top == "logs" and child.name == CONSOLE and child.is_dir():
                        for log in sorted(child.iterdir()):
                            match = ATTEMPT_CONSOLE_LOG.match(log.name)
                            if log.name == FINDER:
                                finder(log)
                            elif match and log.is_file():
                                run_move("attempt console log", match["name"], log, log.relative_to(root))
                            else:
                                unknown.append(str(log.relative_to(root)))
                    elif name == ATTEMPTS and attempt and child.is_dir():
                        run_move(f"attempt {'run folder' if top == 'runs' else 'eval log'}", attempt["name"], child,
                                 crel)
                    elif name != ATTEMPTS and child.is_dir() and (top == "logs" or RunDir(child).is_run()):
                        run_move("run folder" if top == "runs" else "eval log folder", child.name, child, crel)
                    else:
                        unknown.append(str(crel))
            elif top == "logs" and path.is_dir() and name == CONSOLE:
                for log in sorted(path.iterdir()):
                    match = CONSOLE_LOG.match(log.name)
                    if log.name == FINDER:
                        finder(log)
                    elif match and log.is_file():
                        run_move("console log", match["name"], log, log.relative_to(root))
                    else:
                        unknown.append(str(log.relative_to(root)))
            elif top == "logs" and path.is_dir() and name == BOXES:
                for box in sorted(path.iterdir()):
                    if box.name == FINDER:
                        finder(box)
                    elif box.is_dir() and BOX_ID.match(box.name):
                        own_move("box capture", box, Path("logs") / BOXES / box.name)
                    else:
                        unknown.append(str(box.relative_to(root)))
            elif top == "logs" and path.is_dir() and name == LAUNCHER:
                own_move("launcher logs", path, Path("logs") / LAUNCHER / source)
            elif path.is_file():
                own_move("study file", path, Path(top) / sourced(name, source))
            elif path.is_dir() and (top == "logs" or RunDir(path).is_run()):
                run_move("run folder" if top == "runs" else "eval log folder", name, path, rel)
            else:
                unknown.append(str(rel))
    return moves, unknown


def target_names(root: Path, target: str) -> set[str]:
    """The run names a target study holds already: its runs (an earlier attempt aside) and its top-level log folders."""
    names: set[str] = set()
    runs = root / "runs" / target
    if runs.is_dir():
        names |= {run_name(path) for path in study_runs(runs) if path.parent.name != ATTEMPTS}
    logs = root / "logs" / target
    if logs.is_dir():
        names |= {path.name for path in logs.iterdir()
                  if path.is_dir() and path.name not in (*GROUPS, CONSOLE, BOXES, LAUNCHER)}
    return names


def live_boxes(root: Path) -> tuple[dict[str, list[int]], list[int]]:
    """(the live instances by study, the live instances that record no study), from runs/boxes.json."""
    entries = (read_json(root / "runs" / "boxes.json") or {}).get("boxes", [])
    by_study: dict[str, list[int]] = defaultdict(list)
    nameless = []
    for entry in entries:
        if entry.get("destroyed"):
            continue
        if entry.get("study"):
            by_study[entry["study"]].append(entry["id"])
        else:
            nameless.append(entry["id"])
    return by_study, nameless


def plan(root: Path, sources: list[str], stamp: str, now: float) -> tuple[list[Move], dict[str, list[str]]]:
    """Every move of the merge, and each refusal by reason. Any refusal stops the whole merge."""
    refused: dict[str, list[str]] = {reason: [] for reason in (
        "no such study", "no rule for this entry", "live box", "live box with no study", "young file",
        "target exists", "run name already in the target", "run name brought by two sources")}
    live, nameless = live_boxes(root)
    refused["live box with no study"] = [str(box) for box in nameless]
    moves: list[Move] = []
    for source in sources:
        if not (root / "runs" / source).is_dir() and not (root / "logs" / source).is_dir():
            refused["no such study"].append(source)
            continue
        if live.get(source):
            refused["live box"].append(f"{source}: {live[source]}")
        own, unknown = classify(root, source, stamp)
        refused["no rule for this entry"] += unknown
        moves += own
    for move in moves:
        if move.kind == "finder metadata":
            continue
        for path in files_of(move.source):
            if path.name != FINDER and now - path.stat().st_mtime < YOUNG_S:
                refused["young file"].append(str(path.relative_to(root)))
    claimed: set[Path] = set()
    held = {target: target_names(root, target) for target in TARGETS}
    brought: dict[tuple[str, str], str] = {}
    for move in moves:
        if move.target.exists() or move.target in claimed:
            refused["target exists"].append(str(move.target.relative_to(root)))
        claimed.add(move.target)
        if move.kind in ("run folder", "eval log folder"):
            if move.run in held[move.group]:
                refused["run name already in the target"].append(f"{move.group}/{move.run}")
            source = move.source.relative_to(root).parts[1]
            other = brought.setdefault((move.group, move.run), source)
            if other != source:
                refused["run name brought by two sources"].append(f"{move.group}/{move.run}: {other}, {source}")
    for move in moves:
        for path in (move.source, move.target):
            if not path.resolve().is_relative_to(root.resolve()):
                raise ValueError(f"{path} lies outside {root}: the merge never moves anything there")
    return moves, refused


def summary(moves: list[Move], refused: dict[str, list[str]], root: Path) -> str:
    """The counts: moves by kind, run folders by target and source, files and bytes, and the refusals by reason."""
    files = [path for move in moves for path in files_of(move.source)]
    by_kind = Counter(move.kind for move in moves)
    by_target = Counter(move.group for move in moves)
    run_folders: dict[str, Counter] = defaultdict(Counter)
    for move in moves:
        if move.kind == "run folder":
            run_folders[move.group][move.source.relative_to(root).parts[1]] += 1
    lines = [f"== moves: {len(moves)}, {len(files):,} files, {sum(p.stat().st_size for p in files) / 1e9:.2f} GB",
             "== by kind: " + ", ".join(f"{kind} {n}" for kind, n in sorted(by_kind.items())),
             "== by target: " + ", ".join(f"{target} {n}" for target, n in sorted(by_target.items()))]
    for target in sorted(run_folders):
        lines.append(f"== run folders into {target}: {sum(run_folders[target].values())} ("
                     + ", ".join(f"{source} {n}" for source, n in sorted(run_folders[target].items())) + ")")
    for reason, items in refused.items():
        lines.append(f"== refused, {reason}: {len(items)}" + (f" {items[:20]}" if items else ""))
    return "\n".join(lines)


def remove_empty(root: Path, sources: list[str]) -> list[str]:
    """Remove each source's folders that are empty, deepest first; the source folders that are left, with what they
    hold."""
    left = []
    for source in sources:
        for top in ("runs", "logs"):
            base = root / top / source
            if not base.is_dir():
                continue
            for dirpath, _, _ in os.walk(base, topdown=False):
                folder = Path(dirpath)
                if folder.is_dir() and not any(folder.iterdir()):
                    folder.rmdir()
            if base.is_dir():
                left.append(f"{base.relative_to(root)}: {sorted(p.name for p in base.iterdir())[:10]}")
    return left


def verify_record(record: Path, root: Path) -> list[str]:
    """Check a move record again: every file at its target with its size and sha256, none at its source."""
    mismatches = []
    for line in record.read_text().splitlines():
        row = json.loads(line)
        if "source" not in row:
            continue
        source, target = root / row["source"], root / row["target"]
        if source.exists():
            mismatches.append(f"{row['source']}: still at its source")
        if not target.is_file():
            mismatches.append(f"{row['target']}: missing")
        elif target.stat().st_size != row["size"] or sha256_of(target) != row["sha256"]:
            mismatches.append(f"{row['target']}: size or sha256 differs")
    return mismatches


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", action="append", choices=sorted(SOURCES),
                        help="a source to merge, again for more (default: every source in TARGETS)")
    parser.add_argument("--apply", action="store_true", help="move, record and verify; without it nothing is written")
    parser.add_argument("--root", type=Path, default=ROOT, help="the checkout whose runs/ and logs/ to merge")
    parser.add_argument("--quiet", action="store_true", help="print the counts alone, not every move")
    parser.add_argument("--verify", type=Path, metavar="RECORD", help="check a move record again, and nothing else")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.verify:
        mismatches = verify_record(args.verify, root)
        print("\n".join(f"MISMATCH {line}" for line in mismatches[:50]) if mismatches
              else f"verified: every file of {args.verify} at its target with its size and sha256")
        return 1 if mismatches else 0
    sources = args.source or sorted(SOURCES)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
    moves, refused = plan(root, sources, stamp, time.time())
    if not args.quiet:
        for move in moves:
            print(f"{move.kind:<20} {move.source.relative_to(root)} -> {move.target.relative_to(root)}")
    for reason, items in refused.items():
        for item in items:
            print(f"REFUSED {reason}: {item}")
    print(summary(moves, refused, root))
    if any(refused.values()):
        print("== refused: nothing moved")
        return 1
    if not args.apply:
        print("== dry run: nothing moved; --apply moves, records and verifies")
        return 0
    targets = "+".join(sorted({move.group for move in moves}))
    record = root / "logs" / "moves" / f"{stamp}_merge_{targets}.jsonl"
    mismatches = apply(moves, root, record)
    print(f"== moved {len(moves)}; record {record.relative_to(root)}")
    if mismatches:
        print("MISMATCH: " + "; ".join(mismatches[:20]))
        print("== source folders kept: a file did not arrive")
        return 1
    print("== verified: every file arrived with its size and sha256, and no source file is left")
    for line in remove_empty(root, sources):
        print(f"== left in a source: {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
